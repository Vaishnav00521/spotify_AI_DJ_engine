import httpx
import pytest

from app.main import create_app
from tests.conftest import make_settings


@pytest.fixture
async def media_client(app_settings, tmp_path):
    root = tmp_path / "media"
    (root / "tracks").mkdir(parents=True)
    (root / "tracks" / "t_2001.ogg").write_bytes(b"OggS" + b"\x00" * 60)
    (tmp_path / "secret.txt").write_text("not for the web")
    settings = make_settings(
        database_url=app_settings.database_url.get_secret_value(), media_dir=str(root)
    )
    app = create_app(settings)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c
    await app.state.engine.dispose()


async def test_audio_is_served_with_an_audio_type(media_client):
    r = await media_client.get("/media/tracks/t_2001.ogg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("audio/")
    assert r.content.startswith(b"OggS")


async def test_missing_audio_is_404(media_client):
    assert (await media_client.get("/media/nope.ogg")).status_code == 404


@pytest.mark.parametrize(
    "path",
    [
        "/media/../secret.txt",
        "/media/tracks/../../secret.txt",
        "/media/%2e%2e/secret.txt",
        "/media/tracks/%2e%2e/%2e%2e/secret.txt",
        "/media/..%2fsecret.txt",
        "/media/%2e%2e%2f%2e%2e%2fetc/passwd",
        "/media//etc/passwd",
    ],
)
async def test_path_traversal_cannot_leave_the_media_folder(media_client, path):
    r = await media_client.get(path)
    assert r.status_code in (400, 404) and b"not for the web" not in r.content


async def test_the_app_starts_and_404s_cleanly_when_the_media_folder_does_not_exist(app_settings):
    settings = make_settings(
        database_url=app_settings.database_url.get_secret_value(), media_dir="/definitely/not/here"
    )
    app = create_app(settings)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        assert (await c.get("/media/tracks/t_2001.ogg")).status_code == 404
        assert (await c.get("/api/v1/health")).status_code == 200
    await app.state.engine.dispose()


async def test_every_response_carries_nosniff(client, media_client):
    for c, path in [
        (client, "/api/v1/health"),
        (client, "/api/v1/users/me"),
        (media_client, "/media/tracks/t_2001.ogg"),
    ]:
        r = await c.get(path)
        assert r.headers["x-content-type-options"] == "nosniff", path


async def test_errors_use_the_shared_shape_and_never_leak_internals(client):
    for method, path in [
        ("GET", "/api/v1/nowhere"),
        ("DELETE", "/api/v1/health"),
        ("GET", "/api/v1/users/me"),
    ]:
        r = await client.request(method, path)
        err = r.json()["error"]
        assert set(err) == {"code", "message", "details"}
        assert "Traceback" not in r.text and "/usr/" not in r.text
    assert (await client.get("/api/v1/nowhere")).json()["error"]["code"] == "NOT_FOUND"
    assert (await client.delete("/api/v1/health")).status_code == 405


async def test_an_unexpected_exception_returns_a_generic_500(harness):
    app = harness.app

    @app.get("/boom")
    async def boom():
        raise RuntimeError("secret detail: password=hunter2")

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        r = await c.get("/boom")
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "INTERNAL"
    assert "hunter2" not in r.text and "RuntimeError" not in r.text


async def test_cors_allows_only_the_frontend_origin(client, harness):
    ok = await client.get("/api/v1/health", headers={"Origin": harness.settings.frontend_origin})
    assert ok.headers["access-control-allow-origin"] == harness.settings.frontend_origin
    assert ok.headers["access-control-allow-credentials"] == "true"
    bad = await client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in bad.headers
