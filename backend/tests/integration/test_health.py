import httpx

from app.main import create_app


async def test_health_ok_against_real_postgres(db_settings):
    app = create_app(db_settings)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "db": "ok"}
    assert r.headers["x-request-id"]
    await app.state.engine.dispose()
