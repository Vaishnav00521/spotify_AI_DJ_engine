import mimetypes
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.ai_dj.llm import build_client
from app.api import ws as ws_api
from app.api.v1 import ROUTERS
from app.auth.ratelimit import Limiters, client_ip
from app.config import Settings, get_settings
from app.db.session import create_engine, create_sessionmaker
from app.errors import register_error_handlers
from app.gateway.catalogue import TrackCatalogue
from app.gateway.clock import SystemClock
from app.gateway.connection_manager import ConnectionManager
from app.gateway.room_state import RoomRegistry
from app.gateway.service import GatewayService
from app.observability.logging import configure_logging, get_logger
from app.persistence.batch_writer import BatchWriter
from app.recommender.service import RecommenderService

for _ext, _type in (
    (".ogg", "audio/ogg"),
    (".wav", "audio/wav"),
    (".mp3", "audio/mpeg"),
    (".png", "image/png"),
    (".jpg", "image/jpeg"),
    (".webp", "image/webp"),
):
    mimetypes.add_type(_type, _ext)


API_SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
}
HSTS = "max-age=31536000; includeSubDomains"
_DOCS_PATHS = frozenset({"/docs", "/redoc", "/openapi.json"})
_QUIET_PATHS = frozenset({"/api/v1/health", "/api/v1/health/live"})


class MediaFiles(StaticFiles):
    async def check_config(self) -> None:
        return None


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    log = get_logger("app")
    engine = create_engine(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        log.info(
            "startup",
            llm_enabled=settings.llm_enabled,
            provider=settings.llm_provider,
            model=settings.llm_model_name,
        )
        if not settings.llm_enabled:
            log.warning("llm_disabled", detail="LLM_API_KEY not set; using template text")
        app.state.gateway.writer.start()
        app.state.recommender.start()
        try:
            restored = await app.state.gateway.restore_live_rooms()
            log.info("rooms_restored", count=restored)
        except Exception as exc:
            log.error("room_restore_failed", error=type(exc).__name__)
        yield
        await app.state.recommender.stop()
        await app.state.gateway.shutdown()
        await engine.dispose()
        log.info("shutdown")

    docs_on = settings.api_docs_enabled
    app = FastAPI(
        title="AI DJ Studio",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if docs_on else None,
        redoc_url="/redoc" if docs_on else None,
        openapi_url="/openapi.json" if docs_on else None,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessionmaker = create_sessionmaker(engine)
    app.state.limiters = Limiters(settings)
    sessionmaker = app.state.sessionmaker
    app.state.recommender = RecommenderService(sessionmaker)
    api_key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else None
    app.state.gateway = GatewayService(
        settings=settings,
        sessionmaker=sessionmaker,
        registry=RoomRegistry(sessionmaker),
        manager=ConnectionManager(settings.ws_queue_limit),
        catalogue=TrackCatalogue(sessionmaker),
        writer=BatchWriter(
            sessionmaker,
            flush_interval=settings.batch_flush_seconds,
            max_batch=settings.batch_flush_events,
        ),
        llm=build_client(
            api_key, settings.llm_endpoint, settings.llm_model_name, settings.llm_provider
        ),
        clock=SystemClock(),
        autotick=settings.gateway_autotick,
    )
    register_error_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def request_log(request: Request, call_next):  # type: ignore[no-untyped-def]
        request_id = uuid.uuid4().hex[:12]
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path not in _DOCS_PATHS:
            for name, value in API_SECURITY_HEADERS.items():
                response.headers.setdefault(name, value)
        if settings.secure_cookies:
            response.headers.setdefault("Strict-Transport-Security", HSTS)
        fields: dict[str, object] = {
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "ms": round((time.perf_counter() - started) * 1000, 1),
        }
        user_id = getattr(request.state, "user_id", None)
        if user_id:
            fields["user_id"] = user_id
        lounge_id = request.scope.get("path_params", {}).get("lounge_id")
        if lounge_id:
            fields["lounge_id"] = lounge_id
        if response.status_code in (401, 403):
            log.warning("access_denied", ip=client_ip(request), **fields)
        elif request.url.path not in _QUIET_PATHS:
            log.info("request", **fields)
        return response

    for router in ROUTERS:
        app.include_router(router, prefix="/api/v1")
    app.include_router(ws_api.router)
    app.mount("/media", MediaFiles(directory=settings.media_dir, check_dir=False), name="media")
    return app
