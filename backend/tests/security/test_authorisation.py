from __future__ import annotations

import uuid

import pytest

from tests.integration.conftest import join, set_lounge_role
from tests.integration.test_gateway_playback import start


async def two_lounges(make_lounge):
    return await make_lounge(), await make_lounge()


async def test_a_host_of_one_lounge_has_no_power_over_another(client, make_lounge):
    a, b = await two_lounges(make_lounge)
    for method, path in [
        ("GET", f"/lounges/{b.id}"),
        ("GET", f"/lounges/{b.id}/queue"),
        ("GET", f"/lounges/{b.id}/chat"),
        ("GET", f"/analytics/lounges/{b.id}"),
        ("PATCH", f"/lounges/{b.id}/settings"),
        ("POST", f"/lounges/{b.id}/start"),
        ("POST", f"/lounges/{b.id}/end"),
        ("POST", f"/lounges/{b.id}/ai/segue"),
        ("POST", f"/lounges/{b.id}/ai/ask"),
    ]:
        r = await client.request(method, f"/api/v1{path}", json={}, headers=a.host.headers)
        assert r.status_code == 403, (method, path, r.text)
        assert r.json()["error"]["code"] == "NOT_A_PARTICIPANT"


async def test_the_lounge_state_is_untouched_after_a_cross_lounge_attempt(client, make_lounge):
    a, b = await two_lounges(make_lounge)
    await client.patch(
        f"/api/v1/lounges/{b.id}/settings", json={"vibeProfile": "hacked"}, headers=a.host.headers
    )
    r = await client.get(f"/api/v1/lounges/{b.id}", headers=b.host.headers)
    assert r.json()["vibeProfile"] == "High-Energy EDM"


async def test_a_dashboard_lists_only_the_callers_lounges(client, make_lounge):
    a, b = await two_lounges(make_lounge)
    r = await client.get("/api/v1/users/me/dashboard", headers=a.host.headers)
    ids = [x["loungeId"] for x in r.json()["activeLounges"]]
    assert a.id in ids and b.id not in ids


async def test_other_peoples_emails_never_appear_in_lounge_payloads(client, make_lounge, make_user):
    lounge = await make_lounge()
    guest = await make_user("guest")
    await join(client, lounge, guest)
    texts = [
        (await client.get(f"/api/v1/lounges/{lounge.id}", headers=guest.headers)).text,
        (await client.get(f"/api/v1/lounges/{lounge.id}/queue", headers=guest.headers)).text,
        (await client.get(f"/api/v1/analytics/lounges/{lounge.id}", headers=guest.headers)).text,
        (await client.get(f"/api/v1/lounges/{lounge.id}/chat", headers=guest.headers)).text,
    ]
    assert not any(lounge.host.email in t or "@example.com" in t for t in texts)


@pytest.mark.parametrize(
    "field", ["hostUserId", "status", "id", "loungeId", "inviteCode", "locked", "currentTrackId"]
)
async def test_settings_cannot_change_protected_properties(client, make_lounge, field):
    lounge = await make_lounge()
    r = await client.patch(
        f"/api/v1/lounges/{lounge.id}/settings", json={field: "x"}, headers=lounge.host.headers
    )
    assert r.status_code == 422


async def test_a_listener_and_a_co_dj_cannot_change_settings(
    harness, client, make_lounge, make_user
):
    lounge = await make_lounge()
    listener, codj = await make_user("l"), await make_user("c")
    for who in (listener, codj):
        await join(client, lounge, who)
    await set_lounge_role(harness, lounge, codj, "co_dj")
    for who in (listener, codj):
        r = await client.patch(
            f"/api/v1/lounges/{lounge.id}/settings", json={"vibeProfile": "x"}, headers=who.headers
        )
        assert r.status_code == 403


async def test_a_removed_member_is_locked_out_everywhere(team, connect, harness, client):
    t = await team()
    await start(harness, t)
    host = await connect(t.lounge, t.host)
    victim = t.listeners[0]
    await connect(t.lounge, victim)
    assert (await host.call("lounge.mod.remove", {"userId": victim.id}))["ok"]
    r = await client.get(f"/api/v1/lounges/{t.lounge.id}", headers=victim.headers)
    assert r.status_code == 403 and r.json()["error"]["code"] == "REMOVED_FROM_LOUNGE"
    again = await join(client, t.lounge, victim)
    assert again.status_code == 403
    late = await connect(t.lounge, victim)
    assert late.closed and late.closed[0] == 4403


async def test_a_co_dj_cannot_hand_the_host_role_to_themselves(team, connect, harness):
    t = await team()
    await start(harness, t)
    await connect(t.lounge, t.host)
    codj = await connect(t.lounge, t.codj)
    answer = await codj.call("lounge.mod.transfer_host", {"userId": t.codj.id})
    assert not answer["ok"] and answer["code"] == "FORBIDDEN"


async def test_an_ended_lounge_refuses_changes_and_joins(harness, client, team, connect):
    t = await team()
    await start(harness, t)
    end = await client.post(f"/api/v1/lounges/{t.lounge.id}/end", headers=t.host.headers)
    assert end.status_code == 200
    base = f"/api/v1/lounges/{t.lounge.id}"
    assert (
        await client.patch(f"{base}/settings", json={"vibeProfile": "x"}, headers=t.host.headers)
    ).status_code == 409
    assert (await client.post(f"{base}/start", headers=t.host.headers)).status_code == 409
    assert (await client.post(f"{base}/end", headers=t.host.headers)).status_code == 409
    late = await join(client, t.lounge, await _new_user(harness))
    assert late.status_code == 409
    sock = await connect(t.lounge, t.host)
    assert sock.closed and sock.closed[0] == 4410


async def _new_user(harness):
    from tests.integration.conftest import PASSWORD, Account

    body = {
        "email": f"{uuid.uuid4().hex[:8]}@example.com",
        "password": PASSWORD,
        "displayName": "N",
    }
    r = await harness.client.post("/api/v1/auth/register", json=body)
    token = r.json()["accessToken"]
    return Account(
        r.json()["user"]["id"], body["email"], token, {"Authorization": f"Bearer {token}"}
    )


async def test_the_chat_cursor_must_belong_to_the_same_lounge(client, make_lounge):
    a, b = await two_lounges(make_lounge)
    r = await client.get(
        f"/api/v1/lounges/{a.id}/chat?before={uuid.uuid4()}", headers=a.host.headers
    )
    assert r.status_code == 422
    r = await client.get(f"/api/v1/lounges/{a.id}/chat?before=not-a-uuid", headers=a.host.headers)
    assert r.status_code == 422


async def test_likes_and_recommendations_belong_to_the_caller(client, make_user, catalogue):
    one, two = await make_user("one"), await make_user("two")
    await client.put("/api/v1/tracks/t_2001/like", headers=one.headers)
    mine = (await client.get("/api/v1/users/me/likes", headers=one.headers)).json()["items"]
    theirs = (await client.get("/api/v1/users/me/likes", headers=two.headers)).json()["items"]
    assert [x["trackId"] for x in mine] == ["t_2001"] and theirs == []
