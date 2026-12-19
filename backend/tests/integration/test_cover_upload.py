import hashlib

import httpx
import pytest

from app.main import create_app

ADMIN = "/api/v1/admin/tracks"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x01" * 200
JPG = b"\xff\xd8\xff\xe0\x00\x10JFIF" + b"\x02" * 200
WEBP = b"RIFF\x24\x08\x00\x00WEBPVP8 " + b"\x03" * 200
MAX = 5 * 1024 * 1024


def version(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()[:10]


@pytest.fixture
async def upload(harness, make_user, catalogue, tmp_path):
    media = tmp_path / "media"
    settings = harness.settings.model_copy(update={"media_dir": str(media)})
    app = create_app(settings)
    admin = await make_user("boss", admin=True)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:

        async def send(track_id, content, name="cover.png", who=admin):
            return await client.post(
                f"{ADMIN}/{track_id}/cover",
                files={"file": (name, content, "application/octet-stream")},
                headers=who.headers,
            )

        async def remove(track_id, who=admin):
            return await client.delete(f"{ADMIN}/{track_id}/cover", headers=who.headers)

        yield type(
            "Upload",
            (),
            {
                "client": client,
                "send": staticmethod(send),
                "remove": staticmethod(remove),
                "media": media,
                "app": app,
                "admin": admin,
            },
        )
    await app.state.engine.dispose()


async def test_a_png_is_stored_under_a_server_made_name_and_linked(upload):
    r = await upload.send("t_2001", PNG, name="../../evil name.png")
    assert r.status_code == 200, r.text
    assert r.json() == {"coverAssetUrl": f"/media/covers/t_2001.png?v={version(PNG)}"}
    stored = upload.media / "covers"
    assert [p.name for p in stored.iterdir()] == ["t_2001.png"]
    assert (stored / "t_2001.png").read_bytes() == PNG
    detail = await upload.client.get("/api/v1/tracks/t_2001", headers=upload.admin.headers)
    assert detail.json()["coverAssetUrl"] == f"/media/covers/t_2001.png?v={version(PNG)}"


async def test_the_uploaded_file_is_served_with_an_image_type(upload):
    await upload.send("t_2001", WEBP, name="x.webp")
    served = await upload.client.get("/media/covers/t_2001.webp")
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/webp"
    assert served.headers["x-content-type-options"] == "nosniff"
    assert served.content == WEBP


@pytest.mark.parametrize(
    ("content", "ext", "served_as"),
    [(PNG, "png", "image/png"), (JPG, "jpg", "image/jpeg"), (WEBP, "webp", "image/webp")],
)
async def test_each_supported_type_is_accepted_whatever_the_filename_says(
    upload, content, ext, served_as
):
    r = await upload.send("t_2002", content, name="picture.bin")
    assert r.status_code == 200, r.text
    assert r.json()["coverAssetUrl"].startswith(f"/media/covers/t_2002.{ext}?v=")
    assert (await upload.client.get(f"/media/covers/t_2002.{ext}")).headers[
        "content-type"
    ] == served_as


async def test_a_new_upload_replaces_the_old_file_of_another_type_and_changes_the_version(upload):
    first = await upload.send("t_2001", PNG)
    second = await upload.send("t_2001", JPG, name="again.jpg")
    assert second.json()["coverAssetUrl"] == f"/media/covers/t_2001.jpg?v={version(JPG)}"
    assert first.json()["coverAssetUrl"] != second.json()["coverAssetUrl"]
    assert sorted(p.name for p in (upload.media / "covers").iterdir()) == ["t_2001.jpg"]


async def test_the_same_image_uploaded_again_keeps_the_same_address(upload):
    one = await upload.send("t_2001", PNG)
    two = await upload.send("t_2001", PNG)
    assert one.json() == two.json()


@pytest.mark.parametrize(
    "content",
    [
        b"just some text",
        b"<html><script>alert(1)</script></html>",
        b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
        b"GIF89a" + b"\x00" * 40,
        b"OggS\x00\x02" + b"\x01" * 100,
        b"RIFF\x24\x08\x00\x00WAVEfmt " + b"\x02" * 100,
    ],
)
async def test_the_type_comes_from_the_content_not_the_name(upload, content):
    r = await upload.send("t_2001", content, name="totally-an-image.png")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "file" in r.json()["error"]["details"]["fields"]
    assert not (upload.media / "covers").exists()


async def test_an_empty_file_is_refused(upload):
    r = await upload.send("t_2001", b"")
    assert r.status_code == 422
    assert r.json()["error"]["details"]["fields"]["file"] == "The file is empty."


async def test_a_file_over_5_mb_is_refused_and_exactly_5_mb_is_kept(upload):
    too_big = await upload.send("t_2001", PNG + b"\x00" * (MAX - len(PNG) + 1))
    assert too_big.status_code == 413
    assert too_big.json()["error"]["code"] == "FILE_TOO_LARGE"
    assert not (upload.media / "covers").exists()
    exact = await upload.send("t_2001", PNG + b"\x00" * (MAX - len(PNG)))
    assert exact.status_code == 200
    assert (upload.media / "covers" / "t_2001.png").stat().st_size == MAX


async def test_an_unknown_track_is_404_and_writes_nothing(upload):
    r = await upload.send("t_9999", PNG)
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
    assert not (upload.media / "covers").exists()


async def test_a_track_id_that_tries_to_leave_the_folder_finds_no_track(upload):
    r = await upload.client.post(
        f"{ADMIN}/..%2F..%2Fescape/cover",
        files={"file": ("a.png", PNG, "image/png")},
        headers=upload.admin.headers,
    )
    assert r.status_code in (404, 422)
    assert not (upload.media / "covers").exists()


async def test_only_an_admin_may_upload_or_remove(upload, make_user):
    listener = await make_user("fan")
    assert (await upload.send("t_2001", PNG, who=listener)).status_code == 403
    assert (await upload.remove("t_2001", who=listener)).status_code == 403
    assert not (upload.media / "covers").exists()


async def test_the_gateways_track_cache_learns_the_new_cover_address(upload):
    before = await upload.app.state.gateway.catalogue.get("t_2001")
    assert before is not None and before.cover_url is None
    await upload.send("t_2001", PNG)
    after = upload.app.state.gateway.catalogue.cached("t_2001")
    assert after is not None and after.cover_url == f"/media/covers/t_2001.png?v={version(PNG)}"


async def test_removing_a_cover_deletes_the_file_and_clears_the_address(upload):
    await upload.send("t_2001", PNG)
    r = await upload.remove("t_2001")
    assert r.status_code == 204 and r.content == b""
    assert list((upload.media / "covers").iterdir()) == []
    detail = await upload.client.get("/api/v1/tracks/t_2001", headers=upload.admin.headers)
    assert detail.json()["coverAssetUrl"] is None
    cached = upload.app.state.gateway.catalogue.cached("t_2001")
    assert cached is not None and cached.cover_url is None
    assert (await upload.client.get("/media/covers/t_2001.png")).status_code == 404


async def test_removing_a_cover_that_was_never_uploaded_is_not_an_error(upload):
    assert (await upload.remove("t_2001")).status_code == 204


async def test_removing_the_cover_of_an_unknown_track_is_404(upload):
    r = await upload.remove("t_9999")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


async def test_the_cover_does_not_touch_the_audio_of_the_track(upload):
    await upload.client.post(
        f"{ADMIN}/t_2001/audio",
        files={"file": ("a.ogg", b"OggS\x00\x02" + b"\x01" * 100, "application/octet-stream")},
        headers=upload.admin.headers,
    )
    await upload.send("t_2001", PNG)
    await upload.remove("t_2001")
    detail = await upload.client.get("/api/v1/tracks/t_2001", headers=upload.admin.headers)
    assert detail.json()["audioAssetUrl"] == "/media/tracks/t_2001.ogg"
    assert (upload.media / "tracks" / "t_2001.ogg").exists()
