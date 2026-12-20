import hashlib
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import OAuth2PasswordRequestForm

from app.auth.deps import SessionDep, SettingsDep
from app.auth.ratelimit import client_ip
from app.config import Settings
from app.errors import AppError, unauthenticated
from app.observability.logging import get_logger
from app.schemas.auth import AuthResponse, PasswordResetRedeem, RegisterRequest, UserOut
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])
log = get_logger("auth")

COOKIE_NAME = "refresh_token"
COOKIE_PATH = "/api/v1/auth"


def _set_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=settings.refresh_token_days * 24 * 3600,
        path=COOKIE_PATH,
        httponly=True,
        samesite="strict",
        secure=settings.secure_cookies,
    )


def _clear_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        COOKIE_NAME,
        path=COOKIE_PATH,
        httponly=True,
        samesite="strict",
        secure=settings.secure_cookies,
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
    request.app.state.limiters.register.enforce(client_ip(request))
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
    limiters = request.app.state.limiters
    ip = client_ip(request)
    key = f"{ip}|{form.username.strip().lower()}"
    limiters.login_ip.enforce(ip)
    limiters.login.enforce(key)
    try:
        user = await auth_service.authenticate(db, settings, form.username, form.password)
    except AppError:
        log.warning(
            "login_failed",
            ip=ip,
            email_digest=hashlib.sha256(form.username.strip().lower().encode()).hexdigest()[:12],
        )
        raise
    limiters.login.reset(key)
    limiters.login_ip.release(ip)
    issued = await auth_service.start_session(db, settings, user)
    _set_cookie(response, settings, issued.refresh_token)
    return _response(issued)


@router.post("/password-reset", status_code=204)
async def redeem_password_reset(
    body: PasswordResetRedeem,
    request: Request,
    response: Response,
    db: SessionDep,
    settings: SettingsDep,
) -> Response:
    _check_origin(request, settings)
    ip = client_ip(request)
    request.app.state.limiters.password_reset.enforce(ip)
    try:
        user = await auth_service.redeem_password_reset(db, settings, body.token, body.new_password)
    except AppError:
        log.warning("password_reset_failed", ip=ip)
        raise
    log.info("password_reset_used", user_id=str(user.id), ip=ip)
    out = Response(status_code=204)
    _clear_cookie(out, settings)
    return out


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
