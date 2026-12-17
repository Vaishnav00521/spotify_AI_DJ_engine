from fastapi import APIRouter, WebSocket

from app.gateway.handlers import StarletteSocket, serve

router = APIRouter()


@router.websocket("/ws/lounges/{lounge_id}")
async def lounge_socket(websocket: WebSocket, lounge_id: str, sessionId: str | None = None) -> None:  # noqa: N803
    state = websocket.app.state
    await serve(
        state.gateway,
        StarletteSocket(websocket),
        lounge_id,
        sessionId,
        state.settings.frontend_origin,
    )
