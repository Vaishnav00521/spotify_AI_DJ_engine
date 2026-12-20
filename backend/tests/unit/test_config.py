import pytest
from pydantic import ValidationError

from tests.conftest import make_settings


def test_defaults_match_the_spec():
    s = make_settings()
    assert s.access_token_minutes == 15
    assert s.outro_window_seconds == 20
    assert s.host_grace_seconds == 30
    assert s.llm_timeout_seconds == 2.5
    assert s.llm_provider == "gemini"
    assert s.llm_model_name == "gemini-3.5-flash-lite"


def test_short_jwt_secret_is_refused():
    with pytest.raises(ValidationError, match="at least 32 bytes"):
        make_settings(jwt_secret="too-short")


def test_placeholder_jwt_secret_is_refused():
    with pytest.raises(ValidationError, match="placeholder"):
        make_settings(jwt_secret="change-me-" + "x" * 40)


def test_more_than_one_worker_is_refused():
    with pytest.raises(ValidationError, match="must be 1"):
        make_settings(web_concurrency=2)


def test_access_token_lifetime_is_capped_at_one_hour():
    with pytest.raises(ValidationError):
        make_settings(access_token_minutes=61)


def test_blank_api_key_means_llm_disabled():
    assert make_settings(llm_api_key="   ").llm_enabled is False
    assert make_settings(llm_api_key="").llm_enabled is False


def test_api_key_enables_llm_and_is_never_shown_in_repr():
    s = make_settings(llm_api_key="fake-key-for-test-1234567890")
    assert s.llm_enabled is True
    assert "fake-key-for-test" not in repr(s)
    assert "x" * 32 not in repr(s)


def test_edge_secret_defaults_to_unset_and_blank_means_unset():
    assert make_settings().edge_shared_secret is None
    assert make_settings(edge_shared_secret="  ").edge_shared_secret is None
    assert make_settings().trusted_proxy_hops == 0


def test_short_or_placeholder_edge_secret_is_refused():
    with pytest.raises(ValidationError, match="at least 32 bytes"):
        make_settings(edge_shared_secret="short")
    with pytest.raises(ValidationError, match="placeholder"):
        make_settings(edge_shared_secret="change-me-" + "x" * 40)


def test_edge_secret_is_never_shown_in_repr():
    s = make_settings(edge_shared_secret="q" * 40)
    assert "q" * 40 not in repr(s)


def test_proxy_hops_are_bounded():
    with pytest.raises(ValidationError):
        make_settings(trusted_proxy_hops=6)
    with pytest.raises(ValidationError):
        make_settings(trusted_proxy_hops=-1)


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("postgresql://u:p@h:5432/d", "postgresql+asyncpg://u:p@h:5432/d"),
        ("postgres://u:p@h:5432/d", "postgresql+asyncpg://u:p@h:5432/d"),
        (
            "postgresql://u:p@h:5432/d?sslmode=require",
            "postgresql+asyncpg://u:p@h:5432/d?ssl=require",
        ),
        ("postgresql+asyncpg://u:p@h:5432/d", "postgresql+asyncpg://u:p@h:5432/d"),
    ],
)
def test_database_urls_are_given_the_async_driver(given, expected):
    s = make_settings(database_url=given, migration_database_url=given)
    assert s.database_url.get_secret_value() == expected
    assert s.migration_url == expected
