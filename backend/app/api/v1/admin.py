from fastapi import APIRouter, Depends, Request, Response, UploadFile

from app.auth.deps import SessionDep, require_admin
from app.errors import AppError
from app.schemas.recommendations import RetrainStarted
from app.schemas.tracks import (
    AcousticIn,
    AcousticOut,
    AudioOut,
    CoverOut,
    DeletedTrack,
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


@router.delete("/tracks/{track_id}", response_model=DeletedTrack)
async def delete_track(track_id: str, request: Request, db: SessionDep) -> DeletedTrack:
    running = request.app.state.gateway.rooms_using_track(track_id)
    result = await track_service.delete_track(
        db, request.app.state.settings.media_dir, track_id, running
    )
    await _refresh(request, track_id)
    request.app.state.recommender.trigger()
    return result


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


@router.post("/tracks/{track_id}/audio", response_model=AudioOut)
async def upload_audio(
    track_id: str, file: UploadFile, request: Request, db: SessionDep
) -> AudioOut:
    data = await file.read(track_service.MAX_AUDIO_BYTES + 1)
    if len(data) > track_service.MAX_AUDIO_BYTES:
        raise AppError(413, "FILE_TOO_LARGE", "Audio files can be up to 25 MB.")
    stored = await track_service.store_audio(
        db, request.app.state.settings.media_dir, track_id, data
    )
    await _refresh(request, track_id)
    return stored


@router.post("/tracks/{track_id}/cover", response_model=CoverOut)
async def upload_cover(
    track_id: str, file: UploadFile, request: Request, db: SessionDep
) -> CoverOut:
    data = await file.read(track_service.MAX_COVER_BYTES + 1)
    if len(data) > track_service.MAX_COVER_BYTES:
        raise AppError(413, "FILE_TOO_LARGE", "Cover images can be up to 5 MB.")
    stored = await track_service.store_cover(
        db, request.app.state.settings.media_dir, track_id, data
    )
    await _refresh(request, track_id)
    return stored


@router.delete("/tracks/{track_id}/cover", status_code=204)
async def remove_cover(track_id: str, request: Request, db: SessionDep) -> Response:
    await track_service.remove_cover(db, request.app.state.settings.media_dir, track_id)
    await _refresh(request, track_id)
    return Response(status_code=204)


@router.post("/recommender/retrain", status_code=202, response_model=RetrainStarted)
async def retrain_recommender(request: Request) -> RetrainStarted:
    started = request.app.state.recommender.trigger()
    return RetrainStarted(status="started" if started else "already_running")
