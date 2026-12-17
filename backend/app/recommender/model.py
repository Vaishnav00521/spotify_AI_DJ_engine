from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from app.recommender.features import Item, content_vector, implicit_rating

DEFAULT_ALPHA = 0.8
CO_LISTEN_BOOST = 0.5
COLD_START_BELOW = 3
STRATEGIES = ("hybrid", "content", "cf", "popularity")


@dataclass(frozen=True)
class Listen:
    user_id: str
    track_id: str
    played_seconds: int
    duration_seconds: int
    completed: bool
    liked: bool
    co_listened_with: tuple[str, ...] = ()

    @property
    def rating(self) -> float:
        return implicit_rating(
            self.played_seconds, self.duration_seconds, self.completed, self.liked
        )

    @property
    def positive(self) -> bool:
        return self.completed or self.liked


@dataclass(frozen=True)
class Rec:
    track_id: str
    score: float
    reason: str
    anchor_track_id: str | None = None


def _unit_rows(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return np.divide(matrix, norms, out=np.zeros_like(matrix), where=norms > 0)


def _scale(values: np.ndarray, mask: np.ndarray) -> np.ndarray:
    out = np.zeros_like(values, dtype=float)
    allowed = values[mask]
    if allowed.size == 0:
        return out
    low, high = allowed.min(), allowed.max()
    if high - low > 1e-12:
        out[mask] = (allowed - low) / (high - low)
    return out


class Model:
    def __init__(
        self,
        items: Sequence[Item],
        listens: Sequence[Listen],
        *,
        alpha: float = DEFAULT_ALPHA,
        co_boost: float = CO_LISTEN_BOOST,
    ) -> None:
        self.items = list(items)
        self.alpha = alpha
        self.co_boost = co_boost
        self.index = {item.id: i for i, item in enumerate(self.items)}
        self.content = (
            np.vstack([content_vector(i) for i in self.items]) if self.items else np.zeros((0, 6))
        )
        self.content_unit = _unit_rows(self.content)

        users = sorted({listen.user_id for listen in listens})
        self.user_index = {u: i for i, u in enumerate(users)}
        self.ratings = np.zeros((len(users), len(self.items)))
        for listen in listens:
            col = self.index.get(listen.track_id)
            if col is not None:
                row = self.user_index[listen.user_id]
                self.ratings[row, col] = max(self.ratings[row, col], listen.rating)
        columns = _unit_rows(self.ratings.T)
        self.item_sim = columns @ columns.T if len(self.items) else np.zeros((0, 0))
        np.fill_diagonal(self.item_sim, 0.0)
        self.popularity = self.ratings.sum(axis=0)
        self.trained_on = len(listens)

    def _vector(self, history: Sequence[Listen]) -> np.ndarray:
        vector = np.zeros(len(self.items))
        for listen in history:
            col = self.index.get(listen.track_id)
            if col is not None:
                vector[col] = max(vector[col], listen.rating)
        return vector

    def _content_scores(self, vector: np.ndarray) -> np.ndarray:
        weights = np.where(vector > 0, vector, 0.0)
        if weights.sum() <= 0:
            return np.zeros(len(self.items))
        profile = (weights[:, None] * self.content).sum(axis=0) / weights.sum()
        norm = np.linalg.norm(profile)
        if norm == 0:
            return np.zeros(len(self.items))
        return self.content_unit @ (profile / norm)

    def _cf_parts(
        self, vector: np.ndarray, history: Sequence[Listen]
    ) -> tuple[np.ndarray, np.ndarray]:
        similar = self.item_sim @ vector
        mates = Counter(c for listen in history for c in listen.co_listened_with)
        weights = np.zeros(len(self.user_index))
        for mate, count in mates.items():
            row = self.user_index.get(mate)
            if row is not None:
                weights[row] = count
        co_part = weights @ self.ratings if weights.sum() > 0 else np.zeros(len(self.items))
        return similar, co_part

    @staticmethod
    def _by_max(values: np.ndarray) -> np.ndarray:
        peak = values.max() if values.size else 0.0
        return values / peak if peak > 0 else np.zeros_like(values)

    def _mask(self, history: Sequence[Listen]) -> np.ndarray:
        mask = np.ones(len(self.items), dtype=bool)
        for listen in history:
            col = self.index.get(listen.track_id)
            if col is not None and listen.positive:
                mask[col] = False
        return mask

    def scores(
        self, history: Sequence[Listen], strategy: str = "hybrid"
    ) -> tuple[np.ndarray, np.ndarray, str]:
        mask = self._mask(history)
        vector = self._vector(history)
        distinct = int((vector > 0).sum())
        if strategy == "popularity" or distinct == 0:
            return _scale(self.popularity, mask), mask, "popularity"
        if strategy == "content" or (strategy == "hybrid" and distinct < COLD_START_BELOW):
            return _scale(self._content_scores(vector), mask), mask, "content"
        similar, co_part = self._cf_parts(vector, history)
        cf = self._by_max(similar) + self.co_boost * self._by_max(co_part)
        if strategy == "cf":
            return _scale(cf, mask), mask, "cf"
        blended = self.alpha * _scale(cf, mask) + (1 - self.alpha) * _scale(
            self._content_scores(vector), mask
        )
        return blended, mask, "hybrid"

    def recommend(
        self, history: Sequence[Listen], k: int = 10, strategy: str = "hybrid"
    ) -> list[Rec]:
        scores, mask, used = self.scores(history, strategy)
        order = sorted(
            (i for i in range(len(self.items)) if mask[i]),
            key=lambda i: (-scores[i], self.items[i].id),
        )
        vector = self._vector(history)
        known = [i for i in range(len(self.items)) if vector[i] > 0]
        by_listeners = np.zeros(len(self.items))
        by_items = np.zeros(len(self.items))
        if used in ("hybrid", "cf"):
            similar, co_part = self._cf_parts(vector, history)
            by_items, by_listeners = self._by_max(similar), self.co_boost * self._by_max(co_part)
        recs = []
        for i in order[:k]:
            if used == "popularity":
                recs.append(Rec(self.items[i].id, float(scores[i]), "popular"))
            elif by_listeners[i] > by_items[i]:
                recs.append(Rec(self.items[i].id, float(scores[i]), "co_listeners"))
            else:
                anchor = max(
                    known, key=lambda j: (float(self.content_unit[i] @ self.content_unit[j]), -j)
                )
                recs.append(
                    Rec(self.items[i].id, float(scores[i]), "similar_to", self.items[anchor].id)
                )
        return recs
