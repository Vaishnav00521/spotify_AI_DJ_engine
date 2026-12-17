import random
from decimal import Decimal
from fractions import Fraction

import pytest

from app.ai_dj.camelot import ALL_KEYS
from app.ai_dj.matcher import (
    Rejection,
    RejectReason,
    TrackFacts,
    bpm_check,
    energy_target,
    evaluate,
    match_segue,
    recency_score,
)


def track(tid, bpm, key, energy="0.5", valence="0.5"):
    return TrackFacts(
        id=tid,
        title=tid,
        artist="x",
        bpm=Decimal(str(bpm)),
        camelot_key=key,
        energy=Decimal(str(energy)),
        valence=Decimal(str(valence)),
    )


D = Decimal


class TestBpmBoundaries:
    @pytest.mark.parametrize(
        ("candidate", "valid", "relation"),
        [
            ("110.4", True, "same"),
            ("129.6", True, "same"),
            ("110.39", False, "same"),
            ("129.61", False, "same"),
            ("55.2", True, "half_time"),
            ("64.8", True, "half_time"),
            ("55.19", False, "half_time"),
            ("64.81", False, "half_time"),
            ("220.8", True, "double_time"),
            ("259.2", True, "double_time"),
            ("220.79", False, "double_time"),
            ("259.21", False, "double_time"),
            ("120", True, "same"),
        ],
    )
    def test_120_at_8_percent(self, candidate, valid, relation):
        result = bpm_check(D(120), D(candidate), D(8))
        assert result.valid is valid
        if valid:
            assert result.relation == relation

    def test_the_rule_is_measured_from_the_current_track(self):
        assert bpm_check(D(120), D("110.4"), D(8)).valid
        assert not bpm_check(D("110.4"), D(120), D(8)).valid

    def test_a_value_that_rounds_to_the_limit_but_is_over_it_is_refused(self):
        over = D(100) * D("1.0804")
        result = bpm_check(D(100), over, D(8))
        assert not result.valid
        assert f"{result.delta_pct:.1f}" == "8.0"

    def test_exactly_on_the_edge_is_valid_with_decimals_where_floats_would_guess(self):
        assert bpm_check(D("130.9"), D("141.372"), D(8)).valid
        assert not bpm_check(D("130.9"), D("141.373"), D(8)).valid

    @pytest.mark.parametrize("tolerance", [0, "0.99", "8.01", 9, 50, -1])
    def test_tolerance_outside_1_to_8_is_refused_never_widened(self, tolerance):
        with pytest.raises(ValueError, match="between 1 and 8"):
            bpm_check(D(120), D(121), D(str(tolerance)))
        with pytest.raises(ValueError, match="between 1 and 8"):
            match_segue(track("a", 120, "8A"), [track("b", 121, "8A")], tolerance_pct=tolerance)

    def test_narrower_tolerance_is_honoured(self):
        assert bpm_check(D(100), D(103), D(3)).valid
        assert not bpm_check(D(100), D("103.01"), D(3)).valid

    def test_the_best_reading_is_reported(self):
        result = bpm_check(D(120), D(62), D(8))
        assert (result.valid, result.relation) == (True, "half_time")
        assert round(result.delta_pct, 1) == D("3.3")


class TestGoldenExample:
    current = track("t_2001", 124, "8A", "0.78", "0.65")
    candidates = [
        track("t_2002", 126, "3B", "0.55"),
        track("t_2003", 128, "9A", "0.72"),
        track("t_2004", 140, "8A", "0.90"),
    ]

    def test_selects_the_adjacent_key_and_reports_the_prd_figures(self):
        decision = match_segue(self.current, self.candidates, sentiment=0.72, tolerance_pct=8)
        picked = decision.selected
        assert picked is not None and picked.track.id == "t_2003"
        reason = picked.reason
        assert reason.bpm_delta_pct == D("3.2")
        assert reason.camelot_relation.value == "adjacent"
        assert reason.bpm_relation == "same"
        assert reason.energy_fit == D("0.81")
        assert reason.score == D("0.82")

    def test_the_target_energy_is_0_912_and_the_exact_score_is_0_8174(self):
        assert energy_target(D("0.78"), D("0.72")) == D("0.912")
        picked = match_segue(self.current, self.candidates, sentiment=0.72).selected
        assert picked is not None and picked.score == D("0.8174")

    def test_the_other_two_are_rejected_for_the_documented_reasons(self):
        decision = match_segue(self.current, self.candidates, sentiment=0.72)
        by_id = {r.track_id: r for r in decision.rejected}
        assert by_id["t_2002"].reason is RejectReason.KEY_CLASH
        assert by_id["t_2002"].detail == "8A to 3B is not compatible"
        assert by_id["t_2004"].reason is RejectReason.BPM_OUT_OF_RANGE
        assert by_id["t_2004"].detail == "140 BPM is 12.9% from 124"


class TestRanking:
    def test_the_same_candidates_choose_differently_in_opposite_moods(self):
        current = track("cur", 120, "8A", "0.5")
        calm = track("calm", 120, "8A", "0.2")
        hype = track("hype", 120, "8A", "0.9")
        happy = match_segue(current, [calm, hype], sentiment=0.95).selected
        sad = match_segue(current, [calm, hype], sentiment=0.05).selected
        assert happy is not None and sad is not None
        assert happy.track.id == "hype"
        assert sad.track.id == "calm"

    def test_trend_nudges_the_target(self):
        assert energy_target(D("0.5"), D("0.5"), D(1)) == D("0.6")
        assert energy_target(D("0.5"), D("0.5"), D(-1)) == D("0.4")

    def test_target_is_clamped(self):
        assert energy_target(D("0.95"), D(1), D(1)) == D(1)
        assert energy_target(D("0.05"), D(0), D(-1)) == D(0)

    def test_harmony_outranks_a_small_energy_gain(self):
        current = track("cur", 120, "8A", "0.5")
        identical = track("same_key", 120, "8A", "0.5")
        adjacent = track("adj", 120, "9A", "0.5")
        decision = match_segue(current, [adjacent, identical])
        assert [r.track.id for r in decision.ranked] == ["same_key", "adj"]

    def test_tie_goes_to_higher_harmony_then_smaller_tempo_change_then_lower_id(self):
        current = track("cur", 100, "8A", "0.5")
        a = track("b_track", 102, "8A")
        b = track("a_track", 102, "8A")
        c = track("c_track", 101, "8A")
        decision = match_segue(current, [a, b, c])
        assert [r.track.id for r in decision.ranked] == ["c_track", "a_track", "b_track"]

    def test_relative_key_scores_between_identical_and_adjacent(self):
        current = track("cur", 120, "8A", "0.5")
        scores = {
            r.track.id: r.harmonic
            for r in match_segue(
                current,
                [track("same", 120, "8A"), track("rel", 120, "8B"), track("adj", 120, "7A")],
            ).ranked
        }
        assert scores == {"same": D("1.0"), "rel": D("0.85"), "adj": D("0.75")}

    def test_wrap_around_12_and_1_are_adjacent(self):
        decision = match_segue(track("cur", 84, "12A"), [track("n", 86, "1A")])
        assert decision.selected is not None
        assert decision.selected.reason.camelot_relation.value == "adjacent"

    def test_the_current_track_is_never_its_own_successor(self):
        cur = track("cur", 120, "8A")
        decision = match_segue(cur, [cur])
        assert decision.selected is None
        assert decision.rejected[0].reason is RejectReason.SAME_TRACK

    def test_duplicate_candidates_are_ranked_once(self):
        cur = track("cur", 120, "8A")
        nxt = track("n", 121, "8A")
        assert len(match_segue(cur, [nxt, nxt, nxt]).ranked) == 1


class TestRecency:
    def test_never_played_scores_one(self):
        assert recency_score("x", ["a", "b", "cur"]) == 1

    def test_scores_rise_with_distance_and_cap_at_one(self):
        history = ["x", "a", "b", "c", "d", "e", "cur"]
        assert recency_score("e", history) == D("0.2")
        assert recency_score("d", history) == D("0.4")
        assert recency_score("a", history) == D(1)
        assert recency_score("x", history) == D(1)

    def test_a_recently_played_track_loses_to_a_fresh_one_when_all_else_is_equal(self):
        cur = track("cur", 120, "8A")
        fresh, stale = track("fresh", 120, "8A"), track("stale", 120, "8A")
        decision = match_segue(cur, [stale, fresh], history=["stale", "other"])
        assert decision.selected is not None and decision.selected.track.id == "fresh"

    def test_current_track_is_appended_to_history_when_missing(self):
        cur = track("cur", 120, "8A")
        with_current = match_segue(cur, [track("p", 120, "8A")], history=["p", "cur"])
        without = match_segue(cur, [track("p", 120, "8A")], history=["p"])
        assert with_current.ranked[0].score == without.ranked[0].score


class TestNoValidSegue:
    def test_returns_none_and_explains_each_rejection(self):
        cur = track("cur", 124, "8A")
        decision = match_segue(cur, [track("a", 200, "8A"), track("b", 124, "3B")])
        assert decision.selected is None and decision.no_valid_segue
        assert {r.track_id: r.reason for r in decision.rejected} == {
            "a": RejectReason.BPM_OUT_OF_RANGE,
            "b": RejectReason.KEY_CLASH,
        }

    def test_both_rules_failing_mentions_both(self):
        outcome = evaluate(
            track("cur", 124, "8A"),
            track("x", 200, "3B"),
            target_energy=D("0.5"),
            history=["cur"],
            tolerance_pct=D(8),
        )
        assert isinstance(outcome, Rejection)
        assert outcome.reason is RejectReason.BPM_OUT_OF_RANGE
        assert "8A to 3B is not compatible" in outcome.detail

    def test_empty_candidates(self):
        assert match_segue(track("cur", 120, "8A"), []).selected is None


_LEVEL = {"A": 0, "B": 1}


def _independent_ok(cur: TrackFacts, cand: TrackFacts, tol: int) -> bool:
    cur_bpm, cand_bpm = Fraction(cur.bpm), Fraction(cand.bpm)
    tempo_ok = any(
        abs(cand_bpm - cur_bpm * m) * 100 <= cur_bpm * m * tol
        for m in (Fraction(1), Fraction(1, 2), Fraction(2))
    )
    cn, cl = int(cur.camelot_key[:-1]), cur.camelot_key[-1]
    kn, kl = int(cand.camelot_key[:-1]), cand.camelot_key[-1]
    step = min((cn - kn) % 12, (kn - cn) % 12)
    key_ok = (cl == kl and step <= 1) or (cl != kl and step == 0)
    return tempo_ok and key_ok


def _random_track(rng: random.Random, tid: str) -> TrackFacts:
    return track(
        tid,
        rng.choice([rng.randint(60, 200), rng.randint(110, 130), rng.randint(55, 65)])
        + rng.choice([0, 0, 0.5, 0.25]),
        rng.choice(ALL_KEYS),
        f"{rng.random():.2f}",
        f"{rng.random():.2f}",
    )


def test_compliance_over_1200_random_cases():
    rng = random.Random(20261217)
    selections = 0
    for case in range(1200):
        tolerance = rng.randint(1, 8)
        current = _random_track(rng, "cur")
        candidates = [_random_track(rng, f"c{i}") for i in range(rng.randint(1, 10))]
        candidates = [
            track(
                c.id,
                (
                    current.bpm
                    * rng.choice([1, 1, Decimal("0.5"), 2])
                    * Decimal(str(rng.uniform(0.9, 1.1)))
                ).quantize(Decimal("0.01")),
                c.camelot_key,
                c.energy,
            )
            if i % 2
            else c
            for i, c in enumerate(candidates)
        ]
        decision = match_segue(
            current,
            candidates,
            sentiment=rng.random(),
            trend=rng.uniform(-1, 1),
            history=[f"c{rng.randint(0, 9)}" for _ in range(rng.randint(0, 6))],
            tolerance_pct=tolerance,
        )
        for ranked in decision.ranked:
            assert _independent_ok(current, ranked.track, tolerance), (case, ranked.track)
        for rej in decision.rejected:
            candidate = next(c for c in candidates if c.id == rej.track_id)
            assert not _independent_ok(current, candidate, tolerance) or (
                rej.reason is RejectReason.SAME_TRACK
            ), (case, rej)
        expected = {c.id for c in candidates if _independent_ok(current, c, tolerance)}
        assert {r.track.id for r in decision.ranked} == expected
        if decision.selected is not None:
            selections += 1
            assert decision.selected.track.id in expected
    assert selections > 300


def test_the_ai_dj_package_never_imports_the_gateway_or_api():
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parents[2] / "app" / "ai_dj"
    pattern = re.compile(r"^\s*(from|import)\s+app\.(gateway|api)\b", re.MULTILINE)
    offenders = [p.name for p in root.glob("*.py") if pattern.search(p.read_text(encoding="utf-8"))]
    assert offenders == []
