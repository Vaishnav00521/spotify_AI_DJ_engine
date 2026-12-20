from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path

from app.ai_dj.sentiment import score_sentiment

DATA = Path(__file__).resolve().parent.parent / "data" / "sentiment_labeled.csv"
LABELS = ("positive", "neutral", "negative")


def load(split: str) -> list[tuple[str, str]]:
    with DATA.open(encoding="utf-8", newline="") as f:
        return [(r["text"], r["label"]) for r in csv.DictReader(f) if split in ("all", r["split"])]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "train", "test", "test2", "all"], default="dev")
    parser.add_argument("--errors", action="store_true", help="list every miss")
    args = parser.parse_args()
    if args.split not in ("dev", "train"):
        print("NOTE: this split must not be used to tune the lexicon or thresholds.\n")
    rows = load(args.split)
    confusion: Counter[tuple[str, str]] = Counter()
    misses = []
    for text, label in rows:
        guess = score_sentiment(text).bucket
        confusion[(label, guess)] += 1
        if guess != label:
            misses.append((label, guess, text))
    correct = sum(confusion[(x, x)] for x in LABELS)
    print(
        f"split={args.split} messages={len(rows)} "
        f"accuracy={correct / len(rows):.1%} ({correct}/{len(rows)})"
    )
    print(f"{'':10}" + "".join(f"{g:>10}" for g in LABELS) + "   recall")
    for actual in LABELS:
        total = sum(confusion[(actual, g)] for g in LABELS)
        row = "".join(f"{confusion[(actual, g)]:>10}" for g in LABELS)
        print(f"{actual:10}{row}   {confusion[(actual, actual)] / total:.1%}")
    for guess in LABELS:
        total = sum(confusion[(a, guess)] for a in LABELS)
        print(
            f"precision {guess}: {confusion[(guess, guess)] / total:.1%}"
            if total
            else f"precision {guess}: n/a"
        )
    if args.errors:
        for label, guess, text in misses:
            print(f"  {label:8} -> {guess:8} {text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
