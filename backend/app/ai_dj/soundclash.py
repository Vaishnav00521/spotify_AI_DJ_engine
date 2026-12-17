from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from app.ai_dj.matcher import Rejection, TrackFacts, energy_target, evaluate, match_segue

MIN_CANDIDATES = 2
MAX_CANDIDATES = 4
DEFAULT_SECONDS = 45
MIN_SECONDS = 15
TIE_DECIDE_SECONDS = 10
OUTRO_GUARD_SECONDS = 10


def eligibility(
    current: TrackFacts,
    candidate: TrackFacts,
    *,
    tolerance_pct: Decimal,
    history: Sequence[str],
    sentiment: Decimal = Decimal("0.5"),
) -> Rejection | None:
    outcome = evaluate(
        current,
        candidate,
        target_energy=energy_target(current.energy, sentiment),
        history=history,
        tolerance_pct=tolerance_pct,
    )
    return outcome if isinstance(outcome, Rejection) else None


def refusal_text(rejection: Rejection) -> str:
    return f"Can't battle: {rejection.detail}."


def plan_duration(requested: int, seconds_left: float, outro_seconds: float) -> int | None:
    room_left = seconds_left - outro_seconds - OUTRO_GUARD_SECONDS
    allowed = int(min(requested, room_left))
    return allowed if allowed >= MIN_SECONDS else None


def choose_candidates(incumbent: str | None, challengers: Sequence[str]) -> list[str]:
    chosen = [incumbent] if incumbent else []
    for track_id in challengers:
        if len(chosen) >= MAX_CANDIDATES:
            break
        if track_id not in chosen:
            chosen.append(track_id)
    return chosen


@dataclass(frozen=True)
class Outcome:
    winner: str | None
    tied: tuple[str, ...]


def decide(candidates: Sequence[str], votes: Mapping[str, str]) -> Outcome:
    counts = {track_id: 0 for track_id in candidates}
    for track_id in votes.values():
        if track_id in counts:
            counts[track_id] += 1
    top = max(counts.values(), default=0)
    leaders = tuple(t for t in candidates if counts[t] == top)
    if top > 0 and len(leaders) == 1:
        return Outcome(leaders[0], ())
    return Outcome(None, leaders)


def ai_tiebreak(
    current: TrackFacts,
    tied: Sequence[TrackFacts],
    *,
    sentiment: Decimal,
    trend: Decimal,
    history: Sequence[str],
    tolerance_pct: Decimal,
) -> str:
    decision = match_segue(current, tied, sentiment, trend, history, tolerance_pct)
    if decision.selected is not None:
        return decision.selected.track.id
    return tied[0].id


def banter(
    winner: TrackFacts,
    others: Sequence[TrackFacts],
    *,
    winner_votes: int,
    total_votes: int,
    broken_by: str | None,
) -> str:
    rivals = " and ".join(f"{t.title}" for t in others) or "the field"
    if broken_by == "host":
        return (
            f"The room was level, so the host made the call: "
            f"{winner.title} by {winner.artist} goes next."
        )
    if broken_by == "ai":
        return (
            f"The room was level, so I'm choosing the cleaner mix: "
            f"{winner.title} by {winner.artist} goes next, ahead of {rivals}."
        )
    return (
        f"{winner.title} by {winner.artist} takes the clash with {winner_votes} of "
        f"{total_votes} votes, ahead of {rivals}. It goes next."
    )
