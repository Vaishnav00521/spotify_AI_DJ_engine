from __future__ import annotations

import json
from pathlib import Path

from app.recommender import synthetic
from app.recommender.evaluate import ALPHAS, K, evaluate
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


if __name__ == "__main__":
    main()
