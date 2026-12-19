from __future__ import annotations

from pathlib import Path

import pytest
from starlette.formparsers import MultiPartParser

from app.services import tracks as track_service
from tests.conftest import make_settings


@pytest.fixture
def app_settings(migrated_url, tmp_path):
    return make_settings(
        database_url=migrated_url,
        bcrypt_rounds=4,
        rate_limit_enabled=False,
        gateway_autotick=False,
        media_dir=str(tmp_path),
    )


OGG = b"OggS" + b"\x00" * 64
WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 32
MP3 = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 64
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 32


@pytest.fixture
async def admin(make_user, catalogue):
    return await make_user("boss", admin=True)


def audio_url(track="t_2001"):
    return f"/api/v1/admin/tracks/{track}/audio"


def cover_url(track="t_2001"):
    return f"/api/v1/admin/tracks/{track}/cover"


def tree(root: Path) -> set[str]:
    return {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize(
    "filename",
    [
        "../../../etc/passwd.ogg",
        "..\\..\\windows\\system32\\x.ogg",
        "/etc/cron.d/evil.ogg",
        "C:\\evil.ogg",
        "evil\x00.ogg",
        "%2e%2e%2f%2e%2e%2fevil.ogg",
        "..%c0%af..%c0%afevil.ogg",
        "ｅｖｉｌ．ｏｇｇ",
        "a" * 400 + ".ogg",
    ],
)
async def test_the_client_filename_never_reaches_the_file_system(client, admin, tmp_path, filename):
    r = await client.post(
        audio_url(), files={"file": (filename, OGG, "audio/ogg")}, headers=admin.headers
    )
    assert r.status_code == 200, r.text
    assert r.json()["audioAssetUrl"] == "/media/tracks/t_2001.ogg"
    assert tree(tmp_path) == {"tracks/t_2001.ogg"}
    outside = {p.name for p in tmp_path.parent.iterdir() if p.is_file()}
    assert not any("evil" in n or "passwd" in n for n in outside)


@pytest.mark.parametrize(
    ("name", "body", "ctype"),
    [
        ("song.ogg", b"#!/bin/sh\nrm -rf /\n", "audio/ogg"),
        ("song.mp3", b"<html><script>alert(1)</script></html>", "audio/mpeg"),
        ("song.wav", b"MZ\x90\x00" + b"\x00" * 64, "audio/wav"),
        ("song.ogg", b"", "audio/ogg"),
        ("song.ogg", b"Ogg", "audio/ogg"),
        ("song.wav", b"RIFF\x00\x00\x00\x00AVI " + b"\x00" * 16, "audio/wav"),
        ("song.ogg", PNG, "audio/ogg"),
    ],
)
async def test_audio_is_judged_by_its_bytes_not_its_name_or_type(
    client, admin, tmp_path, name, body, ctype
):
    r = await client.post(audio_url(), files={"file": (name, body, ctype)}, headers=admin.headers)
    assert r.status_code == 422
    assert tree(tmp_path) == set()


@pytest.mark.parametrize(
    ("name", "body", "ctype"),
    [
        (
            "c.svg",
            b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
            "image/svg+xml",
        ),
        ("c.png", b'<svg onload="alert(1)"></svg>', "image/png"),
        ("c.gif", b"GIF89a" + b"\x00" * 32, "image/gif"),
        ("c.png", b"<html></html>", "image/png"),
        ("c.png", OGG, "image/png"),
        ("c.png", b"", "image/png"),
    ],
)
async def test_covers_refuse_svg_gif_and_anything_that_is_not_an_image(
    client, admin, tmp_path, name, body, ctype
):
    r = await client.post(cover_url(), files={"file": (name, body, ctype)}, headers=admin.headers)
    assert r.status_code == 422
    assert tree(tmp_path) == set()


async def test_an_oversized_audio_file_is_refused_and_nothing_is_stored(client, admin, tmp_path):
    big = OGG + b"\x00" * track_service.MAX_AUDIO_BYTES
    r = await client.post(audio_url(), files={"file": ("big.ogg", big)}, headers=admin.headers)
    assert r.status_code == 413 and r.json()["error"]["code"] == "FILE_TOO_LARGE"
    assert tree(tmp_path) == set()


async def test_an_oversized_cover_is_refused_and_nothing_is_stored(client, admin, tmp_path):
    big = PNG + b"\x00" * track_service.MAX_COVER_BYTES
    r = await client.post(cover_url(), files={"file": ("big.png", big)}, headers=admin.headers)
    assert r.status_code == 413
    assert tree(tmp_path) == set()


async def test_a_file_exactly_at_the_limit_is_accepted(client, admin):
    ok = OGG + b"\x00" * (track_service.MAX_AUDIO_BYTES - len(OGG))
    r = await client.post(audio_url(), files={"file": ("ok.ogg", ok)}, headers=admin.headers)
    assert r.status_code == 200


async def test_an_unknown_track_gets_a_404_and_no_file(client, admin, tmp_path):
    r = await client.post(
        audio_url("t_999999"), files={"file": ("a.ogg", OGG)}, headers=admin.headers
    )
    assert r.status_code == 404
    assert tree(tmp_path) == set()


async def test_replacing_a_file_removes_the_old_format(client, admin, tmp_path):
    await client.post(audio_url(), files={"file": ("a.ogg", OGG)}, headers=admin.headers)
    await client.post(audio_url(), files={"file": ("a.wav", WAV)}, headers=admin.headers)
    assert tree(tmp_path) == {"tracks/t_2001.wav"}


@pytest.mark.parametrize(
    ("data", "ext", "ctype"),
    [(PNG, "png", "image/png"), (JPG, "jpg", "image/jpeg"), (WEBP, "webp", "image/webp")],
)
async def test_covers_are_served_with_a_fixed_image_type_and_nosniff(
    client, admin, data, ext, ctype
):
    r = await client.post(cover_url(), files={"file": ("x.bin", data)}, headers=admin.headers)
    assert r.status_code == 200
    url = r.json()["coverAssetUrl"]
    assert url.startswith(f"/media/covers/t_2001.{ext}?v=")
    served = await client.get(url)
    assert served.status_code == 200
    assert served.headers["content-type"] == ctype
    assert served.headers["x-content-type-options"] == "nosniff"


async def test_a_polyglot_with_valid_magic_bytes_is_inert_when_served(client, admin):
    page = OGG + b"<html><script>alert(document.cookie)</script></html>"
    r = await client.post(audio_url(), files={"file": ("x.ogg", page)}, headers=admin.headers)
    assert r.status_code == 200
    served = await client.get("/media/tracks/t_2001.ogg")
    assert served.headers["content-type"] == "audio/ogg"
    assert served.headers["x-content-type-options"] == "nosniff"
    assert "html" not in served.headers["content-type"]


@pytest.mark.parametrize(
    "path",
    [
        "/media/../.env",
        "/media/%2e%2e/.env",
        "/media/%2e%2e/%2e%2e/etc/passwd",
        "/media/..%2f..%2fetc/passwd",
        "/media/tracks/..%5c..%5c.env",
        "/media/tracks/%00",
        "/media/tracks/",
        "/media/",
        "/media",
    ],
)
async def test_media_never_escapes_lists_or_leaks(client, admin, path):
    await client.post(audio_url(), files={"file": ("a.ogg", OGG)}, headers=admin.headers)
    r = await client.get(path)
    assert r.status_code in (301, 307, 308, 400, 404)
    assert "t_2001" not in r.text and "root:" not in r.text and "JWT_SECRET" not in r.text


async def test_no_partial_files_are_left_behind(client, admin, tmp_path):
    await client.post(audio_url(), files={"file": ("a.ogg", OGG)}, headers=admin.headers)
    assert not [p for p in tmp_path.rglob("*.part")]


@pytest.mark.parametrize("who", ["anonymous", "listener"])
async def test_sec001_the_upload_body_is_not_parsed_before_the_caller_is_authorised(
    client, make_user, catalogue, monkeypatch, who
):
    parsed: list[int] = []
    original = MultiPartParser.parse

    async def counting(self):
        parsed.append(1)
        return await original(self)

    monkeypatch.setattr(MultiPartParser, "parse", counting)
    headers = {} if who == "anonymous" else (await make_user("plain")).headers
    r = await client.post(
        audio_url(), files={"file": ("a.ogg", OGG + b"\x00" * 200_000)}, headers=headers
    )
    assert r.status_code in (401, 403)
    assert not parsed, "the multipart body was read and spooled before authorisation"
