import os

import pytest

from app.config import Settings

TEST_JWT_SECRET = "test-only-secret-" + "x" * 32  # noqa: S105


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "database_url": "postgresql+asyncpg://nobody:nopass@127.0.0.1:1/none",
        "jwt_secret": TEST_JWT_SECRET,
        "anthropic_api_key": None,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def db_settings() -> Settings:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set; start the db service and export it")
    return make_settings(database_url=url)
