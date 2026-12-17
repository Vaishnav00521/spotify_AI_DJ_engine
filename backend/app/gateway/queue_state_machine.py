from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

POSITION_STEP = 1000


class QueueError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Entry:
    entry_id: str
    track_id: str
    position: int
    voters: frozenset[str] = frozenset()
    pinned: bool = False
    source: str = "user"
    added_by: str | None = None

    @property
    def vote_count(self) -> int:
        return len(self.voters)


Queue = tuple[Entry, ...]


def ordered(
    entries: Sequence[Entry], battle_winner: str | None = None, hold: Sequence[str] | None = None
) -> list[Entry]:
    if hold is not None:
        rank = {entry_id: i for i, entry_id in enumerate(hold)}
        return sorted(
            entries, key=lambda e: (rank.get(e.entry_id, len(rank)), e.position, e.entry_id)
        )
    return sorted(
        entries,
        key=lambda e: (
            e.entry_id != battle_winner,
            not e.pinned,
            -e.vote_count,
            e.position,
            e.entry_id,
        ),
    )


def find(entries: Sequence[Entry], entry_id: str) -> Entry:
    for entry in entries:
        if entry.entry_id == entry_id:
            return entry
    raise QueueError("NOT_FOUND", "That queue entry no longer exists")


def _replace(entries: Queue, updated: Entry) -> Queue:
    return tuple(updated if e.entry_id == updated.entry_id else e for e in entries)


def next_position(entries: Sequence[Entry]) -> int:
    return (max((e.position for e in entries), default=0)) + POSITION_STEP


def toggle_vote(entries: Queue, entry_id: str, user_id: str) -> tuple[Queue, bool]:
    entry = find(entries, entry_id)
    if user_id in entry.voters:
        return _replace(entries, replace(entry, voters=entry.voters - {user_id})), False
    return _replace(entries, replace(entry, voters=entry.voters | {user_id})), True


def add(
    entries: Queue,
    *,
    entry_id: str,
    track_id: str,
    added_by: str | None,
    source: str = "user",
    after_entry: str | None = None,
) -> Queue:
    if any(e.track_id == track_id for e in entries):
        raise QueueError("ALREADY_QUEUED", "That track is already in Next Up")
    if after_entry is None:
        position = next_position(entries)
    else:
        anchor = find(entries, after_entry)
        following = [e.position for e in entries if e.position > anchor.position]
        position = position_between(anchor.position, min(following) if following else None)
        if position is None:
            entries = renumber(entries)
            anchor = find(entries, after_entry)
            following = [e.position for e in entries if e.position > anchor.position]
            position = position_between(anchor.position, min(following) if following else None)
            assert position is not None
    entry = Entry(entry_id, track_id, position, frozenset(), False, source, added_by)
    return (*entries, entry)


def position_between(before: int, after: int | None) -> int | None:
    if after is None:
        return before + POSITION_STEP
    if after - before < 2:
        return None
    return (before + after) // 2


def renumber(entries: Queue) -> Queue:
    by_position = sorted(entries, key=lambda e: (e.position, e.entry_id))
    new_position = {e.entry_id: (i + 1) * POSITION_STEP for i, e in enumerate(by_position)}
    return tuple(replace(e, position=new_position[e.entry_id]) for e in entries)


def promote(entries: Queue, entry_id: str) -> Queue:
    find(entries, entry_id)
    return tuple(replace(e, pinned=(e.entry_id == entry_id)) for e in entries)


def remove(entries: Queue, entry_id: str) -> Queue:
    find(entries, entry_id)
    return tuple(e for e in entries if e.entry_id != entry_id)


def pop_played(entries: Queue, entry_id: str) -> Queue:
    return remove(entries, entry_id)


def top(entries: Sequence[Entry], n: int, battle_winner: str | None = None) -> list[Entry]:
    return ordered(entries, battle_winner)[:n]
