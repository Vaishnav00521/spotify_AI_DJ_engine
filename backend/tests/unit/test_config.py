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
