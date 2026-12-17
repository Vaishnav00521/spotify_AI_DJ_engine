from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from starlette.websockets import WebSocketDisconnect

from app.gateway.clock import FakeClock
from app.gateway.handlers import serve


class FakeSocket:
    def __init__(
        self,
        *,
        subprotocols: list[str] | None = None,
        query_token: str | None = None,
        origin: str | None = None,
        block_sends: bool = False,
    ) -> None:
        self.requested_subprotocols = subprotocols or []
        self.query_token = query_token
        self.origin = origin
        self.accepted_subprotocol: str | None = None
        self.accepted = False
        self.closed: tuple[int, str] | None = None
        self.sent: list[dict[str, Any]] = []
        self._inbound: asyncio.Queue[str | None] = asyncio.Queue()
        self._unblock = asyncio.Event()
        if not block_sends:
            self._unblock.set()

    async def accept(self, subprotocol: str | None = None) -> None:
        self.accepted = True
        self.accepted_subprotocol = subprotocol

    async def receive_text(self) -> str:
        item = await self._inbound.get()
        if item is None:
            raise WebSocketDisconnect(1000)
        return item

    async def send_text(self, data: str) -> None:
        await self._unblock.wait()
        self.sent.append(json.loads(data))

    async def close(self, code: int = 1000, reason: str = "") -> None:
        if self.closed is None:
            self.closed = (code, reason)
        self._inbound.put_nowait(None)

    def unblock(self) -> None:
        self._unblock.set()

    def push(self, raw: str) -> None:
        self._inbound.put_nowait(raw)

    def disconnect(self) -> None:
        self._inbound.put_nowait(None)


@dataclass
class Client:
    socket: FakeSocket
    task: asyncio.Task[None]
    user_id: str
    cursor: int = 0
    _n: int = field(default=0)

    def send(
        self, event: str, payload: dict[str, Any] | None = None, cid: str | None = "auto"
    ) -> str | None:
        if cid == "auto":
            self._n += 1
            cid = f"c-{self.user_id[:4]}-{self._n}"
        message: dict[str, Any] = {"event": event, "payload": payload or {}}
        if cid is not None:
            message["clientMsgId"] = cid
        self.socket.push(json.dumps(message))
        return cid

    def send_raw(self, raw: str) -> None:
        self.socket.push(raw)

    def events(self, name: str | None = None) -> list[dict[str, Any]]:
        return [m for m in self.socket.sent if name is None or m["event"] == name]

    def new(self, name: str | None = None) -> list[dict[str, Any]]:
        fresh = self.socket.sent[self.cursor :]
        self.cursor = len(self.socket.sent)
        return [m for m in fresh if name is None or m["event"] == name]

    async def wait_for(
        self,
        event: str,
        where: Callable[[dict[str, Any]], bool] = lambda m: True,
        timeout_s: float = 2.0,
    ) -> dict[str, Any]:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:  # noqa: ASYNC110
            for m in self.socket.sent:
                if m["event"] == event and where(m["payload"]):
                    return m
            await asyncio.sleep(0.005)
        seen = [m["event"] for m in self.socket.sent]
        raise AssertionError(f"timed out waiting for {event}; saw {seen}")

    async def ack(self, cid: str | None, timeout_s: float = 2.0) -> dict[str, Any]:  # noqa: ASYNC109
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            for m in self.socket.sent:
                if (
                    m["event"] in ("lounge.ack", "lounge.error")
                    and m["payload"].get("clientMsgId") == cid
                ):
                    return m
            await asyncio.sleep(0.005)
        raise AssertionError(f"no answer to {cid}; saw {[m['event'] for m in self.socket.sent]}")

    async def call(self, event: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        cid = self.send(event, payload)
        answer = await self.ack(cid)
        return {"ok": answer["event"] == "lounge.ack", **answer["payload"]}

    def snapshot(self) -> dict[str, Any]:
        return self.events("lounge.state.snapshot")[0]["payload"]

    def last_queue(self) -> dict[str, Any]:
        return self.events("lounge.queue.update")[-1]["payload"]

    async def settle(self) -> None:
        for _ in range(8):
            await asyncio.sleep(0)

    async def close(self) -> None:
        self.socket.disconnect()
        await asyncio.wait_for(self.task, timeout=2)

    @property
    def closed(self) -> tuple[int, str] | None:
        return self.socket.closed


def now_ms() -> int:
    return int(time.time() * 1000)


def real_clock() -> FakeClock:
    return FakeClock(wall_ms=now_ms())


async def open_socket(
    gw: Any,
    lounge_id: str,
    token: str | None,
    *,
    session_id: str | None = None,
    user_id: str = "",
    via: str = "subprotocol",
    origin: str | None = None,
    block_sends: bool = False,
    frontend_origin: str = "http://localhost:5173",
) -> Client:
    socket = FakeSocket(
        subprotocols=["bearer", token] if (token and via == "subprotocol") else [],
        query_token=token if via == "query" else None,
        origin=origin,
        block_sends=block_sends,
    )
    task = asyncio.get_running_loop().create_task(
        serve(gw, socket, lounge_id, session_id, frontend_origin)
    )
    client = Client(socket, task, user_id or (session_id or "anon"))
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and not socket.sent and socket.closed is None:  # noqa: ASYNC110
        await asyncio.sleep(0.005)
    return client


async def tick(gw: Any, room: Any) -> None:
    await gw.tick(room)
    await asyncio.sleep(0.02)
