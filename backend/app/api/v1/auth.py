from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import OAuth2PasswordRequestForm

from app.auth.deps import SessionDep, SettingsDep
from app.config import Settings
from app.errors import AppError, unauthenticated
from app.schemas.auth import AuthResponse, RegisterRequest, UserOut
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE_NAME = "refresh_token"
COOKIE_PATH = "/api/v1/auth"


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _set_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=settings.refresh_token_days * 24 * 3600,
        path=COOKIE_PATH,
        httponly=True,
        samesite="strict",
        secure=settings.cookie_secure,
    )


def _clear_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        COOKIE_NAME,
        path=COOKIE_PATH,
        httponly=True,
        samesite="strict",
        secure=settings.cookie_secure,
    )


def _check_origin(request: Request, settings: Settings) -> None:
    origin = request.headers.get("Origin")
    if origin is not None and origin != settings.frontend_origin:
        raise AppError(403, "FORBIDDEN", "Cross-site request refused.")


def _response(issued: auth_service.IssuedSession) -> AuthResponse:
    return AuthResponse(
        access_token=issued.access_token,
        expires_in=issued.expires_in,
        user=UserOut.model_validate(issued.user),
    )


@router.post("/register", status_code=201, response_model=AuthResponse)
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    db: SessionDep,
    settings: SettingsDep,
) -> AuthResponse:
    request.app.state.limiters.register.enforce(_client_ip(request))
    user = await auth_service.register_user(
        db, settings, body.email, body.password, body.display_name
    )
    issued = await auth_service.start_session(db, settings, user)
    _set_cookie(response, settings, issued.refresh_token)
    return _response(issued)


@router.post("/login", response_model=AuthResponse)
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    request: Request,
    response: Response,
    db: SessionDep,
    settings: SettingsDep,
) -> AuthResponse:
    limiter = request.app.state.limiters.login
    key = f"{_client_ip(request)}|{form.username.strip().lower()}"
    limiter.enforce(key)
    user = await auth_service.authenticate(db, settings, form.username, form.password)
    limiter.reset(key)
    issued = await auth_service.start_session(db, settings, user)
    _set_cookie(response, settings, issued.refresh_token)
    return _response(issued)


@router.post("/refresh", response_model=AuthResponse)
async def refresh(
    request: Request, response: Response, db: SessionDep, settings: SettingsDep
) -> AuthResponse:
    _check_origin(request, settings)
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise unauthenticated("No session. Sign in.")
    issued = await auth_service.rotate_refresh(db, settings, token)
    _set_cookie(response, settings, issued.refresh_token)
    return _response(issued)


@router.post("/logout", status_code=204)
async def logout(
    request: Request, response: Response, db: SessionDep, settings: SettingsDep
) -> Response:
    _check_origin(request, settings)
    await auth_service.logout(db, request.cookies.get(COOKIE_NAME))
    out = Response(status_code=204)
    _clear_cookie(out, settings)
    return out
