import uuid

import pytest
from fastapi.routing import APIRoute
from sqlalchemy import update

from app.api.v1 import ROUTERS
from app.auth.deps import get_current_user
from app.db.models import LoungeParticipant, User
from tests.integration.conftest import join, set_lounge_role

PUBLIC = {
    ("GET", "/health"),
    ("GET", "/health/live"),
    ("HEAD", "/health"),
    ("HEAD", "/health/live"),
    ("GET", "/health/gateway"),
    ("POST", "/auth/register"),
    ("POST", "/auth/login"),
    ("POST", "/auth/refresh"),
    ("POST", "/auth/logout"),
    ("POST", "/auth/password-reset"),
}


def _depends_on_current_user(dependant) -> bool:
    return any(
        d.call is get_current_user or _depends_on_current_user(d) for d in dependant.dependencies
    )


def _all_routes() -> list[tuple[str, str, APIRoute]]:
    return [
        (method, route.path, route)
        for router in ROUTERS
        for route in router.routes
        if isinstance(route, APIRoute)
        for method in sorted(route.methods)
    ]


def test_every_route_is_authenticated_or_explicitly_public():
    unprotected = []
    for method, path, route in _all_routes():
        if (method, path) in PUBLIC:
            continue
        if not _depends_on_current_user(route.dependant):
            unprotected.append(f"{method} {path}")
    assert not unprotected, f"routes with no authentication: {unprotected}"


def test_the_public_list_has_no_stale_entries():
    actual = {(method, path) for method, path, _ in _all_routes()}
    assert PUBLIC <= actual, PUBLIC - actual


def test_public_routes_are_only_the_auth_and_health_routes():
    assert {path for _, path in PUBLIC} <= {
        "/health", "/health/live", "/health/gateway",
        "/auth/register", "/auth/login", "/auth/refresh", "/auth/logout", "/auth/password-reset",
    }  # fmt: skip


PROTECTED = [
    ("GET", "/users/me"),
    ("GET", "/users/me/dashboard"),
    ("PATCH", "/users/me"),
    ("GET", "/users/me/likes"),
    ("PUT", "/tracks/t_2001/like"),
    ("DELETE", "/tracks/t_2001/like"),
    ("GET", "/tracks/t_2001/compatible"),
    ("GET", "/tracks"),
    ("GET", "/tracks/t_2001"),
    ("GET", "/tracks/t_2001/acoustic-profile"),
    ("POST", "/admin/tracks"),
    ("PUT", "/admin/tracks/t_2001/acoustic-profile"),
    ("POST", "/admin/tracks/t_2001/timeline"),
    ("POST", "/admin/tracks/t_2001/audio"),
    ("POST", "/admin/tracks/t_2001/cover"),
    ("DELETE", "/admin/tracks/t_2001/cover"),
    ("DELETE", "/admin/tracks/t_2001"),
    ("POST", "/lounges"),
    ("POST", "/lounges/join"),
    ("GET", "/lounges/lg_demo01"),
    ("PATCH", "/lounges/lg_demo01/settings"),
    ("POST", "/lounges/lg_demo01/start"),
    ("POST", "/lounges/lg_demo01/end"),
    ("GET", "/lounges/lg_demo01/queue"),
    ("POST", "/lounges/lg_demo01/ai/segue"),
    ("POST", "/lounges/lg_demo01/ai/ask"),
    ("GET", "/analytics/lounges/lg_demo01"),
    ("GET", "/lounges/lg_demo01/chat"),
    ("GET", "/recommendations/me"),
    ("POST", "/admin/recommender/retrain"),
    ("POST", "/admin/password-resets"),
]


@pytest.mark.parametrize(("method", "path"), PROTECTED)
async def test_no_token_means_401(client, method, path):
    r = await client.request(method, f"/api/v1{path}", json={})
    assert r.status_code == 401, r.text
    assert r.json()["error"]["code"] == "UNAUTHENTICATED"


def test_the_protected_list_covers_every_non_public_route():
    listed = set(PROTECTED)
    for method, path, _ in _all_routes():
        if (method, path) in PUBLIC:
            continue
        concrete = path.replace("{track_id}", "t_2001").replace("{lounge_id}", "lg_demo01")
        assert (method, concrete) in listed, f"add {method} {path} to PROTECTED"


ADMIN_CALLS = [
    ("POST", "/admin/tracks"),
    ("PUT", "/admin/tracks/t_2001/acoustic-profile"),
    ("POST", "/admin/tracks/t_2001/timeline"),
    ("POST", "/admin/tracks/t_2001/audio"),
    ("POST", "/admin/tracks/t_2001/cover"),
    ("DELETE", "/admin/tracks/t_2001/cover"),
    ("POST", "/admin/recommender/retrain"),
    ("POST", "/admin/password-resets"),
]


@pytest.mark.parametrize(("method", "path"), ADMIN_CALLS)
@pytest.mark.parametrize("role", ["listener", "co_dj", "host"])
async def test_admin_endpoints_refuse_every_lounge_role_even_with_a_bad_body(
    client, make_user, make_lounge, harness, method, path, role
):
    lounge = await make_lounge()
    user = lounge.host
    if role != "host":
        user = await make_user("member")
        assert (await join(client, lounge, user)).status_code == 200
        await set_lounge_role(harness, lounge, user, role)
    r = await client.request(method, f"/api/v1{path}", json={}, headers=user.headers)
    assert r.status_code == 403, r.text
    assert r.json()["error"]["code"] == "FORBIDDEN"


@pytest.mark.parametrize(("method", "path"), ADMIN_CALLS)
async def test_admin_passes_the_role_check(client, make_user, catalogue, method, path):
    admin = await make_user("boss", admin=True)
    r = await client.request(method, f"/api/v1{path}", json={}, headers=admin.headers)
    assert r.status_code == {
        ("POST", "/admin/recommender/retrain"): 202,
        ("DELETE", "/admin/tracks/t_2001/cover"): 204,
    }.get((method, path), 422)


LOUNGE_ROLES = ["non_member", "listener", "co_dj", "host", "removed", "admin"]


async def _actor(role, client, make_user, harness, lounge):
    if role == "host":
        return lounge.host
    if role == "admin":
        return await make_user("boss", admin=True)
    user = await make_user(role)
    if role == "non_member":
        return user
    assert (await join(client, lounge, user)).status_code == 200
    if role == "co_dj":
        await set_lounge_role(harness, lounge, user, "co_dj")
    if role == "removed":
        async with harness.app.state.sessionmaker() as s:
            await s.execute(
                update(LoungeParticipant)
                .where(LoungeParticipant.user_id == uuid.UUID(user.id))
                .values(removed=True)
            )
            await s.commit()
    return user


EXPECT_GET = {
    "non_member": (403, "NOT_A_PARTICIPANT"),
    "listener": (200, None),
    "co_dj": (200, None),
    "host": (200, None),
    "removed": (403, "REMOVED_FROM_LOUNGE"),
    "admin": (200, None),
}
EXPECT_PATCH = {
    "non_member": (403, "NOT_A_PARTICIPANT"),
    "listener": (403, "FORBIDDEN"),
    "co_dj": (403, "FORBIDDEN"),
    "host": (200, None),
    "removed": (403, "REMOVED_FROM_LOUNGE"),
    "admin": (200, None),
}


@pytest.mark.parametrize("role", LOUNGE_ROLES)
async def test_reading_a_lounge(client, make_user, make_lounge, harness, role):
    lounge = await make_lounge()
    actor = await _actor(role, client, make_user, harness, lounge)
    r = await client.get(f"/api/v1/lounges/{lounge.id}", headers=actor.headers)
    status, code = EXPECT_GET[role]
    assert r.status_code == status, r.text
    if code:
        assert r.json()["error"]["code"] == code


@pytest.mark.parametrize("role", LOUNGE_ROLES)
async def test_changing_lounge_settings(client, make_user, make_lounge, harness, role):
    lounge = await make_lounge()
    actor = await _actor(role, client, make_user, harness, lounge)
    r = await client.patch(
        f"/api/v1/lounges/{lounge.id}/settings", json={"vibeProfile": "Late"}, headers=actor.headers
    )
    status, code = EXPECT_PATCH[role]
    assert r.status_code == status, r.text
    if code:
        assert r.json()["error"]["code"] == code
    else:
        assert r.json()["vibeProfile"] == "Late"


async def test_the_role_in_the_response_is_the_callers_role(
    client, make_user, make_lounge, harness
):
    lounge = await make_lounge()
    co = await make_user("co")
    await join(client, lounge, co)
    await set_lounge_role(harness, lounge, co, "co_dj")
    admin = await make_user("boss", admin=True)
    got = {
        "host": (
            await client.get(f"/api/v1/lounges/{lounge.id}", headers=lounge.host.headers)
        ).json(),
        "co": (await client.get(f"/api/v1/lounges/{lounge.id}", headers=co.headers)).json(),
        "admin": (await client.get(f"/api/v1/lounges/{lounge.id}", headers=admin.headers)).json(),
    }
    assert [got[k]["loungeRole"] for k in ("host", "co", "admin")] == ["host", "co_dj", "admin"]


async def test_an_unknown_lounge_is_404_not_403(client, make_user, catalogue):
    user = await make_user()
    r = await client.get("/api/v1/lounges/lg_nope0000", headers=user.headers)
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


async def test_host_in_one_lounge_has_no_power_in_another(client, make_user, make_lounge):
    mine = await make_lounge()
    other = await make_lounge()
    r = await client.patch(
        f"/api/v1/lounges/{other.id}/settings", json={"vibeProfile": "x"}, headers=mine.host.headers
    )
    assert r.status_code == 403 and r.json()["error"]["code"] == "NOT_A_PARTICIPANT"


async def test_a_demoted_admin_loses_access_immediately_not_at_token_expiry(
    client, make_user, harness, catalogue
):
    admin = await make_user("boss", admin=True)
    ok = await client.post("/api/v1/admin/tracks", json={}, headers=admin.headers)
    assert ok.status_code == 422
    async with harness.app.state.sessionmaker() as s:
        (await s.get(User, uuid.UUID(admin.id))).role = "listener"
        await s.commit()
    r = await client.post("/api/v1/admin/tracks", json={}, headers=admin.headers)
    assert r.status_code == 403
