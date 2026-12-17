from app.auth.ratelimit import SlidingWindowLimiter
from app.db.models import ChatMessage, QueueEvent
from tests.fakes import FakeLLM
from tests.integration.test_gateway_playback import start
from tests.integration.test_gateway_social import room_of, rows

QUESTION = "Where was the main arpeggio written?"
GOOD = {
    "answer": "On a train between two fictional cities.",
    "sourceEvents": ["evt_5542"],
    "confidence": "grounded",
}


async def live(team, connect, harness):
    t = await team()
    c = {"host": await connect(t.lounge, t.host), "a": await connect(t.lounge, t.listeners[0])}
    await start(harness, t)
    return t, c


async def test_a_question_is_answered_from_the_notes_and_everyone_sees_it(
    team, connect, harness, gw
):
    gw.llm = FakeLLM(GOOD)
    t, c = await live(team, connect, harness)
    sent = await c["a"].call("lounge.ai.ask", {"question": QUESTION})
    assert sent["ok"] and sent["questionId"]
    for who in c.values():
        answer = (await who.wait_for("lounge.ai.answer"))["payload"]
        assert answer["answer"] == "On a train between two fictional cities."
        assert answer["confidence"] == "grounded" and answer["generator"] == "claude"
        assert answer["sourceEvents"] == ["evt_5542"] and answer["question"] == QUESTION
        assert answer["askedBy"] == t.listeners[0].id and answer["questionId"] == sent["questionId"]
    assert "evt_5542" in gw.llm.calls[0]["user"]
    late = await connect(t.lounge, t.listeners[1])
    stored_in_chat = [m for m in late.snapshot()["chat"] if m["type"] == "ai_answer"]
    assert [m["body"] for m in stored_in_chat] == ["On a train between two fictional cities."]
    assert stored_in_chat[0]["sourceEvents"] == ["evt_5542"]


async def test_the_answer_is_stored_and_logged(team, connect, harness, gw):
    gw.llm = FakeLLM(GOOD)
    t, c = await live(team, connect, harness)
    await c["a"].call("lounge.ai.ask", {"question": QUESTION})
    await gw.writer.flush()
    stored = await rows(harness, ChatMessage, ChatMessage.msg_type == "ai_answer")
    assert len(stored) == 1 and list(stored[0].source_events) == ["evt_5542"]
    logged = await rows(
        harness, QueueEvent, QueueEvent.lounge_id == t.lounge.id, QueueEvent.type == "aiQuestion"
    )
    assert len(logged) == 1 and logged[0].payload["confidence"] == "grounded"
    assert str(logged[0].user_id) == t.listeners[0].id
    assert room_of(gw, t).questions_asked == 1


async def test_a_question_the_notes_cannot_answer_never_reaches_the_model(
    team, connect, harness, gw
):
    gw.llm = FakeLLM(GOOD)
    _, c = await live(team, connect, harness)
    await c["a"].call("lounge.ai.ask", {"question": "What is the capital of France?"})
    answer = (await c["host"].wait_for("lounge.ai.answer"))["payload"]
    assert answer["confidence"] == "no_data" and answer["sourceEvents"] == []
    assert answer["generator"] == "none" and "don't have notes" in answer["answer"]
    assert gw.llm.calls == []


async def test_without_a_credential_the_answer_comes_from_the_note_text(team, connect, harness, gw):
    gw.llm = None
    _, c = await live(team, connect, harness)
    await c["a"].call("lounge.ai.ask", {"question": QUESTION})
    answer = (await c["host"].wait_for("lounge.ai.answer"))["payload"]
    assert answer["generator"] == "template" and answer["confidence"] == "partial"
    assert "train between two fictional cities" in answer["answer"]
    assert answer["sourceEvents"] == ["evt_5542"]


async def test_only_the_last_few_played_tracks_are_in_scope(team, connect, harness, gw):
    gw.llm = FakeLLM(GOOD)
    t, c = await live(team, connect, harness)
    room_of(gw, t).history = ["t_2001", "t_2002", "t_2003", "t_2005", "t_2006", "t_2007"]
    await c["a"].call("lounge.ai.ask", {"question": QUESTION})
    answer = (await c["host"].wait_for("lounge.ai.answer"))["payload"]
    assert answer["confidence"] == "no_data"


async def test_markup_in_a_question_is_removed_and_long_ones_are_cut(team, connect, harness, gw):
    gw.llm = FakeLLM(GOOD)
    _, c = await live(team, connect, harness)
    await c["a"].call("lounge.ai.ask", {"question": f"<b>{QUESTION}</b><script>x()</script>"})
    answer = (await c["host"].wait_for("lounge.ai.answer"))["payload"]
    assert answer["question"] == QUESTION
    await c["a"].call("lounge.ai.ask", {"question": "long " * 150})
    assert len(c["host"].events("lounge.ai.answer")[-1]["payload"]["question"]) <= 300
    empty = await c["a"].call("lounge.ai.ask", {"question": "<i></i>  "})
    assert not empty["ok"] and empty["code"] == "INVALID_PAYLOAD"


async def test_five_questions_a_minute_for_each_person_over_both_routes(
    team, connect, harness, gw, clock
):
    gw.llm = None
    gw.ask.limiter = SlidingWindowLimiter(5, 60.0, clock=clock.mono)
    t, c = await live(team, connect, harness)
    results = []
    for i in range(3):
        results.append((await c["a"].call("lounge.ai.ask", {"question": f"tempo {i}?"}))["ok"])
    for i in range(2):
        r = await harness.client.post(
            f"/api/v1/lounges/{t.lounge.id}/ai/ask",
            json={"question": f"key {i}?"},
            headers=t.listeners[0].headers,
        )
        results.append(r.status_code == 200)
    assert results == [True] * 5
    over = await harness.client.post(
        f"/api/v1/lounges/{t.lounge.id}/ai/ask",
        json={"question": "one more?"},
        headers=t.listeners[0].headers,
    )
    assert over.status_code == 429 and over.json()["error"]["code"] == "RATE_LIMITED"
    other = await c["host"].call("lounge.ai.ask", {"question": "tempo?"})
    assert other["ok"]
    clock.advance(61)
    assert (await c["a"].call("lounge.ai.ask", {"question": "tempo again?"}))["ok"]


async def test_a_muted_person_cannot_ask(team, connect, harness, gw):
    t, c = await live(team, connect, harness)
    await c["host"].call("lounge.mod.mute", {"userId": t.listeners[0].id, "muted": True})
    answer = await c["a"].call("lounge.ai.ask", {"question": QUESTION})
    assert not answer["ok"] and answer["code"] == "MUTED"
    r = await harness.client.post(
        f"/api/v1/lounges/{t.lounge.id}/ai/ask",
        json={"question": QUESTION},
        headers=t.listeners[0].headers,
    )
    assert r.status_code == 403 and r.json()["error"]["code"] == "MUTED"


async def test_the_rest_endpoint_answers_and_tells_the_room(team, connect, harness, gw):
    gw.llm = FakeLLM(GOOD)
    t, c = await live(team, connect, harness)
    r = await harness.client.post(
        f"/api/v1/lounges/{t.lounge.id}/ai/ask",
        json={"question": QUESTION},
        headers=t.listeners[1].headers,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["answer"] == "On a train between two fictional cities."
    assert body["confidence"] == "grounded" and body["sourceEvents"] == ["evt_5542"]
    assert body["generator"] == "claude" and body["questionId"]
    seen = (await c["host"].wait_for("lounge.ai.answer"))["payload"]
    assert seen["questionId"] == body["questionId"]


async def test_the_rest_endpoint_validates_and_checks_who_is_asking(
    team, connect, harness, gw, make_user
):
    t = await team()
    url = f"/api/v1/lounges/{t.lounge.id}/ai/ask"
    not_live = await harness.client.post(
        url, json={"question": QUESTION}, headers=t.listeners[0].headers
    )
    assert not_live.status_code == 409 and not_live.json()["error"]["code"] == "LOUNGE_NOT_LIVE"
    await connect(t.lounge, t.host)
    await start(harness, t)
    too_long = await harness.client.post(
        url, json={"question": "x" * 301}, headers=t.listeners[0].headers
    )
    assert too_long.status_code == 422
    extra = await harness.client.post(
        url, json={"question": "hi?", "role": "host"}, headers=t.listeners[0].headers
    )
    assert extra.status_code == 422
    anonymous = await harness.client.post(url, json={"question": QUESTION})
    assert anonymous.status_code == 401
    stranger = await make_user("stranger")
    outsider = await harness.client.post(url, json={"question": QUESTION}, headers=stranger.headers)
    assert outsider.status_code == 403
