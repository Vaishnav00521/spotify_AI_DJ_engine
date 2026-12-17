from __future__ import annotations

import time
from typing import Protocol


class Clock(Protocol):
    def mono(self) -> float: ...

    def wall_ms(self) -> int: ...


class SystemClock:
    def mono(self) -> float:
        return time.monotonic()

    def wall_ms(self) -> int:
        return int(time.time() * 1000)


class FakeClock:
    def __init__(self, wall_ms: int = 1_700_000_000_000, mono: float = 1000.0) -> None:
        self._wall_ms = wall_ms
        self._mono = mono

    def mono(self) -> float:
        return self._mono

    def wall_ms(self) -> int:
        return self._wall_ms

    def advance(self, seconds: float) -> None:
        self._mono += seconds
        self._wall_ms += int(seconds * 1000)
