from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from app.ai_dj.camelot import KeyRelation, relation

MIN_TOLERANCE_PCT = Decimal(1)
MAX_TOLERANCE_PCT = Decimal(8)
RECENCY_WINDOW = 5

_HARMONIC = {
    KeyRelation.IDENTICAL: Decimal("1.0"),
    KeyRelation.RELATIVE: Decimal("0.85"),
    KeyRelation.ADJACENT: Decimal("0.75"),
}
_W_HARMONIC, _W_ENERGY, _W_RECENCY = Decimal("0.5"), Decimal("0.3"), Decimal("0.2")
_MULTIPLIERS: tuple[tuple[Decimal, str], ...] = (
    (Decimal(1), "same"),
    (Decimal("0.5"), "half_time"),
    (Decimal(2), "double_time"),
)


class RejectReason(StrEnum):
    KEY_CLASH = "KEY_CLASH"
    BPM_OUT_OF_RANGE = "BPM_OUT_OF_RANGE"
    SAME_TRACK = "SAME_TRACK"


@dataclass(frozen=True)
class TrackFacts:
    id: str
    title: str
    artist: str
    bpm: Decimal
    camelot_key: str
    energy: Decimal
    valence: Decimal


@dataclass(frozen=True)
class BpmCheck:
    valid: bool
    delta_pct: Decimal
    relation: str


@dataclass(frozen=True)
class MatchReason:
    bpm_delta_pct: Decimal
    camelot_relation: KeyRelation
    bpm_relation: str
    energy_fit: Decimal
    score: Decimal


@dataclass(frozen=True)
class RankedCandidate:
    track: TrackFacts
    reason: MatchReason
    score: Decimal
    harmonic: Decimal
    delta_pct: Decimal


@dataclass(frozen=True)
class Rejection:
    track_id: str
    reason: RejectReason
    detail: str


@dataclass(frozen=True)
class SegueDecision:
    selected: RankedCandidate | None
    ranked: tuple[RankedCandidate, ...]
    rejected: tuple[Rejection, ...]

    @property
    def no_valid_segue(self) -> bool:
        return self.selected is None


def _dec(value: float | int | str | Decimal) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _check_tolerance(tolerance_pct: Decimal) -> Decimal:
    if not (MIN_TOLERANCE_PCT <= tolerance_pct <= MAX_TOLERANCE_PCT):
        raise ValueError("tolerance_pct must be between 1 and 8")
    return tolerance_pct


def bpm_check(current_bpm: Decimal, candidate_bpm: Decimal, tolerance_pct: Decimal) -> BpmCheck:
    tolerance = _check_tolerance(_dec(tolerance_pct)) / 100
    best: BpmCheck | None = None
    for multiplier, name in _MULTIPLIERS:
        target = current_bpm * multiplier
        distance = abs(candidate_bpm - target)
        delta = Decimal(100) * distance / target
        option = BpmCheck(valid=distance <= target * tolerance, delta_pct=delta, relation=name)
        if best is None or (option.valid, -option.delta_pct) > (best.valid, -best.delta_pct):
            best = option
    assert best is not None
    return best


def energy_target(
    current_energy: Decimal, sentiment: Decimal, trend: Decimal = Decimal(0)
) -> Decimal:
    raw = current_energy + Decimal("0.30") * (2 * sentiment - 1) + Decimal("0.10") * trend
    return max(Decimal(0), min(Decimal(1), raw))


def recency_score(candidate_id: str, history: Sequence[str]) -> Decimal:
    for index in range(len(history) - 1, -1, -1):
        if history[index] == candidate_id:
            ago = len(history) - 1 - index
            return min(Decimal(1), Decimal(ago) / RECENCY_WINDOW)
    return Decimal(1)


def _quantise(value: Decimal, places: str) -> Decimal:
    return value.quantize(Decimal(places), rounding=ROUND_HALF_UP)


def evaluate(
    current: TrackFacts,
    candidate: TrackFacts,
    *,
    target_energy: Decimal,
    history: Sequence[str],
    tolerance_pct: Decimal,
) -> RankedCandidate | Rejection:
    if candidate.id == current.id:
        return Rejection(candidate.id, RejectReason.SAME_TRACK, "This is the track now playing")

    bpm = bpm_check(current.bpm, candidate.bpm, tolerance_pct)
    key = relation(current.camelot_key, candidate.camelot_key)
    if not bpm.valid:
        detail = (
            f"{candidate.bpm.normalize():f} BPM is {_quantise(bpm.delta_pct, '0.1')}% "
            f"from {current.bpm.normalize():f}"
        )
        if key is KeyRelation.CLASH:
            detail += f"; {current.camelot_key} to {candidate.camelot_key} is not compatible"
        return Rejection(candidate.id, RejectReason.BPM_OUT_OF_RANGE, detail)
    if key is KeyRelation.CLASH:
        return Rejection(
            candidate.id,
            RejectReason.KEY_CLASH,
            f"{current.camelot_key} to {candidate.camelot_key} is not compatible",
        )

    harmonic = _HARMONIC[key]
    energy_fit = Decimal(1) - abs(candidate.energy - target_energy)
    recency = recency_score(candidate.id, history)
    score = _W_HARMONIC * harmonic + _W_ENERGY * energy_fit + _W_RECENCY * recency
    reason = MatchReason(
        bpm_delta_pct=_quantise(bpm.delta_pct, "0.1"),
        camelot_relation=key,
        bpm_relation=bpm.relation,
        energy_fit=_quantise(energy_fit, "0.01"),
        score=_quantise(score, "0.01"),
    )
    return RankedCandidate(candidate, reason, score, harmonic, bpm.delta_pct)


def match_segue(
    current: TrackFacts,
    candidates: Iterable[TrackFacts],
    sentiment: float | Decimal = Decimal("0.5"),
    trend: float | Decimal = Decimal(0),
    history: Sequence[str] = (),
    tolerance_pct: float | int | Decimal = 8,
) -> SegueDecision:
    tolerance = _check_tolerance(_dec(tolerance_pct))
    target = energy_target(current.energy, _dec(sentiment), _dec(trend))
    full_history = (
        list(history) if history and history[-1] == current.id else [*history, current.id]
    )

    ranked: list[RankedCandidate] = []
    rejected: list[Rejection] = []
    seen: set[str] = set()
    for candidate in candidates:
        if candidate.id in seen:
            continue
        seen.add(candidate.id)
        outcome = evaluate(
            current,
            candidate,
            target_energy=target,
            history=full_history,
            tolerance_pct=tolerance,
        )
        if isinstance(outcome, Rejection):
            rejected.append(outcome)
        else:
            ranked.append(outcome)

    ranked.sort(key=lambda r: (-r.score, -r.harmonic, r.delta_pct, r.track.id))
    return SegueDecision(
        selected=ranked[0] if ranked else None,
        ranked=tuple(ranked),
        rejected=tuple(rejected),
    )
