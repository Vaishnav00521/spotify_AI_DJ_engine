from __future__ import annotations

import argparse
import csv
import json
from decimal import Decimal
from pathlib import Path

from app.ai_dj.matcher import TrackFacts
from app.ai_dj.qa import THRESHOLD, NoteIndex, notes_for_track, retrieve

DATA = Path(__file__).resolve().parent.parent / "data"


def build_index() -> NoteIndex:
    raw = json.loads((DATA / "tracks.json").read_text(encoding="utf-8"))
    tracks = raw["tracks"] if isinstance(raw, dict) else raw
    notes = []
    for t in tracks:
        facts = TrackFacts(
            t["id"],
            t["title"],
            t["artist"],
            Decimal(str(t["bpm"])),
            t["camelotKey"],
            Decimal(str(t["energy"])),
            Decimal(str(t["valence"])),
        )
        notes += notes_for_track(
            facts, t["artistBio"], [(e["id"], e["text"]) for e in t["timeline"]]
        )
    return NoteIndex(notes)


def load(split: str) -> list[dict[str, str]]:
    with (DATA / "qa_questions.csv").open(encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f) if split == "all" or r["split"] == split]


def score(index: NoteIndex, rows: list[dict[str, str]], threshold: float) -> tuple[int, int, list]:
    right, wrong = 0, []
    for r in rows:
        found = retrieve(index, r["question"], r["context"].split("|"), threshold=threshold)
        top = found[0][0].id if found else None
        ok = top == r["expected"] if r["expected"] else top is None
        right += ok
        if not ok:
            wrong.append((r["question"], r["expected"] or "(none)", top or "(none)"))
    return right, len(rows), wrong


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="dev", choices=["dev", "test", "test2", "all"])
    parser.add_argument("--errors", action="store_true")
    args = parser.parse_args()
    index = build_index()
    rows = load(args.split)
    answerable = sum(1 for r in rows if r["expected"])
    print(f"notes indexed: {len(index)}; questions: {len(rows)} ({answerable} answerable)")
    if args.split == "dev":
        print("threshold  correct")
        for step in range(10, 95, 5):
            t = step / 100
            right, total, _ = score(index, rows, t)
            mark = "   <- shipped" if abs(t - THRESHOLD) < 0.011 else ""
            print(f"  {t:.2f}     {right}/{total}{mark}")
    right, total, wrong = score(index, rows, THRESHOLD)
    print(f"\nthreshold {THRESHOLD}: {right}/{total} correct on {args.split}")
    refused = sum(1 for _, want, got in wrong if want == "(none)")
    unanswerable = total - answerable
    print(
        f"  unanswerable refused: {unanswerable - refused}/{unanswerable}; "
        f"answerable with the right note first: {answerable - (len(wrong) - refused)}/{answerable}"
    )
    if args.errors:
        for q, want, got in wrong:
            print(f"  MISS {q!r}: wanted {want}, got {got}")


if __name__ == "__main__":
    main()
