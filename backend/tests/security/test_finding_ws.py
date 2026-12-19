from __future__ import annotations

import asyncio
import uuid

import pytest

from app.gateway.catalogue import TrackCatalogue
from app.gateway.connection_manager import ConnectionManager
from app.gateway.events import BadMessage, parse_message
from app.gateway.room_state import RoomRegistry
from app.gateway.service import GatewayService
from app.persistence.batch_writer import BatchWriter
from tests.integration.test_gateway_playback import start


@pytest.fixture
async def gw(harness, clock):
    sm = harness.app.state.sessionmaker
    settings = harness.settings.model_copy(update={"rate_limit_enabled": True})
    service = GatewayService(
        settings=settings,
        sessionmaker=sm,
        registry=RoomRegistry(sm),
        manager=ConnectionManager(settings.ws_queue_limit),
        catalogue=TrackCatalogue(sm),
        writer=BatchWriter(sm),
        llm=None,
        clock=clock,
        autotick=False,
    )
    harness.app.state.gateway = service
    yield service
    await service.shutdown()


async def flood(client, event, payloads, wait=6.0):
    cids = []
    for start_at in range(0, len(payloads), 10):
        cids += [client.send(event, p) for p in payloads[start_at : start_at + 10]]
        await asyncio.sleep(0.005)
    deadline = asyncio.get_running_loop().time() + wait
    answers: dict[str, dict] = {}
    while len(answers) < len(cids) and asyncio.get_running_loop().time() < deadline:
        for m in client.socket.sent:
            cid = m["payload"].get("clientMsgId")
            if m["event"] in ("lounge.ack", "lounge.error") and cid in cids:
                answers[cid] = m
        await asyncio.sleep(0.02)
    return [answers[c] for c in cids if c in answers]


def limited(answers) -> int:
    return sum(
        1
        for m in answers
        if m["event"] == "lounge.error" and m["payload"]["code"] == "RATE_LIMITED"
    )


async def test_sec002_a_ping_flood_is_rate_limited(team, connect, harness):
    t = await team()
    await start(harness, t)
    host = await connect(t.lounge, t.host)
    guest = await connect(t.lounge, t.listeners[0])
    payloads = [{"clientSentAt": i, "rttMs": 50 if i % 2 else 500} for i in range(300)]
    answers = await flood(guest, "lounge.sync.ping", payloads)
    await asyncio.sleep(0.3)
    quality_updates = [
        m for m in host.events("lounge.presence.update") if m["payload"]["action"] == "quality"
    ]
    assert len(answers) == 300
    assert limited(answers) > 0, (
        f"no ping was refused; host received {len(quality_updates)} broadcasts"
    )
    assert len(quality_updates) < 100


@pytest.mark.parametrize(
    ("event", "payload"),
    [
        ("lounge.track.like", {"trackId": "t_2001", "liked": True}),
        ("lounge.queue.remove", {"entryId": "e_none"}),
        ("lounge.queue.promote", {"entryId": "e_none"}),
        ("lounge.soundclash.force_resolve", {"battleId": "b_none"}),
    ],
)
async def test_sec002_other_unthrottled_events_are_rate_limited(
    team, connect, harness, event, payload
):
    t = await team()
    await start(harness, t)
    codj = await connect(t.lounge, t.codj)
    answers = await flood(codj, event, [payload] * 300)
    assert len(answers) == 300
    assert limited(answers) > 0


async def test_sec003_one_user_cannot_hold_an_unbounded_number_of_sockets(team, connect, harness):
    t = await team()
    await start(harness, t)
    sockets = [
        await connect(t.lounge, t.listeners[0], session_id=uuid.uuid4().hex) for _ in range(40)
    ]
    refused = [s for s in sockets if s.closed is not None and s.closed[0] != 4000]
    assert refused, "all 40 simultaneous sockets from one account were accepted"


def test_sec003_a_deeply_nested_frame_is_a_clean_rejection():
    with pytest.raises(BadMessage):
        parse_message("[" * 16_000)
    with pytest.raises(BadMessage):
        parse_message('{"event":"lounge.sync.ping","payload":' + "[" * 8_000 + "]" * 8_000 + "}")


async def test_sec003_a_deeply_nested_frame_does_not_log_a_crash(team, connect, harness):
    import structlog

    t = await team()
    await start(harness, t)
    guest = await connect(t.lounge, t.listeners[0])
    with structlog.testing.capture_logs() as logs:
        guest.send_raw("[" * 16_000)
        await asyncio.sleep(0.2)
    assert not [e for e in logs if e.get("event") == "handler_failed"]
    assert [m["payload"]["code"] for m in guest.events("lounge.error")] == ["INVALID_PAYLOAD"]


async def test_sec013_a_token_in_the_query_string_is_not_accepted(team, connect):
    t = await team()
    sock = await connect(t.lounge, t.host, via="query")
    assert sock.closed and sock.closed[0] == 4401
