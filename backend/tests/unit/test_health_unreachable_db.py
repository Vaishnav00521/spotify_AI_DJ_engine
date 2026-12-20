import httpx

from app.main import create_app
from tests.conftest import make_settings


async def test_health_is_503_and_reveals_nothing_when_db_is_down():
    app = create_app(make_settings())
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/api/v1/health")
    assert r.status_code == 503
    assert r.json() == {"status": "degraded", "db": "unreachable"}
    assert "127.0.0.1" not in r.text and "nopass" not in r.text
    await app.state.engine.dispose()


async def test_cors_allows_only_the_frontend_origin():
    app = create_app(make_settings())
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        ok = await client.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
        other = await client.get("/api/v1/health", headers={"Origin": "http://evil.example"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in other.headers
    await app.state.engine.dispose()


async def test_liveness_is_200_without_touching_the_database():
    app = create_app(make_settings())
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/api/v1/health/live")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
    await app.state.engine.dispose()


async def test_an_unreachable_database_is_logged_in_one_line_without_a_traceback():
    from structlog.testing import capture_logs

    app = create_app(make_settings())
    transport = httpx.ASGITransport(app=app)
    with capture_logs() as logs:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            await client.get("/api/v1/health")
    entry = next(e for e in logs if e["event"] == "health_db_unreachable")
    assert "exc_info" not in entry
    assert set(entry) <= {"event", "log_level", "error"}
    await app.state.engine.dispose()


async def test_health_checks_are_not_logged_as_requests_but_other_paths_are():
    from structlog.testing import capture_logs

    app = create_app(make_settings())
    transport = httpx.ASGITransport(app=app)
    with capture_logs() as logs:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            await client.get("/api/v1/health/live")
            await client.get("/api/v1/health")
            await client.get("/api/v1/health/gateway")
    logged = [e["path"] for e in logs if e["event"] == "request"]
    assert logged == ["/api/v1/health/gateway"]
    await app.state.engine.dispose()


async def test_uptime_monitors_that_send_head_get_the_same_answer_as_get():
    app = create_app(make_settings())
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        live = await client.head("/api/v1/health/live")
        ready = await client.head("/api/v1/health")
    assert live.status_code == 200 and live.content == b""
    assert ready.status_code == 503
    await app.state.engine.dispose()
