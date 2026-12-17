import asyncio
import re
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select, update

from app.db.models import DjLounge, LoungeParticipant
from tests.integration.conftest import join, set_lounge_role

LOUNGES = "/api/v1/lounges"
CREATE = {
    "seedTrackId": "t_2001",
    "vibeProfile": "High-Energy EDM",
    "maxParticipants": 40,
    "bpmTolerancePct": 8,
    "soundclashEnabled": True,
    "aiVerbosity": "normal",
}


async def test_create_matches_the_prd_response_shape(client, make_user, catalogue):
    host = await make_user("host")
    r = await client.post(LOUNGES, json=CREATE, headers=host.headers)
    assert r.status_code == 201
    body = r.json()
    assert set(body) == {"loungeId", "inviteCode", "status", "hostUserId", "createdAt"}
    assert re.fullmatch(r"lg_[0-9a-f]{8}", body["loungeId"])
    assert re.fullmatch(r"SP-[A-HJ-NP-Z2-9]{4}", body["inviteCode"])
    assert body["status"] == "scheduled" and body["hostUserId"] == host.id
    assert datetime.fromisoformat(body["createdAt"]).tzinfo is not None


async def test_creator_becomes_host_and_defaults_apply(client, make_user, catalogue):
    host = await make_user("host")
    r = await client.post(
        LOUNGES, json={"seedTrackId": "t_2001", "vibeProfile": "Chill"}, headers=host.headers
    )
    lounge = (await client.get(f"{LOUNGES}/{r.json()['loungeId']}", headers=host.headers)).json()
    assert lounge["loungeRole"] == "host" and lounge["participantCount"] == 1
    assert (lounge["maxParticipants"], lounge["bpmTolerancePct"]) == (40, 8)
    assert lounge["soundclashEnabled"] is True and lounge["aiVerbosity"] == "normal"
    assert lounge["segueApprovalRequired"] is False and lounge["locked"] is False


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"seedTrackId": "t_9999"}, "seedTrackId"),
        ({"vibeProfile": ""}, "vibeProfile"),
        ({"vibeProfile": "x" * 61}, "vibeProfile"),
        ({"maxParticipants": 1}, "maxParticipants"),
        ({"maxParticipants": 51}, "maxParticipants"),
        ({"bpmTolerancePct": 0}, "bpmTolerancePct"),
        ({"bpmTolerancePct": 9}, "bpmTolerancePct"),
        ({"aiVerbosity": "loud"}, "aiVerbosity"),
        ({"soundclashEnabled": "yes"}, "soundclashEnabled"),
        ({"maxParticipants": "40"}, "maxParticipants"),
        ({"hostUserId": "someone-else"}, "hostUserId"),
    ],
)
async def test_create_validation(client, make_user, catalogue, overrides, field):
    host = await make_user("host")
    r = await client.post(LOUNGES, json={**CREATE, **overrides}, headers=host.headers)
    assert r.status_code == 422, r.text
    assert field in r.json()["error"]["details"]["fields"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"maxParticipants": 2},
        {"maxParticipants": 50},
        {"bpmTolerancePct": 1},
        {"bpmTolerancePct": 8},
    ],
)
async def test_create_boundaries_are_accepted(client, make_user, catalogue, overrides):
    host = await make_user("host")
    r = await client.post(LOUNGES, json={**CREATE, **overrides}, headers=host.headers)
    assert r.status_code == 201, r.text


async def test_tolerance_can_never_exceed_the_prd_ceiling_through_any_route(
    client, make_user, make_lounge
):
    lounge = await make_lounge(bpmTolerancePct=5)
    r = await client.patch(
        f"{LOUNGES}/{lounge.id}/settings", json={"bpmTolerancePct": 9}, headers=lounge.host.headers
    )
    assert r.status_code == 422


async def test_vibe_profile_is_sanitised(client, make_user, catalogue):
    host = await make_user("host")
    r = await client.post(
        LOUNGES, json={**CREATE, "vibeProfile": "<b>Late</b> Night"}, headers=host.headers
    )
    lounge = (await client.get(f"{LOUNGES}/{r.json()['loungeId']}", headers=host.headers)).json()
    assert lounge["vibeProfile"] == "Late Night"


async def test_invite_codes_and_ids_are_unique_across_many_lounges(client, make_user, catalogue):
    host = await make_user("host")
    rs = [await client.post(LOUNGES, json=CREATE, headers=host.headers) for _ in range(25)]
    assert len({r.json()["inviteCode"] for r in rs}) == 25
    assert len({r.json()["loungeId"] for r in rs}) == 25


async def test_join_by_code_makes_a_listener(client, make_user, make_lounge):
    lounge = await make_lounge()
    guest = await make_user("guest")
    r = await join(client, lounge, guest)
    assert r.status_code == 200
    assert r.json() == {"loungeId": lounge.id, "loungeRole": "listener", "status": "scheduled"}
    got = (await client.get(f"{LOUNGES}/{lounge.id}", headers=guest.headers)).json()
    assert got["participantCount"] == 2


@pytest.mark.parametrize("mangle", [str.lower, lambda c: f"  {c}  ", lambda c: c[3:]])
async def test_the_code_is_forgiving_about_case_spaces_and_the_prefix(
    client, make_user, make_lounge, mangle
):
    lounge = await make_lounge()
    guest = await make_user("guest")
    r = await client.post(
        f"{LOUNGES}/join", json={"inviteCode": mangle(lounge.code)}, headers=guest.headers
    )
    assert r.status_code == 200


async def test_joining_twice_is_harmless(client, make_user, make_lounge):
    lounge = await make_lounge()
    guest = await make_user("guest")
    assert (await join(client, lounge, guest)).status_code == 200
    assert (await join(client, lounge, guest)).status_code == 200
    got = (await client.get(f"{LOUNGES}/{lounge.id}", headers=guest.headers)).json()
    assert got["participantCount"] == 2


async def test_the_host_joining_their_own_lounge_keeps_the_host_role(client, make_lounge):
    lounge = await make_lounge()
    r = await join(client, lounge, lounge.host)
    assert r.status_code == 200 and r.json()["loungeRole"] == "host"


@pytest.mark.parametrize("code", ["SP-ZZZZ", "SP-0000", "nonsense", "SP-", "x" * 32])
async def test_unknown_or_malformed_codes_are_404(client, make_user, catalogue, code):
    guest = await make_user("guest")
    r = await client.post(f"{LOUNGES}/join", json={"inviteCode": code}, headers=guest.headers)
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


async def test_a_full_lounge_refuses_new_people_but_not_those_already_in(
    client, make_user, make_lounge
):
    lounge = await make_lounge(maxParticipants=2)
    first, late = await make_user("first"), await make_user("late")
    assert (await join(client, lounge, first)).status_code == 200
    r = await join(client, lounge, late)
    assert r.status_code == 409 and r.json()["error"]["code"] == "LOUNGE_FULL"
    assert (await join(client, lounge, first)).status_code == 200


async def test_capacity_holds_under_concurrent_joins(client, make_user, make_lounge, harness):
    lounge = await make_lounge(maxParticipants=5)
    guests = [await make_user(f"g{i}") for i in range(12)]
    results = await asyncio.gather(*(join(client, lounge, g) for g in guests))
    codes = sorted(r.status_code for r in results)
    assert codes.count(200) == 4 and codes.count(409) == 8, codes
    async with harness.app.state.sessionmaker() as s:
        n = (
            await s.execute(
                select(func.count())
                .select_from(LoungeParticipant)
                .where(LoungeParticipant.lounge_id == lounge.id)
            )
        ).scalar_one()
    assert n == 5


async def test_leaving_frees_a_seat(client, make_user, make_lounge, harness):
    lounge = await make_lounge(maxParticipants=2)
    a, b = await make_user("a"), await make_user("b")
    await join(client, lounge, a)
    assert (await join(client, lounge, b)).status_code == 409
    async with harness.app.state.sessionmaker() as s:
        await s.execute(
            update(LoungeParticipant)
            .where(LoungeParticipant.user_id == uuid.UUID(a.id))
            .values(left_at=datetime.now(UTC))
        )
        await s.commit()
    assert (await join(client, lounge, b)).status_code == 200


async def _patch_lounge(harness, lounge, **values):
    async with harness.app.state.sessionmaker() as s:
        await s.execute(update(DjLounge).where(DjLounge.id == lounge.id).values(**values))
        await s.commit()


async def test_a_locked_lounge_refuses_new_people_but_lets_members_back_in(
    client, make_user, make_lounge, harness
):
    lounge = await make_lounge()
    member, outsider = await make_user("member"), await make_user("outsider")
    await join(client, lounge, member)
    await _patch_lounge(harness, lounge, locked=True)
    r = await join(client, lounge, outsider)
    assert r.status_code == 403 and r.json()["error"]["code"] == "LOUNGE_LOCKED"
    assert (await join(client, lounge, member)).status_code == 200


async def test_an_ended_lounge_cannot_be_joined(client, make_user, make_lounge, harness):
    lounge = await make_lounge()
    await _patch_lounge(harness, lounge, status="ended")
    r = await join(client, lounge, await make_user("late"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "LOUNGE_ENDED"


async def test_a_removed_person_cannot_rejoin(client, make_user, make_lounge, harness):
    lounge = await make_lounge()
    pest = await make_user("pest")
    await join(client, lounge, pest)
    async with harness.app.state.sessionmaker() as s:
        await s.execute(
            update(LoungeParticipant)
            .where(LoungeParticipant.user_id == uuid.UUID(pest.id))
            .values(removed=True)
        )
        await s.commit()
    r = await join(client, lounge, pest)
    assert r.status_code == 403 and r.json()["error"]["code"] == "REMOVED_FROM_LOUNGE"


async def test_a_removed_person_does_not_take_a_seat(client, make_user, make_lounge, harness):
    lounge = await make_lounge(maxParticipants=2)
    pest, other = await make_user("pest"), await make_user("other")
    await join(client, lounge, pest)
    async with harness.app.state.sessionmaker() as s:
        await s.execute(
            update(LoungeParticipant)
            .where(LoungeParticipant.user_id == uuid.UUID(pest.id))
            .values(removed=True)
        )
        await s.commit()
    assert (await join(client, lounge, other)).status_code == 200


async def test_join_is_rate_limited_per_user(harness, make_user, make_lounge):
    from app.auth.ratelimit import Limiters
    from tests.conftest import make_settings

    lounge = await make_lounge()
    harness.app.state.limiters = Limiters(make_settings(rate_limit_enabled=True))
    guest = await make_user("guest")
    codes = [(await join(harness.client, lounge, guest)).status_code for _ in range(12)]
    assert codes[:10] == [200] * 10 and codes[10:] == [429, 429]
    r = await join(harness.client, lounge, guest)
    assert r.json()["error"]["code"] == "RATE_LIMITED" and int(r.headers["retry-after"]) > 0


async def test_host_can_change_each_setting(client, make_lounge):
    lounge = await make_lounge()
    r = await client.patch(
        f"{LOUNGES}/{lounge.id}/settings",
        json={
            "vibeProfile": "Sunrise",
            "maxParticipants": 10,
            "bpmTolerancePct": 4,
            "soundclashEnabled": False,
            "aiVerbosity": "chatty",
            "segueApprovalRequired": True,
        },
        headers=lounge.host.headers,
    )
    assert r.status_code == 200, r.text
    b = r.json()
    assert (b["vibeProfile"], b["maxParticipants"], b["bpmTolerancePct"]) == ("Sunrise", 10, 4)
    assert (b["soundclashEnabled"], b["aiVerbosity"], b["segueApprovalRequired"]) == (
        False,
        "chatty",
        True,
    )


async def test_a_partial_update_leaves_other_settings_alone(client, make_lounge):
    lounge = await make_lounge(bpmTolerancePct=3)
    r = await client.patch(
        f"{LOUNGES}/{lounge.id}/settings",
        json={"aiVerbosity": "quiet"},
        headers=lounge.host.headers,
    )
    assert r.json()["bpmTolerancePct"] == 3 and r.json()["aiVerbosity"] == "quiet"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"locked": True},
        {"status": "live"},
        {"hostUserId": "x"},
        {"vibeProfile": None},
        {"maxParticipants": 1},
    ],
)
async def test_invalid_updates_are_rejected(client, make_lounge, body):
    lounge = await make_lounge()
    r = await client.patch(
        f"{LOUNGES}/{lounge.id}/settings", json=body, headers=lounge.host.headers
    )
    assert r.status_code == 422, r.text


async def test_capacity_cannot_drop_below_the_people_already_inside(client, make_user, make_lounge):
    lounge = await make_lounge()
    for i in range(3):
        await join(client, lounge, await make_user(f"g{i}"))
    r = await client.patch(
        f"{LOUNGES}/{lounge.id}/settings", json={"maxParticipants": 3}, headers=lounge.host.headers
    )
    assert (
        r.status_code == 422
        and "4 people" in r.json()["error"]["details"]["fields"]["maxParticipants"]
    )
    ok = await client.patch(
        f"{LOUNGES}/{lounge.id}/settings", json={"maxParticipants": 4}, headers=lounge.host.headers
    )
    assert ok.status_code == 200


async def test_an_ended_lounge_cannot_be_reconfigured(client, make_lounge, harness):
    lounge = await make_lounge()
    await _patch_lounge(harness, lounge, status="ended")
    r = await client.patch(
        f"{LOUNGES}/{lounge.id}/settings", json={"vibeProfile": "x"}, headers=lounge.host.headers
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "LOUNGE_ENDED"


async def test_dashboard_lists_active_and_past_lounges_for_the_caller_only(
    client, make_user, make_lounge, harness
):
    mine = await make_lounge()
    other = await make_lounge()
    guest = await make_user("guest")
    await join(client, mine, guest)
    await join(client, other, guest)
    await _patch_lounge(
        harness, other, status="ended", started_at=datetime(2026, 1, 1, tzinfo=UTC),
        ended_at=datetime(2026, 1, 1, 1, tzinfo=UTC),
    )  # fmt: skip
    d = (await client.get("/api/v1/users/me/dashboard", headers=guest.headers)).json()
    assert [a["loungeId"] for a in d["activeLounges"]] == [mine.id]
    assert d["activeLounges"][0]["participantCount"] == 2
    assert d["activeLounges"][0]["loungeRole"] == "listener"
    assert [p["loungeId"] for p in d["pastLounges"]] == [other.id]
    assert d["pastLounges"][0]["endedAt"].startswith("2026-01-01T01:00:00")
    assert d["tasteProfile"] is None
    host_view = (await client.get("/api/v1/users/me/dashboard", headers=mine.host.headers)).json()
    assert [a["loungeRole"] for a in host_view["activeLounges"]] == ["host"]


async def test_dashboard_for_a_new_user_is_empty(client, make_user):
    user = await make_user()
    d = (await client.get("/api/v1/users/me/dashboard", headers=user.headers)).json()
    assert d == {"activeLounges": [], "pastLounges": [], "tasteProfile": None}


async def test_promoting_to_co_dj_is_reflected_in_the_dashboard(
    client, make_user, make_lounge, harness
):
    lounge = await make_lounge()
    guest = await make_user("guest")
    await join(client, lounge, guest)
    await set_lounge_role(harness, lounge, guest, "co_dj")
    d = (await client.get("/api/v1/users/me/dashboard", headers=guest.headers)).json()
    assert d["activeLounges"][0]["loungeRole"] == "co_dj"
