import asyncio
import uuid

from sqlalchemy import select

from app.auth.ratelimit import SlidingWindowLimiter
from app.db.models import ChatMessage, DjLounge, Interaction, LoungeParticipant, QueueEvent
from tests.gateway_harness import tick
from tests.integration.test_gateway_playback import start


async def rows(harness, model, *where):
    async with harness.app.state.sessionmaker() as s:  # type: ignore[attr-defined]
        return list((await s.execute(select(model).where(*where))).scalars())


def room_of(gw, t):
    return gw.registry.get_loaded(t.lounge.id)


async def live(team, connect, harness, who=("host", "guest")):
    t = await team()
    clients = {"host": await connect(t.lounge, t.host)}
    if "guest" in who:
        clients["guest"] = await connect(t.lounge, t.listeners[0])
    await start(harness, t)
    return t, clients


async def test_a_chat_message_reaches_everyone_with_its_mood_and_is_stored(
    team, connect, harness, gw
):
    t, c = await live(team, connect, harness)
    answer = await c["guest"].call("lounge.chat.send", {"body": "this track is fire 🔥"})
    assert answer["ok"] and answer["messageId"]
    for who in c.values():
        m = (await who.wait_for("lounge.chat.message"))["payload"]
        assert m["body"] == "this track is fire 🔥" and m["sentimentBucket"] == "positive"
        assert m["userId"] == t.listeners[0].id and m["messageId"] == answer["messageId"]
        assert m["displayName"]
    await gw.writer.flush()
    stored = await rows(harness, ChatMessage, ChatMessage.lounge_id == t.lounge.id)
    assert [(r.body, r.sentiment_bucket, r.msg_type) for r in stored] == [
        ("this track is fire 🔥", "positive", "chat")
    ]


async def test_markup_is_stripped_and_a_message_with_nothing_left_is_refused(
    team, connect, harness
):
    _, c = await live(team, connect, harness)
    ok = await c["guest"].call(
        "lounge.chat.send", {"body": "<b>hi</b> <script>alert(1)</script>there"}
    )
    assert ok["ok"]
    body = (await c["host"].wait_for("lounge.chat.message"))["payload"]["body"]
    assert "<" not in body and "alert" not in body and body.startswith("hi")
    empty = await c["guest"].call("lounge.chat.send", {"body": "<script>x</script>   "})
    assert not empty["ok"] and empty["code"] == "INVALID_PAYLOAD"


async def test_long_messages_are_cut_at_500_characters_and_absurd_ones_refused(
    team, connect, harness
):
    _, c = await live(team, connect, harness)
    assert (await c["guest"].call("lounge.chat.send", {"body": "a" * 900}))["ok"]
    body = (await c["host"].wait_for("lounge.chat.message"))["payload"]["body"]
    assert len(body) == 500
    too_big = await c["guest"].call("lounge.chat.send", {"body": "a" * 2001})
    assert not too_big["ok"] and too_big["code"] == "INVALID_PAYLOAD"


async def test_chat_is_limited_to_five_messages_in_five_seconds(team, connect, harness, gw, clock):
    gw.social.chat_limiter = SlidingWindowLimiter(5, 5.0, clock=clock.mono)
    _, c = await live(team, connect, harness)
    results = [
        (await c["guest"].call("lounge.chat.send", {"body": f"message {i}"}))["ok"]
        for i in range(6)
    ]
    assert results == [True] * 5 + [False]
    assert c["guest"].events("lounge.error")[-1]["payload"]["code"] == "RATE_LIMITED"
    clock.advance(6)
    assert (await c["guest"].call("lounge.chat.send", {"body": "back again"}))["ok"]


async def test_a_late_joiner_gets_the_recent_chat_in_the_snapshot(team, connect, harness):
    t, c = await live(team, connect, harness)
    for i in range(3):
        await c["guest"].call("lounge.chat.send", {"body": f"hello {i}"})
    late = await connect(t.lounge, t.listeners[1])
    chat = late.snapshot()["chat"]
    assert [m["body"] for m in chat] == ["hello 0", "hello 1", "hello 2"]


async def test_only_the_last_fifty_messages_are_kept_in_memory(team, connect, harness, gw):
    t, c = await live(team, connect, harness)
    for i in range(55):
        await c["guest"].call("lounge.chat.send", {"body": f"line {i}"})
    kept = [m["body"] for m in room_of(gw, t).chat]
    assert kept[0] == "line 5" and kept[-1] == "line 54" and len(kept) == 50
    await gw.writer.flush()
    assert len(await rows(harness, ChatMessage, ChatMessage.lounge_id == t.lounge.id)) == 55


async def test_typing_goes_to_everyone_else_not_back_to_the_typist(team, connect, harness):
    _, c = await live(team, connect, harness)
    await c["guest"].call("lounge.chat.typing", {"isTyping": True})
    seen = (await c["host"].wait_for("lounge.chat.typing"))["payload"]
    assert seen["isTyping"] is True and seen["displayName"]
    assert c["guest"].events("lounge.chat.typing") == []


async def test_a_reaction_toggles_and_counts(team, connect, harness):
    _, c = await live(team, connect, harness)
    sent = await c["guest"].call("lounge.chat.send", {"body": "drop incoming"})
    mid = sent["messageId"]
    on = await c["host"].call("lounge.chat.react", {"messageId": mid, "emoji": "🔥"})
    assert on["ok"] and on["on"] is True
    await c["guest"].call("lounge.chat.react", {"messageId": mid, "emoji": "🔥"})
    counts = [m["payload"]["count"] for m in c["host"].events("lounge.chat.reaction")]
    assert counts == [1, 2]
    off = await c["host"].call("lounge.chat.react", {"messageId": mid, "emoji": "🔥"})
    assert off["on"] is False
    assert c["host"].events("lounge.chat.reaction")[-1]["payload"]["count"] == 1


async def test_reactions_must_be_from_the_list_and_on_a_real_message(team, connect, harness):
    _, c = await live(team, connect, harness)
    mid = (await c["guest"].call("lounge.chat.send", {"body": "hello"}))["messageId"]
    bad_emoji = await c["host"].call("lounge.chat.react", {"messageId": mid, "emoji": "💩"})
    assert not bad_emoji["ok"] and bad_emoji["code"] == "INVALID_PAYLOAD"
    missing = await c["host"].call("lounge.chat.react", {"messageId": "nope", "emoji": "🔥"})
    assert not missing["ok"] and missing["code"] == "NOT_FOUND"


async def test_reactions_appear_in_the_snapshot_counts(team, connect, harness):
    t, c = await live(team, connect, harness)
    mid = (await c["guest"].call("lounge.chat.send", {"body": "hello"}))["messageId"]
    await c["host"].call("lounge.chat.react", {"messageId": mid, "emoji": "👏"})
    late = await connect(t.lounge, t.listeners[1])
    assert late.snapshot()["chat"][0]["reactions"] == {"👏": 1}


async def test_the_room_score_is_broadcast_every_two_seconds_with_a_sample_size(
    team, connect, harness, gw, clock
):
    t, c = await live(team, connect, harness)
    room = room_of(gw, t)
    await c["guest"].call("lounge.chat.send", {"body": "I love this, amazing"})
    clock.advance(2.5)
    await tick(gw, room)
    score = (await c["host"].wait_for("lounge.sentiment.score"))["payload"]
    assert score["rollingScore"] > 0.6 and score["sampleSize"] == 1
    assert score["windowSeconds"] == 60 and -1 <= score["trend"] <= 1
    before = len(c["host"].events("lounge.sentiment.score"))
    clock.advance(0.5)
    await tick(gw, room)
    assert len(c["host"].events("lounge.sentiment.score")) == before


async def test_a_burst_of_negative_chat_flips_a_happy_room_within_one_window(
    team, connect, harness, gw, clock
):
    gw.social.chat_limiter = SlidingWindowLimiter(1000, 5.0, clock=clock.mono)
    t, c = await live(team, connect, harness)
    room = room_of(gw, t)
    for _ in range(12):
        await c["guest"].call("lounge.chat.send", {"body": "this is great, love it"})
        clock.advance(5)
        await tick(gw, room)
    assert room.sentiment > 0.65
    for text in ("this is awful", "I hate this song", "so boring, skip it", "terrible mix") * 4:
        if room.sentiment < 0.4:
            break
        await c["guest"].call("lounge.chat.send", {"body": text})
        clock.advance(1)
        await tick(gw, room)
    assert room.sentiment < 0.4
    latest = c["host"].events("lounge.sentiment.score")[-1]["payload"]
    assert latest["rollingScore"] < 0.4 and latest["trend"] < 0


async def test_an_energy_vote_nudges_the_score_and_a_second_press_takes_it_back(
    team, connect, harness, gw, clock
):
    t, c = await live(team, connect, harness)
    room = room_of(gw, t)
    clock.advance(2.5)
    await tick(gw, room)
    neutral = room.sentiment
    up = await c["guest"].call("lounge.energy.vote", {"direction": "up"})
    assert up["energyVote"] == "up"
    clock.advance(2.5)
    await tick(gw, room)
    assert room.sentiment > neutral
    again = await c["guest"].call("lounge.energy.vote", {"direction": "up"})
    assert again["energyVote"] is None
    clock.advance(2.5)
    await tick(gw, room)
    assert abs(room.sentiment - neutral) < 1e-9
    await c["guest"].call("lounge.energy.vote", {"direction": "down"})
    late = await connect(t.lounge, t.listeners[0], session_id="second-tab")
    assert late.snapshot()["myEnergyVote"] == "down"


async def test_the_sentiment_log_is_sparse_not_one_row_per_broadcast(
    team, connect, harness, gw, clock
):
    t, c = await live(team, connect, harness)
    room = room_of(gw, t)
    for _ in range(30):
        clock.advance(2)
        await tick(gw, room)
    await gw.writer.flush()
    ticks = await rows(
        harness, QueueEvent, QueueEvent.lounge_id == t.lounge.id, QueueEvent.type == "sentimentTick"
    )
    broadcasts = len(c["host"].events("lounge.sentiment.score"))
    assert broadcasts >= 29 and 5 <= len(ticks) <= 7


async def test_the_chat_mood_changes_what_the_dj_picks_next(team, connect, harness, gw, clock):
    picks = {}
    gw.social.chat_limiter = SlidingWindowLimiter(1000, 5.0, clock=clock.mono)
    for mood, line in (("up", "this is amazing, love it, play more"), ("down", "this is awful")):
        t, c = await live(team, connect, harness)
        room = room_of(gw, t)
        remaining = room.now.duration_seconds - (clock.mono() - room.now.started_mono)
        clock.advance(remaining - 45)
        await tick(gw, room)
        for _ in range(8):
            await c["guest"].call("lounge.chat.send", {"body": line})
            clock.advance(1)
        clock.advance(2.5)
        await tick(gw, room)
        remaining = room.now.duration_seconds - (clock.mono() - room.now.started_mono)
        clock.advance(remaining - 19)
        await tick(gw, room)
        await gw.settle(room)
        assert room.decision is not None and room.decision.choice.found
        picks[mood] = (room.decision.choice.track.id, room.sentiment)
    assert picks["up"][1] > 0.6 > 0.4 > picks["down"][1]
    assert picks["up"][0] != picks["down"][0], picks


async def test_finishing_a_track_records_who_listened_liked_and_who_else_was_there(
    team, connect, harness, gw, clock
):
    t, c = await live(team, connect, harness)
    room = room_of(gw, t)
    second = await connect(t.lounge, t.listeners[1])
    await tick(gw, room)
    like = await c["guest"].call("lounge.track.like", {"trackId": "t_2001", "liked": True})
    assert like["ok"]
    for _ in range(40):
        clock.advance(6)
        await tick(gw, room)
        if room.now.track_id != "t_2001":
            break
    assert room.now.track_id != "t_2001"
    await gw.writer.flush()
    played = await rows(harness, Interaction, Interaction.lounge_id == t.lounge.id)
    by_user = {str(r.user_id): r for r in played}
    assert set(by_user) == {t.host.id, t.listeners[0].id, t.listeners[1].id}
    mine = by_user[t.listeners[0].id]
    assert mine.track_id == "t_2001" and mine.liked and mine.completed
    assert 150 <= mine.played_seconds <= 214
    assert {str(u) for u in mine.co_listened_with} == {t.host.id, t.listeners[1].id}
    assert not by_user[t.host.id].liked
    assert second is not None


async def test_someone_who_was_there_under_five_seconds_is_not_recorded(
    team, connect, harness, gw, clock
):
    t, _ = await live(team, connect, harness, who=("host",))
    room = room_of(gw, t)
    await tick(gw, room)
    remaining = room.now.duration_seconds - (clock.mono() - room.now.started_mono)
    clock.advance(remaining - 4)
    await tick(gw, room)
    await connect(t.lounge, t.listeners[2])
    await tick(gw, room)
    clock.advance(3)
    await tick(gw, room)
    clock.advance(1.5)
    await tick(gw, room)
    assert room.now.track_id != "t_2001"
    await gw.writer.flush()
    played = await rows(harness, Interaction, Interaction.lounge_id == t.lounge.id)
    assert {str(r.user_id) for r in played} == {t.host.id}


async def test_a_like_for_a_track_that_is_not_playing_is_refused(team, connect, harness):
    _, c = await live(team, connect, harness)
    stale = await c["guest"].call("lounge.track.like", {"trackId": "t_2002", "liked": True})
    assert not stale["ok"] and stale["code"] == "STALE"


async def test_only_the_host_may_moderate(team, connect, harness):
    t, c = await live(team, connect, harness)
    codj = await connect(t.lounge, t.codj)
    target = t.listeners[0].id
    for client in (c["guest"], codj):
        for event, payload in (
            ("lounge.mod.mute", {"userId": target, "muted": True}),
            ("lounge.mod.remove", {"userId": target}),
            ("lounge.mod.lock", {"locked": True}),
            ("lounge.mod.transfer_host", {"userId": target}),
            ("lounge.mod.set_co_dj", {"userId": target, "isCoDj": True}),
        ):
            answer = await client.call(event, payload)
            assert not answer["ok"] and answer["code"] == "FORBIDDEN", event


async def test_a_muted_person_cannot_chat_react_or_vote_energy_and_unmuting_restores_them(
    team, connect, harness, gw
):
    t, c = await live(team, connect, harness)
    mid = (await c["host"].call("lounge.chat.send", {"body": "welcome"}))["messageId"]
    assert (await c["host"].call("lounge.mod.mute", {"userId": t.listeners[0].id, "muted": True}))[
        "ok"
    ]
    for event, payload in (
        ("lounge.chat.send", {"body": "hello?"}),
        ("lounge.chat.react", {"messageId": mid, "emoji": "🔥"}),
        ("lounge.energy.vote", {"direction": "up"}),
    ):
        answer = await c["guest"].call(event, payload)
        assert not answer["ok"] and answer["code"] == "MUTED", event
    entry = (await c["host"].call("lounge.queue.add", {"trackId": "t_2003"}))["entryId"]
    assert (await c["guest"].call("lounge.queue.vote", {"entryId": entry}))["ok"]
    presence = [m["payload"] for m in c["guest"].events("lounge.presence.update")]
    assert presence[-1]["action"] == "muted" and presence[-1]["muted"] is True
    stored = await rows(
        harness,
        LoungeParticipant,
        LoungeParticipant.lounge_id == t.lounge.id,
        LoungeParticipant.user_id == uuid.UUID(t.listeners[0].id),
    )
    assert stored[0].muted is True
    await c["host"].call("lounge.mod.mute", {"userId": t.listeners[0].id, "muted": False})
    assert (await c["guest"].call("lounge.chat.send", {"body": "thanks"}))["ok"]


async def test_a_mute_survives_a_reconnect_after_the_person_left_the_room(
    team, connect, harness, gw, clock
):
    t, c = await live(team, connect, harness)
    await c["host"].call("lounge.mod.mute", {"userId": t.listeners[0].id, "muted": True})
    await c["guest"].close()
    clock.advance(40)
    await tick(gw, room_of(gw, t))
    assert t.listeners[0].id not in room_of(gw, t).participants
    back = await connect(t.lounge, t.listeners[0])
    answer = await back.call("lounge.chat.send", {"body": "am I muted"})
    assert not answer["ok"] and answer["code"] == "MUTED"


async def test_removing_someone_closes_their_socket_and_keeps_them_out(team, connect, harness):
    t, c = await live(team, connect, harness)
    answer = await c["host"].call("lounge.mod.remove", {"userId": t.listeners[0].id})
    assert answer["ok"]
    await asyncio.wait_for(c["guest"].task, timeout=2)
    assert c["guest"].closed is not None and c["guest"].closed[0] == 4403
    again = await connect(t.lounge, t.listeners[0])
    assert again.closed is not None and again.closed[0] == 4403
    stored = await rows(
        harness,
        LoungeParticipant,
        LoungeParticipant.lounge_id == t.lounge.id,
        LoungeParticipant.user_id == uuid.UUID(t.listeners[0].id),
    )
    assert stored[0].removed is True


async def test_the_host_cannot_moderate_themselves_or_a_missing_person(team, connect, harness):
    t, c = await live(team, connect, harness)
    me = await c["host"].call("lounge.mod.mute", {"userId": t.host.id, "muted": True})
    assert not me["ok"] and me["code"] == "FORBIDDEN"
    ghost = await c["host"].call("lounge.mod.remove", {"userId": str(uuid.uuid4())})
    assert not ghost["ok"] and ghost["code"] == "NOT_FOUND"


async def test_locking_the_lounge_is_saved_and_announced(team, connect, harness, gw, make_user):
    t, c = await live(team, connect, harness)
    assert (await c["host"].call("lounge.mod.lock", {"locked": True}))["ok"]
    update = (await c["guest"].wait_for("lounge.settings.update"))["payload"]
    assert update["locked"] is True
    async with harness.app.state.sessionmaker() as s:  # type: ignore[attr-defined]
        assert (await s.get(DjLounge, t.lounge.id)).locked is True
    newcomer = await make_user("late")
    refused = await harness.client.post(
        "/api/v1/lounges/join", json={"inviteCode": t.lounge.code}, headers=newcomer.headers
    )
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "LOUNGE_LOCKED"


async def test_making_someone_co_dj_lets_them_manage_the_queue(team, connect, harness):
    t, c = await live(team, connect, harness)
    refused = await c["guest"].call("lounge.queue.add", {"trackId": "t_2003"})
    assert not refused["ok"] and refused["code"] == "FORBIDDEN"
    assert (
        await c["host"].call("lounge.mod.set_co_dj", {"userId": t.listeners[0].id, "isCoDj": True})
    )["ok"]
    assert (await c["guest"].call("lounge.queue.add", {"trackId": "t_2003"}))["ok"]
    await c["host"].call("lounge.mod.set_co_dj", {"userId": t.listeners[0].id, "isCoDj": False})
    again = await c["guest"].call("lounge.queue.add", {"trackId": "t_2004"})
    assert not again["ok"] and again["code"] == "FORBIDDEN"


async def test_transferring_the_host_swaps_roles_and_is_saved(team, connect, harness, gw):
    t, c = await live(team, connect, harness)
    codj = await connect(t.lounge, t.codj)
    assert (await c["host"].call("lounge.mod.transfer_host", {"userId": t.codj.id}))["ok"]
    room = room_of(gw, t)
    assert room.host_id == t.codj.id
    assert room.participants[t.codj.id].role == "host"
    assert room.participants[t.host.id].role == "co_dj"
    await gw.settle(room)
    stored = await rows(harness, LoungeParticipant, LoungeParticipant.lounge_id == t.lounge.id)
    roles = {str(r.user_id): r.lounge_role for r in stored}
    assert roles[t.codj.id] == "host" and roles[t.host.id] == "co_dj"
    assert (await codj.call("lounge.mod.lock", {"locked": False}))["ok"]
    denied = await c["host"].call("lounge.mod.lock", {"locked": True})
    assert not denied["ok"] and denied["code"] == "FORBIDDEN"


async def test_moderation_is_written_to_the_event_log(team, connect, harness, gw):
    t, c = await live(team, connect, harness)
    await c["host"].call("lounge.mod.mute", {"userId": t.listeners[0].id, "muted": True})
    await c["host"].call("lounge.mod.lock", {"locked": True})
    await gw.writer.flush()
    logged = await rows(
        harness, QueueEvent, QueueEvent.lounge_id == t.lounge.id, QueueEvent.type == "moderation"
    )
    assert sorted(r.payload["action"] for r in logged) == ["lock", "mute"]
    assert all(str(r.user_id) == t.host.id for r in logged)
