import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import func, select, update

from app.auth.tokens import issue_access_token
from app.db.models import RefreshToken
from tests.integration.conftest import PASSWORD

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/users/me"


def reg_body(**overrides):
    body = {"email": "robin@example.com", "password": PASSWORD, "displayName": "Robin"}
    body.update(overrides)
    return body


async def test_register_returns_session_and_sets_a_locked_down_cookie(client):
    r = await client.post(REGISTER, json=reg_body())
    assert r.status_code == 201
    body = r.json()
    assert body["tokenType"] == "bearer" and body["expiresIn"] == 900
    assert body["user"]["role"] == "listener" and body["user"]["email"] == "robin@example.com"
    assert "passwordHash" not in str(body) and "password_hash" not in str(body)
    cookie = r.headers["set-cookie"].lower()
    assert "refresh_token=" in cookie
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert "path=/api/v1/auth" in cookie and "max-age=604800" in cookie


async def test_register_cannot_choose_a_role(client):
    r = await client.post(REGISTER, json=reg_body(role="admin"))
    assert r.status_code == 422
    assert "role" in r.json()["error"]["details"]["fields"]


async def test_register_validation_reports_every_bad_field_at_once(client):
    r = await client.post(
        REGISTER, json={"email": "nope", "password": "short", "displayName": "<b></b>"}
    )
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "VALIDATION_ERROR"
    assert set(err["details"]["fields"]) == {"email", "password", "displayName"}
    assert not any("Value error" in m for m in err["details"]["fields"].values())


@pytest.mark.parametrize(
    ("password", "ok"),
    [("a" * 9, False), ("a" * 10, True), ("a" * 72, True), ("a" * 73, False), ("é" * 37, False)],
)
async def test_password_length_boundaries(client, password, ok):
    r = await client.post(REGISTER, json=reg_body(password=password))
    assert (r.status_code == 201) is ok, r.text


async def test_display_name_is_sanitised_to_plain_text(client):
    r = await client.post(REGISTER, json=reg_body(displayName="<script>alert(1)</script>Robin"))
    assert r.status_code == 201
    assert r.json()["user"]["displayName"] == "Robin"


async def test_duplicate_email_is_a_conflict_regardless_of_case(client):
    assert (await client.post(REGISTER, json=reg_body())).status_code == 201
    r = await client.post(REGISTER, json=reg_body(email="ROBIN@Example.com"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "EMAIL_TAKEN"


async def login(client, email="robin@example.com", password=PASSWORD):
    return await client.post(LOGIN, data={"username": email, "password": password})


async def test_login_succeeds_and_the_token_opens_a_protected_route(client):
    await client.post(REGISTER, json=reg_body())
    client.cookies.clear()
    r = await login(client)
    assert r.status_code == 200
    me = await client.get(ME, headers={"Authorization": f"Bearer {r.json()['accessToken']}"})
    assert me.status_code == 200 and me.json()["displayName"] == "Robin"


async def test_wrong_password_and_unknown_email_look_identical(client):
    await client.post(REGISTER, json=reg_body())
    wrong = await login(client, password="not-the-password")
    unknown = await login(client, email="ghost@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


async def test_login_is_case_insensitive_on_email(client):
    await client.post(REGISTER, json=reg_body())
    assert (await login(client, email="ROBIN@EXAMPLE.COM")).status_code == 200


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer"},
        {"Authorization": "Bearer garbage"},
        {"Authorization": "Basic abc"},
    ],
)
async def test_protected_route_rejects_missing_or_bad_credentials(client, headers):
    r = await client.get(ME, headers=headers)
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHENTICATED"
    assert r.headers["www-authenticate"] == "Bearer"


async def test_expired_access_token_says_so(client, harness):
    reg = (await client.post(REGISTER, json=reg_body())).json()
    old = datetime.now(UTC) - timedelta(hours=1)
    token, _ = issue_access_token(harness.settings, uuid.UUID(reg["user"]["id"]), "listener", old)
    r = await client.get(ME, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "TOKEN_EXPIRED"


async def test_refresh_rotates_the_token_and_returns_a_new_access_token(client):
    await client.post(REGISTER, json=reg_body())
    first = client.cookies["refresh_token"]
    r = await client.post(REFRESH)
    assert r.status_code == 200 and r.json()["accessToken"]
    assert client.cookies["refresh_token"] != first


async def test_refresh_without_a_cookie_is_unauthenticated(client):
    r = await client.post(REFRESH)
    assert r.status_code == 401


async def test_reusing_an_old_refresh_token_revokes_the_whole_family(client, harness):
    await client.post(REGISTER, json=reg_body())
    stolen = client.cookies["refresh_token"]
    assert (await client.post(REFRESH)).status_code == 200
    newest = client.cookies["refresh_token"]

    client.cookies.clear()
    client.cookies.set("refresh_token", stolen, path="/api/v1/auth")
    r = await client.post(REFRESH)
    assert r.status_code == 401 and r.json()["error"]["code"] == "REFRESH_REUSED"

    client.cookies.clear()
    client.cookies.set("refresh_token", newest, path="/api/v1/auth")
    r = await client.post(REFRESH)
    assert r.status_code == 401

    async with harness.app.state.sessionmaker() as s:
        live = (
            await s.execute(
                select(func.count())
                .select_from(RefreshToken)
                .where(RefreshToken.revoked_at.is_(None))
            )
        ).scalar_one()
    assert live == 0


async def test_a_separate_login_survives_another_logins_reuse_incident(client):
    await client.post(REGISTER, json=reg_body())
    stolen = client.cookies["refresh_token"]
    await client.post(REFRESH)
    client.cookies.clear()
    other = await login(client)
    assert other.status_code == 200
    survivor = client.cookies["refresh_token"]

    client.cookies.clear()
    client.cookies.set("refresh_token", stolen, path="/api/v1/auth")
    assert (await client.post(REFRESH)).status_code == 401

    client.cookies.clear()
    client.cookies.set("refresh_token", survivor, path="/api/v1/auth")
    assert (await client.post(REFRESH)).status_code == 200


async def test_expired_refresh_token_is_refused(client, harness):
    await client.post(REGISTER, json=reg_body())
    async with harness.app.state.sessionmaker() as s:
        await s.execute(
            update(RefreshToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
        await s.commit()
    r = await client.post(REFRESH)
    assert r.status_code == 401 and r.json()["error"]["code"] == "TOKEN_EXPIRED"


async def test_only_a_hash_of_the_refresh_token_is_stored(client, harness):
    await client.post(REGISTER, json=reg_body())
    raw = client.cookies["refresh_token"]
    async with harness.app.state.sessionmaker() as s:
        hashes = (await s.execute(select(RefreshToken.token_hash))).scalars().all()
    assert raw not in hashes and all(len(h) == 64 for h in hashes)


async def test_concurrent_refreshes_with_one_token_cannot_both_win(client, harness):
    await client.post(REGISTER, json=reg_body())
    token = client.cookies["refresh_token"]
    client.cookies.clear()

    async def attempt() -> int:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=harness.app),
            base_url="http://test",
            cookies={"refresh_token": token},
        ) as c:
            return (await c.post(REFRESH)).status_code

    codes = sorted(await asyncio.gather(attempt(), attempt()))
    assert codes.count(200) == 1


async def test_logout_revokes_the_family_and_clears_the_cookie(client):
    await client.post(REGISTER, json=reg_body())
    token = client.cookies["refresh_token"]
    r = await client.post(LOGOUT)
    assert r.status_code == 204
    assert (
        "refresh_token=" in r.headers["set-cookie"]
        and "max-age=0" in r.headers["set-cookie"].lower()
    )
    client.cookies.set("refresh_token", token, path="/api/v1/auth")
    assert (await client.post(REFRESH)).status_code == 401


async def test_logout_without_a_session_is_harmless(client):
    assert (await client.post(LOGOUT)).status_code == 204


@pytest.mark.parametrize("path", [REFRESH, LOGOUT])
async def test_cookie_endpoints_refuse_a_foreign_origin(client, path):
    await client.post(REGISTER, json=reg_body())
    r = await client.post(path, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


async def test_cookie_endpoints_accept_the_app_origin(client, harness):
    await client.post(REGISTER, json=reg_body())
    r = await client.post(REFRESH, headers={"Origin": harness.settings.frontend_origin})
    assert r.status_code == 200
