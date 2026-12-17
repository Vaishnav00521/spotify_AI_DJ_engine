from typing import Annotated

from fastapi import APIRouter, Query

from app.ai_dj.camelot import KEY_HELP, is_valid_key
from app.auth.deps import SessionDep, UserDep
from app.errors import validation_error
from app.schemas.tracks import AcousticProfileOut, TrackDetailOut, TrackPage
from app.services import tracks as track_service

router = APIRouter(prefix="/tracks", tags=["tracks"])


@router.get("", response_model=TrackPage)
async def list_tracks(
    _: UserDep,
    db: SessionDep,
    q: Annotated[str | None, Query(max_length=100)] = None,
    bpm_min: Annotated[float | None, Query(alias="bpmMin", ge=0, le=300)] = None,
    bpm_max: Annotated[float | None, Query(alias="bpmMax", ge=0, le=300)] = None,
    key: Annotated[list[str] | None, Query()] = None,
    energy_min: Annotated[float | None, Query(alias="energyMin", ge=0, le=1)] = None,
    energy_max: Annotated[float | None, Query(alias="energyMax", ge=0, le=1)] = None,
    limit: Annotated[int, Query(ge=1, le=track_service.MAX_PAGE)] = 50,
    cursor: Annotated[str | None, Query(max_length=100)] = None,
) -> TrackPage:
    keys = key or []
    bad = [k for k in keys if not is_valid_key(k)]
    if bad:
        raise validation_error({"key": f"'{bad[0]}' is not a valid Camelot key. {KEY_HELP}"})
    return await track_service.search_tracks(
        db,
        q=q,
        bpm_min=bpm_min,
        bpm_max=bpm_max,
        keys=keys,
        energy_min=energy_min,
        energy_max=energy_max,
        limit=limit,
        cursor=cursor,
    )


@router.get("/{track_id}", response_model=TrackDetailOut)
async def get_track(track_id: str, _: UserDep, db: SessionDep) -> TrackDetailOut:
    return track_service.track_detail(await track_service.get_track(db, track_id))


@router.get("/{track_id}/acoustic-profile", response_model=AcousticProfileOut)
async def get_acoustic_profile(track_id: str, _: UserDep, db: SessionDep) -> AcousticProfileOut:
    return await track_service.acoustic_profile(db, track_id)
