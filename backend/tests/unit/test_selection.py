from decimal import Decimal

from app.ai_dj.matcher import TrackFacts
from app.ai_dj.selection import QueuedTrack, SearchScope, SelectionSource, choose_next


def t(tid, bpm, key, energy="0.5"):
    return TrackFacts(tid, tid, "x", Decimal(str(bpm)), key, Decimal(energy), Decimal("0.5"))


CUR = t("cur", 124, "8A", "0.78")
GOOD = t("good", 128, "9A", "0.72")
CLASH = t("clash", 126, "3B")
FAST = t("fast", 140, "8A")
CATALOGUE = [CUR, GOOD, CLASH, FAST, t("cat1", 120, "8A", "0.70"), t("cat2", 126, "8B", "0.60")]


def q(entry_id, track, pinned=False):
    return QueuedTrack(entry_id, track, pinned)


def pick(next_up, **kw):
    return choose_next(CUR, next_up, CATALOGUE, sentiment=0.72, **kw)


def test_the_ai_takes_the_best_valid_entry_and_skips_invalid_ones():
    choice = pick([q("e1", CLASH), q("e2", FAST), q("e3", GOOD)])
    assert (choice.source, choice.track, choice.entry_id) == (SelectionSource.AI, GOOD, "e3")
    assert choice.scope is SearchScope.NEXT_UP
    assert {r.track_id for r in choice.rejected} == {"clash", "fast"}


def test_a_valid_pin_plays_as_host_pin():
    choice = pick([q("e1", GOOD), q("e2", t("also", 125, "8A"), pinned=True)])
    assert choice.source is SelectionSource.HOST_PIN and choice.entry_id == "e2"
    assert choice.reason is not None


def test_a_pin_that_breaks_a_rule_still_plays_but_is_a_host_override_with_no_ai_claim():
    choice = pick([q("e1", GOOD), q("e2", CLASH, pinned=True)])
    assert choice.source is SelectionSource.HOST_OVERRIDE
    assert choice.track == CLASH and choice.reason is None
    assert choice.rejected and choice.rejected[0].track_id == "clash"


def test_a_battle_winner_beats_a_pin():
    choice = pick(
        [q("e1", GOOD, pinned=True), q("e2", t("win", 125, "8A"))], battle_winner_entry="e2"
    )
    assert choice.source is SelectionSource.BATTLE and choice.entry_id == "e2"


def test_top_five_are_searched_before_the_rest():
    top_five = [q(f"e{i}", t(f"ok{i}", 125, "8A", "0.2")) for i in range(5)]
    rest = [q("late", t("late", 124, "8A", "0.912"))]
    assert pick(top_five + rest).entry_id != "late"


def test_the_rest_of_the_queue_is_used_when_the_top_five_have_nothing_valid():
    top_five = [q(f"e{i}", t(f"bad{i}", 90 + i, "3B")) for i in range(5)]
    choice = pick(top_five + [q("late", GOOD)])
    assert choice.entry_id == "late" and choice.scope is SearchScope.NEXT_UP


def test_the_catalogue_is_used_when_the_queue_has_nothing_valid():
    choice = pick([q("e1", CLASH)])
    assert choice.source is SelectionSource.AI and choice.entry_id is None
    assert choice.scope is SearchScope.CATALOGUE
    assert choice.track is not None and choice.track.id in {"good", "cat1", "cat2"}


def test_the_catalogue_search_skips_the_last_five_played_and_the_queue():
    history = ["good", "cat1", "cat2"]
    choice = pick([], history=history)
    assert choice.track is None


def test_nothing_valid_anywhere_returns_nothing():
    choice = choose_next(CUR, [q("e1", CLASH)], [CUR, CLASH, FAST], sentiment=0.5)
    assert not choice.found and choice.source is None


def test_rejected_tracks_are_never_chosen_again():
    choice = pick([q("e1", GOOD)], excluded={"good"})
    assert choice.track is not None and choice.track.id != "good"


def test_a_rejected_pin_falls_through_to_the_ai():
    choice = pick([q("e1", GOOD), q("e2", CLASH, pinned=True)], excluded={"clash"})
    assert choice.source is SelectionSource.AI and choice.track == GOOD


def test_tolerance_is_passed_through():
    near = t("near", 127, "8A")
    assert pick([q("e1", near)], tolerance_pct=3).track == near
    far = choose_next(CUR, [q("e1", GOOD)], [], sentiment=0.5, tolerance_pct=3)
    assert not far.found
