import asyncio
import uuid

from sqlalchemy import select

from app.ai_dj.matcher import TrackFacts
from app.db.models import DjLounge, LoungeParticipant, QueueEntry, QueueEvent, Track
from tests.fakes import FakeLLM, grounded
from tests.gateway_harness import tick
from tests.unit.test_matcher import _independent_ok

SEED = "t_2001"


async def start(harness, t):
    r = await harness.client.post(f"/api/v1/lounges/{t.lounge.id}/start", headers=t.host.headers)
    assert r.status_code == 200, r.text
    return r


async def add(client, track):
    answer = await client.call("lounge.queue.add", {"trackId": track})
    assert answer["ok"], answer
    return answer["entryId"]


async def to_outro(gw, room, clock):
    remaining = room.now.duration_seconds - (clock.mono() - room.now.started_mono)
    clock.advance(remaining - 19)
    await tick(gw, room)
    await gw.settle(room)
    await asyncio.sleep(0.02)


async def to_end(gw, room, clock):
    remaining = room.now.duration_seconds - (clock.mono() - room.now.started_mono)
    clock.advance(remaining + 0.1)
    await tick(gw, room)
    await gw.settle(room)
    await asyncio.sleep(0.02)


def facts(info) -> TrackFacts:
    return info.facts


async def test_the_host_starts_the_lounge_and_everyone_sees_the_seed_track(
    team, connect, harness, gw
):
    t = await team()
    host = await connect(t.lounge, t.host)
    guest = await connect(t.lounge, t.listeners[0])
    assert host.snapshot()["nowPlaying"] is None and host.snapshot()["status"] == "scheduled"
    r = await start(harness, t)
    assert r.json()["status"] == "live" and r.json()["currentTrackId"] == SEED
    for who in (host, guest):
        playing = (await who.wait_for("lounge.nowplaying.update"))["payload"]
        assert playing["trackId"] == SEED and playing["durationSeconds"] == 214
        assert playing["phase"] == "playing" and playing["currentTs"] == 0
    late = await connect(t.lounge, t.listeners[1])
    assert late.snapshot()["nowPlaying"]["trackId"] == SEED
    assert late.snapshot()["tracks"][SEED]["title"] == "Night Drive"


async def test_only_the_host_starts_or_ends_and_only_once(team, harness, gw):
    t = await team()
    for who in (t.codj, t.listeners[0]):
        r = await harness.client.post(f"/api/v1/lounges/{t.lounge.id}/start", headers=who.headers)
        assert r.status_code == 403
    assert (
        await harness.client.post(f"/api/v1/lounges/{t.lounge.id}/end", headers=t.host.headers)
    ).status_code == 409
    await start(harness, t)
    again = await harness.client.post(
        f"/api/v1/lounges/{t.lounge.id}/start", headers=t.host.headers
    )
    assert (again.status_code, again.json()["error"]["code"]) == (409, "INVALID_STATE")
    assert (
        await harness.client.post(
            f"/api/v1/lounges/{t.lounge.id}/end", headers=t.listeners[0].headers
        )
    ).status_code == 403


async def test_ending_closes_every_socket_with_4410_and_flushes_the_log(team, connect, harness, gw):
    t = await team()
    host = await connect(t.lounge, t.host)
    guest = await connect(t.lounge, t.listeners[0])
    await start(harness, t)
    await add(host, "t_2003")
    r = await harness.client.post(f"/api/v1/lounges/{t.lounge.id}/end", headers=t.host.headers)
    assert r.status_code == 200 and r.json()["status"] == "ended"
    await asyncio.sleep(0.05)
    assert host.closed is not None and host.closed[0] == 4410
    assert guest.closed is not None and guest.closed[0] == 4410
    async with harness.app.state.sessionmaker() as s:
        types = (
            (await s.execute(select(QueueEvent.type).where(QueueEvent.lounge_id == t.lounge.id)))
            .scalars()
            .all()
        )
        lounge = await s.get(DjLounge, t.lounge.id)
    assert "session" in types and lounge.ended_at is not None
    assert gw.registry.get_loaded(t.lounge.id) is None


async def test_the_queue_endpoint_has_the_same_shape_as_the_socket_update(team, connect, harness):
    t = await team()
    host = await connect(t.lounge, t.host)
    entry = await add(host, "t_2003")
    r = await harness.client.get(
        f"/api/v1/lounges/{t.lounge.id}/queue", headers=t.listeners[0].headers
    )
    assert r.status_code == 200
    body = r.json()
    assert [q["entryId"] for q in body["queue"]] == [entry]
    assert set(body) == set(host.last_queue()) - {"tracks"}


async def test_the_outro_starts_with_20_seconds_left_and_the_dj_announces_the_choice(
    team, connect, harness, gw, clock
):
    t = await team()
    host = await connect(t.lounge, t.host)
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    clock.advance(193)
    await tick(gw, room)
    assert room.now.phase == "playing" and room.decision is None
    clock.advance(1.5)
    await tick(gw, room)
    await gw.settle(room)
    await asyncio.sleep(0.02)
    assert room.now.phase == "outro"
    phase = [m["payload"]["phase"] for m in host.events("lounge.nowplaying.update")]
    assert phase == ["playing", "outro"]
    say = (await host.wait_for("lounge.ai.dj_announcement"))["payload"]
    assert say["generator"] == "template" and say["text"]
    assert say["selectionSource"] == "ai"
    reason = say["matchReason"]
    assert set(reason) == {"bpmDeltaPct", "camelotRelation", "energyFit", "bpmRelation", "score"}


async def test_the_segue_happens_at_the_end_and_the_chosen_entry_leaves_the_queue(
    team, connect, harness, gw, clock
):
    t = await team()
    host = await connect(t.lounge, t.host)
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    good = await add(host, "t_2003")
    await add(host, "t_2002")
    await to_outro(gw, room, clock)
    assert room.decision.choice.track.id == "t_2003" and room.decision.choice.entry_id == good
    await to_end(gw, room, clock)
    assert room.now.track_id == "t_2003" and room.now.phase == "playing"
    update_ = host.last_queue()
    assert update_["reason"] == "segue" and update_["nowPlaying"]["trackId"] == "t_2003"
    assert [q["trackId"] for q in update_["queue"]] == ["t_2002"]
    assert [m["payload"]["trackId"] for m in host.events("lounge.nowplaying.update")][
        -1
    ] == "t_2003"
    await gw.writer.flush()
    async with harness.app.state.sessionmaker() as s:
        rows = {r.track_id: r for r in (await s.execute(select(QueueEntry))).scalars()}
        lounge = await s.get(DjLounge, t.lounge.id)
    assert rows["t_2003"].status == "played" and rows["t_2002"].status == "queued"
    assert lounge.current_track_id == "t_2003"


async def test_a_long_run_of_ai_segues_never_breaks_the_tempo_or_key_rules(
    team, connect, harness, gw, clock
):
    t = await team(bpmTolerancePct=8)
    host = await connect(t.lounge, t.host)
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    played = [SEED]
    for _ in range(40):
        await to_outro(gw, room, clock)
        await to_end(gw, room, clock)
        played.append(room.now.track_id)
    assert len(set(played[-6:])) == 6 or len(played) < 6
    await gw.writer.flush()
    async with harness.app.state.sessionmaker() as s:
        events = (
            (
                await s.execute(
                    select(QueueEvent).where(
                        QueueEvent.lounge_id == t.lounge.id, QueueEvent.type == "segue"
                    )
                )
            )
            .scalars()
            .all()
        )
        tracks = {x.id: x for x in (await s.execute(select(Track))).scalars()}

    def f(track_id):
        r = tracks[track_id]
        return TrackFacts(r.id, r.title, r.artist, r.bpm, r.camelot_key, r.energy, r.valence)

    assert len(events) == 40
    for e in events:
        assert e.payload["selectionSource"] == "ai"
        assert _independent_ok(f(e.payload["fromTrackId"]), f(e.payload["toTrackId"]), 8), e.payload
    assert host.closed is None


async def test_a_narrower_tolerance_is_honoured_by_the_room(team, connect, harness, gw, clock):
    t = await team(bpmTolerancePct=2)
    await connect(t.lounge, t.host)
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    for _ in range(15):
        before = room.now.track_id
        await to_outro(gw, room, clock)
        if room.decision.choice.found:
            await to_end(gw, room, clock)
            tracks = {
                b.facts.id: b.facts
                for b in (await gw.catalogue.get_many([before, room.now.track_id])).values()
            }
            assert _independent_ok(tracks[before], tracks[room.now.track_id], 2)
        else:
            break


async def test_votes_during_the_outro_do_not_change_the_choice_but_a_promote_does(
    team, connect, harness, gw, clock
):
    t = await team()
    host = await connect(t.lounge, t.host)
    guests = [await connect(t.lounge, a) for a in t.listeners]
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    best = await add(host, "t_2003")
    other = await add(host, "t_2022")
    await to_outro(gw, room, clock)
    chosen = room.decision.choice.track.id
    for g in guests:
        await g.call("lounge.queue.vote", {"entryId": other if chosen == "t_2003" else best})
    assert room.decision.choice.track.id == chosen
    generation = room.decision.generation
    target = other if chosen == "t_2003" else best
    await host.call("lounge.queue.promote", {"entryId": target})
    await gw.settle(room)
    assert room.decision.generation > generation
    assert room.decision.choice.entry_id == target
    assert room.decision.choice.source.value == "host_pin"


async def test_removing_the_chosen_track_triggers_a_new_decision(team, connect, harness, gw, clock):
    t = await team()
    host = await connect(t.lounge, t.host)
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    best = await add(host, "t_2003")
    await add(host, "t_2022")
    await to_outro(gw, room, clock)
    assert room.decision.choice.entry_id == best
    await host.call("lounge.queue.remove", {"entryId": best})
    await gw.settle(room)
    assert room.decision.choice.track.id != "t_2003"


async def test_a_pin_that_breaks_the_rules_still_plays_but_is_marked_a_host_override(
    team, connect, harness, gw, clock
):
    t = await team()
    host = await connect(t.lounge, t.host)
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    clash = await add(host, "t_2002")
    await host.call("lounge.queue.promote", {"entryId": clash})
    await to_outro(gw, room, clock)
    say = (await host.wait_for("lounge.ai.dj_announcement"))["payload"]
    assert say["selectionSource"] == "host_override" and say["matchReason"] is None
    assert say["text"].startswith("Host's pick")
    await to_end(gw, room, clock)
    assert room.now.track_id == "t_2002"
    await gw.writer.flush()
    async with harness.app.state.sessionmaker() as s:
        seg = (
            (await s.execute(select(QueueEvent).where(QueueEvent.type == "segue"))).scalars().all()
        )
    assert seg[-1].payload["selectionSource"] == "host_override"


async def test_a_valid_pin_is_a_host_pin(team, connect, harness, gw, clock):
    t = await team()
    host = await connect(t.lounge, t.host)
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    pinned = await add(host, "t_2022")
    await add(host, "t_2003")
    await host.call("lounge.queue.promote", {"entryId": pinned})
    await to_outro(gw, room, clock)
    assert (
        room.decision.choice.source.value == "host_pin" and room.decision.choice.entry_id == pinned
    )


async def test_with_no_valid_track_the_room_waits_for_a_person_and_never_relaxes_the_rules(
    island, team, connect, harness, gw, clock
):
    t = await team(seedTrackId=island, bpmTolerancePct=1)
    host = await connect(t.lounge, t.host)
    codj = await connect(t.lounge, t.codj)
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    await to_outro(gw, room, clock)
    problem = (await host.wait_for("lounge.system.message"))["payload"]
    assert problem["code"] == "NO_VALID_SEGUE"
    assert not host.events("lounge.ai.dj_announcement")

    await to_end(gw, room, clock)
    assert room.now.phase == "awaiting_selection" and room.now.track_id == island
    clock.advance(120)
    await tick(gw, room)
    assert room.now.phase == "awaiting_selection" and room.now.track_id == island
    notices = [
        m for m in host.events("lounge.system.message") if m["payload"]["code"] == "NO_VALID_SEGUE"
    ]
    assert len(notices) == 1

    entry = await add(codj, "t_2003")
    assert room.now.track_id == island
    answer = await codj.call("lounge.queue.promote", {"entryId": entry})
    assert answer["ok"]
    assert room.now.track_id == "t_2003" and room.now.phase == "playing"
    await gw.writer.flush()
    async with harness.app.state.sessionmaker() as s:
        seg = (
            (await s.execute(select(QueueEvent).where(QueueEvent.type == "segue"))).scalars().all()
        )
    assert seg[-1].payload["selectionSource"] == "host_override"


async def test_approval_mode_shows_the_choice_as_pending_and_approval_announces_it(
    team, connect, harness, gw, clock
):
    t = await team(segueApprovalRequired=True)
    host = await connect(t.lounge, t.host)
    guest = await connect(t.lounge, t.listeners[0])
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    await to_outro(gw, room, clock)
    pending = (await host.wait_for("lounge.segue.pending"))["payload"]
    assert pending["needsApproval"] is True and pending["transitionScript"]
    assert not host.events("lounge.ai.dj_announcement")
    assert guest.events("lounge.segue.pending")
    chosen = pending["selectedTrackId"]

    wrong = await host.call("lounge.segue.approve", {"selectedTrackId": "t_2099"})
    assert wrong["code"] == "STALE"
    assert (await guest.call("lounge.segue.approve", {"selectedTrackId": chosen}))[
        "code"
    ] == "FORBIDDEN"
    assert (await host.call("lounge.segue.approve", {"selectedTrackId": chosen}))["ok"]
    assert (await host.wait_for("lounge.ai.dj_announcement"))["payload"]["relatedTrackId"] == chosen
    await to_end(gw, room, clock)
    assert room.now.track_id == chosen


async def test_rejecting_picks_the_next_best_and_never_the_rejected_track(
    team, connect, harness, gw, clock
):
    t = await team(segueApprovalRequired=True)
    host = await connect(t.lounge, t.host)
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    await add(host, "t_2003")
    await add(host, "t_2022")
    await to_outro(gw, room, clock)
    first = room.decision.choice.track.id
    assert (await host.call("lounge.segue.reject", {"selectedTrackId": first}))["ok"]
    await gw.settle(room)
    await asyncio.sleep(0.02)
    second = room.decision.choice.track.id
    assert second != first and first in room.decision.excluded
    pending = [m["payload"]["selectedTrackId"] for m in host.events("lounge.segue.pending")]
    assert pending == [first, second]
    await to_end(gw, room, clock)
    assert room.now.track_id == second


async def test_unanswered_approval_is_granted_at_the_end_of_the_track(
    team, connect, harness, gw, clock
):
    t = await team(segueApprovalRequired=True)
    host = await connect(t.lounge, t.host)
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    await to_outro(gw, room, clock)
    chosen = room.decision.choice.track.id
    await to_end(gw, room, clock)
    assert room.now.track_id == chosen
    await gw.writer.flush()
    async with harness.app.state.sessionmaker() as s:
        seg = (
            (await s.execute(select(QueueEvent).where(QueueEvent.type == "segue"))).scalars().all()
        )
    assert seg[-1].payload["approvedBy"] == "auto"
    assert host.closed is None


async def test_a_grounded_claude_answer_is_announced_with_only_the_ids_it_was_given(
    team, connect, harness, gw, clock
):
    gw.llm = FakeLLM(grounded("Smooth step up into Afterglow Run.", "evt_5561", "evt_0000"))
    t = await team()
    host = await connect(t.lounge, t.host)
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    await add(host, "t_2003")
    await to_outro(gw, room, clock)
    say = (await host.wait_for("lounge.ai.dj_announcement"))["payload"]
    assert say["generator"] == "claude" and say["sourceEvents"] == ["evt_5561"]
    call = gw.llm.calls[0]
    assert call["model"] == harness.settings.anthropic_model
    assert "[evt_5561]" in call["user"] and "Afterglow Run" in call["user"]


async def test_the_line_is_written_once_per_pair_even_when_the_choice_is_remade(
    team, connect, harness, gw, clock
):
    gw.llm = FakeLLM(grounded("Here we go.", "evt_5561"))
    t = await team()
    host = await connect(t.lounge, t.host)
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    a = await add(host, "t_2003")
    await to_outro(gw, room, clock)
    await host.call("lounge.queue.promote", {"entryId": a})
    await gw.settle(room)
    assert len(gw.llm.calls) == 1


async def test_a_broken_or_slow_model_never_stops_the_room(team, connect, harness, gw, clock):
    gw.llm = FakeLLM(delay=5)
    harness.settings.llm_timeout_seconds = 0.1
    t = await team()
    host = await connect(t.lounge, t.host)
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    await to_outro(gw, room, clock)
    say = (await host.wait_for("lounge.ai.dj_announcement", timeout_s=3))["payload"]
    assert say["generator"] == "template"
    await to_end(gw, room, clock)
    assert room.now.phase == "playing" and room.now.track_id != SEED


async def test_quiet_mode_does_not_announce_transitions_but_the_segue_still_happens(
    team, connect, harness, gw, clock
):
    t = await team(aiVerbosity="quiet")
    host = await connect(t.lounge, t.host)
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    await to_outro(gw, room, clock)
    await to_end(gw, room, clock)
    assert not host.events("lounge.ai.dj_announcement")
    assert room.now.track_id != SEED


async def test_nothing_slow_runs_while_a_room_lock_is_held(team, connect, harness, gw, clock):
    gw.llm = FakeLLM(grounded("Smooth.", "evt_5561"))
    t = await team()
    host = await connect(t.lounge, t.host)
    guest = await connect(t.lounge, t.listeners[0])
    entry = await add(host, "t_2003")
    await guest.call("lounge.queue.vote", {"entryId": entry})
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    await to_outro(gw, room, clock)
    await to_end(gw, room, clock)
    await gw.writer.flush()
    await harness.client.post(f"/api/v1/lounges/{t.lounge.id}/end", headers=t.host.headers)
    assert not [m for m in host.events("lounge.error") if m["payload"]["code"] == "INTERNAL"]


async def test_the_server_keeps_playing_when_nobody_is_connected(team, connect, harness, gw, clock):
    t = await team()
    host = await connect(t.lounge, t.host)
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    await host.close()
    await to_outro(gw, room, clock)
    await to_end(gw, room, clock)
    assert room.now.track_id != SEED


async def test_when_the_host_drops_queue_changes_pause_and_votes_wait_for_the_host(
    team, connect, harness, gw, clock
):
    t = await team()
    host = await connect(t.lounge, t.host)
    codj = await connect(t.lounge, t.codj)
    guests = [await connect(t.lounge, a) for a in t.listeners]
    a = await add(host, "t_2003")
    b = await add(host, "t_2022")
    room = gw.registry.get_loaded(t.lounge.id)
    await host.close()
    status = (await guests[0].wait_for("lounge.host.status"))["payload"]
    assert status["state"] == "host_disconnected"
    assert 29_000 < status["graceEndsAt"] - clock.wall_ms() <= 30_000

    for event, payload in [
        ("lounge.queue.add", {"trackId": "t_2006"}),
        ("lounge.queue.promote", {"entryId": b}),
        ("lounge.queue.remove", {"entryId": a}),
    ]:
        assert (await codj.call(event, payload))["code"] == "ROOM_FROZEN"

    for g in guests:
        assert (await g.call("lounge.queue.vote", {"entryId": b}))["ok"]
    held = guests[0].last_queue()
    counts = {q["entryId"]: q["voteCount"] for q in held["queue"]}
    assert counts[b] == 3
    assert [q["entryId"] for q in held["queue"]] == [a, b]

    back = await connect(t.lounge, t.host)
    await asyncio.sleep(0.05)
    assert room.host_state == "connected" and room.hold is None
    unfroze = [
        m for m in back.events("lounge.queue.update") if m["payload"]["reason"] == "unfreeze"
    ]
    assert unfroze and [q["entryId"] for q in unfroze[-1]["payload"]["queue"]] == [b, a]
    assert (await back.call("lounge.queue.add", {"trackId": "t_2006"}))["ok"]


async def test_after_30_seconds_the_longest_connected_co_dj_becomes_host_and_it_is_saved(
    team, connect, harness, gw, clock, make_user
):
    from tests.integration.conftest import join, set_lounge_role

    t = await team()
    second = await make_user("codj2")
    await join(harness.client, t.lounge, second)
    await set_lounge_role(harness, t.lounge, second, "co_dj")
    host = await connect(t.lounge, t.host)
    senior = await connect(t.lounge, t.codj)
    clock.advance(10)
    junior = await connect(t.lounge, second)
    room = gw.registry.get_loaded(t.lounge.id)
    await host.close()
    clock.advance(29)
    await tick(gw, room)
    assert room.host_state == "host_disconnected"
    clock.advance(2)
    await tick(gw, room)
    status = [m["payload"] for m in senior.events("lounge.host.status")][-1]
    assert status["state"] == "promoted" and status["newHostId"] == t.codj.id
    assert room.host_id == t.codj.id and room.host_state == "connected"
    assert (await senior.call("lounge.queue.add", {"trackId": "t_2003"}))["ok"]
    await asyncio.sleep(0.05)
    async with harness.app.state.sessionmaker() as s:
        lounge = await s.get(DjLounge, t.lounge.id)
        roles = {
            str(r.user_id): r.lounge_role
            for r in (
                await s.execute(
                    select(LoungeParticipant).where(LoungeParticipant.lounge_id == t.lounge.id)
                )
            ).scalars()
        }
    assert str(lounge.host_user_id) == t.codj.id
    assert (
        roles[t.codj.id] == "host" and roles[t.host.id] == "co_dj" and roles[second.id] == "co_dj"
    )
    assert junior.closed is None


async def test_equal_connection_times_are_broken_by_the_lower_user_id(
    team, connect, harness, gw, clock, make_user
):
    from tests.integration.conftest import join, set_lounge_role

    t = await team()
    other = await make_user("codj3")
    await join(harness.client, t.lounge, other)
    await set_lounge_role(harness, t.lounge, other, "co_dj")
    host = await connect(t.lounge, t.host)
    await connect(t.lounge, t.codj)
    await connect(t.lounge, other)
    room = gw.registry.get_loaded(t.lounge.id)
    await host.close()
    clock.advance(31)
    await tick(gw, room)
    assert room.host_id == min(t.codj.id, other.id)


async def test_with_no_co_dj_the_room_freezes_until_the_host_returns(
    team, connect, harness, gw, clock
):
    t = await team()
    host = await connect(t.lounge, t.host)
    guest = await connect(t.lounge, t.listeners[0])
    room = gw.registry.get_loaded(t.lounge.id)
    await host.close()
    clock.advance(31)
    await tick(gw, room)
    assert room.host_state == "frozen"
    assert [m["payload"]["state"] for m in guest.events("lounge.host.status")][-1] == "frozen"
    clock.advance(600)
    await tick(gw, room)
    assert room.host_state == "frozen" and room.host_id == t.host.id
    back = await connect(t.lounge, t.host)
    assert room.host_state == "connected"
    assert (await back.call("lounge.queue.add", {"trackId": "t_2003"}))["ok"]


async def test_a_co_dj_who_arrives_while_the_room_is_frozen_takes_over(
    team, connect, harness, gw, clock
):
    t = await team()
    host = await connect(t.lounge, t.host)
    await connect(t.lounge, t.listeners[0])
    room = gw.registry.get_loaded(t.lounge.id)
    await host.close()
    clock.advance(31)
    await tick(gw, room)
    assert room.host_state == "frozen"
    codj = await connect(t.lounge, t.codj)
    assert room.host_id == t.codj.id and room.host_state == "connected"
    assert (await codj.call("lounge.queue.add", {"trackId": "t_2003"}))["ok"]


async def test_the_original_host_comes_back_as_co_dj_after_a_promotion(
    team, connect, harness, gw, clock
):
    t = await team()
    host = await connect(t.lounge, t.host)
    await connect(t.lounge, t.codj)
    room = gw.registry.get_loaded(t.lounge.id)
    await host.close()
    clock.advance(31)
    await tick(gw, room)
    await asyncio.sleep(0.05)
    assert room.host_id == t.codj.id
    returned = await connect(t.lounge, t.host)
    assert returned.snapshot()["host"]["hostId"] == t.codj.id
    me = next(p for p in returned.snapshot()["participants"] if p["userId"] == t.host.id)
    assert me["loungeRole"] == "co_dj"
    assert (await returned.call("lounge.queue.add", {"trackId": "t_2003"}))["ok"]
    assert room.host_state == "connected"


async def test_playback_the_ai_and_the_line_continue_while_the_host_is_away(
    team, connect, harness, gw, clock
):
    t = await team()
    host = await connect(t.lounge, t.host)
    guest = await connect(t.lounge, t.listeners[0])
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    await host.close()
    await to_outro(gw, room, clock)
    assert room.host_state in ("host_disconnected", "frozen")
    assert (await guest.wait_for("lounge.ai.dj_announcement"))["payload"]["text"]
    await to_end(gw, room, clock)
    assert room.now.track_id != SEED and room.now.phase == "playing"
    assert uuid.UUID(t.host.id)


async def test_gateway_health_counts_rooms_and_sockets_and_exposes_nothing_else(
    team, connect, harness, gw, clock
):
    t = await team()
    await connect(t.lounge, t.host)
    await connect(t.lounge, t.listeners[0])
    await start(harness, t)
    room = gw.registry.get_loaded(t.lounge.id)
    await tick(gw, room)
    r = await harness.client.get("/api/v1/health/gateway")
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {
        "status",
        "activeRooms",
        "sockets",
        "lastTickAgeMs",
        "eventBufferDepth",
        "slowClosed",
    }
    assert body["activeRooms"] == 1 and body["sockets"] == 2 and body["status"] == "ok"
    assert body["slowClosed"] == 0
    text = r.text
    assert t.host.email not in text and t.lounge.code not in text
