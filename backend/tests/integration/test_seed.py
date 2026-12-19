import json
from pathlib import Path

import pytest
from sqlalchemy import func, select, update

from app.db.models import DjLounge, LoungeParticipant, Track, User
from app.domain.ids import is_valid_invite_code
from app.recommender import synthetic
from scripts import seed as seed_module
from scripts.seed import CATALOGUE, DEMO_LOUNGE_ID, SeedError, row_counts
from tests.conftest import make_settings

PASSWORDS = {
    "seed_admin_password": "admin-dev-password-1",
    "seed_host_password": "host-dev-password-2",
    "seed_codj_password": "codj-dev-password-3",
    "seed_listener_password": "listener-dev-password-4",
}


@pytest.fixture
def seed_settings(migrated_url, tmp_path):
    return make_settings(
        database_url=migrated_url, bcrypt_rounds=4, media_dir=str(tmp_path), **PASSWORDS
    )


@pytest.fixture
async def fresh(harness):
    async with harness.app.state.sessionmaker() as s:
        yield s


def expected_counts():
    tracks = json.loads(CATALOGUE.read_text(encoding="utf-8"))["tracks"]
    return {
        "users": 4 + 40,
        "tracks": 60,
        "track_timeline_events": sum(len(t["timeline"]) for t in tracks),
        "dj_lounges": 1,
        "lounge_participants": 2,
        "interactions": len(
            synthetic.generate(
                synthetic.labels_from_catalogue(tracks),
                {t["id"]: t["durationSeconds"] for t in tracks},
            )
        ),
    }


async def test_seed_creates_what_the_plan_says(harness, fresh, seed_settings):
    counts = await seed_module.run(seed_settings)
    assert counts == expected_counts()


async def test_running_the_seed_twice_changes_no_row_count(harness, fresh, seed_settings):
    first = await seed_module.run(seed_settings)
    second = await seed_module.run(seed_settings)
    third = await seed_module.run(seed_settings)
    assert first == second == third == expected_counts()


async def test_role_accounts_and_the_demo_lounge(harness, fresh, seed_settings):
    await seed_module.run(seed_settings)
    users = {u.email: u for u in (await fresh.execute(select(User))).scalars()}
    assert users["admin@example.com"].role == "admin"
    for email in ("host@example.com", "codj@example.com", "listener@example.com"):
        assert users[email].role == "listener"

    lounge = await fresh.get(DjLounge, DEMO_LOUNGE_ID)
    assert is_valid_invite_code(lounge.invite_code) and lounge.invite_code != "SP-DM42"
    first_code = lounge.invite_code
    await seed_module.run(seed_settings)
    await fresh.refresh(lounge)
    assert lounge.invite_code == first_code
    assert lounge.seed_track_id == "t_2001" and lounge.host_user_id == users["host@example.com"].id
    roles = {
        r.user_id: r.lounge_role for r in (await fresh.execute(select(LoungeParticipant))).scalars()
    }
    assert roles == {
        users["host@example.com"].id: "host",
        users["codj@example.com"].id: "co_dj",
    }


async def test_seeded_accounts_can_sign_in_with_the_environment_passwords(
    harness, client, fresh, seed_settings
):
    await seed_module.run(seed_settings)
    for email, key in [
        ("admin@example.com", "seed_admin_password"),
        ("host@example.com", "seed_host_password"),
        ("codj@example.com", "seed_codj_password"),
        ("listener@example.com", "seed_listener_password"),
    ]:
        r = await client.post(
            "/api/v1/auth/login", data={"username": email, "password": PASSWORDS[key]}
        )
        assert r.status_code == 200, (email, r.text)
        client.cookies.clear()
    wrong = await client.post(
        "/api/v1/auth/login",
        data={"username": "host@example.com", "password": PASSWORDS["seed_admin_password"]},
    )
    assert wrong.status_code == 401


async def test_the_seeded_listener_can_join_the_demo_lounge_by_code(
    harness, client, fresh, seed_settings
):
    await seed_module.run(seed_settings)
    login = await client.post(
        "/api/v1/auth/login",
        data={"username": "listener@example.com", "password": PASSWORDS["seed_listener_password"]},
    )
    headers = {"Authorization": f"Bearer {login.json()['accessToken']}"}
    code = (await fresh.get(DjLounge, DEMO_LOUNGE_ID)).invite_code
    r = await client.post("/api/v1/lounges/join", json={"inviteCode": code}, headers=headers)
    assert r.status_code == 200 and r.json()["loungeRole"] == "listener"


async def test_the_seed_refuses_to_run_in_production(harness, fresh, seed_settings):
    production = seed_settings.model_copy(update={"app_env": "production"})
    with pytest.raises(SeedError):
        await seed_module.run(production)


async def test_synthetic_users_exist_but_nobody_can_sign_in_as_them(
    harness, client, fresh, seed_settings
):
    await seed_module.run(seed_settings)
    synthetic = (
        (await fresh.execute(select(User).where(User.email.like("synthetic%@seed.example"))))
        .scalars()
        .all()
    )
    assert len(synthetic) == 40
    assert len({u.password_hash for u in synthetic}) == 1
    for guess in (*PASSWORDS.values(), "password", "synthetic01"):
        r = await client.post(
            "/api/v1/auth/login", data={"username": "synthetic01@seed.example", "password": guess}
        )
        assert r.status_code == 401


async def test_reseeding_does_not_reset_a_changed_password_but_does_repair_a_role(
    harness, client, fresh, seed_settings
):
    await seed_module.run(seed_settings)
    host = (await fresh.execute(select(User).where(User.email == "host@example.com"))).scalar_one()
    admin = (
        await fresh.execute(select(User).where(User.email == "admin@example.com"))
    ).scalar_one()
    host_id, admin_id, original = host.id, admin.id, host.password_hash
    await fresh.execute(update(User).where(User.id == admin_id).values(role="listener"))
    await fresh.commit()

    await seed_module.run(seed_settings)
    fresh.expire_all()
    assert (await fresh.get(User, host_id)).password_hash == original
    assert (await fresh.get(User, admin_id)).role == "admin"


async def test_reseeding_restores_edited_catalogue_rows_and_keeps_added_ones(
    harness, fresh, seed_settings
):
    await seed_module.run(seed_settings)
    await fresh.execute(update(Track).where(Track.id == "t_2001").values(title="Edited", bpm=99))
    fresh.add(
        Track(
            id="t_9001",
            title="Mine",
            artist="Me",
            duration_seconds=60,
            bpm=100,
            camelot_key="1A",
            energy=0.5,
            valence=0.5,
        )  # fmt: skip
    )
    await fresh.commit()
    await seed_module.run(seed_settings)
    fresh.expire_all()
    t = await fresh.get(Track, "t_2001")
    assert (t.title, float(t.bpm)) == ("Night Drive", 124.0)
    assert await fresh.get(Track, "t_9001") is not None


async def test_audio_urls_follow_the_files_that_exist(harness, fresh, seed_settings):
    media = Path(seed_settings.media_dir) / "tracks"
    media.mkdir()
    (media / "t_2001.ogg").write_bytes(b"x")
    await seed_module.run(seed_settings)
    urls = dict((await fresh.execute(select(Track.id, Track.audio_asset_url))).all())
    assert urls["t_2001"] == "/media/tracks/t_2001.ogg"
    assert sum(u is not None for u in urls.values()) == 1

    (media / "t_2002.ogg").write_bytes(b"x")
    await seed_module.run(seed_settings)
    fresh.expire_all()
    urls = dict((await fresh.execute(select(Track.id, Track.audio_asset_url))).all())
    assert urls["t_2002"] == "/media/tracks/t_2002.ogg"


@pytest.mark.parametrize(
    ("override", "fragment"),
    [
        ({"seed_admin_password": None}, "SEED_ADMIN_PASSWORD is not set"),
        ({"seed_host_password": "change-me-dev-only"}, "placeholder"),
        ({"seed_codj_password": "short"}, "at least 10"),
        ({"seed_listener_password": "x" * 80}, "at most 72"),
    ],
)
async def test_the_seed_refuses_missing_placeholder_or_weak_passwords(
    harness, fresh, seed_settings, override, fragment
):
    bad = make_settings(
        database_url=seed_settings.database_url.get_secret_value(),
        bcrypt_rounds=4,
        media_dir=seed_settings.media_dir,
        **{**PASSWORDS, **override},
    )
    with pytest.raises(SeedError, match=fragment):
        await seed_module.run(bad)
    assert (await row_counts(fresh))["users"] == 0


async def test_every_seeded_track_passes_the_database_constraints_and_keys_are_unique(
    harness, fresh, seed_settings
):
    await seed_module.run(seed_settings)
    n = (await fresh.execute(select(func.count()).select_from(Track))).scalar_one()
    keys = (await fresh.execute(select(Track.camelot_key).distinct())).scalars().all()
    assert n == 60 and len(keys) >= 12
