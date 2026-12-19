from decimal import Decimal

from sqlalchemy import func, select

from app.db.models import QueueEvent, SessionSummary
from app.services.analytics import fresh_summary
from tests.fakes import FakeLLM
from tests.gateway_harness import tick
from tests.integration.test_gateway_playback import add, start
from tests.integration.test_gateway_social import room_of, rows


async def run_session(team, connect, harness, gw, clock):
    gw.llm = FakeLLM(
        {"answer": "On a train.", "sourceEvents": ["evt_5542"], "confidence": "grounded"}
    )
    t = await team()
    c = {
        "host": await connect(t.lounge, t.host),
        "codj": await connect(t.lounge, t.codj),
        "a": await connect(t.lounge, t.listeners[0]),
        "b": await connect(t.lounge, t.listeners[1]),
    }
    await start(harness, t)
    room = room_of(gw, t)
    await add(c["host"], "t_2003")
    await c["a"].call("lounge.chat.send", {"body": "this is great, love it"})
    for _ in range(16):
        clock.advance(2)
        await tick(gw, room)
    await c["a"].call("lounge.ai.ask", {"question": "Where was the main arpeggio written?"})
    await c["a"].call("lounge.soundclash.submit", {"trackId": "t_2016"})
    opened = await c["codj"].call("lounge.soundclash.open", {})
    await c["a"].call(
        "lounge.soundclash.vote", {"battleId": opened["battleId"], "trackId": "t_2016"}
    )
    clock.advance(46)
    await tick(gw, room)
    remaining = room.now.duration_seconds - (clock.mono() - room.now.started_mono)
    clock.advance(remaining + 0.1)
    await tick(gw, room)
    await gw.settle(room)
    return t, c


async def test_the_summary_at_the_end_equals_a_fresh_calculation_from_the_log(
    team, connect, harness, gw, clock
):
    t, c = await run_session(team, connect, harness, gw, clock)
    ended = await harness.client.post(f"/api/v1/lounges/{t.lounge.id}/end", headers=t.host.headers)
    assert ended.status_code == 200, ended.text
    async with harness.app.state.sessionmaker() as s:
        stored = await s.get(SessionSummary, t.lounge.id)
        fresh = await fresh_summary(s, t.lounge.id)
        assert stored is not None
        assert stored.duration_seconds == fresh.duration_seconds
        assert stored.peak_concurrent == fresh.peak_concurrent
        assert stored.battles_held == fresh.battles_held
        assert stored.ai_questions == fresh.ai_questions
        assert stored.tracks_played == fresh.tracks_played
        assert stored.avg_sentiment == fresh.avg_sentiment
        assert stored.sentiment_timeline == fresh.sentiment_timeline

        async def count(kind):
            return await s.scalar(
                select(func.count())
                .select_from(QueueEvent)
                .where(QueueEvent.lounge_id == t.lounge.id, QueueEvent.type == kind)
            )

        assert stored.battles_held == await count("battleResolved") == 1
        assert stored.ai_questions == await count("aiQuestion") == 1
        assert stored.tracks_played == await count("segue") + 1 == 2
        ticks = await rows(
            harness,
            QueueEvent,
            QueueEvent.lounge_id == t.lounge.id,
            QueueEvent.type == "sentimentTick",
        )
        assert len(ticks) == len(stored.sentiment_timeline) >= 3
        scores = [Decimal(str(x.payload["score"])) for x in ticks]
        assert stored.avg_sentiment == (sum(scores) / len(scores)).quantize(Decimal("0.001"))
        assert stored.peak_concurrent == 4


async def test_duration_is_the_gap_between_the_session_start_and_end_events(
    team, connect, harness, gw, clock
):
    t, _ = await run_session(team, connect, harness, gw, clock)
    started = clock.wall_ms()
    await harness.client.post(f"/api/v1/lounges/{t.lounge.id}/end", headers=t.host.headers)
    async with harness.app.state.sessionmaker() as s:
        marks = {
            e.payload["action"]: e.ts
            for e in (
                await s.execute(
                    select(QueueEvent).where(
                        QueueEvent.lounge_id == t.lounge.id, QueueEvent.type == "session"
                    )
                )
            ).scalars()
        }
        stored = await s.get(SessionSummary, t.lounge.id)
    assert marks["end"] == started
    assert stored.duration_seconds == (marks["end"] - marks["start"]) // 1000 >= 80


async def test_the_analytics_endpoint_returns_the_same_figures(team, connect, harness, gw, clock):
    t, _ = await run_session(team, connect, harness, gw, clock)
    url = f"/api/v1/analytics/lounges/{t.lounge.id}"
    live = await harness.client.get(url, headers=t.listeners[0].headers)
    assert live.status_code == 200
    body = live.json()
    assert body["status"] == "live" and body["battlesHeld"] == 1 and body["aiQuestions"] == 1
    assert body["tracksPlayed"] == 2 and body["peakConcurrent"] == 4
    assert body["sentimentTimeline"][0].keys() == {"ts", "score", "sampleSize"}
    await harness.client.post(f"/api/v1/lounges/{t.lounge.id}/end", headers=t.host.headers)
    done = (await harness.client.get(url, headers=t.listeners[0].headers)).json()
    assert done["status"] == "ended"
    assert {
        k: done[k] for k in ("battlesHeld", "aiQuestions", "tracksPlayed", "peakConcurrent")
    } == {k: body[k] for k in ("battlesHeld", "aiQuestions", "tracksPlayed", "peakConcurrent")}
    assert done["durationSeconds"] >= body["durationSeconds"]


async def test_only_people_in_the_lounge_may_read_its_analytics(team, connect, harness, make_user):
    t = await team()
    url = f"/api/v1/analytics/lounges/{t.lounge.id}"
    outsider = await make_user("outsider")
    assert (await harness.client.get(url, headers=outsider.headers)).status_code == 403
    assert (await harness.client.get(url)).status_code == 401
    admin = await make_user("boss", admin=True)
    assert (await harness.client.get(url, headers=admin.headers)).status_code == 200
    assert (await harness.client.get(url, headers=t.listeners[0].headers)).status_code == 200


async def test_chat_history_pages_back_newest_first(team, connect, harness, gw, clock):
    t = await team()
    host = await connect(t.lounge, t.host)
    await start(harness, t)
    for i in range(7):
        await host.call("lounge.chat.send", {"body": f"message {i}"})
        clock.advance(1)
    url = f"/api/v1/lounges/{t.lounge.id}/chat"
    first = (await harness.client.get(url, params={"limit": 3}, headers=t.host.headers)).json()
    assert [m["body"] for m in first["items"]] == ["message 6", "message 5", "message 4"]
    assert first["hasMore"] is True
    second = (
        await harness.client.get(
            url,
            params={"limit": 3, "before": first["items"][-1]["messageId"]},
            headers=t.host.headers,
        )
    ).json()
    assert [m["body"] for m in second["items"]] == ["message 3", "message 2", "message 1"]
    last = (
        await harness.client.get(
            url,
            params={"limit": 3, "before": second["items"][-1]["messageId"]},
            headers=t.host.headers,
        )
    ).json()
    assert [m["body"] for m in last["items"]] == ["message 0"] and last["hasMore"] is False
    assert first["items"][0]["displayName"] and first["items"][0]["type"] == "chat"


async def test_chat_history_rejects_bad_cursors_and_strangers(team, connect, harness, make_user):
    t = await team()
    url = f"/api/v1/lounges/{t.lounge.id}/chat"
    bad = await harness.client.get(url, params={"before": "nope"}, headers=t.host.headers)
    assert bad.status_code == 422
    huge = await harness.client.get(url, params={"limit": 500}, headers=t.host.headers)
    assert huge.status_code == 422
    outsider = await make_user("outsider")
    assert (await harness.client.get(url, headers=outsider.headers)).status_code == 403


async def test_the_summary_lists_the_tracks_that_were_played_in_order(
    team, connect, harness, gw, clock
):
    t, _ = await run_session(team, connect, harness, gw, clock)
    url = f"/api/v1/analytics/lounges/{t.lounge.id}"
    body = (await harness.client.get(url, headers=t.listeners[0].headers)).json()
    ids = [item["trackId"] for item in body["tracks"]]
    assert len(ids) == body["tracksPlayed"] == 2
    assert ids[0] == "t_2001"
    assert set(body["tracks"][0]) >= {"trackId", "title", "artist", "acoustic", "audioAssetUrl"}
    await harness.client.post(f"/api/v1/lounges/{t.lounge.id}/end", headers=t.host.headers)
    done = (await harness.client.get(url, headers=t.listeners[0].headers)).json()
    assert [item["trackId"] for item in done["tracks"]] == ids


async def test_a_lounge_that_never_started_has_no_tracks_played(team, harness):
    t = await team()
    body = (
        await harness.client.get(
            f"/api/v1/analytics/lounges/{t.lounge.id}", headers=t.listeners[0].headers
        )
    ).json()
    assert body["tracks"] == [] and body["tracksPlayed"] == 0


def test_played_track_ids_start_with_the_seed_and_follow_the_segues():
    from app.services.analytics import EventRow, played_track_ids

    events = [
        EventRow("session", 1, {"action": "start"}),
        EventRow("segue", 100, {"toTrackId": "t_2"}),
        EventRow("segue", 200, {"toTrackId": "t_3"}),
        EventRow("join", 150, {"participantCount": 2}),
    ]
    assert played_track_ids(events, "t_1") == ["t_1", "t_2", "t_3"]
    assert played_track_ids(events, None) == []
    assert played_track_ids([EventRow("join", 1, {})], "t_1") == []
