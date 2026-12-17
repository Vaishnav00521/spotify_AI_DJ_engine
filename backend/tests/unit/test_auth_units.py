import time
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.auth.passwords import (
    MAX_BYTES,
    hash_password,
    password_problem,
    verify_password,
)
from app.auth.ratelimit import Limiters, SlidingWindowLimiter
from app.auth.rbac import ROLE_RANK, effective_role, has_at_least, role_rank
from app.auth.tokens import (
    decode_access_token,
    hash_refresh_token,
    issue_access_token,
    new_refresh_token,
)
from app.errors import AppError
from tests.conftest import make_settings

UID = uuid.uuid4()
NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def test_access_token_round_trips_with_the_documented_claims():
    s = make_settings()
    token, expires_in = issue_access_token(s, UID, "listener", NOW)
    assert expires_in == 900
    raw = jwt.decode(
        token, s.jwt_secret.get_secret_value(), algorithms=["HS256"], options={"verify_exp": False}
    )
    assert set(raw) == {"sub", "role", "jti", "iat", "exp"}
    assert raw["exp"] - raw["iat"] == 900
    claims = decode_access_token(s, token, NOW + timedelta(minutes=14, seconds=59))
    assert claims.user_id == UID and claims.role == "listener"


def test_token_is_expired_at_exactly_fifteen_minutes():
    s = make_settings()
    token, _ = issue_access_token(s, UID, "listener", NOW)
    with pytest.raises(AppError) as e:
        decode_access_token(s, token, NOW + timedelta(minutes=15))
    assert e.value.status == 401 and e.value.code == "TOKEN_EXPIRED"


def test_each_token_has_a_unique_id():
    s = make_settings()
    a, _ = issue_access_token(s, UID, "listener", NOW)
    b, _ = issue_access_token(s, UID, "listener", NOW)
    assert a != b


def test_token_signed_with_another_secret_is_rejected():
    other = make_settings(jwt_secret="a-completely-different-secret-" + "y" * 20)
    token, _ = issue_access_token(other, UID, "admin", NOW)
    with pytest.raises(AppError) as e:
        decode_access_token(make_settings(), token, NOW)
    assert e.value.code == "UNAUTHENTICATED"


def test_algorithm_none_is_rejected():
    s = make_settings()
    payload = {"sub": str(UID), "role": "admin", "jti": "x", "iat": 1, "exp": 9999999999}
    forged = jwt.encode(payload, key="", algorithm="none")
    with pytest.raises(AppError):
        decode_access_token(s, forged, NOW)


@pytest.mark.filterwarnings("ignore:The HMAC key")
def test_a_different_hmac_algorithm_is_rejected():
    s = make_settings()
    payload = {"sub": str(UID), "role": "admin", "jti": "x", "iat": 1, "exp": 9999999999}
    forged = jwt.encode(payload, s.jwt_secret.get_secret_value(), algorithm="HS512")
    with pytest.raises(AppError):
        decode_access_token(s, forged, NOW)


@pytest.mark.parametrize("missing", ["sub", "exp", "iat", "jti"])
def test_a_token_missing_a_required_claim_is_rejected(missing):
    s = make_settings()
    payload = {"sub": str(UID), "role": "listener", "jti": "x", "iat": 1, "exp": 9999999999}
    del payload[missing]
    token = jwt.encode(payload, s.jwt_secret.get_secret_value(), algorithm="HS256")
    with pytest.raises(AppError):
        decode_access_token(s, token, NOW)


def test_a_non_uuid_subject_is_rejected():
    s = make_settings()
    payload = {"sub": "not-a-uuid", "role": "listener", "jti": "x", "iat": 1, "exp": 9999999999}
    token = jwt.encode(payload, s.jwt_secret.get_secret_value(), algorithm="HS256")
    with pytest.raises(AppError):
        decode_access_token(s, token, NOW)


def test_garbage_is_rejected():
    for junk in ["", "abc", "a.b.c", "Bearer x"]:
        with pytest.raises(AppError):
            decode_access_token(make_settings(), junk, NOW)


def test_refresh_tokens_are_long_unique_and_hashed_deterministically():
    tokens = {new_refresh_token() for _ in range(200)}
    assert len(tokens) == 200 and all(len(t) >= 43 for t in tokens)
    t = next(iter(tokens))
    assert hash_refresh_token(t) == hash_refresh_token(t) and len(hash_refresh_token(t)) == 64
    assert t not in hash_refresh_token(t)


@pytest.mark.parametrize(
    ("pw", "problem"),
    [
        ("a" * 9, True),
        ("a" * 10, False),
        ("a" * 72, False),
        ("a" * 73, True),
        ("é" * 36, False),
        ("é" * 37, True),
    ],
)
def test_password_policy(pw, problem):
    assert (password_problem(pw) is not None) is problem


async def test_hash_verify_round_trip_and_wrong_password():
    h = await hash_password("correct-horse-battery", 4)
    assert h.startswith("$2b$04$") and "correct" not in h
    assert await verify_password("correct-horse-battery", h, 4) is True
    assert await verify_password("wrong-horse-battery", h, 4) is False


async def test_same_password_hashes_differently_each_time():
    assert await hash_password("correct-horse-battery", 4) != await hash_password(
        "correct-horse-battery", 4
    )


async def test_unknown_user_still_costs_a_hash_and_always_fails():
    h = await hash_password("correct-horse-battery", 10)
    t = time.perf_counter()
    assert await verify_password("correct-horse-battery", None, 10) is False
    unknown = time.perf_counter() - t
    t = time.perf_counter()
    assert await verify_password("wrong-horse-battery", h, 10) is False
    wrong = time.perf_counter() - t
    assert unknown > wrong * 0.4


async def test_over_long_password_fails_without_raising():
    assert await verify_password("x" * (MAX_BYTES + 1), "anything", 4) is False


def test_role_order():
    assert ROLE_RANK["listener"] < ROLE_RANK["co_dj"] < ROLE_RANK["host"] < ROLE_RANK["admin"]


@pytest.mark.parametrize("actual", ["listener", "co_dj", "host", "admin"])
@pytest.mark.parametrize("minimum", ["listener", "co_dj", "host", "admin"])
def test_has_at_least_matches_the_order(actual, minimum):
    assert has_at_least(actual, minimum) is (role_rank(actual) >= role_rank(minimum))


def test_unknown_roles_get_nothing():
    assert role_rank("superuser") == -1
    assert has_at_least("superuser", "listener") is False
    assert has_at_least("admin", "superuser") is False


def test_effective_role():
    assert effective_role("admin", None) == "admin"
    assert effective_role("admin", "listener") == "admin"
    assert effective_role("listener", "host") == "host"
    assert effective_role("listener", None) is None


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def test_limiter_allows_up_to_the_limit_then_blocks_with_retry_after():
    clock = Clock()
    lim = SlidingWindowLimiter(3, 60, clock)
    assert [lim.hit("k") for _ in range(3)] == [0, 0, 0]
    wait = lim.hit("k")
    assert 55 <= wait <= 61


def test_limiter_window_slides():
    clock = Clock()
    lim = SlidingWindowLimiter(2, 60, clock)
    lim.hit("k")
    clock.t += 30
    lim.hit("k")
    assert lim.hit("k") > 0
    clock.t += 31
    assert lim.hit("k") == 0
    assert lim.hit("k") > 0


def test_limiter_keys_are_independent_and_blocked_attempts_are_not_recorded():
    clock = Clock()
    lim = SlidingWindowLimiter(1, 60, clock)
    assert lim.hit("a") == 0 and lim.hit("b") == 0
    for _ in range(50):
        lim.hit("a")
    clock.t += 61
    assert lim.hit("a") == 0


def test_limiter_reset_and_disabled():
    lim = SlidingWindowLimiter(1, 60, Clock())
    lim.hit("k")
    assert lim.hit("k") > 0
    lim.reset("k")
    assert lim.hit("k") == 0
    off = SlidingWindowLimiter(1, 60, Clock(), enabled=False)
    assert all(off.hit("k") == 0 for _ in range(100))


def test_enforce_raises_429_with_a_retry_after_header():
    lim = SlidingWindowLimiter(1, 60, Clock())
    lim.enforce("k")
    with pytest.raises(AppError) as e:
        lim.enforce("k")
    assert e.value.status == 429 and e.value.code == "RATE_LIMITED"
    assert int(e.value.headers["Retry-After"]) > 0


def test_documented_limits():
    lim = Limiters(make_settings(rate_limit_enabled=True))
    assert (lim.login.limit, lim.login.window) == (10, 15 * 60)
    assert (lim.register.limit, lim.register.window) == (5, 3600)
    assert (lim.join.limit, lim.join.window) == (10, 60)
