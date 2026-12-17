import asyncio
import json
import time
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, update

from app.auth.tokens import issue_access_token
from app.db.models import DjLounge, LoungeParticipant, QueueEntry, QueueEvent, QueueVote
from tests.gateway_harness import open_socket, tick


async def test_a_valid_token_in_the_subprotocol_gets_a_snapshot_first(team, connect):
    t = await team()
    started = time.monotonic()
    host = await connect(t.lounge, t.host)
    assert host.socket.accepted_subprotocol == "bearer"
    assert host.events()[0]["event"] == "lounge.state.snapshot"
    assert time.monotonic() - started < 2
    snap = host.snapshot()
    assert snap["stateVersion"] == 0 and snap["queue"] == [] and snap["nowPlaying"] is None
    assert snap["settings"]["segueApprovalRequired"] is False
    assert snap["host"]["state"] == "connected"
    assert [p["loungeRole"] for p in snap["participants"]] == ["host"]


async def test_the_query_token_fallback_works_and_sends_no_subprotocol(team, connect):
    t = await team()
    client = await connect(t.lounge, t.host, via="query")
    assert client.socket.accepted_subprotocol is None
    assert client.events("lounge.state.snapshot")


async def test_no_token_is_4401(team, gw):
    t = await team()
    client = await open_socket(gw, t.lounge.id, None)
    assert client.closed is not None and client.closed[0] == 4401


async def test_a_garbage_token_is_4401(team, gw):
    t = await team()
    client = await open_socket(gw, t.lounge.id, "not-a-jwt")
    assert client.closed is not None and client.closed[0] == 4401


async def test_an_expired_token_is_4401(team, gw, harness):
    t = await team()
    old = datetime.now(UTC) - timedelta(hours=2)
    token, _ = issue_access_token(harness.settings, uuid.UUID(t.host.id), "listener", now=old)
    client = await open_socket(gw, t.lounge.id, token)
    assert client.closed is not None and client.closed[0] == 4401


async def test_someone_who_never_joined_is_4403(team, make_user, gw):
    t = await team()
    outsider = await make_user("outsider")
    client = await open_socket(gw, t.lounge.id, outsider.token)
    assert client.closed is not None and client.closed[0] == 4403


async def test_a_removed_member_is_4403(team, gw, harness):
    t = await team()
    async with harness.app.state.sessionmaker() as s:
        row = await s.get(LoungeParticipant, (t.lounge.id, uuid.UUID(t.listeners[0].id)))
        row.removed = True
        await s.commit()
    client = await open_socket(gw, t.lounge.id, t.listeners[0].token)
    assert client.closed is not None and client.closed[0] == 4403


async def test_an_unknown_lounge_is_refused(team, gw):
    t = await team()
    client = await open_socket(gw, "lg_nope0000", t.host.token)
    assert client.closed is not None and client.closed[0] == 4403


async def test_an_ended_lounge_is_4410(team, gw, harness):
    t = await team()
    async with harness.app.state.sessionmaker() as s:
        await s.execute(update(DjLounge).where(DjLounge.id == t.lounge.id).values(status="ended"))
        await s.commit()
    client = await open_socket(gw, t.lounge.id, t.host.token)
    assert client.closed is not None and client.closed[0] == 4410


async def test_a_full_room_is_4409_but_people_already_in_it_are_not_turned_away(
    team, connect, gw, harness
):
    t = await team()
    async with harness.app.state.sessionmaker() as s:
        await s.execute(
            update(DjLounge).where(DjLounge.id == t.lounge.id).values(max_participants=2)
        )
        await s.commit()
    first = await connect(t.lounge, t.host)
    second = await connect(t.lounge, t.codj)
    third = await open_socket(gw, t.lounge.id, t.listeners[0].token)
    assert third.closed is not None and third.closed[0] == 4409
    again = await connect(t.lounge, t.host)
    assert again.closed is None and first.closed is None and second.closed is None


async def test_a_page_on_another_origin_is_refused(team, gw):
    t = await team()
    client = await open_socket(gw, t.lounge.id, t.host.token, origin="https://evil.example")
    assert client.closed is not None and client.closed[0] == 4403
    ok = await open_socket(gw, t.lounge.id, t.host.token, origin="http://localhost:5173")
    assert ok.closed is None


async def test_a_bad_session_id_is_refused(team, gw):
    t = await team()
    client = await open_socket(gw, t.lounge.id, t.host.token, session_id="../../etc/passwd")
    assert client.closed is not None and client.closed[0] == 1008


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        ("not json", "INVALID_PAYLOAD"),
        ("[1, 2]", "INVALID_PAYLOAD"),
        ('{"payload": {}}', "INVALID_PAYLOAD"),
        ('{"event": "lounge.nope", "payload": {}, "clientMsgId": "x1"}', "UNKNOWN_EVENT"),
        ('{"event": "lounge.queue.vote", "payload": {}, "clientMsgId": "x2"}', "INVALID_PAYLOAD"),
        (
            '{"event": "lounge.queue.vote", "payload": {"entryId": 5}, "clientMsgId": "x3"}',
            "INVALID_PAYLOAD",
        ),
        (
            '{"event":"lounge.queue.vote","payload":{"entryId":"a","z":1},"clientMsgId":"4"}',
            "INVALID_PAYLOAD",
        ),
        ('{"event": "lounge.queue.add", "payload": {"trackId": "DROP TABLE"}}', "INVALID_PAYLOAD"),
        ('{"event": "lounge.chat.shout", "payload": {"body": "hi"}}', "UNKNOWN_EVENT"),
        ('{"event": "lounge.sync.ping", "payload": {}, "extra": 1}', "INVALID_PAYLOAD"),
    ],
)
async def test_bad_messages_get_an_error_and_do_not_close_the_socket(team, connect, raw, code):
    t = await team()
    client = await connect(t.lounge, t.host)
    client.send_raw(raw)
    await client.settle()
    await asyncio.sleep(0.05)
    errors = client.events("lounge.error")
    assert errors and errors[-1]["payload"]["code"] == code
    assert client.closed is None


async def test_an_oversized_message_is_refused(team, connect):
    t = await team()
    client = await connect(t.lounge, t.host)
    client.send_raw(json.dumps({"event": "lounge.sync.ping", "payload": {"pad": "x" * 20_000}}))
    await asyncio.sleep(0.05)
    assert client.events("lounge.error")[-1]["payload"]["message"] == "Message is too large"


async def test_the_error_carries_the_client_message_id(team, connect):
    t = await team()
    client = await connect(t.lounge, t.host)
    answer = await client.call("lounge.queue.vote", {"entryId": "missing"})
    assert answer["ok"] is False and answer["code"] == "NOT_FOUND"
    assert answer["clientMsgId"].startswith("c-")


async def test_joining_is_announced_once_even_with_two_tabs(team, connect):
    t = await team()
    host = await connect(t.lounge, t.host)
    host.new()
    first = await connect(t.lounge, t.listeners[0])
    await host.wait_for("lounge.presence.update", lambda p: p["action"] == "joined")
    await connect(t.lounge, t.listeners[0])
    await asyncio.sleep(0.05)
    joined = [m for m in host.new("lounge.presence.update") if m["payload"]["action"] == "joined"]
    assert len(joined) == 1
    assert joined[0]["payload"]["participantCount"] == 2
    assert first.closed is None


async def test_closing_one_of_two_tabs_does_not_announce_a_departure(team, connect, gw, clock):
    t = await team()
    host = await connect(t.lounge, t.host)
    tab1 = await connect(t.lounge, t.listeners[0])
    await connect(t.lounge, t.listeners[0])
    host.new()
    await tab1.close()
    clock.advance(60)
    await tick(gw, gw.registry.get_loaded(t.lounge.id))
    assert not [m for m in host.new("lounge.presence.update") if m["payload"]["action"] == "left"]


async def test_leaving_is_announced_only_after_the_30_second_hold(team, connect, gw, clock):
    t = await team()
    host = await connect(t.lounge, t.host)
    guest = await connect(t.lounge, t.listeners[0])
    room = gw.registry.get_loaded(t.lounge.id)
    host.new()
    await guest.close()
    clock.advance(29)
    await tick(gw, room)
    assert not [m for m in host.new("lounge.presence.update") if m["payload"]["action"] == "left"]
    clock.advance(2)
    await tick(gw, room)
    left = [m for m in host.new("lounge.presence.update") if m["payload"]["action"] == "left"]
    assert len(left) == 1 and left[0]["payload"]["participantCount"] == 1


async def test_reconnecting_within_30_seconds_resumes_silently(team, connect, gw, clock):
    t = await team()
    host = await connect(t.lounge, t.host)
    session = uuid.uuid4().hex
    guest = await connect(t.lounge, t.listeners[0], session_id=session)
    room = gw.registry.get_loaded(t.lounge.id)
    host.new()
    await guest.close()
    clock.advance(10)
    await tick(gw, room)
    again = await connect(t.lounge, t.listeners[0], session_id=session)
    clock.advance(60)
    await tick(gw, room)
    assert again.events("lounge.state.snapshot")
    presence = [m["payload"]["action"] for m in host.new("lounge.presence.update")]
    assert "left" not in presence and "joined" not in presence


async def test_a_new_connection_with_the_same_session_replaces_the_old_one(team, connect):
    t = await team()
    session = uuid.uuid4().hex
    old = await connect(t.lounge, t.listeners[0], session_id=session)
    new = await connect(t.lounge, t.listeners[0], session_id=session)
    await asyncio.sleep(0.05)
    assert old.closed is not None and old.closed[0] == 4000
    assert new.closed is None


async def test_ping_is_answered_with_a_pong(team, connect):
    t = await team()
    client = await connect(t.lounge, t.host)
    answer = await client.call("lounge.sync.ping", {"clientSentAt": 1234})
    assert answer["ok"]
    pong = client.events("lounge.sync.pong")[-1]["payload"]
    assert pong["clientSentAt"] == 1234 and pong["serverReceivedAt"] > 0


@pytest.mark.parametrize(("rtt", "quality"), [(40, "good"), (150, "fair"), (500, "poor")])
async def test_connection_quality_follows_the_reported_round_trip(team, connect, rtt, quality):
    t = await team()
    host = await connect(t.lounge, t.host)
    guest = await connect(t.lounge, t.listeners[0])
    await guest.call("lounge.sync.ping", {"clientSentAt": 1, "rttMs": rtt})
    if quality != "good":
        update_ = await host.wait_for("lounge.presence.update", lambda p: p["action"] == "quality")
        assert update_["payload"]["connectionQuality"] == quality


async def test_silence_for_15_seconds_marks_a_connection_lost(team, connect, gw, clock):
    t = await team()
    host = await connect(t.lounge, t.host)
    await connect(t.lounge, t.listeners[0])
    host.new()
    clock.advance(16)
    await tick(gw, gw.registry.get_loaded(t.lounge.id))
    lost = [m for m in host.new("lounge.presence.update") if m["payload"]["action"] == "quality"]
    assert {m["payload"]["connectionQuality"] for m in lost} == {"lost"}


async def test_a_listener_cannot_change_the_queue(team, connect):
    t = await team()
    guest = await connect(t.lounge, t.listeners[0])
    for event, payload in [
        ("lounge.queue.add", {"trackId": "t_2003"}),
        ("lounge.queue.promote", {"entryId": "x"}),
        ("lounge.queue.remove", {"entryId": "x"}),
        ("lounge.segue.approve", {"selectedTrackId": "t_2003"}),
        ("lounge.segue.reject", {"selectedTrackId": "t_2003"}),
    ]:
        answer = await guest.call(event, payload)
        assert (answer["ok"], answer["code"]) == (False, "FORBIDDEN"), event


async def test_a_co_dj_can_add_and_so_can_the_host(team, connect):
    t = await team()
    codj = await connect(t.lounge, t.codj)
    host = await connect(t.lounge, t.host)
    assert (await codj.call("lounge.queue.add", {"trackId": "t_2003"}))["ok"]
    assert (await host.call("lounge.queue.add", {"trackId": "t_2005"}))["ok"]


async def test_an_admin_can_act_in_a_lounge_they_never_joined(team, make_user, gw, connect):
    t = await team()
    admin = await make_user("root", admin=True)
    client = await connect(t.lounge, admin)
    assert (await client.call("lounge.queue.add", {"trackId": "t_2003"}))["ok"]


async def test_every_client_event_has_a_permission_entry_and_a_payload_model():
    from app.gateway.events import EVENT_PERMISSIONS, PAYLOADS

    assert set(EVENT_PERMISSIONS) == set(PAYLOADS)
    assert set(EVENT_PERMISSIONS.values()) <= {"listener", "co_dj", "host"}


async def add(client, track):
    answer = await client.call("lounge.queue.add", {"trackId": track})
    assert answer["ok"], answer
    return answer["entryId"]


async def test_adding_broadcasts_the_whole_queue_with_a_new_version(team, connect):
    t = await team()
    host = await connect(t.lounge, t.host)
    guest = await connect(t.lounge, t.listeners[0])
    entry = await add(host, "t_2003")
    for who in (host, guest):
        update_ = await who.wait_for("lounge.queue.update", lambda p: p["reason"] == "add")
        payload = update_["payload"]
        assert payload["stateVersion"] == 1
        assert [q["entryId"] for q in payload["queue"]] == [entry]
        assert payload["queue"][0]["position"] == 1000 and payload["queue"][0]["voteCount"] == 0
    snap = (await connect(t.lounge, t.listeners[1])).snapshot()
    assert snap["stateVersion"] == 1 and snap["tracks"]["t_2003"]["title"] == "Afterglow Run"


async def test_a_client_that_was_already_connected_learns_a_track_added_afterwards(team, connect):
    t = await team()
    host = await connect(t.lounge, t.host)
    guest = await connect(t.lounge, t.listeners[0])
    assert "t_2003" not in guest.snapshot()["tracks"]
    await add(host, "t_2003")
    update_ = await guest.wait_for("lounge.queue.update", lambda p: p["reason"] == "add")
    assert update_["payload"]["tracks"]["t_2003"]["title"] == "Afterglow Run"
    assert "audioUrl" in update_["payload"]["tracks"]["t_2003"]


async def test_a_vote_update_stays_light_and_names_no_tracks(team, connect):
    t = await team()
    host = await connect(t.lounge, t.host)
    guest = await connect(t.lounge, t.listeners[0])
    entry = await add(host, "t_2003")
    assert (await guest.call("lounge.queue.vote", {"entryId": entry}))["ok"]
    update_ = await host.wait_for("lounge.queue.update", lambda p: p["reason"] == "vote")
    assert "tracks" not in update_["payload"]


async def test_a_track_cannot_be_queued_twice_and_an_unknown_one_is_refused(team, connect):
    t = await team()
    host = await connect(t.lounge, t.host)
    await add(host, "t_2003")
    assert (await host.call("lounge.queue.add", {"trackId": "t_2003"}))["code"] == "ALREADY_QUEUED"
    assert (await host.call("lounge.queue.add", {"trackId": "t_9999"}))["code"] == "INVALID_PAYLOAD"
    assert host.last_queue()["stateVersion"] == 1


async def test_voting_reorders_everyone_s_queue_and_toggles(team, connect):
    t = await team()
    host = await connect(t.lounge, t.host)
    guests = [await connect(t.lounge, a) for a in t.listeners]
    first = await add(host, "t_2003")
    second = await add(host, "t_2005")
    answer = await guests[0].call("lounge.queue.vote", {"entryId": second})
    assert answer["ok"] and answer["voted"] is True
    for who in (host, *guests):
        update_ = await who.wait_for("lounge.queue.update", lambda p: p["stateVersion"] == 3)
        order = [q["entryId"] for q in update_["payload"]["queue"]]
        assert order == [second, first]
    again = await guests[0].call("lounge.queue.vote", {"entryId": second})
    assert again["voted"] is False
    assert [q["entryId"] for q in host.last_queue()["queue"]] == [first, second]


async def test_a_snapshot_reports_my_votes(team, connect):
    t = await team()
    host = await connect(t.lounge, t.host)
    entry = await add(host, "t_2003")
    guest = await connect(t.lounge, t.listeners[0])
    await guest.call("lounge.queue.vote", {"entryId": entry})
    fresh = await connect(t.lounge, t.listeners[0])
    assert fresh.snapshot()["myVotes"] == [entry]
    other = await connect(t.lounge, t.listeners[1])
    assert other.snapshot()["myVotes"] == []


async def test_ten_clients_voting_at_once_all_converge_on_one_version_with_every_vote(
    team, connect, make_user, harness
):
    from tests.integration.conftest import join

    t = await team()
    extra = [await make_user("extra") for _ in range(6)]
    for who in extra:
        await join(harness.client, t.lounge, who)
    host = await connect(t.lounge, t.host)
    entry = await add(host, "t_2003")
    voters = [await connect(t.lounge, a) for a in [*t.listeners, *extra, t.codj]]
    assert len(voters) == 10
    base = host.last_queue()["stateVersion"]

    cids = [v.send("lounge.queue.vote", {"entryId": entry}) for v in voters]
    answers = await asyncio.gather(*(v.ack(c) for v, c in zip(voters, cids, strict=True)))
    assert all(a["event"] == "lounge.ack" for a in answers)

    final = base + 10
    for who in [host, *voters]:
        last = await who.wait_for("lounge.queue.update", lambda p: p["stateVersion"] == final)
        assert last["payload"]["queue"][0]["voteCount"] == 10
        versions = [m["payload"]["stateVersion"] for m in who.events("lounge.queue.update")]
        assert versions == sorted(versions) and len(set(versions)) == len(versions)
    room = gw_room(harness, t)
    assert room is None or True


def gw_room(harness, t):
    return harness.app.state.gateway.registry.get_loaded(t.lounge.id)


async def test_voting_is_rate_limited_per_user(team, connect, clock, harness):
    harness.settings.rate_limit_enabled = True
    t = await team()
    gateway = harness.app.state.gateway
    from app.auth.ratelimit import SlidingWindowLimiter

    gateway.vote_limiter = SlidingWindowLimiter(10, 5.0, clock=clock.mono)
    host = await connect(t.lounge, t.host)
    entry = await add(host, "t_2003")
    guest = await connect(t.lounge, t.listeners[0])
    results = [(await guest.call("lounge.queue.vote", {"entryId": entry}))["ok"] for _ in range(11)]
    assert results == [True] * 10 + [False]
    assert guest.events("lounge.error")[-1]["payload"]["code"] == "RATE_LIMITED"
    clock.advance(6)
    assert (await guest.call("lounge.queue.vote", {"entryId": entry}))["ok"]


async def test_a_repeated_client_message_id_is_acknowledged_but_not_applied_twice(team, connect):
    t = await team()
    host = await connect(t.lounge, t.host)
    entry = await add(host, "t_2003")
    guest = await connect(t.lounge, t.listeners[0])
    guest.send("lounge.queue.vote", {"entryId": entry}, cid="dup-1")
    await guest.ack("dup-1")
    guest.send("lounge.queue.vote", {"entryId": entry}, cid="dup-1")
    await asyncio.sleep(0.1)
    acks = [m for m in guest.events("lounge.ack") if m["payload"]["clientMsgId"] == "dup-1"]
    assert len(acks) == 2 and acks[1]["payload"].get("duplicate") is True
    assert host.last_queue()["queue"][0]["voteCount"] == 1


async def test_promote_pins_to_the_top_and_replaces_an_earlier_pin(team, connect):
    t = await team()
    host = await connect(t.lounge, t.host)
    a, b, c = [await add(host, x) for x in ("t_2003", "t_2005", "t_2006")]
    guest = await connect(t.lounge, t.listeners[0])
    await guest.call("lounge.queue.vote", {"entryId": b})
    assert (await host.call("lounge.queue.promote", {"entryId": c}))["ok"]
    order = [(q["entryId"], q["pinned"]) for q in host.last_queue()["queue"]]
    assert order == [(c, True), (b, False), (a, False)]
    await host.call("lounge.queue.promote", {"entryId": a})
    order = [(q["entryId"], q["pinned"]) for q in host.last_queue()["queue"]]
    assert order[0] == (a, True) and [p for _, p in order].count(True) == 1


async def test_remove_drops_the_entry_and_it_can_be_queued_again(team, connect):
    t = await team()
    host = await connect(t.lounge, t.host)
    entry = await add(host, "t_2003")
    assert (await host.call("lounge.queue.remove", {"entryId": entry}))["ok"]
    assert host.last_queue()["queue"] == []
    assert (await host.call("lounge.queue.remove", {"entryId": entry}))["code"] == "NOT_FOUND"
    assert await add(host, "t_2003")


async def test_multiple_rooms_are_isolated(team, connect, harness, make_lounge, make_user):
    from tests.integration.conftest import join

    one = await team()
    other_host = await make_user("host2")
    r = await harness.client.post(
        "/api/v1/lounges",
        json={"seedTrackId": "t_2001", "vibeProfile": "Other"},
        headers=other_host.headers,
    )
    other_id = r.json()["loungeId"]
    a = await connect(one.lounge, one.host)
    b = await connect(other_id, other_host)
    await add(a, "t_2003")
    await add(a, "t_2005")
    await asyncio.sleep(0.05)
    assert a.last_queue()["stateVersion"] == 2
    assert not b.events("lounge.queue.update")
    await add(b, "t_2003")
    assert b.last_queue()["stateVersion"] == 1 and len(b.last_queue()["queue"]) == 1
    assert join is not None


async def test_an_expired_token_is_told_to_refresh_and_a_new_one_restores_access(
    team, connect, gw, harness
):
    t = await team()
    host = await connect(t.lounge, t.host)
    (conn,) = gw.manager.connections(t.lounge.id)
    conn.token_exp_ms = gw.clock.wall_ms() - 1
    answer = await host.call("lounge.queue.add", {"trackId": "t_2003"})
    assert answer["code"] == "TOKEN_EXPIRED"
    assert (await host.call("lounge.sync.ping", {"clientSentAt": 1}))["ok"]

    token, _ = issue_access_token(harness.settings, uuid.UUID(t.host.id), "listener")
    assert (await host.call("lounge.auth.refresh", {"accessToken": token}))["ok"]
    assert conn.token_exp_ms > gw.clock.wall_ms()
    assert (await host.call("lounge.queue.add", {"trackId": "t_2003"}))["ok"]


async def test_a_refresh_with_someone_else_s_token_is_refused(team, connect):
    t = await team()
    host = await connect(t.lounge, t.host)
    answer = await host.call("lounge.auth.refresh", {"accessToken": t.listeners[0].token})
    assert (answer["ok"], answer["code"]) == (False, "FORBIDDEN")
    junk = await host.call("lounge.auth.refresh", {"accessToken": "x" * 30})
    assert junk["code"] == "UNAUTHENTICATED"


async def test_a_slow_client_is_closed_with_1013_and_nobody_else_waits(team, connect, gw, harness):
    t = await team()
    gw.manager.queue_limit = 4
    host = await connect(t.lounge, t.host)
    slow = await connect(t.lounge, t.listeners[0], block_sends=True)
    entry = await add(host, "t_2003")
    voters = [await connect(t.lounge, t.listeners[1]), await connect(t.lounge, t.listeners[2])]
    for i in range(12):
        await voters[i % 2].call("lounge.queue.vote", {"entryId": entry})
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.2)
    assert slow.closed is not None and slow.closed[0] == 1013
    assert gw.manager.slow_closed >= 1
    versions = [m["payload"]["stateVersion"] for m in host.events("lounge.queue.update")]
    assert versions[-1] == 13 and versions == sorted(versions)
    slow.socket.unblock()


async def test_votes_cause_no_database_writes_until_the_flush(team, connect, gw, harness):
    from sqlalchemy import event

    t = await team()
    host = await connect(t.lounge, t.host)
    entry = await add(host, "t_2003")
    guests = [await connect(t.lounge, a) for a in t.listeners]
    await gw.writer.flush()

    writes: list[str] = []

    @event.listens_for(harness.app.state.engine.sync_engine, "before_cursor_execute")
    def _watch(conn, cursor, statement, params, context, executemany):
        if statement.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")):
            writes.append(statement[:40])

    for g in guests:
        await g.call("lounge.queue.vote", {"entryId": entry})
    for _ in range(20):
        await guests[0].call("lounge.queue.vote", {"entryId": entry})
        await asyncio.sleep(0)
    assert writes == []
    await gw.writer.flush()
    assert 0 < len(writes) <= 4


async def test_the_queue_and_the_event_log_are_saved_by_the_flush(team, connect, gw, harness):
    t = await team()
    host = await connect(t.lounge, t.host)
    guest = await connect(t.lounge, t.listeners[0])
    a = await add(host, "t_2003")
    b = await add(host, "t_2005")
    await guest.call("lounge.queue.vote", {"entryId": a})
    await host.call("lounge.queue.promote", {"entryId": b})
    await host.call("lounge.queue.remove", {"entryId": a})
    await gw.writer.flush()
    async with harness.app.state.sessionmaker() as s:
        rows = {
            str(r.id): r
            for r in (
                await s.execute(select(QueueEntry).where(QueueEntry.lounge_id == t.lounge.id))
            ).scalars()
        }
        assert rows[a].status == "removed" and rows[b].status == "queued" and rows[b].pinned
        assert (await s.execute(select(func.count()).select_from(QueueVote))).scalar_one() == 0
        types = [
            e.type
            for e in (
                await s.execute(
                    select(QueueEvent)
                    .where(QueueEvent.lounge_id == t.lounge.id)
                    .order_by(QueueEvent.ts)
                )
            ).scalars()
        ]
    assert types.count("join") == 2 and types.count("reorder") == 4 and types.count("vote") == 1


async def test_a_room_is_rebuilt_from_the_database_after_a_restart(team, connect, gw, harness):
    from app.gateway.catalogue import TrackCatalogue
    from app.gateway.connection_manager import ConnectionManager
    from app.gateway.room_state import RoomRegistry
    from app.gateway.service import GatewayService
    from app.persistence.batch_writer import BatchWriter

    t = await team()
    host = await connect(t.lounge, t.host)
    guest = await connect(t.lounge, t.listeners[0])
    a = await add(host, "t_2003")
    await add(host, "t_2005")
    await guest.call("lounge.queue.vote", {"entryId": a})
    assert (
        await harness.client.post(f"/api/v1/lounges/{t.lounge.id}/start", headers=t.host.headers)
    ).status_code == 200
    await gw.writer.flush()

    sm = harness.app.state.sessionmaker
    reborn = GatewayService(
        settings=harness.settings,
        sessionmaker=sm,
        registry=RoomRegistry(sm),
        manager=ConnectionManager(),
        catalogue=TrackCatalogue(sm),
        writer=BatchWriter(sm),
        llm=None,
        clock=gw.clock,
        autotick=False,
    )
    assert await reborn.restore_live_rooms() == 1
    room = reborn.registry.get_loaded(t.lounge.id)
    assert [e.track_id for e in room.ordered_entries()] == ["t_2003", "t_2005"]
    assert room.entries[0].vote_count == 1 and room.status == "live"
    assert room.now.track_id == "t_2001"
