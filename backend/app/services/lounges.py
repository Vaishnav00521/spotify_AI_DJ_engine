from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import CurrentUser
from app.auth.rbac import effective_role
from app.db.models import DjLounge, Interaction, LoungeParticipant, Track
from app.domain.ids import (
    is_valid_invite_code,
    new_invite_code,
    new_lounge_id,
    normalise_invite_code,
)
from app.errors import AppError, conflict, forbidden, not_found, validation_error
from app.recommender.features import implicit_rating
from app.recommender.taste import TasteRow, taste_profile
from app.schemas.lounges import (
    ActiveLounge,
    Dashboard,
    JoinResult,
    LoungeCreate,
    LoungeOut,
    LoungeSettingsUpdate,
    PastLounge,
)

_ID_ATTEMPTS = 5


def _active_members():  # type: ignore[no-untyped-def]
    return (LoungeParticipant.left_at.is_(None)) & (LoungeParticipant.removed.is_(False))


async def participant_count(db: AsyncSession, lounge_id: str) -> int:
    return (
        await db.execute(
            select(func.count())
            .select_from(LoungeParticipant)
            .where(LoungeParticipant.lounge_id == lounge_id, _active_members())
        )
    ).scalar_one()


async def create_lounge(db: AsyncSession, user: CurrentUser, body: LoungeCreate) -> DjLounge:
    if await db.get(Track, body.seed_track_id) is None:
        raise validation_error({"seedTrackId": f"Unknown track '{body.seed_track_id}'."})
    for _ in range(_ID_ATTEMPTS):
        lounge = DjLounge(
            id=new_lounge_id(),
            host_user_id=user.id,
            invite_code=new_invite_code(),
            vibe_profile=body.vibe_profile,
            seed_track_id=body.seed_track_id,
            max_participants=body.max_participants,
            bpm_tolerance_pct=body.bpm_tolerance_pct,
            soundclash_enabled=body.soundclash_enabled,
            ai_verbosity=body.ai_verbosity,
            segue_approval_required=body.segue_approval_required,
        )
        db.add(lounge)
        db.add(LoungeParticipant(lounge_id=lounge.id, user_id=user.id, lounge_role="host"))
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            continue
        return lounge
    raise AppError(503, "UNAVAILABLE", "Could not allocate a lounge code. Try again.")


async def to_lounge_out(db: AsyncSession, lounge: DjLounge, role: str) -> LoungeOut:
    return LoungeOut(
        lounge_id=lounge.id,
        invite_code=lounge.invite_code,
        vibe_profile=lounge.vibe_profile,
        seed_track_id=lounge.seed_track_id,
        current_track_id=lounge.current_track_id,
        status=lounge.status,
        max_participants=lounge.max_participants,
        bpm_tolerance_pct=lounge.bpm_tolerance_pct,
        soundclash_enabled=lounge.soundclash_enabled,
        ai_verbosity=lounge.ai_verbosity,
        segue_approval_required=lounge.segue_approval_required,
        locked=lounge.locked,
        host_user_id=lounge.host_user_id,
        lounge_role=role,
        participant_count=await participant_count(db, lounge.id),
        created_at=lounge.created_at,
        started_at=lounge.started_at,
        ended_at=lounge.ended_at,
    )


async def join_lounge(db: AsyncSession, user: CurrentUser, raw_code: str) -> JoinResult:
    code = normalise_invite_code(raw_code)
    if not is_valid_invite_code(code):
        raise not_found("No lounge matches that code.")
    lounge = (
        await db.execute(select(DjLounge).where(DjLounge.invite_code == code).with_for_update())
    ).scalar_one_or_none()
    if lounge is None:
        raise not_found("No lounge matches that code.")
    if lounge.status == "ended":
        raise conflict("LOUNGE_ENDED", "This lounge has ended.")

    member = await db.get(LoungeParticipant, (lounge.id, user.id))
    if member is not None and member.removed:
        raise forbidden("You were removed from this lounge.", "REMOVED_FROM_LOUNGE")

    already_in = member is not None and member.left_at is None
    if not already_in:
        if lounge.locked and member is None:
            raise forbidden("The host has locked this lounge.", "LOUNGE_LOCKED")
        if await participant_count(db, lounge.id) >= lounge.max_participants:
            raise conflict("LOUNGE_FULL", "This lounge is full.")
        if member is None:
            member = LoungeParticipant(lounge_id=lounge.id, user_id=user.id, lounge_role="listener")
            db.add(member)
        else:
            member.left_at = None
    await db.commit()
    role = effective_role(user.role, member.lounge_role) if member else "listener"
    return JoinResult(lounge_id=lounge.id, lounge_role=role or "listener", status=lounge.status)


async def update_settings(db: AsyncSession, lounge_id: str, body: LoungeSettingsUpdate) -> DjLounge:
    lounge = (
        await db.execute(select(DjLounge).where(DjLounge.id == lounge_id).with_for_update())
    ).scalar_one()
    if lounge.status == "ended":
        raise conflict("LOUNGE_ENDED", "This lounge has ended.")
    changes = body.model_dump(exclude_unset=True)
    new_max = changes.get("max_participants")
    if new_max is not None:
        members = await participant_count(db, lounge_id)
        if new_max < members:
            raise validation_error(
                {"maxParticipants": f"{members} people are already in this lounge."}
            )
    for field, value in changes.items():
        setattr(lounge, field, value)
    await db.commit()
    return lounge


async def dashboard(db: AsyncSession, user: CurrentUser) -> Dashboard:
    rows = (
        await db.execute(
            select(DjLounge, LoungeParticipant.lounge_role)
            .join(LoungeParticipant, LoungeParticipant.lounge_id == DjLounge.id)
            .where(LoungeParticipant.user_id == user.id, LoungeParticipant.removed.is_(False))
            .order_by(LoungeParticipant.joined_at.desc())
            .limit(100)
        )
    ).all()
    active: list[ActiveLounge] = []
    past: list[PastLounge] = []
    for lounge, role in rows:
        if lounge.status == "ended":
            past.append(PastLounge(
                lounge_id=lounge.id, vibe_profile=lounge.vibe_profile, lounge_role=role,
                started_at=lounge.started_at, ended_at=lounge.ended_at,
            ))  # fmt: skip
        else:
            active.append(ActiveLounge(
                lounge_id=lounge.id, vibe_profile=lounge.vibe_profile, lounge_role=role,
                participant_count=await participant_count(db, lounge.id),
            ))  # fmt: skip
    past.sort(key=lambda p: p.ended_at or datetime.min.replace(tzinfo=UTC), reverse=True)
    return Dashboard(active_lounges=active, past_lounges=past, taste_profile=await _taste(db, user))


async def _taste(db: AsyncSession, user: CurrentUser) -> dict[str, object] | None:
    rows = (
        await db.execute(
            select(Interaction, Track)
            .join(Track, Track.id == Interaction.track_id)
            .where(Interaction.user_id == user.id)
        )
    ).all()
    return taste_profile(
        [
            TasteRow(
                float(t.bpm),
                t.camelot_key,
                float(t.energy),
                float(t.valence),
                implicit_rating(i.played_seconds, t.duration_seconds, i.completed, i.liked),
            )
            for i, t in rows
        ]
    )
