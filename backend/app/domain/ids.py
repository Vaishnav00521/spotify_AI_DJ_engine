import re
import secrets

INVITE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
INVITE_RE = re.compile(r"SP-(?:[A-HJ-NP-Z2-9]{4}|[A-HJ-NP-Z2-9]{6})")
INVITE_LENGTH = 6


def new_invite_code() -> str:
    return "SP-" + "".join(secrets.choice(INVITE_ALPHABET) for _ in range(INVITE_LENGTH))


def normalise_invite_code(raw: str) -> str:
    code = raw.strip().upper()
    if not code.startswith("SP-"):
        code = "SP-" + code
    return code


def is_valid_invite_code(code: str) -> bool:
    return INVITE_RE.fullmatch(code) is not None


def new_lounge_id() -> str:
    return "lg_" + secrets.token_hex(4)
