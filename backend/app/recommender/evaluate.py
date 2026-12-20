from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from app.recommender.features import Item
from app.recommender.model import Listen, Model

MIN_POSITIVES = 10
TEST_SIZE = 5
VALIDATION_SIZE = 2
VALIDATION_DRAWS = 3
ALPHAS = tuple(round(a / 10, 1) for a in range(0, 11))
K = 5
RANDOM_DRAWS = 20


@dataclass
class Report:
    alpha: float
    validation: dict[float, float]
    eligible_users: int
    total_users: int
    precision: dict[str, float] = field(default_factory=dict)
    interval: dict[str, tuple[float, float]] = field(default_factory=dict)
    per_user: dict[str, list[float]] = field(default_factory=dict)
    held_out: dict[str, set[str]] = field(default_factory=dict)
    train: list[Listen] = field(default_factory=list)


def _positives(listens: Sequence[Listen]) -> dict[str, list[str]]:
    found: dict[str, list[str]] = defaultdict(list)
    for listen in listens:
        if listen.positive and listen.track_id not in found[listen.user_id]:
            found[listen.user_id].append(listen.track_id)
    return found


def _without(listens: Sequence[Listen], hidden: set[tuple[str, str]]) -> list[Listen]:
    return [x for x in listens if (x.user_id, x.track_id) not in hidden]


def _precision(
    model: Model, listens: Sequence[Listen], held: dict[str, set[str]], strategy: str
) -> list[float]:
    by_user: dict[str, list[Listen]] = defaultdict(list)
    for listen in listens:
        by_user[listen.user_id].append(listen)
    out = []
    for user, targets in sorted(held.items()):
        top = [r.track_id for r in model.recommend(by_user.get(user, []), K, strategy)]
        out.append(len(set(top) & targets) / K)
    return out


def _random_precision(
    items: Sequence[Item], listens: Sequence[Listen], held: dict[str, set[str]], rng: random.Random
) -> list[float]:
    by_user: dict[str, set[str]] = defaultdict(set)
    for listen in listens:
        if listen.positive:
            by_user[listen.user_id].add(listen.track_id)
    ids = [i.id for i in items]
    out = []
    for user, targets in sorted(held.items()):
        pool = [t for t in ids if t not in by_user.get(user, set())]
        hits = [len(set(rng.sample(pool, K)) & targets) / K for _ in range(RANDOM_DRAWS)]
        out.append(sum(hits) / len(hits))
    return out


def ceiling(
    train: Sequence[Listen],
    held: dict[str, set[str]],
    taste: Mapping[str, set[str]],
    *,
    seed: int = 1,
) -> float:
    seen: dict[str, set[str]] = defaultdict(set)
    for listen in train:
        if listen.positive:
            seen[listen.user_id].add(listen.track_id)
    rng = random.Random(seed)  # noqa: S311
    out = []
    for user, targets in sorted(held.items()):
        candidates = sorted(taste.get(user, set()) - seen[user])
        picks = rng.sample(candidates, min(K, len(candidates)))
        out.append(len(set(picks) & targets) / K)
    return sum(out) / len(out) if out else 0.0


def _interval(
    values: Sequence[float], rng: random.Random, draws: int = 1000
) -> tuple[float, float]:
    means = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(draws))
    return means[int(0.025 * draws)], means[int(0.975 * draws) - 1]


def evaluate(items: Sequence[Item], listens: Sequence[Listen], *, seed: int = 11) -> Report:
    rng = random.Random(seed)  # noqa: S311
    positives = _positives(listens)
    all_users = {listen.user_id for listen in listens}
    eligible = sorted(u for u, p in positives.items() if len(p) >= MIN_POSITIVES)
    test = {u: set(rng.sample(positives[u], TEST_SIZE)) for u in eligible}
    hidden_test = {(u, t) for u, ts in test.items() for t in ts}

    validation: dict[float, float] = {}
    draws = []
    for _ in range(VALIDATION_DRAWS):
        held = {
            u: set(rng.sample([t for t in positives[u] if t not in test[u]], VALIDATION_SIZE))
            for u in eligible
        }
        hidden = hidden_test | {(u, t) for u, ts in held.items() for t in ts}
        draws.append((held, _without(listens, hidden)))
    for alpha in ALPHAS:
        scores = []
        for held, train in draws:
            model = Model(items, train, alpha=alpha)
            scores += _precision(model, train, held, "hybrid")
        validation[alpha] = sum(scores) / len(scores)
    best = max(validation.values())
    alpha = min(
        (a for a, v in validation.items() if abs(v - best) < 1e-9), key=lambda a: abs(a - 0.5)
    )

    train = _without(listens, hidden_test)
    model = Model(items, train, alpha=alpha)
    report = Report(
        alpha, validation, len(eligible), len(all_users), held_out=test, train=list(train)
    )
    runs = {
        "hybrid": _precision(model, train, test, "hybrid"),
        "content-only": _precision(model, train, test, "content"),
        "CF-only": _precision(model, train, test, "cf"),
        "popularity": _precision(model, train, test, "popularity"),
        "random": _random_precision(items, train, test, rng),
    }
    for name, values in runs.items():
        report.per_user[name] = values
        report.precision[name] = sum(values) / len(values)
        report.interval[name] = _interval(values, rng)
    return report
