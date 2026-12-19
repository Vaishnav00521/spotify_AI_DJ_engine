from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.auth.deps import LoungeAccess, SessionDep, UserDep, require_lounge_role
from app.auth.ratelimit import client_ip
from app.errors import conflict
from app.schemas.lounges import (
    JoinRequest,
    JoinResult,
    LoungeCreate,
    LoungeCreated,
    LoungeOut,
    LoungeSettingsUpdate,
)
from app.services import lounges as lounge_service

router = APIRouter(prefix="/lounges", tags=["lounges"])

ParticipantDep = Annotated[LoungeAccess, Depends(require_lounge_role("listener"))]
HostDep = Annotated[LoungeAccess, Depends(require_lounge_role("host"))]


@router.post("", status_code=201, response_model=LoungeCreated)
async def create_lounge(
    body: LoungeCreate, request: Request, user: UserDep, db: SessionDep
) -> LoungeCreated:
    request.app.state.limiters.create_lounge.enforce(
        str(user.id), "You have created many lounges recently. Try again later."
    )
    lounge = await lounge_service.create_lounge(db, user, body)
    return LoungeCreated(
        lounge_id=lounge.id,
        invite_code=lounge.invite_code,
        status=lounge.status,
        host_user_id=lounge.host_user_id,
        created_at=lounge.created_at,
    )


@router.post("/join", response_model=JoinResult)
async def join_lounge(
    body: JoinRequest, request: Request, user: UserDep, db: SessionDep
) -> JoinResult:
    limiters = request.app.state.limiters
    ip = client_ip(request)
    limiters.join.enforce(str(user.id), "Too many join attempts. Slow down.")
    limiters.join_ip.enforce(ip, "Too many join attempts from this address. Try again later.")
    result = await lounge_service.join_lounge(db, user, body.invite_code)
    limiters.join_ip.release(ip)
    return result


@router.get("/{lounge_id}", response_model=LoungeOut)
async def get_lounge(access: ParticipantDep, db: SessionDep) -> LoungeOut:
    return await lounge_service.to_lounge_out(db, access.lounge, access.role)


@router.patch("/{lounge_id}/settings", response_model=LoungeOut)
async def update_settings(
    body: LoungeSettingsUpdate, request: Request, access: HostDep, db: SessionDep
) -> LoungeOut:
    lounge = await lounge_service.update_settings(db, access.lounge.id, body)
    await request.app.state.gateway.apply_settings(lounge.id, body.model_dump(exclude_unset=True))
    return await lounge_service.to_lounge_out(db, lounge, access.role)


@router.post("/{lounge_id}/start", response_model=LoungeOut)
async def start_lounge(request: Request, access: HostDep, db: SessionDep) -> LoungeOut:
    lounge = access.lounge
    if lounge.status != "scheduled":
        raise conflict("INVALID_STATE", "This lounge is already live or has ended.")
    lounge.status = "live"
    lounge.started_at = datetime.now(UTC)
    lounge.current_track_id = lounge.seed_track_id
    await db.commit()
    await request.app.state.gateway.start_room(lounge.id)
    return await lounge_service.to_lounge_out(db, lounge, access.role)


@router.post("/{lounge_id}/end", response_model=LoungeOut)
async def end_lounge(request: Request, access: HostDep, db: SessionDep) -> LoungeOut:
    lounge = access.lounge
    if lounge.status != "live":
        raise conflict("INVALID_STATE", "Only a live lounge can be ended.")
    lounge.status = "ended"
    lounge.ended_at = datetime.now(UTC)
    await db.commit()
    await request.app.state.gateway.end_room(lounge.id)
    return await lounge_service.to_lounge_out(db, lounge, access.role)


@router.get("/{lounge_id}/queue")
async def get_queue(request: Request, access: ParticipantDep) -> dict[str, object]:
    return await request.app.state.gateway.queue_snapshot(access.lounge.id)
