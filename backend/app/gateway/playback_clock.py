from __future__ import annotations

from dataclasses import dataclass

OUTRO_SECONDS = 20
TICK_SECONDS = 0.5


@dataclass(frozen=True)
class Position:
    seconds: float
    remaining: float
    in_outro: bool
    finished: bool


def position(
    started_mono: float,
    now_mono: float,
    duration_seconds: int,
    outro_seconds: float = OUTRO_SECONDS,
) -> Position:
    elapsed = max(0.0, now_mono - started_mono)
    seconds = min(elapsed, float(duration_seconds))
    remaining = max(0.0, duration_seconds - elapsed)
    return Position(
        seconds=round(seconds, 3),
        remaining=round(remaining, 3),
        in_outro=remaining <= outro_seconds,
        finished=elapsed >= duration_seconds,
    )
