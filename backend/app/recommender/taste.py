from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TasteRow:
    bpm: float
    camelot_key: str
    energy: float
    valence: float
    weight: float


def _percentile(pairs: Sequence[tuple[float, float]], q: float) -> float:
    ordered = sorted(pairs)
    target = q * sum(w for _, w in ordered)
    running = 0.0
    for value, weight in ordered:
        running += weight
        if running >= target - 1e-12:
            return value
    return ordered[-1][0]


def taste_profile(rows: Sequence[TasteRow]) -> dict[str, Any] | None:
    if not rows:
        return None
    weights = [r.weight for r in rows]
    if sum(weights) <= 0:
        weights = [1.0] * len(rows)
    total = sum(weights)
    pairs = [(r.bpm, w) for r, w in zip(rows, weights, strict=True)]
    shares: dict[str, float] = defaultdict(float)
    for r, w in zip(rows, weights, strict=True):
        shares[r.camelot_key] += w
    top = sorted(shares.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
    return {
        "sampleSize": len(rows),
        "bpmRange": {
            "min": round(_percentile(pairs, 0.10)),
            "median": round(_percentile(pairs, 0.50)),
            "max": round(_percentile(pairs, 0.90)),
        },
        "topKeys": [{"camelotKey": k, "share": round(v / total, 2)} for k, v in top],
        "avgEnergy": round(
            sum(r.energy * w for r, w in zip(rows, weights, strict=True)) / total, 2
        ),
        "avgValence": round(
            sum(r.valence * w for r, w in zip(rows, weights, strict=True)) / total, 2
        ),
    }
