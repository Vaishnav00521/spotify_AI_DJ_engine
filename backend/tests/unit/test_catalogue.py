import json
import re
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parents[2] / "data" / "tracks.json"
KEY_RE = re.compile(r"^(1[0-2]|[1-9])[AB]$")


@pytest.fixture(scope="module")
def tracks() -> dict[str, dict]:
    doc = json.loads(DATA.read_text(encoding="utf-8"))
    return {t["id"]: t for t in doc["tracks"]}


def key_relation(a: str, b: str) -> str:
    na, la, nb, lb = int(a[:-1]), a[-1], int(b[:-1]), b[-1]
    if (na, la) == (nb, lb):
        return "identical"
    neighbours = {na % 12 + 1, (na - 2) % 12 + 1}
    if la == lb and nb in neighbours:
        return "adjacent"
    if na == nb:
        return "relative"
    return "clash"


def bpm_delta_pct(cur, cand, tolerance_pct=8):
    cur, cand, tol = Fraction(str(cur)), Fraction(str(cand)), Fraction(tolerance_pct, 100)
    best = None
    for m in (Fraction(1), Fraction(1, 2), Fraction(2)):
        ref = cur * m
        delta = abs(cand - ref) / ref
        if delta <= tol and (best is None or delta < best):
            best = delta
    return None if best is None else best * 100


def valid_segue(cur: dict, cand: dict, tolerance_pct=8) -> bool:
    return (
        cur["id"] != cand["id"]
        and key_relation(cur["camelotKey"], cand["camelotKey"]) != "clash"
        and bpm_delta_pct(cur["bpm"], cand["bpm"], tolerance_pct) is not None
    )


def test_the_checker_itself_on_known_cases():
    assert key_relation("8A", "8A") == "identical"
    assert key_relation("8A", "9A") == key_relation("8A", "7A") == "adjacent"
    assert key_relation("12A", "1A") == key_relation("1B", "12B") == "adjacent"
    assert key_relation("8A", "8B") == "relative"
    assert key_relation("8A", "9B") == key_relation("8A", "3B") == "clash"
    assert bpm_delta_pct(120, 129.6) == 8 and bpm_delta_pct(120, 129.7) is None
    assert bpm_delta_pct(120, 110.4) == 8 and bpm_delta_pct(110.4, 120) is None
    assert bpm_delta_pct(140, 70) == 0 and bpm_delta_pct(72, 144) == 0


def test_sixty_tracks_fifteen_hero_and_forty_five_generated(tracks):
    assert len(tracks) == 60
    assert sorted(tracks) == [f"t_{n}" for n in range(2001, 2061)]
    assert sum(t["genre"] == "hero" for t in tracks.values()) == 15


def test_every_field_is_inside_its_database_constraint(tracks):
    for t in tracks.values():
        assert KEY_RE.match(t["camelotKey"]), t["id"]
        assert 0 < t["bpm"] <= 300 and 0 <= t["energy"] <= 1 and 0 <= t["valence"] <= 1
        assert t["durationSeconds"] > 0 and t["title"] and t["artist"] and t["artistBio"]


def test_durations_are_short_except_the_documented_long_track(tracks):
    assert tracks["t_2001"]["durationSeconds"] == 214
    for tid, t in tracks.items():
        if tid != "t_2001" and t["genre"] != "hero":
            assert 90 <= t["durationSeconds"] <= 150, tid


def test_titles_are_unique(tracks):
    titles = [t["title"] for t in tracks.values()]
    assert len(titles) == len(set(titles))


def test_timeline_ids_follow_the_documented_scheme_and_are_unique(tracks):
    seen = set()
    for tid, t in tracks.items():
        n = int(tid[2:]) - 2000
        for i, ev in enumerate(t["timeline"]):
            assert ev["id"] == f"evt_{5531 + 10 * n + i}", (tid, ev["id"])
            assert ev["id"] not in seen
            seen.add(ev["id"])
            assert 0 <= ev["ts"] < t["durationSeconds"], (tid, ev)
            assert ev["type"] in {"sample_credit", "trivia", "glossary", "artist_bio"}
            assert ev["text"].strip()
        assert [e["ts"] for e in t["timeline"]] == sorted(e["ts"] for e in t["timeline"])
    assert tracks["t_2001"]["timeline"][0] == {
        "id": "evt_5541", "ts": 12, "type": "sample_credit",
        "text": "Vocal chop sampled from a 1981 soul record.",
    }  # fmt: skip
    assert tracks["t_2003"]["timeline"][0]["id"] == "evt_5561"


def test_note_counts(tracks):
    for tid, t in tracks.items():
        n = len(t["timeline"])
        assert (3 <= n <= 6) if t["genre"] == "hero" else (3 <= n <= 5), (tid, n)


@pytest.mark.parametrize(
    "chain",
    [
        ["t_2001", "t_2003", "t_2005", "t_2006", "t_2007"],
        ["t_2008", "t_2009", "t_2010", "t_2011"],
        ["t_2012", "t_2013", "t_2014", "t_2015"],
    ],
)
def test_each_seed_chain_is_a_valid_run_at_the_default_tolerance(tracks, chain):
    for a, b in zip(chain, chain[1:], strict=False):
        assert valid_segue(tracks[a], tracks[b]), f"{a} -> {b}"


def test_chain_keys_and_bpms_match_the_documented_table(tracks):
    expected = {
        "t_2001": ("8A", 124), "t_2003": ("9A", 128), "t_2005": ("9B", 126),
        "t_2006": ("10B", 125), "t_2007": ("10A", 122), "t_2008": ("12A", 84),
        "t_2009": ("1A", 86), "t_2010": ("1B", 82), "t_2011": ("12B", 80),
        "t_2012": ("5A", 140), "t_2013": ("5A", 70), "t_2014": ("6A", 72),
        "t_2015": ("6B", 144), "t_2002": ("3B", 126), "t_2004": ("8A", 140),
    }  # fmt: skip
    for tid, (key, bpm) in expected.items():
        assert (tracks[tid]["camelotKey"], tracks[tid]["bpm"]) == (key, bpm), tid


def test_half_and_double_time_relations_are_what_the_chain_claims(tracks):
    assert bpm_delta_pct(tracks["t_2012"]["bpm"], tracks["t_2013"]["bpm"]) == 0
    assert bpm_delta_pct(tracks["t_2014"]["bpm"], tracks["t_2015"]["bpm"]) == 0
    assert abs(Decimal(70) - Decimal(140)) / Decimal(140) > Decimal("0.08")


def test_key_clash_case(tracks):
    cur, bad = tracks["t_2001"], tracks["t_2002"]
    assert key_relation(cur["camelotKey"], bad["camelotKey"]) == "clash"
    assert bpm_delta_pct(cur["bpm"], bad["bpm"]) is not None
    assert not valid_segue(cur, bad)


def test_bpm_clash_case(tracks):
    cur, bad = tracks["t_2001"], tracks["t_2004"]
    assert key_relation(cur["camelotKey"], bad["camelotKey"]) == "identical"
    assert bpm_delta_pct(cur["bpm"], bad["bpm"]) is None
    assert round(abs(140 - 124) / 124 * 100, 1) == 12.9
    assert not valid_segue(cur, bad)


def test_the_prd_golden_example(tracks):
    cur, cand = tracks["t_2001"], tracks["t_2003"]
    assert round(float(bpm_delta_pct(cur["bpm"], cand["bpm"])), 1) == 3.2
    assert key_relation(cur["camelotKey"], cand["camelotKey"]) == "adjacent"
    target = min(1, max(0, cur["energy"] + 0.30 * (2 * 0.72 - 1)))
    assert round(target, 3) == 0.912
    energy_fit = 1 - abs(cand["energy"] - target)
    assert round(energy_fit, 3) == 0.808
    assert round(0.5 * 0.75 + 0.3 * energy_fit + 0.2 * 1, 3) == 0.817


def test_no_track_is_a_dead_end_at_the_default_tolerance(tracks):
    counts = {tid: sum(valid_segue(cur, o) for o in tracks.values()) for tid, cur in tracks.items()}
    assert min(counts.values()) >= 2, {k: v for k, v in counts.items() if v < 2}
    thin = [tid for tid, n in counts.items() if n < 3]
    assert len(thin) <= 3, thin


def test_the_key_clash_decoy_still_has_somewhere_to_go(tracks):
    assert sum(valid_segue(tracks["t_2002"], o) for o in tracks.values()) >= 3
