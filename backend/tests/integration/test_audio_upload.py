import httpx
import pytest

from app.main import create_app

ADMIN = "/api/v1/admin/tracks"
OGG = b"OggS\x00\x02" + b"\x01" * 200
WAV = b"RIFF\x24\x08\x00\x00WAVEfmt " + b"\x02" * 200
MP3 = b"ID3\x04\x00\x00" + b"\x03" * 200
MAX = 25 * 1024 * 1024


@pytest.fixture
async def upload(harness, make_user, catalogue, tmp_path):
    media = tmp_path / "media"
    settings = harness.settings.model_copy(update={"media_dir": str(media)})
    app = create_app(settings)
    admin = await make_user("boss", admin=True)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:

        async def send(track_id, content, name="clip.ogg", who=admin):
            return await client.post(
                f"{ADMIN}/{track_id}/audio",
                files={"file": (name, content, "application/octet-stream")},
                headers=who.headers,
            )

        yield type(
            "Upload",
            (),
            {
                "client": client,
                "send": staticmethod(send),
                "media": media,
                "app": app,
                "admin": admin,
            },
        )
    await app.state.engine.dispose()


async def test_an_ogg_upload_is_stored_under_a_server_made_name_and_linked(upload):
    r = await upload.send("t_2001", OGG, name="../../evil name.ogg")
    assert r.status_code == 200, r.text
    assert r.json() == {"audioAssetUrl": "/media/tracks/t_2001.ogg"}
    stored = upload.media / "tracks"
    assert [p.name for p in stored.iterdir()] == ["t_2001.ogg"]
    assert (stored / "t_2001.ogg").read_bytes() == OGG
    detail = await upload.client.get("/api/v1/tracks/t_2001", headers=upload.admin.headers)
    assert detail.json()["audioAssetUrl"] == "/media/tracks/t_2001.ogg"


async def test_the_uploaded_file_is_served_with_an_audio_type(upload):
    await upload.send("t_2001", WAV, name="x.wav")
    served = await upload.client.get("/media/tracks/t_2001.wav")
    assert served.status_code == 200
    assert served.headers["content-type"].startswith("audio/")
    assert served.headers["x-content-type-options"] == "nosniff"
    assert served.content == WAV


@pytest.mark.parametrize(("content", "ext"), [(OGG, "ogg"), (WAV, "wav"), (MP3, "mp3")])
async def test_each_supported_type_is_accepted_whatever_the_filename_says(upload, content, ext):
    r = await upload.send("t_2002", content, name="song.bin")
    assert r.status_code == 200, r.text
    assert r.json()["audioAssetUrl"] == f"/media/tracks/t_2002.{ext}"


async def test_a_new_upload_replaces_the_old_file_of_another_type(upload):
    await upload.send("t_2001", OGG)
    r = await upload.send("t_2001", MP3, name="again.mp3")
    assert r.json()["audioAssetUrl"] == "/media/tracks/t_2001.mp3"
    assert sorted(p.name for p in (upload.media / "tracks").iterdir()) == ["t_2001.mp3"]


@pytest.mark.parametrize(
    "content",
    [
        b"just some text",
        b"<html><script>alert(1)</script></html>",
        b"\x89PNG\r\n\x1a\n" + b"\x00" * 40,
    ],
)
async def test_the_type_comes_from_the_content_not_the_name(upload, content):
    r = await upload.send("t_2001", content, name="totally-audio.ogg")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "file" in r.json()["error"]["details"]["fields"]
    assert not (upload.media / "tracks").exists()


async def test_an_empty_file_is_refused(upload):
    r = await upload.send("t_2001", b"")
    assert r.status_code == 422
    assert r.json()["error"]["details"]["fields"]["file"] == "The file is empty."


async def test_a_file_over_25_mb_is_refused_and_exactly_25_mb_is_kept(upload):
    too_big = await upload.send("t_2001", OGG + b"\x00" * (MAX - len(OGG) + 1))
    assert too_big.status_code == 413
    assert too_big.json()["error"]["code"] == "FILE_TOO_LARGE"
    assert not (upload.media / "tracks").exists()
    exact = await upload.send("t_2001", OGG + b"\x00" * (MAX - len(OGG)))
    assert exact.status_code == 200
    assert (upload.media / "tracks" / "t_2001.ogg").stat().st_size == MAX


async def test_an_unknown_track_is_404_and_writes_nothing(upload):
    r = await upload.send("t_9999", OGG)
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
    assert not (upload.media / "tracks").exists()


async def test_a_track_id_that_tries_to_leave_the_folder_finds_no_track(upload):
    r = await upload.client.post(
        f"{ADMIN}/..%2F..%2Fescape/audio",
        files={"file": ("a.ogg", OGG, "audio/ogg")},
        headers=upload.admin.headers,
    )
    assert r.status_code in (404, 422)
    assert not (upload.media / "tracks").exists()


async def test_only_an_admin_may_upload(upload, make_user):
    listener = await make_user("fan")
    r = await upload.send("t_2001", OGG, who=listener)
    assert r.status_code == 403
    assert not (upload.media / "tracks").exists()


async def test_the_gateways_track_cache_learns_the_new_audio_address(upload):
    before = await upload.app.state.gateway.catalogue.get("t_2001")
    assert before is not None and before.audio_url is None
    await upload.send("t_2001", OGG)
    after = upload.app.state.gateway.catalogue.cached("t_2001")
    assert after is not None and after.audio_url == "/media/tracks/t_2001.ogg"
