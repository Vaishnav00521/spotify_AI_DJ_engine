import pytest

from app.services.tracks import sniff_audio


@pytest.mark.parametrize(
    ("head", "kind"),
    [
        (b"OggS\x00\x02" + b"\x00" * 10, "ogg"),
        (b"RIFF\x24\x08\x00\x00WAVEfmt ", "wav"),
        (b"ID3\x04\x00\x00" + b"\x00" * 10, "mp3"),
        (b"\xff\xfb\x90\x00" + b"\x00" * 12, "mp3"),
        (b"\xff\xf3\x90\x00" + b"\x00" * 12, "mp3"),
    ],
)
def test_known_audio_is_recognised_from_its_first_bytes(head, kind):
    assert sniff_audio(head) == kind


@pytest.mark.parametrize(
    "head",
    [
        b"",
        b"O",
        b"hello world, not audio",
        b"RIFF\x24\x08\x00\x00AVI LIST",
        b"\xff\xf1\x50\x80" + b"\x00" * 12,
        b"\xff\xe0\x00\x00",
        b"\xff\xeb\x90\x00",
        b"<html><script>alert(1)</script>",
        b"\x89PNG\r\n\x1a\n" + b"\x00" * 8,
        b"MZ\x90\x00" + b"\x00" * 12,
    ],
)
def test_anything_else_is_refused(head):
    assert sniff_audio(head) is None
