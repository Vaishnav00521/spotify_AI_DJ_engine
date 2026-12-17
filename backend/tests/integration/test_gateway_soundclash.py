from app.db.models import QueueEvent, SoundclashBattle, SoundclashCandidate, SoundclashVote
from tests.gateway_harness import tick
from tests.integration.test_gateway_playback import add, start
from tests.integration.test_gateway_social import room_of, rows


async def setup(team, connect, harness, **settings):
    t = await team(**settings)
    c = {
        "host": await connect(t.lounge, t.host),
        "codj": await connect(t.lounge, t.codj),
        "a": await connect(t.lounge, t.listeners[0]),
        "b": await connect(t.lounge, t.listeners[1]),
    }
    await start(harness, t)
    return t, c


async def open_battle(c, challenger="t_2016", seconds=45):
    submitted = await c["a"].call("lounge.soundclash.submit", {"trackId": challenger})
    assert submitted["ok"], submitted
    opened = await c["codj"].call("lounge.soundclash.open", {"durationSeconds": seconds})
    assert opened["ok"], opened
    return opened["battleId"]


async def battle_ready(team, connect, harness, **settings):
    t, c = await setup(team, connect, harness, **settings)
    entry = await add(c["host"], "t_2003")
    battle = await open_battle(c)
    return t, c, entry, battle


async def vote(c, who, battle, track):
    return await c[who].call("lounge.soundclash.vote", {"battleId": battle, "trackId": track})


async def test_a_track_that_does_not_fit_is_refused_with_the_reason(team, connect, harness):
    _, c = await setup(team, connect, harness)
    tempo = await c["a"].call("lounge.soundclash.submit", {"trackId": "t_2004"})
    assert not tempo["ok"] and tempo["code"] == "SEGUE_INCOMPATIBLE"
    assert tempo["message"] == "Can't battle: 140 BPM is 12.9% from 124."
    key = await c["a"].call("lounge.soundclash.submit", {"trackId": "t_2002"})
    assert key["code"] == "SEGUE_INCOMPATIBLE" and "8A to 3B is not compatible" in key["message"]


async def test_a_new_submission_replaces_the_old_one(team, connect, harness):
    _, c = await setup(team, connect, harness)
    assert (await c["a"].call("lounge.soundclash.submit", {"trackId": "t_2016"}))["ok"]
    assert (await c["a"].call("lounge.soundclash.submit", {"trackId": "t_2017"}))["ok"]
    pending = c["b"].events("lounge.soundclash.pending")[-1]["payload"]["challengers"]
    assert [x["trackId"] for x in pending] == ["t_2017"]


async def test_two_challengers_make_the_ai_open_a_battle_by_itself(team, connect, harness):
    _, c = await setup(team, connect, harness)
    assert (await c["a"].call("lounge.soundclash.submit", {"trackId": "t_2016"}))["ok"]
    assert not c["b"].events("lounge.soundclash.open")
    assert (await c["b"].call("lounge.soundclash.submit", {"trackId": "t_2017"}))["ok"]
    opened = (await c["host"].wait_for("lounge.soundclash.open"))["payload"]
    assert opened["openedBy"] == "ai" and opened["durationSeconds"] == 45
    assert [x["trackId"] for x in opened["candidates"]] == ["t_2016", "t_2017"]


async def test_a_second_submission_during_a_battle_is_refused(team, connect, harness):
    _, c, _, _ = await battle_ready(team, connect, harness)
    refused = await c["b"].call("lounge.soundclash.submit", {"trackId": "t_2017"})
    assert not refused["ok"] and refused["code"] == "BATTLE_ACTIVE"


async def test_a_co_dj_opens_with_the_queued_track_and_a_challenger(team, connect, harness):
    _, c, _, battle = await battle_ready(team, connect, harness)
    opened = (await c["b"].wait_for("lounge.soundclash.open"))["payload"]
    assert opened["battleId"] == battle and opened["openedBy"] == "co_dj"
    assert [x["trackId"] for x in opened["candidates"]] == ["t_2003", "t_2016"]
    assert opened["durationSeconds"] == 45
    assert opened["closesAt"] - c["b"].events("lounge.soundclash.open")[-1]["ts"] == 45_000


async def test_a_battle_needs_two_tracks_that_fit(team, connect, harness):
    _, c = await setup(team, connect, harness)
    none = await c["codj"].call("lounge.soundclash.open", {})
    assert not none["ok"] and none["code"] == "NOT_ENOUGH_CANDIDATES"
    await c["a"].call("lounge.soundclash.submit", {"trackId": "t_2016"})
    alone = await c["codj"].call("lounge.soundclash.open", {})
    assert alone["code"] == "NOT_ENOUGH_CANDIDATES"


async def test_a_queued_track_that_does_not_fit_does_not_join_the_battle(team, connect, harness):
    _, c = await setup(team, connect, harness)
    await add(c["host"], "t_2004")
    await c["a"].call("lounge.soundclash.submit", {"trackId": "t_2016"})
    refused = await c["codj"].call("lounge.soundclash.open", {})
    assert refused["code"] == "NOT_ENOUGH_CANDIDATES"
    await c["b"].call("lounge.soundclash.submit", {"trackId": "t_2017"})
    opened = c["host"].events("lounge.soundclash.open")[-1]["payload"]
    assert [x["trackId"] for x in opened["candidates"]] == ["t_2016", "t_2017"]


async def test_a_battle_cannot_open_too_close_to_the_outro(team, connect, harness, gw, clock):
    t, c, _ = await _queued(team, connect, harness)
    room = room_of(gw, t)
    await c["a"].call("lounge.soundclash.submit", {"trackId": "t_2016"})
    remaining = room.now.duration_seconds - (clock.mono() - room.now.started_mono)
    clock.advance(remaining - 44)
    refused = await c["codj"].call("lounge.soundclash.open", {})
    assert not refused["ok"] and refused["code"] == "TOO_CLOSE_TO_OUTRO"


async def _queued(team, connect, harness, **settings):
    t, c = await setup(team, connect, harness, **settings)
    entry = await add(c["host"], "t_2003")
    return t, c, entry


async def test_a_short_window_shortens_the_battle_instead_of_refusing_it(
    team, connect, harness, gw, clock
):
    t, c, _ = await _queued(team, connect, harness)
    room = room_of(gw, t)
    await c["a"].call("lounge.soundclash.submit", {"trackId": "t_2016"})
    remaining = room.now.duration_seconds - (clock.mono() - room.now.started_mono)
    clock.advance(remaining - 60)
    opened = await c["codj"].call("lounge.soundclash.open", {"durationSeconds": 45})
    assert opened["ok"] and opened["durationSeconds"] == 30


async def test_listeners_cannot_open_force_or_break_ties_and_a_co_dj_cannot_break_ties(
    team, connect, harness
):
    _, c, _, battle = await battle_ready(team, connect, harness)
    for who in ("a", "b"):
        for event, payload in (
            ("lounge.soundclash.open", {}),
            ("lounge.soundclash.force_resolve", {"battleId": battle}),
            ("lounge.soundclash.tiebreak", {"battleId": battle, "trackId": "t_2003"}),
        ):
            answer = await c[who].call(event, payload)
            assert answer["code"] == "FORBIDDEN", (who, event)
    denied = await c["codj"].call(
        "lounge.soundclash.tiebreak", {"battleId": battle, "trackId": "t_2003"}
    )
    assert denied["code"] == "FORBIDDEN"


async def test_soundclash_can_be_turned_off_for_a_lounge(team, connect, harness):
    _, c = await setup(team, connect, harness, soundclashEnabled=False)
    for who, event, payload in (
        ("a", "lounge.soundclash.submit", {"trackId": "t_2016"}),
        ("codj", "lounge.soundclash.open", {}),
        ("a", "lounge.soundclash.vote", {"battleId": "x", "trackId": "t_2016"}),
    ):
        answer = await c[who].call(event, payload)
        assert answer["code"] == "SOUNDCLASH_DISABLED", event


async def test_one_changeable_vote_per_person_with_live_tallies(team, connect, harness, gw, clock):
    t, c, _, battle = await battle_ready(team, connect, harness)
    assert (await vote(c, "a", battle, "t_2003"))["ok"]
    assert (await vote(c, "b", battle, "t_2003"))["ok"]
    assert (await vote(c, "a", battle, "t_2016"))["ok"]
    clock.advance(0.5)
    await tick(gw, room_of(gw, t))
    last = c["host"].events("lounge.soundclash.tally")[-1]["payload"]
    assert last["tallies"] == {"t_2003": 1, "t_2016": 1} and last["totalVotes"] == 2


async def test_tally_broadcasts_are_limited_to_four_a_second(team, connect, harness, clock):
    _, c, _, battle = await battle_ready(team, connect, harness)
    for i in range(6):
        await vote(c, "a" if i % 2 else "b", battle, "t_2003" if i % 3 else "t_2016")
    assert len(c["host"].events("lounge.soundclash.tally")) == 1
    clock.advance(0.3)
    await vote(c, "a", battle, "t_2003")
    assert len(c["host"].events("lounge.soundclash.tally")) == 2


async def test_votes_for_a_stranger_track_or_another_battle_are_refused(team, connect, harness):
    _, c, _, battle = await battle_ready(team, connect, harness)
    stranger = await vote(c, "a", battle, "t_2017")
    assert not stranger["ok"] and stranger["code"] == "INVALID_PAYLOAD"
    other = await vote(c, "a", "not-this-one", "t_2003")
    assert other["code"] == "STALE"


async def test_votes_after_the_battle_closed_are_refused(team, connect, harness, gw, clock):
    t, c, _, battle = await battle_ready(team, connect, harness)
    await vote(c, "a", battle, "t_2003")
    clock.advance(46)
    await tick(gw, room_of(gw, t))
    late = await vote(c, "b", battle, "t_2016")
    assert not late["ok"] and late["code"] == "BATTLE_CLOSED"


async def test_a_late_joiner_sees_the_running_battle_and_their_own_vote(team, connect, harness):
    t, c, _, battle = await battle_ready(team, connect, harness)
    await vote(c, "a", battle, "t_2016")
    again = await connect(t.lounge, t.listeners[0], session_id="phone-tab-1")
    clash = again.snapshot()["soundclash"]
    assert clash["battleId"] == battle and clash["status"] == "open"
    assert clash["myVote"] == "t_2016" and clash["candidateTrackIds"] == ["t_2003", "t_2016"]
    assert clash["tallies"] == {"t_2003": 0, "t_2016": 1}


async def test_the_winner_moves_to_next_up_number_one_in_one_state_version(
    team, connect, harness, gw, clock
):
    t, c, _, battle = await battle_ready(team, connect, harness)
    other = await add(c["host"], "t_2017")
    await c["host"].call("lounge.queue.promote", {"entryId": other})
    await vote(c, "a", battle, "t_2016")
    await vote(c, "b", battle, "t_2016")
    await vote(c, "codj", battle, "t_2003")
    before = c["host"].last_queue()["stateVersion"]
    clock.advance(46)
    await tick(gw, room_of(gw, t))
    resolved = (await c["host"].wait_for("lounge.soundclash.resolved"))["payload"]
    assert resolved["winnerTrackId"] == "t_2016" and resolved["tieBrokenBy"] is None
    assert resolved["tallies"] == {"t_2003": 1, "t_2016": 2}
    for who in c.values():
        queue = (await who.wait_for("lounge.queue.update", lambda p: p["stateVersion"] > before))[
            "payload"
        ]
        assert queue["stateVersion"] == before + 1
        tracks = [e["trackId"] for e in queue["queue"]]
        assert tracks[0] == "t_2016"
        assert set(tracks) == {"t_2016", "t_2003", "t_2017"}
    assert room_of(gw, t).battle is None and room_of(gw, t).battles_held == 1


async def test_a_queued_winner_moves_rather_than_being_duplicated(
    team, connect, harness, gw, clock
):
    t, c, entry, battle = await battle_ready(team, connect, harness)
    await vote(c, "a", battle, "t_2003")
    clock.advance(46)
    await tick(gw, room_of(gw, t))
    resolved = (await c["host"].wait_for("lounge.soundclash.resolved"))["payload"]
    assert resolved["entryId"] == entry
    queue = c["host"].last_queue()["queue"]
    assert [e["trackId"] for e in queue].count("t_2003") == 1


async def test_the_dj_announces_the_result_even_in_quiet_mode(team, connect, harness, gw, clock):
    t, c, _, battle = await battle_ready(team, connect, harness, aiVerbosity="quiet")
    await vote(c, "a", battle, "t_2016")
    clock.advance(46)
    await tick(gw, room_of(gw, t))
    line = (
        await c["b"].wait_for("lounge.ai.dj_announcement", lambda p: p.get("kind") == "battle")
    )["payload"]
    assert "takes the clash with 1 of 1 votes" in line["text"] and line["generator"] == "template"
    assert line["relatedTrackId"] == "t_2016"


async def test_the_battle_winner_is_what_plays_next(team, connect, harness, gw, clock):
    t, c, _, battle = await battle_ready(team, connect, harness)
    await vote(c, "a", battle, "t_2016")
    room = room_of(gw, t)
    clock.advance(46)
    await tick(gw, room)
    remaining = room.now.duration_seconds - (clock.mono() - room.now.started_mono)
    clock.advance(remaining - 19)
    await tick(gw, room)
    await gw.settle(room)
    assert room.decision.choice.track.id == "t_2016"
    assert room.decision.choice.source.value == "battle"
    clock.advance(25)
    await tick(gw, room)
    assert room.now.track_id == "t_2016"


async def test_a_battle_that_started_before_the_host_dropped_still_closes_on_time(
    team, connect, harness, gw, clock
):
    t, c, _, battle = await battle_ready(team, connect, harness)
    await vote(c, "a", battle, "t_2016")
    await c["host"].close()
    room = room_of(gw, t)
    clock.advance(31)
    await tick(gw, room)
    assert room.battle is not None
    clock.advance(15)
    await tick(gw, room)
    resolved = (await c["a"].wait_for("lounge.soundclash.resolved"))["payload"]
    assert resolved["winnerTrackId"] == "t_2016"


async def test_a_co_dj_cannot_open_while_the_host_is_away(team, connect, harness, gw, clock):
    t, c = await setup(team, connect, harness)
    await add(c["host"], "t_2003")
    await c["a"].call("lounge.soundclash.submit", {"trackId": "t_2016"})
    await c["host"].close()
    clock.advance(1)
    await tick(gw, room_of(gw, t))
    refused = await c["codj"].call("lounge.soundclash.open", {})
    assert not refused["ok"] and refused["code"] == "ROOM_FROZEN"


async def test_a_tie_gives_the_host_ten_seconds_to_decide(team, connect, harness, gw, clock):
    t, c, _, battle = await battle_ready(team, connect, harness)
    await vote(c, "a", battle, "t_2003")
    await vote(c, "b", battle, "t_2016")
    room = room_of(gw, t)
    clock.advance(46)
    await tick(gw, room)
    tie = (await c["a"].wait_for("lounge.soundclash.tie"))["payload"]
    assert sorted(tie["tiedTrackIds"]) == ["t_2003", "t_2016"]
    assert tie["decideBy"] - c["a"].events("lounge.soundclash.tie")[-1]["ts"] == 10_000
    assert room.battle is not None and room.battle.status == "tie"
    assert not (await vote(c, "codj", battle, "t_2016"))["ok"]
    chosen = await c["host"].call(
        "lounge.soundclash.tiebreak", {"battleId": battle, "trackId": "t_2003"}
    )
    assert chosen["ok"]
    resolved = (await c["a"].wait_for("lounge.soundclash.resolved"))["payload"]
    assert resolved["winnerTrackId"] == "t_2003" and resolved["tieBrokenBy"] == "host"


async def test_the_host_can_only_pick_one_of_the_tied_tracks(team, connect, harness, gw, clock):
    t, c, _, battle = await battle_ready(team, connect, harness)
    clock.advance(46)
    await tick(gw, room_of(gw, t))
    bad = await c["host"].call(
        "lounge.soundclash.tiebreak", {"battleId": battle, "trackId": "t_2017"}
    )
    assert not bad["ok"] and bad["code"] == "INVALID_PAYLOAD"


async def test_if_the_host_does_nothing_the_ai_breaks_the_tie_by_segue_score(
    team, connect, harness, gw, clock
):
    t, c, _, battle = await battle_ready(team, connect, harness)
    room = room_of(gw, t)
    clock.advance(46)
    await tick(gw, room)
    assert room.battle.status == "tie"
    clock.advance(9)
    await tick(gw, room)
    assert room.battle is not None
    clock.advance(2)
    await tick(gw, room)
    resolved = (await c["a"].wait_for("lounge.soundclash.resolved"))["payload"]
    assert resolved["tieBrokenBy"] == "ai"
    assert resolved["winnerTrackId"] == "t_2016"


async def test_a_co_dj_can_force_the_result_and_a_level_vote_goes_straight_to_the_ai(
    team, connect, harness, gw, clock
):
    t, c, _, battle = await battle_ready(team, connect, harness)
    await vote(c, "a", battle, "t_2003")
    await vote(c, "b", battle, "t_2016")
    assert (await c["codj"].call("lounge.soundclash.force_resolve", {"battleId": battle}))["ok"]
    resolved = (await c["a"].wait_for("lounge.soundclash.resolved"))["payload"]
    assert resolved["tieBrokenBy"] == "ai"


async def test_forcing_with_a_clear_leader_just_takes_the_leader(team, connect, harness):
    _, c, _, battle = await battle_ready(team, connect, harness)
    await vote(c, "a", battle, "t_2003")
    await c["codj"].call("lounge.soundclash.force_resolve", {"battleId": battle})
    resolved = (await c["a"].wait_for("lounge.soundclash.resolved"))["payload"]
    assert resolved["winnerTrackId"] == "t_2003" and resolved["tieBrokenBy"] is None


async def test_a_battle_is_written_once_when_it_resolves_not_per_vote(
    team, connect, harness, gw, clock
):
    t, c, _, battle = await battle_ready(team, connect, harness)
    await vote(c, "a", battle, "t_2016")
    await vote(c, "b", battle, "t_2016")
    await vote(c, "codj", battle, "t_2003")
    await gw.writer.flush()
    assert await rows(harness, SoundclashBattle, SoundclashBattle.lounge_id == t.lounge.id) == []
    clock.advance(46)
    await tick(gw, room_of(gw, t))
    await gw.writer.flush()
    battles = await rows(harness, SoundclashBattle, SoundclashBattle.lounge_id == t.lounge.id)
    assert len(battles) == 1
    saved = battles[0]
    assert saved.status == "resolved" and saved.winning_track_id == "t_2016"
    assert saved.opened_by == "co_dj" and saved.tie_broken_by is None
    candidates = await rows(harness, SoundclashCandidate, SoundclashCandidate.battle_id == saved.id)
    assert {c_.track_id: c_.vote_count for c_ in candidates} == {"t_2003": 1, "t_2016": 2}
    stored_votes = await rows(harness, SoundclashVote, SoundclashVote.battle_id == saved.id)
    assert len(stored_votes) == 3
    logged = await rows(harness, QueueEvent, QueueEvent.lounge_id == t.lounge.id)
    kinds = [e.type for e in logged]
    assert kinds.count("battleOpened") == 1 and kinds.count("battleVote") == 3
    assert kinds.count("battleResolved") == 1
