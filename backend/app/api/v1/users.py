from fastapi import APIRouter

from app.auth.deps import SessionDep, UserDep
from app.db.models import User
from app.errors import unauthenticated
from app.schemas.auth import ProfileUpdate, UserOut
from app.schemas.lounges import Dashboard
from app.schemas.tracks import LikedPage
from app.services import lounges as lounge_service
from app.services import tracks as track_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserOut)
async def me(user: UserDep, db: SessionDep) -> User:
    row = await db.get(User, user.id)
    if row is None:
        raise unauthenticated()
    return row


@router.patch("/me", response_model=UserOut)
async def update_me(body: ProfileUpdate, user: UserDep, db: SessionDep) -> User:
    row = await db.get(User, user.id)
    if row is None:
        raise unauthenticated()
    row.display_name = body.display_name
    await db.commit()
    return row


@router.get("/me/likes", response_model=LikedPage)
async def my_likes(user: UserDep, db: SessionDep) -> LikedPage:
    return await track_service.liked_tracks(db, user.id)


@router.get("/me/dashboard", response_model=Dashboard)
async def dashboard(user: UserDep, db: SessionDep) -> Dashboard:
    return await lounge_service.dashboard(db, user)
