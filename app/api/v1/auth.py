"""Эндпоинты аутентификации (4.3, 8.1): register, login, refresh, logout.
Access token — только в HttpOnly cookie; refresh не отдаём клиенту (сессия в БД)."""
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.di import (
    get_login_use_case,
    get_refresh_use_case,
    get_register_use_case,
    get_mfa_verify_use_case,
)
from app.application.use_cases.auth import (
    LoginUseCase,
    RefreshUseCase,
    RegisterUseCase,
    MFAVerifyUseCase,
)
from app.services.audit import log_action
from shared.core.config import get_settings
from shared.core.database import get_db
from shared.models.user import User
from shared.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
    MFASetupResponse,
    MFAVerifyRequest,
)
from app.api.v1.deps import get_current_user
from shared.core.security import generate_mfa_secret, verify_mfa_code

router = APIRouter()
_settings = get_settings()
logger = logging.getLogger(__name__)


def _access_cookie_max_age() -> int:
    return _settings.security.access_token_expire_minutes * 60


def _session_cookie_max_age() -> int:
    return _settings.security.refresh_token_expire_days * 86400


def _set_access_cookie(response: Response, access_token: str) -> None:
    response.set_cookie(
        key=_settings.security.access_cookie_name,
        value=access_token,
        max_age=_access_cookie_max_age(),
        httponly=_settings.security.access_cookie_http_only,
        secure=_settings.security.access_cookie_secure,
        samesite=_settings.security.access_cookie_same_site,
        path="/",
    )


def _set_session_cookie(response: Response, session_id: str) -> None:
    response.set_cookie(
        key=_settings.security.session_cookie_name,
        value=session_id,
        max_age=_session_cookie_max_age(),
        httponly=_settings.security.session_cookie_http_only,
        secure=_settings.security.session_cookie_secure,
        samesite=_settings.security.session_cookie_same_site,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    for key, opts in [
        (_settings.security.access_cookie_name, _settings.security.access_cookie_same_site),
        (_settings.security.session_cookie_name, _settings.security.session_cookie_same_site),
    ]:
        response.delete_cookie(key=key, path="/", httponly=True, samesite=opts)


def _user_to_response(user: User) -> UserResponse:
    return UserResponse(
        id=str(user.id),
        email=user.email,
        name=user.name,
        role=user.role or "user",
        is_active=user.is_active,
        mfa_enabled=user.mfa_enabled,
    )


def _expires_in_seconds() -> int:
    return _settings.security.access_token_expire_minutes * 60


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest,
    use_case: RegisterUseCase = Depends(get_register_use_case),
) -> UserResponse:
    """Регистрация: email, name, password; проверка уникальности email; роль user (4.3)."""
    user = await use_case.execute(body)
    return _user_to_response(user)


@router.post("/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    use_case: LoginUseCase = Depends(get_login_use_case),
) -> TokenResponse:
    """Вход: access и session_id только в HttpOnly cookie; в теле токенов не отдаём."""
    try:
        access, session_id, expires_in, user_id, mfa_required = await use_case.execute(body)
    except HTTPException as e:
        await log_action(
            db=db,
            user_id=None,
            action="login_failed",
            resource_type="user",
            details={"reason": e.detail, "email": body.email},
            request=request,
        )
        await db.commit()
        raise
    except Exception as e:
        logger.exception("Login use case failed: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Login failed. Ensure DB migrations are applied (alembic upgrade head).",
        ) from e
    action = "login_mfa_required" if mfa_required else "login_success"
    await log_action(
        db=db,
        user_id=user_id,
        action=action,
        resource_type="user",
        resource_id=user_id,
        details={},
        request=request,
    )
    await db.commit()
    if access:
        _set_access_cookie(response, access)
    _set_session_cookie(response, session_id)
    return TokenResponse(
        access_token="",
        refresh_token="",
        token_type="bearer",
        expires_in=expires_in,
        mfa_required=mfa_required,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: Request,
    response: Response,
    use_case: RefreshUseCase = Depends(get_refresh_use_case),
) -> TokenResponse:
    """Обновление: session_id из HttpOnly cookie; новый access только в cookie. Refresh на клиент не отдаём."""
    session_id = request.cookies.get(_settings.security.session_cookie_name)
    if not session_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session required (cookie)",
        )
    access, expires_in = await use_case.execute(session_id)
    _set_access_cookie(response, access)
    return TokenResponse(
        access_token="",
        refresh_token="",
        token_type="bearer",
        expires_in=expires_in,
    )


@router.post("/logout", status_code=status.HTTP_200_OK)
async def logout(response: Response):
    """Выход: очистка access и session cookie (4.3)."""
    _clear_auth_cookies(response)
    return {"message": "Logged out"}


@router.post("/mfa/setup", response_model=MFASetupResponse)
async def mfa_setup(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MFASetupResponse:
    """Инициализация MFA для текущего пользователя: выдаёт секрет для привязки в приложении-аутентификаторе."""
    user = current_user
    if getattr(user, "mfa_enabled", False):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="MFA already enabled",
        )
    secret = generate_mfa_secret()
    user.mfa_secret = secret
    await db.commit()
    return MFASetupResponse(secret=secret)


@router.post("/mfa/enable")
async def mfa_enable(
    body: MFAVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Включение MFA: проверяет код для ранее выданного секрета и включает mfa_enabled."""
    user = current_user
    if not user.mfa_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="MFA not initialized",
        )
    if not verify_mfa_code(user.mfa_secret, body.code):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid MFA code",
        )
    user.mfa_enabled = True
    await db.commit()
    return {"mfa_enabled": True}


@router.post("/mfa/disable")
async def mfa_disable(
    body: MFAVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Отключение MFA: требует корректного кода и сбрасывает mfa_secret/mfa_enabled."""
    user = current_user
    if not user.mfa_enabled or not user.mfa_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="MFA not enabled",
        )
    if not verify_mfa_code(user.mfa_secret, body.code):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid MFA code",
        )
    user.mfa_enabled = False
    user.mfa_secret = None
    await db.commit()
    return {"mfa_enabled": False}


@router.post("/mfa/verify", response_model=TokenResponse)
async def mfa_verify(
    body: MFAVerifyRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    use_case: MFAVerifyUseCase = Depends(get_mfa_verify_use_case),
):
    """Подтверждение MFA после login: по session_id из cookie и коду выдаёт access в HttpOnly cookie."""
    session_id = request.cookies.get(_settings.security.session_cookie_name)
    if not session_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session required (cookie)",
        )
    access, expires_in, user_id = await use_case.execute(session_id, body.code)
    _set_access_cookie(response, access)
    await log_action(
        db=db,
        user_id=user_id,
        action="login_mfa_success",
        resource_type="user",
        resource_id=user_id,
        details={},
        request=request,
    )
    await db.commit()
    return TokenResponse(
        access_token="",
        refresh_token="",
        token_type="bearer",
        expires_in=expires_in,
        mfa_required=False,
    )
