from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from app.ai_dj.matcher import (
    MatchReason,
    RankedCandidate,
    Rejection,
    TrackFacts,
    energy_target,
    evaluate,
    match_segue,
)

TOP_OF_QUEUE = 5
RECENT_EXCLUDED = 5


class SelectionSource(StrEnum):
    AI = "ai"
    HOST_PIN = "host_pin"
    HOST_OVERRIDE = "host_override"
    BATTLE = "battle"


class SearchScope(StrEnum):
    CANDIDATES = "candidates"
    NEXT_UP = "next_up"
    CATALOGUE = "catalogue"


@dataclass(frozen=True)
class QueuedTrack:
    entry_id: str
    track: TrackFacts
    pinned: bool = False


@dataclass(frozen=True)
class NextChoice:
    source: SelectionSource | None
    track: TrackFacts | None
    entry_id: str | None
    reason: MatchReason | None
    scope: SearchScope | None
    rejected: tuple[Rejection, ...] = ()

    @property
    def found(self) -> bool:
        return self.track is not None


NOTHING = NextChoice(None, None, None, None, None)


def _as_pick(
    queued: QueuedTrack,
    source: SelectionSource,
    current: TrackFacts,
    *,
    sentiment: Decimal,
    trend: Decimal,
    history: Sequence[str],
    tolerance_pct: Decimal,
) -> NextChoice:
    outcome = evaluate(
        current,
        queued.track,
        target_energy=energy_target(current.energy, sentiment, trend),
        history=[*history, current.id] if not history or history[-1] != current.id else history,
        tolerance_pct=tolerance_pct,
    )
    if isinstance(outcome, Rejection):
        if source is SelectionSource.HOST_PIN:
            source = SelectionSource.HOST_OVERRIDE
        return NextChoice(
            source, queued.track, queued.entry_id, None, SearchScope.NEXT_UP, (outcome,)
        )
    return NextChoice(source, queued.track, queued.entry_id, outcome.reason, SearchScope.NEXT_UP)


def choose_next(
    current: TrackFacts,
    next_up: Sequence[QueuedTrack],
    catalogue: Iterable[TrackFacts],
    *,
    sentiment: float | Decimal = Decimal("0.5"),
    trend: float | Decimal = Decimal(0),
    history: Sequence[str] = (),
    tolerance_pct: float | int | Decimal = 8,
    battle_winner_entry: str | None = None,
    excluded: Collection[str] = frozenset(),
) -> NextChoice:
    sentiment_d = sentiment if isinstance(sentiment, Decimal) else Decimal(str(sentiment))
    trend_d = trend if isinstance(trend, Decimal) else Decimal(str(trend))
    tolerance = tolerance_pct if isinstance(tolerance_pct, Decimal) else Decimal(str(tolerance_pct))
    common = {
        "sentiment": sentiment_d,
        "trend": trend_d,
        "history": history,
        "tolerance_pct": tolerance,
    }
    open_entries = [q for q in next_up if q.track.id not in excluded]

    if battle_winner_entry is not None:
        winner = next((q for q in open_entries if q.entry_id == battle_winner_entry), None)
        if winner is not None:
            return _as_pick(winner, SelectionSource.BATTLE, current, **common)

    pinned = next((q for q in open_entries if q.pinned), None)
    if pinned is not None:
        return _as_pick(pinned, SelectionSource.HOST_PIN, current, **common)

    by_track = {q.track.id: q for q in open_entries}
    rejected: list[Rejection] = []
    for group in (open_entries[:TOP_OF_QUEUE], open_entries[TOP_OF_QUEUE:]):
        if not group:
            continue
        decision = match_segue(
            current, (q.track for q in group), sentiment_d, trend_d, history, tolerance
        )
        rejected.extend(decision.rejected)
        if decision.selected is not None:
            return _ai_pick(decision.selected, by_track[decision.selected.track.id], rejected)

    skip = {current.id, *excluded, *(q.track.id for q in next_up), *history[-RECENT_EXCLUDED:]}
    pool = [t for t in catalogue if t.id not in skip]
    decision = match_segue(current, pool, sentiment_d, trend_d, history, tolerance)
    if decision.selected is not None:
        return NextChoice(
            SelectionSource.AI,
            decision.selected.track,
            None,
            decision.selected.reason,
            SearchScope.CATALOGUE,
            tuple(rejected),
        )
    return NextChoice(None, None, None, None, None, tuple(rejected))


def _ai_pick(
    chosen: RankedCandidate, queued: QueuedTrack, rejected: Sequence[Rejection]
) -> NextChoice:
    return NextChoice(
        SelectionSource.AI,
        chosen.track,
        queued.entry_id,
        chosen.reason,
        SearchScope.NEXT_UP,
        tuple(rejected),
    )
