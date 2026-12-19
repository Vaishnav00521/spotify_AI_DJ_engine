from __future__ import annotations

import uuid
from pathlib import Path

import pytest
import structlog
from sqlalchemy import text

from app.auth.ratelimit import SlidingWindowLimiter
from app.config import Settings
from tests.conftest import make_settings
from tests.integration.conftest import PASSWORD
from tests.integration.test_gateway_playback import start

GOLDEN = {
    "currentTrackId": "t_2001",
    "currentTs": 10,
    "candidateTrackIds": ["t_2002", "t_2003"],
    "currentSentimentScore": 0.5,
}


@pytest.fixture
def app_settings(migrated_url) -> Settings:
    return make_settings(
        database_url=migrated_url,
        bcrypt_rounds=4,
        rate_limit_enabled=True,
        gateway_autotick=False,
    )


async def test_sec006_a_flood_of_logins_for_different_emails_from_one_address_is_throttled(client):
    codes = []
    for i in range(80):
        r = await client.post(
            "/api/v1/auth/login",
            data={"username": f"victim{i}@example.com", "password": "guess-number-1"},
        )
        codes.append(r.status_code)
    assert 429 in codes, (
        "80 attempts against 80 different accounts from one address were all answered"
    )


def test_sec006_the_limiter_does_not_remember_an_unbounded_number_of_keys():
    now = [0.0]
    limiter = SlidingWindowLimiter(10, 900.0, clock=lambda: now[0])
    for i in range(25_000):
        limiter.hit(f"1.2.3.4|user{i}@example.com")
    assert len(limiter._hits) <= 10_000


async def test_sec007_guessing_invite_codes_across_several_accounts_is_throttled(
    client, make_user, catalogue
):
    accounts = [await make_user(f"guesser{i}") for i in range(3)]
    codes = []
    for account in accounts:
        for n in range(9):
            r = await client.post(
                "/api/v1/lounges/join",
                json={"inviteCode": f"SP-{'ABCD'[n % 4]}{'EFGH'[n % 4]}22"},
                headers=account.headers,
            )
            codes.append(r.status_code)
    assert 429 in codes, "27 wrong invite codes from one address were never throttled"


async def test_sec008_the_segue_endpoint_refuses_an_ended_lounge(client, team, harness):
    t = await team()
    await start(harness, t)
    assert (
        await client.post(f"/api/v1/lounges/{t.lounge.id}/end", headers=t.host.headers)
    ).status_code == 200
    r = await client.post(
        f"/api/v1/lounges/{t.lounge.id}/ai/segue", json=GOLDEN, headers=t.host.headers
    )
    assert r.status_code == 409


async def test_sec008_creating_lounges_is_limited_per_user(client, make_user, catalogue):
    user = await make_user("builder")
    codes = []
    for _ in range(40):
        r = await client.post(
            "/api/v1/lounges",
            json={"seedTrackId": "t_2001", "vibeProfile": "spam"},
            headers=user.headers,
        )
        codes.append(r.status_code)
    assert 429 in codes, "40 lounges in a row were created by one account"


async def test_sec009_the_application_does_not_run_as_a_database_superuser(harness):
    async with harness.app.state.engine.connect() as conn:
        row = (
            await conn.execute(
                text(
                    "select rolsuper, rolcreaterole, rolcreatedb "
                    "from pg_roles where rolname = current_user"
                )
            )
        ).one()
    assert tuple(row) == (False, False, False)


def test_sec010_the_backend_image_does_not_run_as_root():
    lines = [ln.strip() for ln in Path("Dockerfile").read_text().splitlines()]
    users = [ln.split()[1] for ln in lines if ln.upper().startswith("USER ")]
    assert users and users[-1].lower() not in {"root", "0"}


def test_sec010_python_dependencies_are_locked():
    names = ("requirements.txt", "requirements.lock", "uv.lock", "poetry.lock", "pylock.toml")
    assert any(Path(n).exists() for n in names)


@pytest.mark.parametrize(
    "header",
    ["content-security-policy", "referrer-policy", "permissions-policy"],
)
async def test_sec011_api_responses_carry_the_browser_hardening_headers(client, header):
    r = await client.get("/api/v1/health")
    assert header in r.headers


async def test_sec011_api_responses_cannot_be_framed(client):
    r = await client.get("/api/v1/health")
    csp = r.headers.get("content-security-policy", "")
    assert (
        r.headers.get("x-frame-options", "").upper() in {"DENY", "SAMEORIGIN"}
        or "frame-ancestors" in csp
    )


async def test_sec012_the_refresh_cookie_is_secure_when_the_frontend_is_https(
    migrated_url, monkeypatch
):
    import httpx

    monkeypatch.delenv("COOKIE_SECURE", raising=False)

    from app.main import create_app

    settings = make_settings(
        database_url=migrated_url,
        bcrypt_rounds=4,
        rate_limit_enabled=False,
        gateway_autotick=False,
        frontend_origin="https://app.example.com",
    )
    app = create_app(settings)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="https://test"
    ) as c:
        body = {
            "email": f"secure-{uuid.uuid4().hex[:8]}@example.com",
            "password": PASSWORD,
            "displayName": "Secure",
        }
        r = await c.post("/api/v1/auth/register", json=body)
        assert r.status_code == 201
        assert "secure" in [p.strip() for p in r.headers["set-cookie"].lower().split(";")]
    await app.state.engine.dispose()


async def test_sec014_an_rbac_denial_is_logged_with_the_user_id(client, make_user):
    user = await make_user("curious")
    with structlog.testing.capture_logs() as logs:
        r = await client.post("/api/v1/admin/recommender/retrain", headers=user.headers)
    assert r.status_code == 403
    assert any(str(user.id) in str(entry.values()) for entry in logs)


async def test_sec014_a_failed_login_is_logged_without_the_password(client, make_user):
    user = await make_user("typo")
    with structlog.testing.capture_logs() as logs:
        r = await client.post(
            "/api/v1/auth/login", data={"username": user.email, "password": "wrong-password-9"}
        )
    assert r.status_code == 401
    joined = " ".join(str(e) for e in logs)
    assert "wrong-password-9" not in joined
    assert any(e.get("event") not in {"request"} for e in logs)


async def test_sec014_an_admin_change_is_logged_with_the_admin_id(client, make_user, catalogue):
    admin = await make_user("boss", admin=True)
    body = {
        "title": "Audit Song", "artist": "Audit", "durationSeconds": 100,
        "acoustic": {"bpm": 120, "camelotKey": "8A", "energy": 0.5, "valence": 0.5},
    }  # fmt: skip
    with structlog.testing.capture_logs() as logs:
        r = await client.post("/api/v1/admin/tracks", json=body, headers=admin.headers)
    assert r.status_code == 201
    assert any(str(admin.id) in str(entry.values()) for entry in logs)
