import asyncio
import json
import secrets
import sys
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.passwords import hash_password, password_problem
from app.config import Settings, get_settings
from app.db.models import (
    DjLounge,
    Interaction,
    LoungeParticipant,
    Track,
    TrackTimelineEvent,
    User,
)
from app.db.session import create_engine, create_sessionmaker
from app.domain.ids import new_invite_code
from app.recommender import synthetic

ROOT = Path(__file__).resolve().parent.parent
CATALOGUE = ROOT / "data" / "tracks.json"

DEMO_LOUNGE_ID = "lg_demo01"
DEMO_SEED_TRACK = "t_2001"
SYNTHETIC_USERS = 40
SYNTHETIC_DOMAIN = "seed.example"

FIRST_NAMES = [
    "Alex", "Blake", "Casey", "Devon", "Emery", "Finley", "Gray", "Harper", "Indigo", "Jules",
    "Kai", "Lane", "Morgan", "Noor", "Oakley", "Parker", "Quinn", "Reese", "Sage", "Tatum",
]  # fmt: skip


@dataclass(frozen=True)
class RoleAccount:
    email: str
    display_name: str
    global_role: str
    lounge_role: str | None
    password_setting: str


ROLE_ACCOUNTS = [
    RoleAccount("admin@example.com", "Admin", "admin", None, "seed_admin_password"),
    RoleAccount("host@example.com", "Demo Host", "listener", "host", "seed_host_password"),
    RoleAccount("codj@example.com", "Demo Co-DJ", "listener", "co_dj", "seed_codj_password"),
    RoleAccount(
        "listener@example.com", "Demo Listener", "listener", None, "seed_listener_password"
    ),
]


class SeedError(Exception):
    pass


def _passwords(settings: Settings) -> dict[str, str]:
    out: dict[str, str] = {}
    for acct in ROLE_ACCOUNTS:
        secret = getattr(settings, acct.password_setting)
        name = acct.password_setting.upper()
        if secret is None:
            raise SeedError(f"{name} is not set. Add it to .env (see .env.example).")
        value = secret.get_secret_value()
        if value.startswith("change-me"):
            raise SeedError(f"{name} is still the placeholder. Choose a real development password.")
        if problem := password_problem(value):
            raise SeedError(f"{name}: {problem}")
        out[acct.email] = value
    return out


async def _ensure_user(
    db: AsyncSession, email: str, display_name: str, role: str, password_hash: str
) -> User:
    user = (
        await db.execute(select(User).where(func.lower(User.email) == email.lower()))
    ).scalar_one_or_none()
    if user is None:
        user = User(email=email, display_name=display_name, role=role, password_hash=password_hash)
        db.add(user)
        await db.flush()
    elif user.role != role:
        user.role = role
    return user


async def _upsert(db: AsyncSession, model: type, key: str, rows: list[dict]) -> None:
    stmt = pg_insert(model).values(rows)
    updates = {c: stmt.excluded[c] for c in rows[0] if c != key}
    await db.execute(stmt.on_conflict_do_update(index_elements=[key], set_=updates))


async def seed_catalogue(db: AsyncSession, media_dir: Path) -> int:
    tracks = json.loads(CATALOGUE.read_text(encoding="utf-8"))["tracks"]
    track_rows, event_rows = [], []
    for t in tracks:
        has_audio = (media_dir / "tracks" / f"{t['id']}.ogg").exists()
        track_rows.append(
            {
                "id": t["id"],
                "title": t["title"],
                "artist": t["artist"],
                "duration_seconds": t["durationSeconds"],
                "audio_asset_url": f"/media/tracks/{t['id']}.ogg" if has_audio else None,
                "bpm": t["bpm"],
                "camelot_key": t["camelotKey"],
                "energy": t["energy"],
                "valence": t["valence"],
                "artist_bio": t["artistBio"],
            }
        )
        event_rows += [
            {
                "id": ev["id"],
                "track_id": t["id"],
                "ts_seconds": ev["ts"],
                "event_type": ev["type"],
                "payload": {"text": ev["text"]},
            }
            for ev in t["timeline"]
        ]
    await _upsert(db, Track, "id", track_rows)
    await _upsert(db, TrackTimelineEvent, "id", event_rows)
    return len(tracks)


async def seed_users(db: AsyncSession, settings: Settings) -> dict[str, User]:
    passwords = _passwords(settings)
    accounts: dict[str, User] = {}
    for acct in ROLE_ACCOUNTS:
        existing = (
            await db.execute(select(User).where(func.lower(User.email) == acct.email.lower()))
        ).scalar_one_or_none()
        pw_hash = (
            existing.password_hash
            if existing
            else await hash_password(passwords[acct.email], settings.bcrypt_rounds)
        )
        accounts[acct.email] = await _ensure_user(
            db, acct.email, acct.display_name, acct.global_role, pw_hash
        )

    unusable = await hash_password(secrets.token_urlsafe(32), settings.bcrypt_rounds)
    for i in range(1, SYNTHETIC_USERS + 1):
        name = f"{FIRST_NAMES[(i - 1) % len(FIRST_NAMES)]} {i:02d}"
        await _ensure_user(db, f"synthetic{i:02d}@{SYNTHETIC_DOMAIN}", name, "listener", unusable)
    return accounts


async def seed_interactions(db: AsyncSession) -> int:
    existing = await db.scalar(
        select(func.count()).select_from(Interaction).where(Interaction.lounge_id.is_(None))
    )
    if existing:
        return 0
    raw = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    tracks = raw["tracks"] if isinstance(raw, dict) else raw
    labels = synthetic.labels_from_catalogue(tracks)
    durations = {str(t["id"]): int(t["durationSeconds"]) for t in tracks}
    ids: dict[int, object] = {}
    for i in range(1, SYNTHETIC_USERS + 1):
        email = f"synthetic{i:02d}@{SYNTHETIC_DOMAIN}"
        ids[i - 1] = (
            await db.execute(select(User.id).where(func.lower(User.email) == email))
        ).scalar_one()
    plays = synthetic.generate(labels, durations, users=SYNTHETIC_USERS)
    db.add_all(
        Interaction(
            user_id=ids[p.user],
            track_id=p.track_id,
            lounge_id=None,
            played_seconds=p.played_seconds,
            completed=p.completed,
            liked=p.liked,
            co_listened_with=[ids[c] for c in p.co_listened_with],
        )
        for p in plays
    )
    await db.flush()
    return len(plays)


async def seed_demo_lounge(db: AsyncSession, accounts: dict[str, User]) -> None:
    host = accounts["host@example.com"]
    if await db.get(DjLounge, DEMO_LOUNGE_ID) is None:
        db.add(
            DjLounge(
                id=DEMO_LOUNGE_ID,
                host_user_id=host.id,
                invite_code=new_invite_code(),
                vibe_profile="High-Energy EDM",
                seed_track_id=DEMO_SEED_TRACK,
                status="scheduled",
            )
        )
        await db.flush()
    for acct in ROLE_ACCOUNTS:
        if acct.lounge_role is None:
            continue
        await db.execute(
            pg_insert(LoungeParticipant)
            .values(
                lounge_id=DEMO_LOUNGE_ID,
                user_id=accounts[acct.email].id,
                lounge_role=acct.lounge_role,
            )
            .on_conflict_do_nothing()
        )


async def row_counts(db: AsyncSession) -> dict[str, int]:
    counts = {}
    for model in (User, Track, TrackTimelineEvent, DjLounge, LoungeParticipant, Interaction):
        counts[model.__tablename__] = (
            await db.execute(select(func.count()).select_from(model))
        ).scalar_one()
    return counts


async def run(settings: Settings | None = None) -> dict[str, int]:
    settings = settings or get_settings()
    if settings.app_env == "production":
        raise SeedError("APP_ENV=production: the development seed never runs there.")
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as db:
            track_count = await seed_catalogue(db, Path(settings.media_dir))
            accounts = await seed_users(db, settings)
            await seed_interactions(db)
            await seed_demo_lounge(db, accounts)
            await db.commit()
            counts = await row_counts(db)
            demo = await db.get(DjLounge, DEMO_LOUNGE_ID)
        print(f"seeded {track_count} tracks from {CATALOGUE.name}")
        if demo is not None:
            print(f"demo lounge {DEMO_LOUNGE_ID}, invite code {demo.invite_code}")
        return counts
    finally:
        await engine.dispose()


def main() -> int:
    try:
        counts = asyncio.run(run())
    except SeedError as exc:
        print(f"seed: {exc}", file=sys.stderr)
        return 1
    for table, n in counts.items():
        print(f"  {table:24} {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
