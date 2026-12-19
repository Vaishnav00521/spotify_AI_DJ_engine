from decimal import Decimal

from sqlalchemy import func, select

from app.ai_dj.camelot import KeyRelation, relation
from app.ai_dj.matcher import bpm_check
from app.db.models import Interaction, Track
from tests.integration.test_gateway_social import live

TRACKS = "/api/v1/tracks"
USERS = "/api/v1/users"
LOUNGES = "/api/v1/lounges"


async def test_a_like_is_stored_once_and_shows_in_my_likes_newest_first(
    client, make_user, catalogue, harness
):
    me = await make_user()
    for track in ("t_2001", "t_2003"):
        r = await client.put(f"{TRACKS}/{track}/like", headers=me.headers)
        assert r.status_code == 200 and r.json() == {"trackId": track, "liked": True}
    again = await client.put(f"{TRACKS}/t_2001/like", headers=me.headers)
    assert again.json()["liked"] is True
    async with harness.app.state.sessionmaker() as s:
        count = (
            await s.execute(
                select(func.count()).select_from(Interaction).where(Interaction.user_id == me.id)
            )
        ).scalar_one()
    assert count == 2
    listed = (await client.get(f"{USERS}/me/likes", headers=me.headers)).json()
    assert [t["trackId"] for t in listed["items"]] == ["t_2003", "t_2001"]
    assert set(listed["items"][0]) >= {"trackId", "title", "artist", "acoustic", "audioAssetUrl"}


async def test_unliking_removes_it_and_is_safe_to_repeat(client, make_user, catalogue):
    me = await make_user()
    await client.put(f"{TRACKS}/t_2001/like", headers=me.headers)
    gone = await client.delete(f"{TRACKS}/t_2001/like", headers=me.headers)
    assert gone.json() == {"trackId": "t_2001", "liked": False}
    again = await client.delete(f"{TRACKS}/t_2001/like", headers=me.headers)
    assert again.status_code == 200
    assert (await client.get(f"{USERS}/me/likes", headers=me.headers)).json()["items"] == []
    await client.put(f"{TRACKS}/t_2001/like", headers=me.headers)
    liked = (await client.get(f"{USERS}/me/likes", headers=me.headers)).json()["items"]
    assert [t["trackId"] for t in liked] == ["t_2001"]


async def test_likes_belong_to_one_person_only(client, make_user, catalogue):
    a, b = await make_user("a"), await make_user("b")
    await client.put(f"{TRACKS}/t_2001/like", headers=a.headers)
    assert (await client.get(f"{USERS}/me/likes", headers=b.headers)).json()["items"] == []
    await client.put(f"{TRACKS}/t_2001/like", headers=b.headers)
    await client.delete(f"{TRACKS}/t_2001/like", headers=a.headers)
    mine = (await client.get(f"{USERS}/me/likes", headers=b.headers)).json()["items"]
    assert [t["trackId"] for t in mine] == ["t_2001"]


async def test_liking_an_unknown_track_is_a_404_and_signed_out_is_a_401(
    client, make_user, catalogue
):
    me = await make_user()
    r = await client.put(f"{TRACKS}/t_9999/like", headers=me.headers)
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
    for method, path in (
        ("PUT", f"{TRACKS}/t_2001/like"),
        ("DELETE", f"{TRACKS}/t_2001/like"),
        ("GET", f"{USERS}/me/likes"),
        ("GET", f"{TRACKS}/t_2001/compatible"),
        ("PATCH", f"{USERS}/me"),
    ):
        assert (await client.request(method, path)).status_code == 401, (method, path)


async def test_compatible_tracks_all_pass_the_matchers_own_rules(
    client, make_user, catalogue, harness
):
    me = await make_user()
    body = (await client.get(f"{TRACKS}/t_2001/compatible", headers=me.headers)).json()
    assert body["tolerancePct"] == 8
    assert body["items"], "the seed catalogue has tracks that fit Night Drive"
    async with harness.app.state.sessionmaker() as s:
        current = await s.get(Track, "t_2001")
        for item in body["items"]:
            other = await s.get(Track, item["trackId"])
            assert item["trackId"] != "t_2001"
            assert relation(current.camelot_key, other.camelot_key) is not KeyRelation.CLASH
            assert bpm_check(current.bpm, other.bpm, Decimal(8)).valid
            assert item["keyRelation"] in ("identical", "adjacent", "relative")
            assert item["bpmRelation"] in ("same", "half_time", "double_time")


async def test_compatible_tracks_leave_out_every_track_that_breaks_a_rule(
    client, make_user, catalogue, harness
):
    me = await make_user()
    body = (await client.get(f"{TRACKS}/t_2001/compatible?limit=50", headers=me.headers)).json()
    returned = {i["trackId"] for i in body["items"]}
    async with harness.app.state.sessionmaker() as s:
        current = await s.get(Track, "t_2001")
        everyone = (await s.execute(select(Track).where(Track.id != "t_2001"))).scalars().all()
        expected = {
            t.id
            for t in everyone
            if relation(current.camelot_key, t.camelot_key) is not KeyRelation.CLASH
            and bpm_check(current.bpm, t.bpm, Decimal(8)).valid
        }
    assert returned == expected


async def test_a_tighter_tolerance_gives_a_subset_and_never_goes_past_eight(
    client, make_user, catalogue
):
    me = await make_user()
    wide = {
        i["trackId"]
        for i in (
            await client.get(f"{TRACKS}/t_2001/compatible?limit=50", headers=me.headers)
        ).json()["items"]
    }
    tight = (
        await client.get(f"{TRACKS}/t_2001/compatible?limit=50&tolerancePct=2", headers=me.headers)
    ).json()
    assert {i["trackId"] for i in tight["items"]} <= wide
    assert all(i["bpmDeltaPct"] <= 2 or i["bpmRelation"] != "same" for i in tight["items"])
    for bad in (0, 9, 20, -1):
        r = await client.get(f"{TRACKS}/t_2001/compatible?tolerancePct={bad}", headers=me.headers)
        assert r.status_code == 422, bad


async def test_compatible_tracks_put_the_same_key_first_and_respect_the_limit(
    client, make_user, catalogue
):
    me = await make_user()
    body = (await client.get(f"{TRACKS}/t_2001/compatible?limit=50", headers=me.headers)).json()
    order = [i["keyRelation"] == "identical" for i in body["items"]]
    assert order == sorted(order, reverse=True)
    small = (await client.get(f"{TRACKS}/t_2001/compatible?limit=2", headers=me.headers)).json()
    assert len(small["items"]) <= 2
    assert (
        await client.get(f"{TRACKS}/t_2001/compatible?limit=0", headers=me.headers)
    ).status_code == 422
    assert (await client.get(f"{TRACKS}/t_9999/compatible", headers=me.headers)).status_code == 404


async def test_a_person_can_change_their_display_name(client, make_user):
    me = await make_user()
    r = await client.patch(f"{USERS}/me", json={"displayName": "  Robin  Lee "}, headers=me.headers)
    assert r.status_code == 200 and r.json()["displayName"] == "Robin Lee"
    again = (await client.get(f"{USERS}/me", headers=me.headers)).json()
    assert again["displayName"] == "Robin Lee" and again["email"] == me.email


async def test_a_bad_display_name_is_refused_and_nothing_else_can_be_changed(client, make_user):
    me = await make_user()
    before = (await client.get(f"{USERS}/me", headers=me.headers)).json()
    for body in ({"displayName": ""}, {"displayName": "   "}, {"displayName": "x" * 41}, {}):
        r = await client.patch(f"{USERS}/me", json=body, headers=me.headers)
        assert r.status_code == 422, body
    for body in ({"displayName": "ok", "role": "admin"}, {"displayName": "ok", "email": "a@b.co"}):
        r = await client.patch(f"{USERS}/me", json=body, headers=me.headers)
        assert r.status_code == 422, body
    after = (await client.get(f"{USERS}/me", headers=me.headers)).json()
    assert after["displayName"] == before["displayName"] and after["role"] == before["role"]


async def test_markup_in_a_display_name_is_stripped(client, make_user):
    me = await make_user()
    r = await client.patch(
        f"{USERS}/me", json={"displayName": "<b>Sam</b><script>x</script>"}, headers=me.headers
    )
    assert r.status_code == 200 and "<" not in r.json()["displayName"]


async def test_host_settings_reach_a_running_room_and_everyone_is_told(team, connect, harness, gw):
    t, c = await live(team, connect, harness)
    r = await harness.client.patch(
        f"{LOUNGES}/{t.lounge.id}/settings",
        json={
            "bpmTolerancePct": 3,
            "aiVerbosity": "chatty",
            "soundclashEnabled": False,
            "segueApprovalRequired": True,
            "maxParticipants": 12,
        },
        headers=t.host.headers,
    )
    assert r.status_code == 200, r.text
    for who in c.values():
        payload = (await who.wait_for("lounge.settings.update"))["payload"]
        assert payload["bpmTolerancePct"] == 3
        assert payload["aiVerbosity"] == "chatty"
        assert payload["soundclashEnabled"] is False
        assert payload["segueApprovalRequired"] is True
    room = gw.registry.get_loaded(t.lounge.id)
    assert room.settings.bpm_tolerance_pct == 3
    assert room.settings.max_participants == 12
    assert room.settings.locked is False


async def test_a_listener_cannot_change_settings_and_the_room_keeps_its_own(
    team, connect, harness, gw
):
    t, c = await live(team, connect, harness)
    before = gw.registry.get_loaded(t.lounge.id).settings.bpm_tolerance_pct
    r = await harness.client.patch(
        f"{LOUNGES}/{t.lounge.id}/settings",
        json={"bpmTolerancePct": 1},
        headers=t.listeners[0].headers,
    )
    assert r.status_code == 403
    assert gw.registry.get_loaded(t.lounge.id).settings.bpm_tolerance_pct == before


async def test_a_refused_setting_changes_nothing_in_the_room(team, connect, harness, gw):
    t, c = await live(team, connect, harness)
    before = gw.registry.get_loaded(t.lounge.id).settings.bpm_tolerance_pct
    r = await harness.client.patch(
        f"{LOUNGES}/{t.lounge.id}/settings", json={"bpmTolerancePct": 9}, headers=t.host.headers
    )
    assert r.status_code == 422
    assert gw.registry.get_loaded(t.lounge.id).settings.bpm_tolerance_pct == before


async def test_changing_settings_on_a_lounge_that_is_not_running_just_saves_them(
    client, make_lounge
):
    lounge = await make_lounge()
    r = await client.patch(
        f"{LOUNGES}/{lounge.id}/settings", json={"bpmTolerancePct": 4}, headers=lounge.host.headers
    )
    assert r.status_code == 200 and r.json()["bpmTolerancePct"] == 4
