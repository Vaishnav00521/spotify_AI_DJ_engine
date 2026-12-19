import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.rbac import effective_role, has_at_least
from app.auth.tokens import decode_access_token
from app.config import Settings
from app.db.models import DjLounge, LoungeParticipant, User
from app.errors import forbidden, not_found, unauthenticated


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.sessionmaker() as session:
        yield session


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_app_settings)]


@dataclass(frozen=True)
class CurrentUser:
    id: uuid.UUID
    email: str
    display_name: str
    role: str


async def get_current_user(request: Request, db: SessionDep, settings: SettingsDep) -> CurrentUser:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise unauthenticated()
    claims = decode_access_token(settings, token.strip())
    user = await db.get(User, claims.user_id)
    if user is None:
        raise unauthenticated("Invalid token.")
    request.state.user_id = str(user.id)
    return CurrentUser(user.id, user.email, user.display_name, user.role)


UserDep = Annotated[CurrentUser, Depends(get_current_user)]


async def require_admin(user: UserDep) -> CurrentUser:
    if user.role != "admin":
        raise forbidden("Admin access is required.")
    return user


AdminDep = Annotated[CurrentUser, Depends(require_admin)]


@dataclass(frozen=True)
class LoungeAccess:
    user: CurrentUser
    lounge: DjLounge
    role: str


def require_lounge_role(minimum: str) -> Callable[..., LoungeAccess]:

    async def dependency(lounge_id: str, user: UserDep, db: SessionDep) -> LoungeAccess:
        lounge = await db.get(DjLounge, lounge_id)
        if lounge is None:
            raise not_found("Lounge not found.")
        member = (
            await db.execute(
                select(LoungeParticipant).where(
                    LoungeParticipant.lounge_id == lounge_id,
                    LoungeParticipant.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if member is not None and member.removed and user.role != "admin":
            raise forbidden("You were removed from this lounge.", "REMOVED_FROM_LOUNGE")
        role = effective_role(user.role, member.lounge_role if member else None)
        if role is None:
            raise forbidden("Join the lounge first.", "NOT_A_PARTICIPANT")
        if not has_at_least(role, minimum):
            raise forbidden(f"This needs the {minimum.replace('_', '-')} role.")
        return LoungeAccess(user, lounge, role)

    return dependency
