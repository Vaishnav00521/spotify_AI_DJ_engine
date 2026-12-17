import mimetypes
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.v1 import ROUTERS
from app.auth.ratelimit import Limiters
from app.config import Settings, get_settings
from app.db.session import create_engine, create_sessionmaker
from app.errors import register_error_handlers
from app.observability.logging import configure_logging, get_logger

for _ext, _type in ((".ogg", "audio/ogg"), (".wav", "audio/wav"), (".mp3", "audio/mpeg")):
    mimetypes.add_type(_type, _ext)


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
        log.info("startup", llm_enabled=settings.llm_enabled, model=settings.anthropic_model)
        if not settings.llm_enabled:
            log.warning("llm_disabled", detail="ANTHROPIC_API_KEY not set; using template text")
        yield
        await engine.dispose()
        log.info("shutdown")

    app = FastAPI(title="AI DJ Studio", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessionmaker = create_sessionmaker(engine)
    app.state.limiters = Limiters(settings)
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
        if request.url.path != "/api/v1/health":
            log.info(
                "request",
                method=request.method,
                path=request.url.path,
                status=response.status_code,
                ms=round((time.perf_counter() - started) * 1000, 1),
            )
        return response

    for router in ROUTERS:
        app.include_router(router, prefix="/api/v1")
    app.mount("/media", MediaFiles(directory=settings.media_dir, check_dir=False), name="media")
    return app
