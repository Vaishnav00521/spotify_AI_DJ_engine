import argparse
import asyncio
import re
import sys

from app.config import Settings, get_settings
from app.db.session import create_engine, create_sessionmaker
from app.errors import AppError
from app.services import auth as auth_service

_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


async def run(email: str, settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    cleaned = email.strip().lower()
    if not _EMAIL_RE.fullmatch(cleaned):
        raise ValueError("That is not an email address.")
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as db:
            issued = await auth_service.issue_password_reset(db, cleaned, None)
    finally:
        await engine.dispose()
    base = settings.frontend_origin.rstrip("/")
    return f"{base}/reset-password#token={issued.token}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Print a one-time password reset link.")
    parser.add_argument("--email", required=True)
    args = parser.parse_args()
    try:
        link = asyncio.run(run(args.email))
    except (AppError, ValueError) as exc:
        print(f"reset_password: {exc}", file=sys.stderr)
        return 1
    print(link)
    print(f"Valid for {auth_service.RESET_TOKEN_MINUTES} minutes and works once.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
