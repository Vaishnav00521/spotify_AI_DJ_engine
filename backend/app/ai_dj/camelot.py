import re
from dataclasses import dataclass
from enum import StrEnum

_KEY_RE = re.compile(r"(1[0-2]|[1-9])([AB])")

ALL_KEYS: tuple[str, ...] = tuple(f"{n}{letter}" for letter in "AB" for n in range(1, 13))
KEY_HELP = "Use 1A-12A or 1B-12B"


class KeyRelation(StrEnum):
    IDENTICAL = "identical"
    ADJACENT = "adjacent"
    RELATIVE = "relative"
    CLASH = "clash"


@dataclass(frozen=True)
class CamelotKey:
    number: int
    letter: str


def parse_key(code: str) -> CamelotKey:
    match = _KEY_RE.fullmatch(code) if isinstance(code, str) else None
    if match is None:
        raise ValueError(f"{code!r} is not a valid Camelot key. {KEY_HELP}")
    return CamelotKey(number=int(match.group(1)), letter=match.group(2))


def is_valid_key(code: object) -> bool:
    return isinstance(code, str) and _KEY_RE.fullmatch(code) is not None


def relation(current: str, candidate: str) -> KeyRelation:
    a, b = parse_key(current), parse_key(candidate)
    if a == b:
        return KeyRelation.IDENTICAL
    if a.letter == b.letter and (a.number - b.number) % 12 in (1, 11):
        return KeyRelation.ADJACENT
    if a.number == b.number:
        return KeyRelation.RELATIVE
    return KeyRelation.CLASH


def is_minor(code: str) -> bool:
    return parse_key(code).letter == "A"


def root_pitch_class(code: str) -> int:
    key = parse_key(code)
    major_root = ((key.number - 8) * 7) % 12
    return major_root if key.letter == "B" else (major_root + 9) % 12
