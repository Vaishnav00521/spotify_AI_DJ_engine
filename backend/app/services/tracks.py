import base64
import binascii
import re
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Track, TrackTimelineEvent
from app.errors import AppError, not_found, validation_error
from app.schemas.tracks import (
    AcousticIn,
    AcousticOut,
    AcousticProfileOut,
    TimelineCreate,
    TimelineItem,
    TrackCreate,
    TrackDetailOut,
    TrackOut,
    TrackPage,
    num,
    to_decimal,
)

MAX_PAGE = 100
_TRACK_ID_LOCK = 71_001
_EVENT_ID_LOCK = 71_002


def acoustic_of(t: Track) -> AcousticOut:
    return AcousticOut(
        bpm=num(t.bpm), camelot_key=t.camelot_key, energy=num(t.energy), valence=num(t.valence)
    )


def track_out(t: Track) -> TrackOut:
    return TrackOut(
        track_id=t.id,
        title=t.title,
        artist=t.artist,
        duration_seconds=t.duration_seconds,
        audio_asset_url=t.audio_asset_url,
        acoustic=acoustic_of(t),
    )


def track_detail(t: Track) -> TrackDetailOut:
    return TrackDetailOut(**track_out(t).model_dump(), artist_bio=t.artist_bio)


def _encode_cursor(track_id: str) -> str:
    return base64.urlsafe_b64encode(track_id.encode()).decode().rstrip("=")


def _decode_cursor(cursor: str) -> str:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
    except (binascii.Error, UnicodeDecodeError):
        raise AppError(400, "BAD_REQUEST", "That page cursor is not valid.") from None
    if not re.fullmatch(r"t_\d+", raw):
        raise AppError(400, "BAD_REQUEST", "That page cursor is not valid.")
    return raw


def _like_escape(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def search_tracks(
    db: AsyncSession,
    *,
    q: str | None,
    bpm_min: float | None,
    bpm_max: float | None,
    keys: list[str],
    energy_min: float | None,
    energy_max: float | None,
    limit: int,
    cursor: str | None,
) -> TrackPage:
    stmt = select(Track).order_by(Track.id)
    if q:
        pattern = f"%{_like_escape(q.strip())}%"
        stmt = stmt.where(
            Track.title.ilike(pattern, escape="\\") | Track.artist.ilike(pattern, escape="\\")
        )
    if bpm_min is not None:
        stmt = stmt.where(Track.bpm >= Decimal(str(bpm_min)))
    if bpm_max is not None:
        stmt = stmt.where(Track.bpm <= Decimal(str(bpm_max)))
    if keys:
        stmt = stmt.where(Track.camelot_key.in_(keys))
    if energy_min is not None:
        stmt = stmt.where(Track.energy >= Decimal(str(energy_min)))
    if energy_max is not None:
        stmt = stmt.where(Track.energy <= Decimal(str(energy_max)))
    if cursor:
        stmt = stmt.where(Track.id > _decode_cursor(cursor))
    rows = (await db.execute(stmt.limit(limit + 1))).scalars().all()
    page = rows[:limit]
    return TrackPage(
        items=[track_out(t) for t in page],
        next_cursor=_encode_cursor(page[-1].id) if len(rows) > limit else None,
    )


async def get_track(db: AsyncSession, track_id: str) -> Track:
    track = await db.get(Track, track_id)
    if track is None:
        raise not_found("Track not found.")
    return track


async def acoustic_profile(db: AsyncSession, track_id: str) -> AcousticProfileOut:
    track = await get_track(db, track_id)
    events = (
        (
            await db.execute(
                select(TrackTimelineEvent)
                .where(TrackTimelineEvent.track_id == track_id)
                .order_by(TrackTimelineEvent.ts_seconds, TrackTimelineEvent.id)
            )
        )
        .scalars()
        .all()
    )
    return AcousticProfileOut(
        track_id=track.id,
        title=track.title,
        artist=track.artist,
        acoustic=acoustic_of(track),
        timeline=[_timeline_item(e) for e in events],
    )


def _timeline_item(e: TrackTimelineEvent) -> TimelineItem:
    return TimelineItem(id=e.id, ts=e.ts_seconds, type=e.event_type, text=e.payload["text"])  # type: ignore[arg-type]


async def _next_number(db: AsyncSession, lock: int, column: str, table: str, prefix: str) -> int:
    await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": lock})
    result = await db.execute(
        text(
            f"SELECT COALESCE(MAX(substr({column}, {len(prefix) + 1})::int), 0) FROM {table} "  # noqa: S608
            f"WHERE {column} ~ '^{prefix}[0-9]+$'"
        )
    )
    return int(result.scalar_one()) + 1


def _apply_acoustic(track: Track, a: AcousticIn) -> None:
    track.bpm = to_decimal(a.bpm, "0.01")
    track.camelot_key = a.camelot_key
    track.energy = to_decimal(a.energy, "0.01")
    track.valence = to_decimal(a.valence, "0.01")


async def create_track(db: AsyncSession, body: TrackCreate) -> Track:
    number = await _next_number(db, _TRACK_ID_LOCK, "id", "tracks", "t_")
    track = Track(
        id=f"t_{max(number, 2001)}",
        title=body.title,
        artist=body.artist,
        duration_seconds=body.duration_seconds,
        artist_bio=body.artist_bio,
    )
    _apply_acoustic(track, body.acoustic)
    db.add(track)
    await db.commit()
    return track


async def replace_acoustic(db: AsyncSession, track_id: str, body: AcousticIn) -> Track:
    track = await get_track(db, track_id)
    _apply_acoustic(track, body)
    await db.commit()
    return track


async def add_timeline_event(db: AsyncSession, track_id: str, body: TimelineCreate) -> TimelineItem:
    track = await get_track(db, track_id)
    if body.ts >= track.duration_seconds:
        raise validation_error(
            {"ts": f"ts must be within the track length (0 to {track.duration_seconds - 1} s)"}
        )
    number = await _next_number(db, _EVENT_ID_LOCK, "id", "track_timeline_events", "evt_")
    event = TrackTimelineEvent(
        id=f"evt_{max(number, 9000)}",
        track_id=track_id,
        ts_seconds=body.ts,
        event_type=body.type,
        payload={"text": body.text},
    )
    db.add(event)
    await db.commit()
    return _timeline_item(event)


async def count_tracks(db: AsyncSession) -> int:
    return (await db.execute(select(func.count()).select_from(Track))).scalar_one()
