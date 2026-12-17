from decimal import Decimal as D

import pytest

from app.ai_dj.matcher import RejectReason, TrackFacts
from app.ai_dj.soundclash import (
    MAX_CANDIDATES,
    ai_tiebreak,
    choose_candidates,
    decide,
    eligibility,
    plan_duration,
    refusal_text,
)


def track(id_, bpm, key, energy="0.7"):
    return TrackFacts(id_, id_, "x", D(str(bpm)), key, D(energy), D("0.5"))


NOW = track("t_now", 124, "8A", "0.78")


class TestEligibility:
    def test_a_fitting_track_may_enter(self):
        assert eligibility(NOW, track("a", 128, "9A"), tolerance_pct=D(8), history=[]) is None

    def test_a_tempo_miss_is_refused_with_the_figures(self):
        r = eligibility(NOW, track("a", 140, "8A"), tolerance_pct=D(8), history=[])
        assert r is not None and r.reason is RejectReason.BPM_OUT_OF_RANGE
        assert refusal_text(r) == "Can't battle: 140 BPM is 12.9% from 124."

    def test_a_key_clash_is_refused(self):
        r = eligibility(NOW, track("a", 124, "3B"), tolerance_pct=D(8), history=[])
        assert r is not None and r.reason is RejectReason.KEY_CLASH

    def test_the_room_tolerance_applies(self):
        assert eligibility(NOW, track("a", 128, "9A"), tolerance_pct=D(2), history=[]) is not None

    def test_the_playing_track_cannot_battle_itself(self):
        r = eligibility(NOW, NOW, tolerance_pct=D(8), history=[])
        assert r is not None and r.reason is RejectReason.SAME_TRACK


class TestTiming:
    def test_the_default_fits_when_there_is_plenty_of_track_left(self):
        assert plan_duration(45, 200, 20) == 45

    def test_it_is_cut_to_end_ten_seconds_before_the_outro(self):
        assert plan_duration(45, 80, 20) == 45
        assert plan_duration(45, 70, 20) == 40
        assert plan_duration(60, 100, 20) == 60 and plan_duration(90, 100, 20) == 70

    def test_below_fifteen_seconds_there_is_no_battle(self):
        assert plan_duration(45, 44, 20) is None
        assert plan_duration(45, 45, 20) == 15


class TestCandidates:
    def test_incumbent_first_then_the_earliest_challengers(self):
        assert choose_candidates("inc", ["a", "b", "c", "d", "e"]) == ["inc", "a", "b", "c"]

    def test_without_an_incumbent_four_challengers_fit(self):
        assert choose_candidates(None, list("abcde")) == list("abcd")
        assert MAX_CANDIDATES == 4

    def test_a_challenger_already_listed_is_not_added_twice(self):
        assert choose_candidates("a", ["a", "b"]) == ["a", "b"]


class TestOutcome:
    def test_most_votes_wins(self):
        out = decide(["a", "b"], {"u1": "a", "u2": "a", "u3": "b"})
        assert out.winner == "a" and out.tied == ()

    def test_level_votes_are_a_tie_between_the_leaders_only(self):
        out = decide(["a", "b", "c"], {"u1": "a", "u2": "b"})
        assert out.winner is None and out.tied == ("a", "b")

    def test_no_votes_is_a_tie_of_everyone(self):
        out = decide(["a", "b", "c"], {})
        assert out.winner is None and out.tied == ("a", "b", "c")

    def test_votes_for_a_non_candidate_are_ignored(self):
        assert decide(["a", "b"], {"u1": "zzz", "u2": "b"}).winner == "b"


class TestTieBreak:
    def kwargs(self):
        return {"sentiment": D("0.5"), "trend": D(0), "history": [], "tolerance_pct": D(8)}

    def test_the_better_segue_score_wins(self):
        near = track("near", 124, "8A", "0.78")
        far = track("far", 130, "9A", "0.4")
        assert ai_tiebreak(NOW, [far, near], **self.kwargs()) == "near"

    @pytest.mark.parametrize("order", [0, 1])
    def test_it_does_not_depend_on_the_order_listed(self, order):
        a, b = track("a", 124, "8A", "0.78"), track("b", 128, "9A", "0.5")
        pair = [a, b] if order == 0 else [b, a]
        assert ai_tiebreak(NOW, pair, **self.kwargs()) == "a"

    def test_if_none_validates_the_first_listed_is_used_rather_than_failing(self):
        assert (
            ai_tiebreak(NOW, [track("x", 200, "3B"), track("y", 90, "5B")], **self.kwargs()) == "x"
        )
