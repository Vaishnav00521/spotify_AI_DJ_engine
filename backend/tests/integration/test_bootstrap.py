import pytest
from pydantic import SecretStr
from sqlalchemy import func, select

from app.auth.passwords import verify_password
from app.db.models import DjLounge, Interaction, Track, User
from scripts import bootstrap
from scripts.bootstrap import BootstrapError
from tests.conftest import make_settings

ADMIN_EMAIL = "owner@studio.test"
ADMIN_PASSWORD = "a-long-production-password"


@pytest.fixture
def media(tmp_path):
    folder = tmp_path / "tracks"
    folder.mkdir()
    (folder / "t_2001.ogg").write_bytes(b"OggS")
    return tmp_path


@pytest.fixture
def boot_settings(migrated_url, media):
    return make_settings(
        database_url=migrated_url,
        bcrypt_rounds=4,
        media_dir=str(media),
        app_env="production",
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
    )


@pytest.fixture
async def fresh(harness):
    async with harness.app.state.sessionmaker() as s:
        yield s


async def _count(db, model):
    return (await db.execute(select(func.count()).select_from(model))).scalar_one()


async def test_it_creates_the_catalogue_and_one_admin_and_nothing_else(
    harness, fresh, boot_settings
):
    result = await bootstrap.run(boot_settings)
    assert result == {
        "catalogue": "imported",
        "tracks": 60,
        "admin": "created",
        "email": ADMIN_EMAIL,
    }
    users = (await fresh.execute(select(User))).scalars().all()
    assert [(u.email, u.role) for u in users] == [(ADMIN_EMAIL, "admin")]
    assert await _count(fresh, DjLounge) == 0
    assert await _count(fresh, Interaction) == 0
    assert await verify_password(ADMIN_PASSWORD, users[0].password_hash, 4)


async def test_the_admin_can_sign_in_through_the_api(harness, client, boot_settings):
    await bootstrap.run(boot_settings)
    ok = await client.post(
        "/api/v1/auth/login", data={"username": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert ok.status_code == 200
    me = await client.get(
        "/api/v1/users/me", headers={"Authorization": f"Bearer {ok.json()['accessToken']}"}
    )
    assert me.json()["role"] == "admin"


async def test_running_it_again_changes_nothing_and_keeps_admin_edits(
    harness, fresh, boot_settings
):
    await bootstrap.run(boot_settings)
    track = await fresh.get(Track, "t_2001")
    track.title = "Renamed by the admin"
    await fresh.commit()
    again = await bootstrap.run(boot_settings)
    assert again == {"catalogue": "kept", "tracks": 60, "admin": "exists", "email": ADMIN_EMAIL}
    await fresh.refresh(track)
    assert track.title == "Renamed by the admin"
    assert await _count(fresh, User) == 1


async def test_a_second_run_does_not_reset_the_admin_password(harness, fresh, boot_settings):
    await bootstrap.run(boot_settings)
    changed = boot_settings.model_copy(
        update={"bootstrap_admin_password": SecretStr("a-different-long-password")}
    )
    await bootstrap.run(changed)
    user = (await fresh.execute(select(User))).scalar_one()
    await fresh.refresh(user)
    assert await verify_password(ADMIN_PASSWORD, user.password_hash, 4)


async def test_it_refuses_to_import_without_audio_unless_told_to(
    harness, fresh, boot_settings, tmp_path
):
    empty = tmp_path / "empty"
    empty.mkdir()
    settings = boot_settings.model_copy(update={"media_dir": str(empty)})
    with pytest.raises(BootstrapError, match="generate_audio"):
        await bootstrap.run(settings)
    assert await _count(fresh, Track) == 0
    result = await bootstrap.run(settings, allow_missing_audio=True)
    assert result["catalogue"] == "imported"
    track = await fresh.get(Track, "t_2001")
    assert track.audio_asset_url is None


async def test_an_existing_non_admin_account_is_never_promoted(harness, fresh, boot_settings):
    fresh.add(User(email=ADMIN_EMAIL, display_name="Someone", role="listener", password_hash="x"))
    await fresh.commit()
    with pytest.raises(BootstrapError, match="already exists"):
        await bootstrap.run(boot_settings)
    user = (await fresh.execute(select(User))).scalar_one()
    assert user.role == "listener"


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"bootstrap_admin_email": None}, "BOOTSTRAP_ADMIN_EMAIL"),
        ({"bootstrap_admin_email": "not-an-email"}, "BOOTSTRAP_ADMIN_EMAIL"),
        ({"bootstrap_admin_password": None}, "BOOTSTRAP_ADMIN_PASSWORD is not set"),
        ({"bootstrap_admin_password": SecretStr("short-pass1")}, "at least 12"),
        ({"bootstrap_admin_password": SecretStr("change-me-with-a-long-tail")}, "placeholder"),
    ],
)
async def test_bad_admin_settings_are_refused_before_anything_is_written(
    harness, fresh, boot_settings, overrides, message
):
    with pytest.raises(BootstrapError, match=message):
        await bootstrap.run(boot_settings.model_copy(update=overrides))
    assert await _count(fresh, User) == 0
    assert await _count(fresh, Track) == 0
