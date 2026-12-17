import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.passwords import hash_password, verify_password
from app.auth.tokens import hash_refresh_token, issue_access_token, new_refresh_token
from app.config import Settings
from app.db.models import RefreshToken, User
from app.errors import conflict, unauthenticated


@dataclass(frozen=True)
class IssuedSession:
    user: User
    access_token: str
    expires_in: int
    refresh_token: str


def _now() -> datetime:
    return datetime.now(UTC)


async def register_user(
    db: AsyncSession, settings: Settings, email: str, password: str, display_name: str
) -> User:
    user = User(
        email=email,
        password_hash=await hash_password(password, settings.bcrypt_rounds),
        display_name=display_name,
        role="listener",
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise conflict("EMAIL_TAKEN", "An account with that email already exists.") from None
    return user


async def authenticate(db: AsyncSession, settings: Settings, email: str, password: str) -> User:
    user = (
        await db.execute(select(User).where(func.lower(User.email) == email.strip().lower()))
    ).scalar_one_or_none()
    ok = await verify_password(
        password, user.password_hash if user else None, settings.bcrypt_rounds
    )
    if not ok or user is None:
        raise unauthenticated("Incorrect email or password.", "UNAUTHENTICATED")
    return user


def _add_refresh_row(
    db: AsyncSession, settings: Settings, user: User, family_id: uuid.UUID, now: datetime
) -> tuple[str, RefreshToken]:
    raw = new_refresh_token()
    row = RefreshToken(
        user_id=user.id,
        family_id=family_id,
        token_hash=hash_refresh_token(raw),
        expires_at=now + timedelta(days=settings.refresh_token_days),
    )
    db.add(row)
    return raw, row


async def start_session(db: AsyncSession, settings: Settings, user: User) -> IssuedSession:
    now = _now()
    raw, _ = _add_refresh_row(db, settings, user, uuid.uuid4(), now)
    await db.commit()
    access, expires_in = issue_access_token(settings, user.id, user.role, now)
    return IssuedSession(user, access, expires_in, raw)


async def _revoke_family(db: AsyncSession, family_id: uuid.UUID, now: datetime) -> None:
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def rotate_refresh(db: AsyncSession, settings: Settings, raw_token: str) -> IssuedSession:
    now = _now()
    row = (
        await db.execute(
            select(RefreshToken)
            .where(RefreshToken.token_hash == hash_refresh_token(raw_token))
            .with_for_update()
        )
    ).scalar_one_or_none()
    if row is None:
        raise unauthenticated("Invalid refresh token.")
    if row.revoked_at is not None:
        await _revoke_family(db, row.family_id, now)
        await db.commit()
        raise unauthenticated("This session is no longer valid. Sign in again.", "REFRESH_REUSED")
    if row.expires_at <= now:
        raise unauthenticated("Your session has expired.", "TOKEN_EXPIRED")

    user = await db.get(User, row.user_id)
    if user is None:
        raise unauthenticated("Invalid refresh token.")
    raw, new_row = _add_refresh_row(db, settings, user, row.family_id, now)
    await db.flush()
    row.revoked_at = now
    row.replaced_by = new_row.id
    await db.commit()
    access, expires_in = issue_access_token(settings, user.id, user.role, now)
    return IssuedSession(user, access, expires_in, raw)


async def logout(db: AsyncSession, raw_token: str | None) -> None:
    if not raw_token:
        return
    row = (
        await db.execute(
            select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token))
        )
    ).scalar_one_or_none()
    if row is not None:
        await _revoke_family(db, row.family_id, _now())
        await db.commit()
