import asyncio
from functools import lru_cache

from pwdlib import PasswordHash
from pwdlib.hashers.bcrypt import BcryptHasher

MIN_LENGTH = 10
MAX_BYTES = 72


@lru_cache(maxsize=4)
def _hasher(rounds: int) -> PasswordHash:
    return PasswordHash((BcryptHasher(rounds=rounds),))


@lru_cache(maxsize=4)
def _dummy_hash(rounds: int) -> str:
    return _hasher(rounds).hash("not-a-real-password-" + "x" * 8)


def password_problem(password: str) -> str | None:
    if len(password) < MIN_LENGTH:
        return f"Password must be at least {MIN_LENGTH} characters."
    if len(password.encode("utf-8")) > MAX_BYTES:
        return f"Password must be at most {MAX_BYTES} bytes."
    return None


async def hash_password(password: str, rounds: int) -> str:
    return await asyncio.to_thread(_hasher(rounds).hash, password)


async def verify_password(password: str, stored_hash: str | None, rounds: int) -> bool:
    if len(password.encode("utf-8")) > MAX_BYTES:
        return False
    target = stored_hash or _dummy_hash(rounds)
    ok = await asyncio.to_thread(_hasher(rounds).verify, password, target)
    return ok and stored_hash is not None
