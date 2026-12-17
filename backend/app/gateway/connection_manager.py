from __future__ import annotations

import asyncio
import contextlib
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.observability.logging import get_logger

log = get_logger("connections")

QUEUE_LIMIT = 256
CLOSE_SLOW = 1013
CLOSE_REPLACED = 4000


class SocketLike(Protocol):
    requested_subprotocols: list[str]
    query_token: str | None
    origin: str | None

    async def accept(self, subprotocol: str | None = None) -> None: ...
    async def receive_text(self) -> str: ...
    async def send_text(self, data: str) -> None: ...
    async def close(self, code: int = 1000, reason: str = "") -> None: ...


@dataclass(eq=False)
class Connection:
    ws: SocketLike
    lounge_id: str
    user_id: str
    session_id: str
    token_exp_ms: int
    queue_limit: int = QUEUE_LIMIT
    outbound: asyncio.Queue[str | None] = field(init=False)
    writer: asyncio.Task[None] | None = field(default=None, init=False)
    closing: bool = field(default=False, init=False)

    def __post_init__(self) -> None:
        self.outbound = asyncio.Queue(maxsize=self.queue_limit)


class ConnectionManager:
    def __init__(self, queue_limit: int = QUEUE_LIMIT) -> None:
        self._by_lounge: dict[str, set[Connection]] = defaultdict(set)
        self.queue_limit = queue_limit
        self.slow_closed = 0
        self._background: set[asyncio.Task[None]] = set()

    def add(self, conn: Connection) -> None:
        self._by_lounge[conn.lounge_id].add(conn)
        conn.writer = asyncio.create_task(self._write(conn), name=f"ws-writer-{conn.session_id}")

    def remove(self, conn: Connection) -> None:
        self._by_lounge[conn.lounge_id].discard(conn)
        if not self._by_lounge[conn.lounge_id]:
            del self._by_lounge[conn.lounge_id]

    def connections(self, lounge_id: str) -> list[Connection]:
        return list(self._by_lounge.get(lounge_id, ()))

    def socket_count(self) -> int:
        return sum(len(conns) for conns in self._by_lounge.values())

    def send(self, conn: Connection, message: str) -> bool:
        if conn.closing:
            return False
        try:
            conn.outbound.put_nowait(message)
            return True
        except asyncio.QueueFull:
            self._overflow(conn)
            return False

    def broadcast(self, lounge_id: str, message: str, exclude: Connection | None = None) -> None:
        for conn in self.connections(lounge_id):
            if conn is not exclude:
                self.send(conn, message)

    def _overflow(self, conn: Connection) -> None:
        conn.closing = True
        self.slow_closed += 1
        log.warning("slow_client_closed", lounge_id=conn.lounge_id, session=conn.session_id[:8])
        while not conn.outbound.empty():
            conn.outbound.get_nowait()
        conn.outbound.put_nowait(None)
        self._background.add(task := asyncio.create_task(self._force_close(conn)))
        task.add_done_callback(self._background.discard)

    async def _force_close(self, conn: Connection) -> None:
        await asyncio.sleep(0.05)
        if conn.writer is not None and not conn.writer.done():
            conn.writer.cancel()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(conn.ws.close(CLOSE_SLOW, "Too slow"), timeout=1)

    async def _write(self, conn: Connection) -> None:
        try:
            while True:
                message = await conn.outbound.get()
                if message is None:
                    with contextlib.suppress(Exception):
                        await asyncio.wait_for(conn.ws.close(CLOSE_SLOW, "Too slow"), timeout=1)
                    return
                await conn.ws.send_text(message)
        except asyncio.CancelledError:
            raise
        except Exception:
            conn.closing = True

    async def close(self, conn: Connection, code: int, reason: str = "") -> None:
        conn.closing = True
        if conn.writer is not None:
            conn.writer.cancel()
        with contextlib.suppress(Exception):
            await asyncio.wait_for(conn.ws.close(code, reason), timeout=1)

    async def close_lounge(self, lounge_id: str, code: int, reason: str = "") -> None:
        for conn in self.connections(lounge_id):
            await self.close(conn, code, reason)

    def stats(self) -> dict[str, Any]:
        return {"sockets": self.socket_count(), "slowClosed": self.slow_closed}
