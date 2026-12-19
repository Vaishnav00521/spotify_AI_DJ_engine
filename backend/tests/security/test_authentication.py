from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from sqlalchemy import select

from app.auth.tokens import issue_access_token
from app.db.models import RefreshToken, User
from tests.integration.conftest import PASSWORD


def secret(settings) -> str:
    value = settings.jwt_secret
    return value.get_secret_value() if hasattr(value, "get_secret_value") else value


def forged(settings, token: str, *, key=None, alg="HS256", drop=(), **changes) -> str:
    claims = jwt.decode(token, options={"verify_signature": False})
    claims.update(changes)
    for name in drop:
        claims.pop(name, None)
    return jwt.encode(claims, secret(settings) if key is None else key, algorithm=alg)


async def whoami(client, token: str):
    return await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"})


async def test_a_token_signed_with_another_secret_is_refused(harness, make_user):
    user = await make_user()
    bad = forged(harness.settings, user.token, key="another-secret-" + "z" * 40)
    assert (await whoami(harness.client, bad)).status_code == 401


async def test_alg_none_is_refused(harness, make_user):
    user = await make_user()
    bad = forged(harness.settings, user.token, key="", alg="none")
    assert (await whoami(harness.client, bad)).status_code == 401


async def test_an_expired_token_is_refused_with_a_clear_code(harness, make_user):
    user = await make_user()
    past = int((datetime.now(UTC) - timedelta(minutes=1)).timestamp())
    bad = forged(harness.settings, user.token, exp=past)
    r = await whoami(harness.client, bad)
    assert r.status_code == 401 and r.json()["error"]["code"] == "TOKEN_EXPIRED"


@pytest.mark.parametrize("claim", ["exp", "iat", "sub", "jti"])
async def test_a_token_missing_a_required_claim_is_refused(harness, make_user, claim):
    user = await make_user()
    bad = forged(harness.settings, user.token, drop=(claim,))
    assert (await whoami(harness.client, bad)).status_code == 401


async def test_a_role_claim_in_the_token_is_never_trusted(harness, make_user):
    user = await make_user("plain")
    bad = forged(harness.settings, user.token, role="admin")
    assert (await whoami(harness.client, bad)).json()["role"] == "listener"
    r = await harness.client.post(
        "/api/v1/admin/recommender/retrain", headers={"Authorization": f"Bearer {bad}"}
    )
    assert r.status_code == 403


async def test_a_demoted_user_loses_admin_on_the_next_request(harness, make_user, catalogue):
    admin = await make_user("boss", admin=True)
    url = "/api/v1/admin/recommender/retrain"
    assert (await harness.client.post(url, headers=admin.headers)).status_code != 403
    async with harness.app.state.sessionmaker() as s:
        row = await s.get(User, uuid.UUID(admin.id))
        row.role = "listener"
        await s.commit()
    assert (await harness.client.post(url, headers=admin.headers)).status_code == 403


async def test_a_token_for_a_deleted_user_is_refused(harness, make_user):
    user = await make_user()
    async with harness.app.state.sessionmaker() as s:
        await s.delete(await s.get(User, uuid.UUID(user.id)))
        await s.commit()
    assert (await whoami(harness.client, user.token)).status_code == 401


@pytest.mark.parametrize("extra", [{"role": "admin"}, {"role": "host"}, {"isAdmin": True}])
async def test_register_rejects_mass_assignment(client, extra):
    body = {"email": "mass@example.com", "password": PASSWORD, "displayName": "Mass", **extra}
    r = await client.post("/api/v1/auth/register", json=body)
    assert r.status_code == 422


async def test_a_new_account_is_always_a_listener(client):
    body = {"email": "plain@example.com", "password": PASSWORD, "displayName": "Plain"}
    r = await client.post("/api/v1/auth/register", json=body)
    assert r.status_code == 201 and r.json()["user"]["role"] == "listener"
    assert "password" not in r.text.lower() or "passwordHash" not in r.text


@pytest.mark.parametrize("field", ["role", "email", "id", "passwordHash"])
async def test_profile_update_changes_only_the_display_name(client, make_user, field):
    user = await make_user()
    r = await client.patch(
        "/api/v1/users/me", json={"displayName": "New", field: "admin"}, headers=user.headers
    )
    assert r.status_code == 422


async def test_passwords_are_stored_as_bcrypt_and_never_returned(harness, make_user):
    user = await make_user()
    async with harness.app.state.sessionmaker() as s:
        stored = (await s.get(User, uuid.UUID(user.id))).password_hash
    assert stored.startswith("$2") and PASSWORD not in stored
    me = await whoami(harness.client, user.token)
    assert "hash" not in me.text.lower() and PASSWORD not in me.text


@pytest.mark.parametrize("password", ["short", "x" * 73, "é" * 40])
async def test_register_enforces_the_password_length_rules(client, password):
    body = {
        "email": f"{uuid.uuid4().hex[:8]}@example.com",
        "password": password,
        "displayName": "P",
    }
    assert (await client.post("/api/v1/auth/register", json=body)).status_code == 422


async def test_unknown_email_and_wrong_password_look_the_same(client, make_user):
    user = await make_user()
    wrong = await client.post(
        "/api/v1/auth/login", data={"username": user.email, "password": "wrong-password-1"}
    )
    unknown = await client.post(
        "/api/v1/auth/login",
        data={"username": "nobody@example.com", "password": "wrong-password-1"},
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


async def test_the_access_token_lives_at_most_fifteen_minutes(harness, make_user):
    user = await make_user()
    claims = jwt.decode(user.token, options={"verify_signature": False})
    assert claims["exp"] - claims["iat"] <= 15 * 60


async def test_the_refresh_cookie_is_locked_down(client):
    body = {"email": "cookie@example.com", "password": PASSWORD, "displayName": "Cookie"}
    r = await client.post("/api/v1/auth/register", json=body)
    header = r.headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=strict" in header and "path=/api/v1/auth" in header


async def test_a_reused_refresh_token_revokes_the_whole_family(harness, client, make_user):
    body = {"email": "fam@example.com", "password": PASSWORD, "displayName": "Fam"}
    await client.post("/api/v1/auth/register", json=body)
    first = client.cookies.get("refresh_token")
    second = await client.post("/api/v1/auth/refresh")
    assert second.status_code == 200
    newest = client.cookies.get("refresh_token")
    assert newest and newest != first
    client.cookies.clear()
    client.cookies.set("refresh_token", first, path="/api/v1/auth")
    replay = await client.post("/api/v1/auth/refresh")
    assert replay.status_code == 401 and replay.json()["error"]["code"] == "REFRESH_REUSED"
    client.cookies.clear()
    client.cookies.set("refresh_token", newest, path="/api/v1/auth")
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401
    async with harness.app.state.sessionmaker() as s:
        rows = (await s.execute(select(RefreshToken))).scalars().all()
    assert rows and all(r.revoked_at is not None for r in rows)


async def test_refresh_tokens_are_stored_hashed(harness, client):
    body = {"email": "hash@example.com", "password": PASSWORD, "displayName": "Hash"}
    await client.post("/api/v1/auth/register", json=body)
    raw = client.cookies.get("refresh_token")
    async with harness.app.state.sessionmaker() as s:
        rows = (await s.execute(select(RefreshToken))).scalars().all()
    assert raw and all(raw not in r.token_hash for r in rows)


async def test_logout_kills_the_refresh_token(client):
    body = {"email": "out@example.com", "password": PASSWORD, "displayName": "Out"}
    await client.post("/api/v1/auth/register", json=body)
    token = client.cookies.get("refresh_token")
    assert (await client.post("/api/v1/auth/logout")).status_code == 204
    client.cookies.set("refresh_token", token, path="/api/v1/auth")
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401


@pytest.mark.parametrize("path", ["/api/v1/auth/refresh", "/api/v1/auth/logout"])
async def test_a_foreign_origin_cannot_refresh_or_log_out(client, path):
    body = {"email": "orig@example.com", "password": PASSWORD, "displayName": "Orig"}
    await client.post("/api/v1/auth/register", json=body)
    r = await client.post(path, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


async def test_cors_allows_only_the_frontend_origin(client):
    ok = await client.options(
        "/api/v1/users/me",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    evil = await client.options(
        "/api/v1/users/me",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in evil.headers
    assert ok.headers.get("access-control-allow-credentials") == "true"
    assert ok.headers.get("access-control-allow-origin") != "*"


async def test_issued_tokens_use_a_pinned_algorithm(harness):
    token, _ = issue_access_token(harness.settings, uuid.uuid4(), "listener", datetime.now(UTC))
    assert jwt.get_unverified_header(token)["alg"] == "HS256"
