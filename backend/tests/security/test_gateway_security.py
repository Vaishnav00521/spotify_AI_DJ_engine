from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from app.db.models import DjLounge
from tests.integration.test_gateway_playback import start
from tests.security.test_authentication import forged


async def live(team, connect, harness):
    t = await team()
    await start(harness, t)
    return t


async def test_a_forged_or_expired_token_is_closed_with_4401(team, connect, harness):
    t = await team()
    past = int((datetime.now(UTC) - timedelta(minutes=1)).timestamp())
    for token in (
        forged(harness.settings, t.host.token, key="wrong-secret-" + "q" * 40),
        forged(harness.settings, t.host.token, exp=past),
        forged(harness.settings, t.host.token, key="", alg="none"),
        "",
        "not-a-jwt",
    ):
        who = type("A", (), {"token": token, "id": ""})()
        sock = await connect(t.lounge, who)
        assert sock.closed and sock.closed[0] == 4401, token[:12]


async def test_a_foreign_origin_is_closed_but_the_frontend_origin_is_accepted(team, connect):
    t = await team()
    bad = await connect(t.lounge, t.host, origin="https://evil.example")
    assert bad.closed and bad.closed[0] == 4403
    good = await connect(t.lounge, t.host, origin="http://localhost:5173")
    assert good.closed is None and good.events("lounge.state.snapshot")


async def test_a_malformed_session_id_is_refused(team, connect):
    t = await team()
    for sid in ("short", "has space in it!!", "x" * 65, "../../etc/passwd"):
        sock = await connect(t.lounge, t.host, session_id=sid)
        assert sock.closed and sock.closed[0] == 1008, sid


async def test_a_full_lounge_closes_with_4409(team, connect, harness):
    t = await team()
    async with harness.app.state.sessionmaker() as s:
        await s.execute(
            update(DjLounge).where(DjLounge.id == t.lounge.id).values(max_participants=2)
        )
        await s.commit()
    await connect(t.lounge, t.host)
    await connect(t.lounge, t.codj)
    third = await connect(t.lounge, t.listeners[0])
    assert third.closed and third.closed[0] == 4409


async def test_another_users_session_id_gives_no_access_to_their_session(team, connect, harness):
    t = await live(team, connect, harness)
    shared = uuid.uuid4().hex
    a = await connect(t.lounge, t.listeners[0], session_id=shared)
    b = await connect(t.lounge, t.listeners[1], session_id=shared)
    await asyncio.sleep(0.1)
    assert a.closed is None and b.closed is None
    host = await connect(t.lounge, t.host)
    await host.call("lounge.chat.send", {"body": "ping both"})
    await a.wait_for("lounge.chat.message")
    await b.wait_for("lounge.chat.message")
    answer = await b.call("lounge.queue.add", {"trackId": "t_2002"})
    assert not answer["ok"] and answer["code"] == "FORBIDDEN"
    room = harness.app.state.gateway.registry.get_loaded(t.lounge.id)
    assert room.participants[t.listeners[0].id].role == "listener"


async def test_one_person_on_two_sockets_still_has_one_vote(team, connect, harness):
    t = await live(team, connect, harness)
    codj = await connect(t.lounge, t.codj)
    entry = (await codj.call("lounge.queue.add", {"trackId": "t_2002"}))["entryId"]
    one = await connect(t.lounge, t.listeners[0])
    two = await connect(t.lounge, t.listeners[0])
    assert (await one.call("lounge.queue.vote", {"entryId": entry}))["voted"] is True
    assert (await two.call("lounge.queue.vote", {"entryId": entry}))["voted"] is False
    room = harness.app.state.gateway.registry.get_loaded(t.lounge.id)
    votes = [len(e.voters) for e in room.entries if e.entry_id == entry]
    assert votes == [0]


async def test_a_replayed_client_message_id_is_not_applied_twice(team, connect, harness):
    t = await live(team, connect, harness)
    guest = await connect(t.lounge, t.listeners[0])
    cid = "replay-0001"
    for _ in range(3):
        guest.send("lounge.chat.send", {"body": "once only"}, cid=cid)
    await asyncio.sleep(0.3)
    bodies = [m["payload"]["body"] for m in guest.events("lounge.chat.message")]
    assert bodies == ["once only"]
    acks = [m for m in guest.events("lounge.ack") if m["payload"]["clientMsgId"] == cid]
    assert len(acks) == 3 and sum(bool(a["payload"].get("duplicate")) for a in acks) == 2


async def test_garbage_frames_do_not_crash_the_handler_or_the_room(team, connect, harness):
    t = await live(team, connect, harness)
    guest = await connect(t.lounge, t.listeners[0])
    frames = [
        "{not json",
        "[1, 2, 3]",
        '"just a string"',
        "null",
        "42",
        json.dumps({"event": "lounge.nope", "payload": {}}),
        json.dumps({"event": "lounge.chat.send", "payload": {"body": 5}}),
        json.dumps({"event": "lounge.chat.send", "payload": {"body": "x", "extra": 1}}),
        json.dumps({"event": "lounge.chat.send", "payload": [], "clientMsgId": "x" * 200}),
        json.dumps(
            {"event": "lounge.queue.add", "payload": {"trackId": "t_2002; DROP TABLE users"}}
        ),
        "x" * 40_000,
    ]
    for raw in frames:
        guest.send_raw(raw)
    await asyncio.sleep(0.4)
    errors = [m["payload"]["code"] for m in guest.events("lounge.error")]
    assert len(errors) == len(frames) and "INTERNAL" not in errors
    assert guest.closed is None
    assert (await guest.call("lounge.chat.send", {"body": "still alive"}))["ok"]


async def test_a_muted_user_cannot_chat_react_or_ask(team, connect, harness):
    t = await live(team, connect, harness)
    host = await connect(t.lounge, t.host)
    guest = await connect(t.lounge, t.listeners[0])
    assert (await host.call("lounge.mod.mute", {"userId": t.listeners[0].id, "muted": True}))["ok"]
    for event, payload in [
        ("lounge.chat.send", {"body": "hi"}),
        ("lounge.ai.ask", {"question": "what is the tempo"}),
        ("lounge.energy.vote", {"direction": "up"}),
    ]:
        answer = await guest.call(event, payload)
        assert not answer["ok"] and answer["code"] == "MUTED", event


async def test_an_expired_token_stops_a_live_socket_until_it_is_refreshed(
    team, connect, harness, gw, clock
):
    t = await live(team, connect, harness)
    guest = await connect(t.lounge, t.listeners[0])
    clock.advance(16 * 60)
    answer = await guest.call("lounge.chat.send", {"body": "late"})
    assert not answer["ok"] and answer["code"] == "TOKEN_EXPIRED"
    ping = await guest.call("lounge.sync.ping", {"clientSentAt": 1})
    assert ping["ok"]


async def test_a_refresh_with_someone_elses_token_is_refused(team, connect, harness):
    t = await live(team, connect, harness)
    guest = await connect(t.lounge, t.listeners[0])
    answer = await guest.call("lounge.auth.refresh", {"accessToken": t.host.token})
    assert not answer["ok"] and answer["code"] == "FORBIDDEN"


async def test_a_battle_vote_for_a_missing_battle_is_refused(team, connect, harness):
    t = await live(team, connect, harness)
    guest = await connect(t.lounge, t.listeners[0])
    answer = await guest.call(
        "lounge.soundclash.vote", {"battleId": "b_missing", "trackId": "t_2002"}
    )
    assert not answer["ok"] and answer["code"] in {"BATTLE_CLOSED", "STALE"}


async def test_a_listener_cannot_open_or_extend_a_battle(team, connect, harness):
    t = await live(team, connect, harness)
    guest = await connect(t.lounge, t.listeners[0])
    for event, payload in [
        ("lounge.soundclash.open", {"durationSeconds": 300}),
        ("lounge.soundclash.force_resolve", {"battleId": "b"}),
        ("lounge.soundclash.tiebreak", {"battleId": "b", "trackId": "t_2002"}),
    ]:
        answer = await guest.call(event, payload)
        assert not answer["ok"] and answer["code"] == "FORBIDDEN", event


async def test_chat_markup_is_stripped_before_it_is_stored_or_broadcast(team, connect, harness):
    t = await live(team, connect, harness)
    host = await connect(t.lounge, t.host)
    guest = await connect(t.lounge, t.listeners[0])
    await guest.call(
        "lounge.chat.send", {"body": "<img src=x onerror=alert(1)>hello<script>x</script>"}
    )
    body = (await host.wait_for("lounge.chat.message"))["payload"]["body"]
    assert "<" not in body and "onerror" not in body and body.startswith("hello")
