from __future__ import annotations

import re
import uuid

from sqlalchemy import select
from starlette.websockets import WebSocket, WebSocketDisconnect

from app.auth.rbac import effective_role
from app.auth.tokens import AccessClaims, decode_access_token
from app.db.models import DjLounge, LoungeParticipant, User
from app.errors import AppError
from app.gateway.connection_manager import Connection, SocketLike
from app.gateway.locking import assert_no_lock
from app.gateway.service import ConnectInfo, GatewayError, GatewayService
from app.observability.logging import get_logger

log = get_logger("ws")

SESSION_ID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")


class StarletteSocket:
    def __init__(self, ws: WebSocket) -> None:
        self._ws = ws
        self.requested_subprotocols: list[str] = list(ws.scope.get("subprotocols", []))
        self.origin: str | None = ws.headers.get("origin")

    async def accept(self, subprotocol: str | None = None) -> None:
        await self._ws.accept(subprotocol=subprotocol)

    async def receive_text(self) -> str:
        return await self._ws.receive_text()

    async def send_text(self, data: str) -> None:
        await self._ws.send_text(data)

    async def close(self, code: int = 1000, reason: str = "") -> None:
        await self._ws.close(code=code, reason=reason)


def extract_token(ws: SocketLike) -> str | None:
    protocols = ws.requested_subprotocols
    if len(protocols) >= 2 and protocols[0] == "bearer":
        return protocols[1]
    return None


async def authorise(
    gw: GatewayService, claims: AccessClaims, lounge_id: str
) -> ConnectInfo | tuple[int, str]:
    assert_no_lock("database read")
    async with gw.sessionmaker() as session:
        user = await session.get(User, claims.user_id)
        lounge = await session.get(DjLounge, lounge_id)
        if user is None:
            return 4401, "Unknown user"
        if lounge is None:
            return 4403, "No such lounge"
        member = await session.scalar(
            select(LoungeParticipant).where(
                LoungeParticipant.lounge_id == lounge_id,
                LoungeParticipant.user_id == claims.user_id,
            )
        )
    role = effective_role(user.role, member.lounge_role if member else None)
    if lounge.status == "ended":
        return 4410, "Lounge has ended"
    if role is None:
        return 4403, "You have not joined this lounge"
    if member is not None and (member.removed or member.left_at is not None):
        return 4403, "You are not a member of this lounge"
    room = gw.registry.get_loaded(lounge_id)
    already_here = room is not None and str(user.id) in room.participants
    if room is not None and not already_here and room.connected_count() >= lounge.max_participants:
        return 4409, "This lounge is full"
    return ConnectInfo(str(user.id), user.display_name, role, bool(member and member.muted))


async def serve(
    gw: GatewayService, ws: SocketLike, lounge_id: str, session_id: str | None, frontend_origin: str
) -> None:
    subprotocol = "bearer" if "bearer" in ws.requested_subprotocols else None
    await ws.accept(subprotocol)

    if ws.origin is not None and ws.origin != frontend_origin:
        await ws.close(4403, "Origin not allowed")
        return
    token = extract_token(ws)
    if not token:
        await ws.close(4401, "Missing token")
        return
    try:
        claims = decode_access_token(gw.settings, token)
    except AppError:
        await ws.close(4401, "Invalid or expired token")
        return
    if session_id is not None and not SESSION_ID_RE.fullmatch(session_id):
        await ws.close(1008, "Invalid sessionId")
        return

    outcome = await authorise(gw, claims, lounge_id)
    if isinstance(outcome, tuple):
        log.warning(
            "ws_rejected", code=outcome[0], user_id=str(claims.user_id), lounge_id=lounge_id
        )
        await ws.close(*outcome)
        return

    conn = Connection(
        ws=ws,
        lounge_id=lounge_id,
        user_id=outcome.user_id,
        session_id=session_id or uuid.uuid4().hex,
        token_exp_ms=int(claims.expires_at.timestamp() * 1000),
        queue_limit=gw.manager.queue_limit,
    )
    try:
        await gw.attach(conn, outcome)
    except GatewayError as err:
        await ws.close(4403, err.message)
        return
    try:
        while True:
            await gw.handle_message(conn, await ws.receive_text())
    except WebSocketDisconnect:
        pass
    except RuntimeError:
        await gw.manager.close(conn, 1003, "Text frames only")
    finally:
        await gw.detach(conn)
