import argparse
import asyncio
import re
import sys
from pathlib import Path

from sqlalchemy import func, select

from app.auth.passwords import hash_password, password_problem
from app.config import Settings, get_settings
from app.db.models import Track, User
from app.db.session import create_engine, create_sessionmaker
from scripts.seed import seed_catalogue

MIN_ADMIN_PASSWORD = 12
_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_PLACEHOLDER_PREFIX = "change-me"


class BootstrapError(Exception):
    pass


def _admin_email(settings: Settings) -> str | None:
    email = (settings.bootstrap_admin_email or "").strip().lower()
    if not email:
        return None
    if not _EMAIL_RE.fullmatch(email):
        raise BootstrapError("BOOTSTRAP_ADMIN_EMAIL is not an email address.")
    return email


def _admin_password(settings: Settings) -> str | None:
    secret = settings.bootstrap_admin_password
    password = secret.get_secret_value() if secret is not None else ""
    if not password:
        return None
    if password.startswith(_PLACEHOLDER_PREFIX):
        raise BootstrapError("BOOTSTRAP_ADMIN_PASSWORD is still the placeholder.")
    if len(password) < MIN_ADMIN_PASSWORD:
        raise BootstrapError(
            f"BOOTSTRAP_ADMIN_PASSWORD must be at least {MIN_ADMIN_PASSWORD} characters."
        )
    if problem := password_problem(password):
        raise BootstrapError(f"BOOTSTRAP_ADMIN_PASSWORD: {problem}")
    return password


def _audio_count(media_dir: Path) -> int:
    folder = media_dir / "tracks"
    return len(list(folder.glob("*.ogg"))) if folder.is_dir() else 0


async def _promote(db, existing: User | None) -> str:
    if existing is None:
        return "waiting for that account to register"
    if existing.role == "admin":
        return "exists"
    admins = (
        await db.execute(select(func.count()).select_from(User).where(User.role == "admin"))
    ).scalar_one()
    if admins:
        return "skipped, an administrator already exists"
    existing.role = "admin"
    return "promoted"


async def run(settings: Settings | None = None, *, allow_missing_audio: bool = False) -> dict:
    settings = settings or get_settings()
    email = _admin_email(settings)
    password = _admin_password(settings)
    if password is not None and email is None:
        raise BootstrapError("BOOTSTRAP_ADMIN_PASSWORD is set without BOOTSTRAP_ADMIN_EMAIL.")
    name = settings.bootstrap_admin_name.strip() or "Administrator"
    media_dir = Path(settings.media_dir)
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as db:
            existing = None
            if email is not None:
                existing = (
                    await db.execute(select(User).where(func.lower(User.email) == email))
                ).scalar_one_or_none()
            if password is not None and existing is not None and existing.role != "admin":
                raise BootstrapError(
                    f"{email} already exists with the role {existing.role}; "
                    "choose another address or change the role by hand."
                )
            track_total = (await db.execute(select(func.count()).select_from(Track))).scalar_one()
            catalogue = "kept"
            if track_total == 0:
                if _audio_count(media_dir) == 0 and not allow_missing_audio:
                    raise BootstrapError(
                        "No audio files in the media folder. Run "
                        "'python -m scripts.generate_audio' first, or pass --without-audio."
                    )
                await seed_catalogue(db, media_dir)
                catalogue = "imported"
            admin = "not requested"
            if email is not None and password is not None:
                admin = "exists"
                if existing is None:
                    hashed = await hash_password(password, settings.bcrypt_rounds)
                    db.add(User(email=email, display_name=name, role="admin", password_hash=hashed))
                    admin = "created"
            elif email is not None:
                admin = await _promote(db, existing)
            await db.commit()
            tracks = (await db.execute(select(func.count()).select_from(Track))).scalar_one()
        return {"catalogue": catalogue, "tracks": tracks, "admin": admin, "email": email}
    finally:
        await engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare an empty production database.")
    parser.add_argument("--without-audio", action="store_true")
    args = parser.parse_args()
    try:
        result = asyncio.run(run(allow_missing_audio=args.without_audio))
    except BootstrapError as exc:
        print(f"bootstrap: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"bootstrap: could not reach the database ({type(exc).__name__})", file=sys.stderr)
        return 1
    print(f"catalogue {result['catalogue']}: {result['tracks']} tracks")
    label = result["email"] or "-"
    print(f"admin {label}: {result['admin']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
