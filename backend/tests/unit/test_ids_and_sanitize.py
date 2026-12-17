import pytest

from app.domain.ids import (
    INVITE_ALPHABET,
    is_valid_invite_code,
    new_invite_code,
    new_lounge_id,
    normalise_invite_code,
)
from app.security.sanitize import sanitize_line, sanitize_text


def test_invite_alphabet_has_32_unambiguous_characters():
    assert len(INVITE_ALPHABET) == 32 == len(set(INVITE_ALPHABET))
    assert not set("0O1I") & set(INVITE_ALPHABET)


def test_generated_codes_are_valid_and_varied():
    codes = {new_invite_code() for _ in range(300)}
    assert all(is_valid_invite_code(c) for c in codes)
    assert len(codes) > 250


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("SP-9X2L", "SP-9X2L"), (" sp-9x2l ", "SP-9X2L"), ("9x2l", "SP-9X2L")],
)
def test_codes_are_normalised(raw, expected):
    assert normalise_invite_code(raw) == expected


@pytest.mark.parametrize(
    "bad", ["SP-9X2", "SP-9X2LL", "SP-0X2L", "SP-OX2L", "SP-1X2L", "XX-9X2L", ""]
)
def test_bad_codes_are_invalid(bad):
    assert not is_valid_invite_code(bad)


def test_lounge_ids_look_right_and_do_not_repeat():
    ids = {new_lounge_id() for _ in range(500)}
    assert len(ids) == 500 and all(i.startswith("lg_") and len(i) == 11 for i in ids)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("hello", "hello"),
        ("<script>alert(1)</script>hi", "hi"),
        ("<img src=x onerror=alert(1)>Nice", "Nice"),
        ("<b>bold</b> move", "bold move"),
        ("R&B and a < b", "R&B and a < b"),
        ("tom &amp; jerry", "tom & jerry"),
        ("  spaced  ", "spaced"),
        ("nul\x00byte\x07bell", "nulbytebell"),
        ("<style>body{display:none}</style>ok", "ok"),
        ("<a href='javascript:alert(1)'>click</a>", "click"),
        ("🔥 banger", "🔥 banger"),
    ],
)
def test_sanitize_text(raw, expected):
    assert sanitize_text(raw) == expected


def test_sanitize_text_keeps_newlines_but_sanitize_line_collapses_them():
    assert sanitize_text("a\nb") == "a\nb"
    assert sanitize_line("a \n  b\t c") == "a b c"


def test_sanitised_output_never_contains_an_executable_tag():
    for payload in ["<svg/onload=alert(1)>", "<iframe src=//evil></iframe>", "<script src=x>"]:
        out = sanitize_text(payload)
        assert "<" not in out or "script" not in out.lower()
        assert "onload" not in out and "<iframe" not in out
