from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

MAX_NOTES = 4


@dataclass(frozen=True)
class Note:
    id: str
    text: str
    ts_seconds: int = 0


def bio_note(track_id: str, bio: str) -> Note | None:
    return Note(f"bio_{track_id}", bio.strip()) if bio.strip() else None


def transition_notes(
    track_id: str, timeline: Sequence[Note], bio: str, limit: int = MAX_NOTES
) -> list[Note]:
    notes = sorted(timeline, key=lambda n: (n.ts_seconds, n.id))[: max(0, limit - 1)]
    bio_entry = bio_note(track_id, bio)
    if bio_entry is not None:
        notes.append(bio_entry)
    return notes[:limit]
