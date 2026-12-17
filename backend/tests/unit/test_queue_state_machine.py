import random

import pytest

from app.gateway import queue_state_machine as q
from app.gateway.queue_state_machine import Entry, QueueError


def build(*track_ids):
    entries: q.Queue = ()
    for i, tid in enumerate(track_ids):
        entries = q.add(entries, entry_id=f"e{i + 1}", track_id=tid, added_by="u1")
    return entries


def ids(entries, **kw):
    return [e.entry_id for e in q.ordered(entries, **kw)]


class TestOrdering:
    def test_votes_then_position(self):
        entries = build("a", "b", "c")
        entries, _ = q.toggle_vote(entries, "e3", "u1")
        entries, _ = q.toggle_vote(entries, "e3", "u2")
        entries, _ = q.toggle_vote(entries, "e2", "u1")
        assert ids(entries) == ["e3", "e2", "e1"]

    def test_equal_votes_fall_back_to_position(self):
        assert ids(build("a", "b", "c")) == ["e1", "e2", "e3"]

    def test_pin_beats_votes(self):
        entries = build("a", "b")
        entries, _ = q.toggle_vote(entries, "e1", "u1")
        entries = q.promote(entries, "e2")
        assert ids(entries) == ["e2", "e1"]

    def test_battle_winner_beats_pin(self):
        entries = q.promote(build("a", "b", "c"), "e2")
        assert ids(entries, battle_winner="e3") == ["e3", "e2", "e1"]

    def test_order_is_total_so_ties_are_repeatable(self):
        entries = (Entry("b", "t1", 1000), Entry("a", "t2", 1000))
        assert ids(entries) == ["a", "b"]

    def test_hold_freezes_order_while_votes_still_count(self):
        entries = build("a", "b")
        held = ids(entries)
        for user in ("u1", "u2", "u3"):
            entries, _ = q.toggle_vote(entries, "e2", user)
        assert ids(entries) == ["e2", "e1"]
        assert ids(entries, hold=held) == ["e1", "e2"]
        assert q.find(entries, "e2").vote_count == 3

    def test_pin_survives_other_votes_and_replacing_it_moves_the_pin(self):
        entries = q.promote(build("a", "b", "c"), "e1")
        entries = q.promote(entries, "e3")
        assert [e.entry_id for e in entries if e.pinned] == ["e3"]


class TestVotes:
    def test_one_vote_per_user_and_it_toggles(self):
        entries = build("a")
        entries, on = q.toggle_vote(entries, "e1", "u1")
        assert on and q.find(entries, "e1").vote_count == 1
        entries, on = q.toggle_vote(entries, "e1", "u1")
        assert not on and q.find(entries, "e1").vote_count == 0

    def test_a_user_can_vote_on_several_entries(self):
        entries = build("a", "b")
        entries, _ = q.toggle_vote(entries, "e1", "u1")
        entries, _ = q.toggle_vote(entries, "e2", "u1")
        assert q.find(entries, "e1").vote_count == q.find(entries, "e2").vote_count == 1

    def test_voting_on_a_missing_entry_is_not_found(self):
        with pytest.raises(QueueError) as err:
            q.toggle_vote(build("a"), "nope", "u1")
        assert err.value.code == "NOT_FOUND"

    def test_votes_are_immutable_data(self):
        entries = build("a")
        before = entries
        q.toggle_vote(entries, "e1", "u1")
        assert entries is before and q.find(entries, "e1").vote_count == 0


class TestAddRemove:
    def test_positions_are_sparse(self):
        assert [e.position for e in build("a", "b", "c")] == [1000, 2000, 3000]

    def test_a_track_cannot_be_queued_twice(self):
        with pytest.raises(QueueError) as err:
            q.add(build("a"), entry_id="e9", track_id="a", added_by="u1")
        assert err.value.code == "ALREADY_QUEUED"

    def test_a_removed_track_can_be_queued_again(self):
        entries = q.remove(build("a"), "e1")
        assert len(q.add(entries, entry_id="e2", track_id="a", added_by="u1")) == 1

    def test_remove_missing_is_not_found(self):
        with pytest.raises(QueueError):
            q.remove(build("a"), "zzz")

    def test_popping_discards_the_entry_and_its_votes(self):
        entries, _ = q.toggle_vote(build("a", "b"), "e1", "u1")
        after = q.pop_played(entries, "e1")
        assert [e.entry_id for e in after] == ["e2"]

    def test_add_after_places_between_neighbours(self):
        entries = q.add(
            build("a", "b"), entry_id="m", track_id="x", added_by=None, after_entry="e1"
        )
        assert q.find(entries, "m").position == 1500
        assert ids(entries) == ["e1", "m", "e2"]

    def test_add_after_the_last_entry_appends(self):
        entries = q.add(build("a"), entry_id="m", track_id="x", added_by=None, after_entry="e1")
        assert q.find(entries, "m").position == 2000


class TestSparsePositions:
    def test_position_between(self):
        assert q.position_between(1000, 2000) == 1500
        assert q.position_between(1000, 1002) == 1001
        assert q.position_between(1000, 1001) is None
        assert q.position_between(1000, None) == 2000

    def test_repeated_inserts_at_one_spot_renumber_once_the_gap_closes(self):
        entries = build("a", "b")
        renumbered = False
        for i in range(14):
            before = {e.entry_id: e.position for e in entries}
            entries = q.add(
                entries, entry_id=f"n{i}", track_id=f"x{i}", added_by=None, after_entry="e1"
            )
            positions = [e.position for e in entries]
            assert len(set(positions)) == len(positions)
            if any(before[k] != q.find(entries, k).position for k in before):
                renumbered = True
        assert renumbered
        assert ids(entries)[0] == "e1" and ids(entries)[-1] == "e2"

    def test_renumber_keeps_relative_order(self):
        entries = (Entry("a", "t1", 5), Entry("b", "t2", 6), Entry("c", "t3", 90))
        again = q.renumber(entries)
        assert [e.position for e in again] == [1000, 2000, 3000]
        assert ids(again) == ids(entries)

    def test_renumber_does_not_change_votes_or_pins(self):
        entries = q.promote(q.toggle_vote(build("a", "b"), "e2", "u1")[0], "e1")
        again = q.renumber(entries)
        assert [(e.pinned, e.vote_count) for e in again] == [
            (e.pinned, e.vote_count) for e in entries
        ]


def test_random_operations_keep_the_invariants():
    rng = random.Random(7)
    entries: q.Queue = ()
    serial = 0
    for _ in range(500):
        op = rng.choice(["add", "add", "vote", "vote", "vote", "promote", "remove", "after"])
        try:
            if op == "add":
                serial += 1
                entries = q.add(entries, entry_id=f"e{serial}", track_id=f"t{serial}", added_by="u")
            elif op == "after" and entries:
                serial += 1
                entries = q.add(
                    entries,
                    entry_id=f"e{serial}",
                    track_id=f"t{serial}",
                    added_by="u",
                    after_entry=rng.choice(entries).entry_id,
                )
            elif entries:
                target = rng.choice(entries).entry_id
                if op == "vote":
                    entries, _ = q.toggle_vote(entries, target, f"u{rng.randint(1, 5)}")
                elif op == "promote":
                    entries = q.promote(entries, target)
                elif op == "remove":
                    entries = q.remove(entries, target)
        except QueueError:
            continue
        assert len({e.entry_id for e in entries}) == len(entries)
        assert len({e.track_id for e in entries}) == len(entries)
        assert len({e.position for e in entries}) == len(entries)
        assert sum(e.pinned for e in entries) <= 1
        assert len(q.ordered(entries)) == len(entries)
