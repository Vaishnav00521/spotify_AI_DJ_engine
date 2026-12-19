from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from app.ai_dj.lexicon import EMOJI, LEXICON, PHRASES

Bucket = Literal["positive", "neutral", "negative"]

POSITIVE_AT = 0.25
WINDOW_SECONDS = 60.0
HALF_LIFE_SECONDS = 20.0
BUCKET_SECONDS = 20.0
ENERGY_STEP = 0.05
ENERGY_CAP = 0.20
REACTION_WEIGHT = 0.5
USER_WEIGHT_CAP = 3.0

_REPEATS = re.compile(r"(.)\1{2,}")
_analyzer = SentimentIntensityAnalyzer()
_analyzer.lexicon.update(LEXICON)
_emoji_tokens = {ch: f"emoji{ord(ch):x}" for ch in EMOJI}
_analyzer.lexicon.update({_emoji_tokens[ch]: value for ch, value in EMOJI.items()})
_emoji_pattern = re.compile("(" + "|".join(re.escape(c) for c in sorted(EMOJI)) + ")")


def prepare(text: str) -> str:
    s = text.lower().replace("\ufe0f", "")
    s = _REPEATS.sub(r"\1\1", s)
    for phrase, token, _ in PHRASES:
        s = s.replace(phrase, f" {token} ")
    return _emoji_pattern.sub(lambda m: f" {_emoji_tokens[m.group(1)]} ", s)


def bucket_for(compound: float) -> Bucket:
    if compound >= POSITIVE_AT:
        return "positive"
    if compound <= -POSITIVE_AT:
        return "negative"
    return "neutral"


@dataclass(frozen=True)
class Scored:
    compound: float
    bucket: Bucket


def score_sentiment(text: str) -> Scored:
    compound = float(_analyzer.polarity_scores(prepare(text))["compound"])
    return Scored(compound, bucket_for(compound))


@dataclass
class _Sample:
    at: float
    compound: float
    weight: float
    user_id: str | None = None


@dataclass(frozen=True)
class RoomScore:
    score: float
    trend: float
    sample_size: int


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class SentimentWindow:
    def __init__(self) -> None:
        self._samples: list[_Sample] = []
        self._energy: dict[str, tuple[float, int]] = {}

    def add(
        self, now: float, compound: float, *, reaction: bool = False, user_id: str | None = None
    ) -> None:
        weight = REACTION_WEIGHT if reaction else 1.0
        self._samples.append(_Sample(now, _clamp(compound, -1.0, 1.0), weight, user_id))
        self._prune(now)

    def _shares(self) -> dict[str, float]:
        held: dict[str, float] = {}
        for s in self._samples:
            if s.user_id is not None:
                held[s.user_id] = held.get(s.user_id, 0.0) + s.weight
        return {u: min(1.0, USER_WEIGHT_CAP / w) for u, w in held.items()}

    def energy_vote(self, now: float, user_id: str, direction: int) -> None:
        if direction == 0:
            self._energy.pop(user_id, None)
        else:
            self._energy[user_id] = (now, 1 if direction > 0 else -1)

    def energy_of(self, user_id: str) -> Literal["up", "down"] | None:
        vote = self._energy.get(user_id)
        return None if vote is None else ("up" if vote[1] > 0 else "down")

    def _prune(self, now: float) -> None:
        cutoff = now - WINDOW_SECONDS
        self._samples = [s for s in self._samples if s.at > cutoff]
        self._energy = {u: v for u, v in self._energy.items() if v[0] > cutoff}

    def _bucket_mean(self, now: float, newest_first_index: int) -> float | None:
        low = now - BUCKET_SECONDS * (newest_first_index + 1)
        high = now - BUCKET_SECONDS * newest_first_index
        chosen = [s for s in self._samples if low < s.at <= high]
        shares = self._shares()
        weights = [s.weight * shares.get(s.user_id or "", 1.0) for s in chosen]
        total = sum(weights)
        if total == 0:
            return None
        return sum(s.compound * w for s, w in zip(chosen, weights, strict=True)) / total

    def current(self, now: float) -> RoomScore:
        self._prune(now)
        shares = self._shares()
        weighted = [
            (
                s,
                s.weight
                * shares.get(s.user_id or "", 1.0)
                * 0.5 ** ((now - s.at) / HALF_LIFE_SECONDS),
            )
            for s in self._samples
        ]
        total = sum(w for _, w in weighted)
        mean = sum(s.compound * w for s, w in weighted) / total if total > 0 else 0.0
        shift = _clamp(
            sum(d * ENERGY_STEP for _, d in self._energy.values()), -ENERGY_CAP, ENERGY_CAP
        )
        score = _clamp(0.5 + 0.5 * mean + shift, 0.0, 1.0)
        newest, oldest = self._bucket_mean(now, 0), self._bucket_mean(now, 2)
        trend = 0.0 if newest is None or oldest is None else _clamp(2 * (newest - oldest), -1, 1)
        return RoomScore(round(score, 4), round(trend, 4), len(self._samples))
