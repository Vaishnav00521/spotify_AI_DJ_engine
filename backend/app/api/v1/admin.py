from fastapi import APIRouter, Depends, Request, Response
from starlette.datastructures import UploadFile

from app.auth.deps import AdminDep, SessionDep, require_admin
from app.errors import AppError, validation_error
from app.observability.logging import get_logger
from app.schemas.auth import PasswordResetIssue, PasswordResetIssued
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
from app.services import auth as auth_service
from app.services import tracks as track_service

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])

_MULTIPART_OVERHEAD = 64 * 1024
log = get_logger("admin")


def _audit(admin: AdminDep, action: str, **fields: object) -> None:
    log.info("admin_action", action=action, admin_id=str(admin.id), **fields)


async def _read_upload(request: Request, limit: int, too_large: str) -> bytes:
    declared = request.headers.get("content-length", "")
    if not declared.isdigit():
        raise AppError(411, "LENGTH_REQUIRED", "Send the file with a Content-Length header.")
    if int(declared) > limit + _MULTIPART_OVERHEAD:
        raise AppError(413, "FILE_TOO_LARGE", too_large)
    form = await request.form()
    try:
        part = form.get("file")
        if not isinstance(part, UploadFile):
            raise validation_error({"file": "A file is required."})
        data = await part.read(limit + 1)
    finally:
        await form.close()
    if len(data) > limit:
        raise AppError(413, "FILE_TOO_LARGE", too_large)
    return data


async def _refresh(request: Request, track_id: str) -> None:
    await request.app.state.gateway.catalogue.refresh(track_id)


@router.post("/tracks", status_code=201, response_model=TrackDetailOut)
async def create_track(
    body: TrackCreate, request: Request, db: SessionDep, admin: AdminDep
) -> TrackDetailOut:
    track = await track_service.create_track(db, body)
    _audit(admin, "track.create", track_id=track.id)
    await _refresh(request, track.id)
    return track_service.track_detail(track)


@router.delete("/tracks/{track_id}", response_model=DeletedTrack)
async def delete_track(
    track_id: str, request: Request, db: SessionDep, admin: AdminDep
) -> DeletedTrack:
    running = request.app.state.gateway.rooms_using_track(track_id)
    result = await track_service.delete_track(
        db, request.app.state.settings.media_dir, track_id, running
    )
    _audit(admin, "track.delete", track_id=track_id)
    await _refresh(request, track_id)
    request.app.state.recommender.trigger()
    return result


@router.put("/tracks/{track_id}/acoustic-profile", response_model=AcousticOut)
async def replace_acoustic_profile(
    track_id: str, body: AcousticIn, request: Request, db: SessionDep, admin: AdminDep
) -> AcousticOut:
    track = await track_service.replace_acoustic(db, track_id, body)
    _audit(admin, "track.acoustic", track_id=track_id)
    await _refresh(request, track_id)
    return track_service.acoustic_of(track)


@router.post("/tracks/{track_id}/timeline", status_code=201, response_model=TimelineItem)
async def add_timeline_entry(
    track_id: str, body: TimelineCreate, request: Request, db: SessionDep, admin: AdminDep
) -> TimelineItem:
    item = await track_service.add_timeline_event(db, track_id, body)
    _audit(admin, "track.timeline", track_id=track_id)
    await _refresh(request, track_id)
    return item


@router.post("/tracks/{track_id}/audio", response_model=AudioOut)
async def upload_audio(
    track_id: str, request: Request, db: SessionDep, admin: AdminDep
) -> AudioOut:
    data = await _read_upload(
        request, track_service.MAX_AUDIO_BYTES, "Audio files can be up to 25 MB."
    )
    stored = await track_service.store_audio(
        db, request.app.state.settings.media_dir, track_id, data
    )
    _audit(admin, "track.audio", track_id=track_id, bytes=len(data))
    await _refresh(request, track_id)
    return stored


@router.post("/tracks/{track_id}/cover", response_model=CoverOut)
async def upload_cover(
    track_id: str, request: Request, db: SessionDep, admin: AdminDep
) -> CoverOut:
    data = await _read_upload(
        request, track_service.MAX_COVER_BYTES, "Cover images can be up to 5 MB."
    )
    stored = await track_service.store_cover(
        db, request.app.state.settings.media_dir, track_id, data
    )
    _audit(admin, "track.cover", track_id=track_id, bytes=len(data))
    await _refresh(request, track_id)
    return stored


@router.delete("/tracks/{track_id}/cover", status_code=204)
async def remove_cover(
    track_id: str, request: Request, db: SessionDep, admin: AdminDep
) -> Response:
    await track_service.remove_cover(db, request.app.state.settings.media_dir, track_id)
    _audit(admin, "track.cover_removed", track_id=track_id)
    await _refresh(request, track_id)
    return Response(status_code=204)


@router.post("/recommender/retrain", status_code=202, response_model=RetrainStarted)
async def retrain_recommender(request: Request, admin: AdminDep) -> RetrainStarted:
    started = request.app.state.recommender.trigger()
    _audit(admin, "recommender.retrain", started=started)
    return RetrainStarted(status="started" if started else "already_running")


@router.post("/password-resets", status_code=201, response_model=PasswordResetIssued)
async def issue_password_reset(
    body: PasswordResetIssue, db: SessionDep, admin: AdminDep
) -> PasswordResetIssued:
    issued = await auth_service.issue_password_reset(db, body.email, admin.id)
    _audit(admin, "password_reset.issue", user_id=str(issued.user.id))
    return PasswordResetIssued(
        token=issued.token,
        expires_at=issued.expires_at,
        path=f"/reset-password#token={issued.token}",
    )
