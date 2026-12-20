import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.observability.logging import get_logger

router = APIRouter(tags=["health"])
log = get_logger(__name__)

DB_CHECK_TIMEOUT_SECONDS = 2.0


@router.api_route("/health/live", methods=["GET", "HEAD"])
async def liveness() -> JSONResponse:
    return JSONResponse(content={"status": "ok"})


@router.api_route("/health", methods=["GET", "HEAD"])
async def health(request: Request) -> JSONResponse:
    try:
        async with request.app.state.engine.connect() as conn:
            await asyncio.wait_for(conn.execute(text("SELECT 1")), DB_CHECK_TIMEOUT_SECONDS)
    except Exception as exc:
        log.warning("health_db_unreachable", error=type(exc).__name__)
        return JSONResponse(status_code=503, content={"status": "degraded", "db": "unreachable"})
    return JSONResponse(content={"status": "ok", "db": "ok"})


@router.get("/health/gateway")
async def gateway_health(request: Request) -> JSONResponse:
    return JSONResponse(content=request.app.state.gateway.stats())
