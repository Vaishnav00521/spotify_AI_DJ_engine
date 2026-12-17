from __future__ import annotations

import math
import re
from dataclasses import dataclass

import numpy as np

BPM_MIN, BPM_MAX = 60.0, 200.0
_CAMELOT = re.compile(r"^(1[0-2]|[1-9])([AB])$")


@dataclass(frozen=True)
class Item:
    id: str
    title: str
    artist: str
    bpm: float
    camelot_key: str
    energy: float
    valence: float
    duration_seconds: int = 120


def camelot_parts(key: str) -> tuple[int, int]:
    match = _CAMELOT.match(key)
    if match is None:
        raise ValueError(f"not a Camelot key: {key!r}")
    return int(match.group(1)), 0 if match.group(2) == "A" else 1


def content_vector(item: Item) -> np.ndarray:
    number, mode = camelot_parts(item.camelot_key)
    bpm_norm = (min(max(item.bpm, BPM_MIN), BPM_MAX) - BPM_MIN) / (BPM_MAX - BPM_MIN)
    angle = 2 * math.pi * number / 12
    return np.array(
        [bpm_norm, item.energy, item.valence, math.sin(angle), math.cos(angle), float(mode)]
    )


def implicit_rating(
    played_seconds: int, duration_seconds: int, completed: bool, liked: bool
) -> float:
    fraction = min(1.0, played_seconds / duration_seconds) if duration_seconds > 0 else 0.0
    return 0.5 * fraction + (1.0 if completed else 0.0) + (2.0 if liked else 0.0)
