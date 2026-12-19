from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.auth.deps import LoungeAccess, SessionDep, require_lounge_role
from app.errors import conflict
from app.schemas.ai import AskOut, AskRequest, SegueOut, SegueRequest
from app.services import ai as ai_service

router = APIRouter(prefix="/lounges", tags=["ai-dj"])

CoDjDep = Annotated[LoungeAccess, Depends(require_lounge_role("co_dj"))]
ListenerDep = Annotated[LoungeAccess, Depends(require_lounge_role("listener"))]


@router.post("/{lounge_id}/ai/segue", response_model=SegueOut)
async def segue(body: SegueRequest, request: Request, access: CoDjDep, db: SessionDep) -> SegueOut:
    request.app.state.limiters.segue.enforce(
        str(access.user.id), "Too many AI requests. Try again shortly."
    )
    if access.lounge.status == "ended":
        raise conflict("LOUNGE_ENDED", "This lounge has ended.")
    return await ai_service.decide_segue(request.app.state.gateway, db, access.lounge, body)


@router.post("/{lounge_id}/ai/ask", response_model=AskOut)
async def ask(body: AskRequest, request: Request, access: ListenerDep) -> AskOut:
    gateway = request.app.state.gateway
    return await ai_service.ask_dj(gateway, access, body.question)
