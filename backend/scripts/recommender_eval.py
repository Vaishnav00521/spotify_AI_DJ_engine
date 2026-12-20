from __future__ import annotations

import json
from pathlib import Path

from app.recommender import synthetic
from app.recommender.evaluate import ALPHAS, K, ceiling, evaluate
from app.recommender.features import Item
from app.recommender.model import Listen

CATALOGUE = Path(__file__).resolve().parent.parent / "data" / "tracks.json"


def load_catalogue() -> tuple[list[Item], dict[str, str]]:
    raw = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    tracks = raw["tracks"] if isinstance(raw, dict) else raw
    items = [
        Item(
            t["id"], t["title"], t["artist"], float(t["bpm"]), t["camelotKey"],
            float(t["energy"]), float(t["valence"]), int(t["durationSeconds"]),
        )
        for t in tracks
    ]  # fmt: skip
    return items, synthetic.labels_from_catalogue(tracks)


def synthetic_listens(items: list[Item], labels: dict[str, str], seed: int = 7) -> list[Listen]:
    durations = {i.id: i.duration_seconds for i in items}
    plays = synthetic.generate(labels, durations, seed=seed)
    return [
        Listen(
            f"u{p.user:02d}", p.track_id, p.played_seconds, p.duration_seconds, p.completed,
            p.liked, tuple(f"u{c:02d}" for c in p.co_listened_with),
        )
        for p in plays
    ]  # fmt: skip


def taste_pools(labels: dict[str, str], users: set[str]) -> dict[str, set[str]]:
    pools = synthetic.group_pools(labels)
    return {u: pools[synthetic.group_of(int(u[1:]))] for u in users}


def main() -> None:
    items, labels = load_catalogue()
    listens = synthetic_listens(items, labels)
    off = sum(
        1 for p in synthetic.generate(labels, {i.id: i.duration_seconds for i in items})
        if p.track_id not in synthetic.group_pools(labels)[synthetic.group_of(p.user)]
    )  # fmt: skip
    report = evaluate(items, listens)
    print(f"tracks {len(items)}; users {report.total_users}; plays {len(listens)}")
    print(f"off-taste plays: {off}/{len(listens)} = {off / len(listens):.0%}")
    print(f"users with at least 10 positive tracks (evaluated): {report.eligible_users}")
    print("\nalpha  validation P@5")
    for alpha in ALPHAS:
        mark = "   <- chosen" if alpha == report.alpha else ""
        print(f"  {alpha:.1f}   {report.validation[alpha]:.3f}{mark}")
    print(f"\nPrecision@{K} on held-out positives (95% interval over users, bootstrap):")
    for name in ("hybrid", "content-only", "CF-only", "popularity", "random"):
        low, high = report.interval[name]
        print(f"  {name:13} {report.precision[name]:.3f}   [{low:.3f}, {high:.3f}]")
    bound = ceiling(report.train, report.held_out, taste_pools(labels, set(report.held_out)))
    print(
        f"  {'upper bound':13} {bound:.3f}   (a recommender told each user's true genre group,"
        " picking at random among that group's tracks the user has not yet completed)"
    )
    print(f"  hybrid reaches {report.precision['hybrid'] / bound:.0%} of the upper bound")

    print("\nSame comparison over ten other synthetic populations (data seeds 1 to 10):")
    print("  seed  hybrid  upper bound")
    rows = []
    for seed in range(1, 11):
        other = synthetic_listens(items, labels, seed)
        rep = evaluate(items, other)
        cap = ceiling(rep.train, rep.held_out, taste_pools(labels, set(rep.held_out)))
        rows.append((rep.precision["hybrid"], cap))
        print(f"  {seed:4}  {rep.precision['hybrid']:.3f}   {cap:.3f}")
    mean_hybrid = sum(r[0] for r in rows) / len(rows)
    mean_bound = sum(r[1] for r in rows) / len(rows)
    print(
        f"  mean  {mean_hybrid:.3f}   {mean_bound:.3f}   "
        f"({mean_hybrid / mean_bound:.0%} of the bound)"
    )
    print(f"  seeds where hybrid reached 0.6: {sum(r[0] >= 0.6 for r in rows)} of {len(rows)}")


if __name__ == "__main__":
    main()
