import html
import re

import nh3

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def sanitize_text(raw: str) -> str:
    stripped = nh3.clean(raw, tags=set())
    return _CONTROL_CHARS.sub("", html.unescape(stripped)).strip()


def sanitize_line(raw: str) -> str:
    return " ".join(sanitize_text(raw).split())
