from fastapi import APIRouter

from app.auth.deps import SessionDep, UserDep
from app.db.models import User
from app.errors import unauthenticated
from app.schemas.auth import UserOut
from app.schemas.lounges import Dashboard
from app.services import lounges as lounge_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserOut)
async def me(user: UserDep, db: SessionDep) -> User:
    row = await db.get(User, user.id)
    if row is None:
        raise unauthenticated()
    return row


@router.get("/me/dashboard", response_model=Dashboard)
async def dashboard(user: UserDep, db: SessionDep) -> Dashboard:
    return await lounge_service.dashboard(db, user)
