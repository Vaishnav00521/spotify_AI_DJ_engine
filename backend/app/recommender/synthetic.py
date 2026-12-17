from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

GENRES = ("club_edm", "chill_lofi", "moody_minor", "disco_funk", "breaks")
HERO = "hero"
HERO_PER_GROUP = 6
SKIP_ON_TASTE = 0.12
ENJOY_OFF_TASTE = 0.20
LIKE_ON_TASTE = 0.30
LIKE_OFF_TASTE = 0.05
MAX_CO_LISTENERS = 3


@dataclass(frozen=True)
class Play:
    user: int
    track_id: str
    played_seconds: int
    duration_seconds: int
    completed: bool
    liked: bool
    co_listened_with: tuple[int, ...]


def group_pools(labels: Mapping[str, str]) -> list[set[str]]:
    heroes = sorted(t for t, g in labels.items() if g == HERO)
    pools = []
    for index, genre in enumerate(GENRES):
        pool = {t for t, g in labels.items() if g == genre}
        for k in range(HERO_PER_GROUP):
            if heroes:
                pool.add(heroes[(index * 3 + k) % len(heroes)])
        pools.append(pool)
    return pools


def generate(
    labels: Mapping[str, str],
    durations: Mapping[str, int],
    *,
    seed: int = 7,
    users: int = 40,
) -> list[Play]:
    rng = random.Random(seed)  # noqa: S311
    pools = group_pools(labels)
    everything = sorted(labels)
    drafts: list[tuple[int, str, int, bool, bool]] = []
    for user in range(users):
        pool = pools[user % len(pools)]
        on_taste = sorted(pool)
        wanted = rng.randint(min(11, len(on_taste)), len(on_taste))
        chosen_on = rng.sample(on_taste, wanted)
        off_taste = sorted(t for t in everything if t not in pool)
        n_off = min(len(off_taste), math.ceil(0.25 * wanted) + rng.randint(0, 2))
        chosen_off = rng.sample(off_taste, n_off)
        for track in chosen_on + chosen_off:
            on = track in pool
            duration = durations[track]
            abandoned = rng.random() < (SKIP_ON_TASTE if on else 1 - ENJOY_OFF_TASTE)
            if abandoned:
                played = int(duration * rng.uniform(0.05, 0.5))
                drafts.append((user, track, played, False, False))
            else:
                played = int(duration * rng.uniform(0.8, 1.0))
                liked = rng.random() < (LIKE_ON_TASTE if on else LIKE_OFF_TASTE)
                drafts.append((user, track, played, True, liked))

    listeners: dict[str, list[int]] = {}
    for user, track, *_ in drafts:
        listeners.setdefault(track, []).append(user)
    plays = []
    for user, track, played, completed, liked in drafts:
        mates = [u for u in listeners[track] if u != user]
        same = [u for u in mates if u % len(pools) == user % len(pools)]
        other = [u for u in mates if u not in same]
        co: list[int] = []
        for _ in range(min(MAX_CO_LISTENERS, len(mates))):
            pick_from = same if (same and (rng.random() < 0.8 or not other)) else other
            if pick_from:
                co.append(pick_from.pop(rng.randrange(len(pick_from))))
        plays.append(
            Play(user, track, played, durations[track], completed, liked, tuple(sorted(co)))
        )
    return plays


def group_of(user: int) -> int:
    return user % len(GENRES)


def labels_from_catalogue(tracks: Sequence[Mapping[str, object]]) -> dict[str, str]:
    return {str(t["id"]): str(t["genre"]) for t in tracks}
