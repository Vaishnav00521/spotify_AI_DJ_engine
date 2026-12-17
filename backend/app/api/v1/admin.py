from fastapi import APIRouter, Depends, Request

from app.auth.deps import SessionDep, require_admin
from app.schemas.recommendations import RetrainStarted
from app.schemas.tracks import (
    AcousticIn,
    AcousticOut,
    TimelineCreate,
    TimelineItem,
    TrackCreate,
    TrackDetailOut,
)
from app.services import tracks as track_service

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


async def _refresh(request: Request, track_id: str) -> None:
    await request.app.state.gateway.catalogue.refresh(track_id)


@router.post("/tracks", status_code=201, response_model=TrackDetailOut)
async def create_track(body: TrackCreate, request: Request, db: SessionDep) -> TrackDetailOut:
    track = await track_service.create_track(db, body)
    await _refresh(request, track.id)
    return track_service.track_detail(track)


@router.put("/tracks/{track_id}/acoustic-profile", response_model=AcousticOut)
async def replace_acoustic_profile(
    track_id: str, body: AcousticIn, request: Request, db: SessionDep
) -> AcousticOut:
    track = await track_service.replace_acoustic(db, track_id, body)
    await _refresh(request, track_id)
    return track_service.acoustic_of(track)


@router.post("/tracks/{track_id}/timeline", status_code=201, response_model=TimelineItem)
async def add_timeline_entry(
    track_id: str, body: TimelineCreate, request: Request, db: SessionDep
) -> TimelineItem:
    item = await track_service.add_timeline_event(db, track_id, body)
    await _refresh(request, track_id)
    return item


@router.post("/recommender/retrain", status_code=202, response_model=RetrainStarted)
async def retrain_recommender(request: Request) -> RetrainStarted:
    started = request.app.state.recommender.trigger()
    return RetrainStarted(status="started" if started else "already_running")
