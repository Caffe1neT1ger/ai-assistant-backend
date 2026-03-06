"""Эндпоинты аутентификации (раздел 4.3): register, login, refresh, logout по 8.1 и 3.1."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.di import (
    get_login_use_case,
    get_refresh_use_case,
    get_register_use_case,
)
from app.application.use_cases.auth import (
    LoginUseCase,
    RefreshUseCase,
    RegisterUseCase,
)
from app.services.audit import log_action
from shared.core.config import get_settings
from shared.core.database import get_db
from shared.models.user import User
from shared.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    RefreshRequest,
    TokenResponse,
    UserResponse,
)

router = APIRouter()
_settings = get_settings()


def _user_to_response(user: User) -> UserResponse:
    return UserResponse(
        id=str(user.id),
        email=user.email,
        name=user.name,
        role=user.role or "user",
        is_active=user.is_active,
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
    db: AsyncSession = Depends(get_db),
    use_case: LoginUseCase = Depends(get_login_use_case),
) -> TokenResponse:
    """Вход: проверка пароля; выдача access_token, refresh_token, token_type, expires_in (8.1)."""
    try:
        access, refresh, expires_in, user_id = await use_case.execute(body)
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
    await log_action(
        db=db,
        user_id=user_id,
        action="login_success",
        resource_type="user",
        resource_id=user_id,
        details={},
        request=request,
    )
    await db.commit()
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        token_type="bearer",
        expires_in=expires_in,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    body: RefreshRequest,
    use_case: RefreshUseCase = Depends(get_refresh_use_case),
) -> TokenResponse:
    """Обновление токена: приём refresh_token; выдача новой пары токенов (4.3)."""
    access, refresh, expires_in = await use_case.execute(body)
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        token_type="bearer",
        expires_in=expires_in,
    )


@router.post("/logout", status_code=status.HTTP_200_OK)
async def logout():
    """Выход: 200; при необходимости — blacklist refresh в Redis (4.3)."""
    return {"message": "Logged out"}
