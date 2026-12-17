from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar

_held_room: ContextVar[str | None] = ContextVar("held_room", default=None)


class LockViolation(RuntimeError): ...


@asynccontextmanager
async def hold_lock(lock: asyncio.Lock, room_id: str) -> AsyncIterator[None]:
    async with lock:
        token = _held_room.set(room_id)
        try:
            yield
        finally:
            _held_room.reset(token)


def assert_no_lock(operation: str) -> None:
    room = _held_room.get()
    if room is not None:
        raise LockViolation(f"{operation} attempted while holding the lock of room {room}")
