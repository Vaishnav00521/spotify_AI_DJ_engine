from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.auth.ratelimit import Limiters
from app.db.models import PasswordResetToken, RefreshToken
from scripts import reset_password
from tests.conftest import make_settings
from tests.integration.conftest import PASSWORD

NEW_PASSWORD = "a-brand-new-passphrase"


async def issue(harness, admin, email):
    r = await harness.client.post(
        "/api/v1/admin/password-resets", json={"email": email}, headers=admin.headers
    )
    assert r.status_code == 201, r.text
    return r.json()


async def redeem(harness, token, password=NEW_PASSWORD, **headers):
    return await harness.client.post(
        "/api/v1/auth/password-reset",
        json={"token": token, "newPassword": password},
        headers=headers,
    )


async def login(harness, email, password):
    return await harness.client.post(
        "/api/v1/auth/login", data={"username": email, "password": password}
    )


async def test_an_admin_issues_a_link_and_the_person_sets_a_new_password(harness, make_user):
    admin = await make_user("boss", admin=True)
    person = await make_user("forgetful")
    issued = await issue(harness, admin, person.email.upper())
    assert issued["path"] == f"/reset-password#token={issued['token']}"
    assert (await redeem(harness, issued["token"])).status_code == 204
    assert (await login(harness, person.email, PASSWORD)).status_code == 401
    assert (await login(harness, person.email, NEW_PASSWORD)).status_code == 200


async def test_a_link_works_once(harness, make_user):
    admin = await make_user("boss", admin=True)
    person = await make_user("forgetful")
    token = (await issue(harness, admin, person.email))["token"]
    assert (await redeem(harness, token)).status_code == 204
    again = await redeem(harness, token, "another-new-passphrase")
    assert again.status_code == 400 and again.json()["error"]["code"] == "INVALID_RESET_TOKEN"
    assert (await login(harness, person.email, NEW_PASSWORD)).status_code == 200


async def test_a_new_link_cancels_the_older_one(harness, make_user):
    admin = await make_user("boss", admin=True)
    person = await make_user("forgetful")
    first = (await issue(harness, admin, person.email))["token"]
    second = (await issue(harness, admin, person.email))["token"]
    assert (await redeem(harness, first)).status_code == 400
    assert (await redeem(harness, second)).status_code == 204


async def test_an_expired_link_is_refused(harness, make_user):
    admin = await make_user("boss", admin=True)
    person = await make_user("forgetful")
    token = (await issue(harness, admin, person.email))["token"]
    async with harness.app.state.sessionmaker() as s:
        row = (await s.execute(select(PasswordResetToken))).scalar_one()
        row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await s.commit()
    r = await redeem(harness, token)
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_RESET_TOKEN"
    assert (await login(harness, person.email, PASSWORD)).status_code == 200


async def test_a_guessed_or_malformed_token_gets_the_same_answer(harness, make_user):
    await make_user("forgetful")
    wrong = await redeem(harness, "x" * 43)
    assert wrong.status_code == 400 and wrong.json()["error"]["code"] == "INVALID_RESET_TOKEN"
    assert (await redeem(harness, "short")).status_code == 422


async def test_the_new_password_must_meet_the_password_rules(harness, make_user):
    admin = await make_user("boss", admin=True)
    person = await make_user("forgetful")
    token = (await issue(harness, admin, person.email))["token"]
    assert (await redeem(harness, token, "short")).status_code == 422
    assert (await redeem(harness, token)).status_code == 204


async def test_a_reset_signs_every_session_out(harness, make_user):
    admin = await make_user("boss", admin=True)
    person = await make_user("forgetful")
    token = (await issue(harness, admin, person.email))["token"]
    await redeem(harness, token)
    async with harness.app.state.sessionmaker() as s:
        rows = (await s.execute(select(RefreshToken))).scalars().all()
        mine = [r for r in rows if str(r.user_id) == person.id]
        assert mine and all(r.revoked_at is not None for r in mine)


async def test_only_admins_can_issue_a_link(harness, make_user):
    person = await make_user("forgetful")
    other = await make_user("other")
    r = await harness.client.post(
        "/api/v1/admin/password-resets", json={"email": person.email}, headers=other.headers
    )
    assert r.status_code == 403
    anon = await harness.client.post("/api/v1/admin/password-resets", json={"email": person.email})
    assert anon.status_code == 401


async def test_an_unknown_email_is_a_404_for_the_admin(harness, make_user):
    admin = await make_user("boss", admin=True)
    r = await harness.client.post(
        "/api/v1/admin/password-resets", json={"email": "nobody@example.com"}, headers=admin.headers
    )
    assert r.status_code == 404


async def test_only_a_hash_of_the_token_is_stored(harness, make_user):
    admin = await make_user("boss", admin=True)
    person = await make_user("forgetful")
    token = (await issue(harness, admin, person.email))["token"]
    async with harness.app.state.sessionmaker() as s:
        row = (await s.execute(select(PasswordResetToken))).scalar_one()
    assert token not in row.token_hash and len(row.token_hash) == 64
    assert str(row.issued_by) == admin.id


async def test_a_cross_site_redeem_is_refused(harness, make_user):
    admin = await make_user("boss", admin=True)
    person = await make_user("forgetful")
    token = (await issue(harness, admin, person.email))["token"]
    r = await redeem(harness, token, Origin="https://evil.example")
    assert r.status_code == 403
    assert (await redeem(harness, token)).status_code == 204


async def test_redeeming_is_rate_limited_per_address(harness):
    harness.app.state.limiters = Limiters(make_settings(rate_limit_enabled=True))
    codes = [(await redeem(harness, "y" * 43)).status_code for _ in range(12)]
    assert codes.count(400) == 10 and codes[-1] == 429


async def test_the_operator_script_prints_a_working_link(harness, make_user, db_settings):
    person = await make_user("forgetful")
    link = await reset_password.run(person.email, harness.settings)
    base, _, token = link.partition("#token=")
    assert base == harness.settings.frontend_origin.rstrip("/") + "/reset-password"
    assert (await redeem(harness, token)).status_code == 204
    assert (await login(harness, person.email, NEW_PASSWORD)).status_code == 200
