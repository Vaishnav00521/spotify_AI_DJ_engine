from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.auth.deps import SessionDep, UserDep
from app.errors import AppError
from app.schemas.recommendations import Recommendations

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.get("/me", response_model=Recommendations)
async def my_recommendations(
    request: Request,
    user: UserDep,
    db: SessionDep,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> Recommendations:
    out = await request.app.state.recommender.recommend(db, user.id, limit)
    if out is None:
        raise AppError(503, "RECOMMENDER_UNAVAILABLE", "Recommendations are not ready yet.")
    return Recommendations.model_validate(out)
