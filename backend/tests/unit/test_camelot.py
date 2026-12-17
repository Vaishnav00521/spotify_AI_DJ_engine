import pytest

from app.ai_dj.camelot import (
    ALL_KEYS,
    KeyRelation,
    is_minor,
    is_valid_key,
    parse_key,
    relation,
    root_pitch_class,
)


def test_all_24_codes_parse_and_round_trip():
    assert len(ALL_KEYS) == 24 and len(set(ALL_KEYS)) == 24
    for code in ALL_KEYS:
        key = parse_key(code)
        assert f"{key.number}{key.letter}" == code
        assert 1 <= key.number <= 12 and key.letter in "AB"


@pytest.mark.parametrize(
    "bad",
    ["0A", "13B", "8C", "8a", "", " 8A", "8A ", "8A\n", "08A", "A8", "8", "AB", "-1A", "1.5A"],
)
def test_invalid_codes_are_rejected(bad):
    assert is_valid_key(bad) is False
    with pytest.raises(ValueError, match="not a valid Camelot key"):
        parse_key(bad)


@pytest.mark.parametrize("bad", [None, 8, 8.0, ["8A"], b"8A"])
def test_non_strings_are_rejected(bad):
    assert is_valid_key(bad) is False
    with pytest.raises(ValueError):
        parse_key(bad)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("8A", "8A", KeyRelation.IDENTICAL),
        ("8A", "7A", KeyRelation.ADJACENT),
        ("8A", "9A", KeyRelation.ADJACENT),
        ("8A", "8B", KeyRelation.RELATIVE),
        ("8B", "8A", KeyRelation.RELATIVE),
        ("8A", "3B", KeyRelation.CLASH),
        ("8A", "9B", KeyRelation.CLASH),
        ("8A", "10A", KeyRelation.CLASH),
        ("8A", "2A", KeyRelation.CLASH),
    ],
)
def test_relations(a, b, expected):
    assert relation(a, b) is expected


@pytest.mark.parametrize("letter", ["A", "B"])
def test_wrap_around_between_12_and_1_is_adjacent_both_ways(letter):
    assert relation(f"12{letter}", f"1{letter}") is KeyRelation.ADJACENT
    assert relation(f"1{letter}", f"12{letter}") is KeyRelation.ADJACENT


def test_wrap_does_not_cross_letters():
    assert relation("12A", "1B") is KeyRelation.CLASH


def test_relation_is_symmetric_for_every_pair():
    for a in ALL_KEYS:
        for b in ALL_KEYS:
            assert relation(a, b) is relation(b, a), (a, b)


def test_every_key_has_exactly_one_identical_two_adjacent_one_relative_partner():
    for a in ALL_KEYS:
        counts: dict[KeyRelation, int] = {}
        for b in ALL_KEYS:
            r = relation(a, b)
            counts[r] = counts.get(r, 0) + 1
        assert counts[KeyRelation.IDENTICAL] == 1
        assert counts[KeyRelation.ADJACENT] == 2
        assert counts[KeyRelation.RELATIVE] == 1
        assert counts[KeyRelation.CLASH] == 20


def test_root_pitch_classes_match_music_theory():
    assert root_pitch_class("8B") == 0
    assert root_pitch_class("8A") == 9
    assert root_pitch_class("9B") == 7
    assert root_pitch_class("1B") == 11
    assert root_pitch_class("12A") == 1
    assert is_minor("8A") and not is_minor("8B")


def test_relative_keys_share_notes_so_root_differs_by_a_minor_third():
    for n in range(1, 13):
        assert (root_pitch_class(f"{n}B") - root_pitch_class(f"{n}A")) % 12 == 3
