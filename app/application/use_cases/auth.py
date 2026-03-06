"""
Auth use cases: register, login, refresh.

Behavior matches existing auth router but isolates business logic from HTTP layer.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi import HTTPException, status

from app.application.ports.repositories import UserRepository
from app.core.config import get_settings
from shared.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    verify_password,
    verify_token,
)
from shared.models.user import User
from shared.schemas.auth import LoginRequest, RegisterRequest, RefreshRequest

_settings = get_settings()


def _expires_in_seconds() -> int:
    return _settings.security.access_token_expire_minutes * 60


class RegisterUseCase:
    def __init__(self, db: AsyncSession, user_repo: UserRepository) -> None:
        self._db = db
        self._users = user_repo

    async def execute(self, body: RegisterRequest) -> User:
        if getattr(_settings.features, "feature_auth_disabled", False):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Auth disabled",
            )
        # Уникальность email
        existing = await self._users.get_by_email(body.email)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered",
            )
        user = await self._users.create(
            email=body.email,
            hashed_password=hash_password(body.password),
            name=body.name,
            role="user",
        )
        return user


class LoginUseCase:
    def __init__(self, user_repo: UserRepository) -> None:
        self._users = user_repo

    async def execute(self, body: LoginRequest) -> tuple[str, str, int, UUID]:
        """Возвращает (access_token, refresh_token, expires_in, user_id) для аудита."""
        if getattr(_settings.features, "feature_auth_disabled", False):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Auth disabled",
            )
        user = await self._users.get_by_email(body.email)
        if not user or not verify_password(body.password, user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User inactive",
            )
        access = create_access_token(user.id, user.email, user.role or "user")
        refresh = create_refresh_token(user.id)
        return access, refresh, _expires_in_seconds(), user.id


class RefreshUseCase:
    def __init__(self, db: AsyncSession, user_repo: UserRepository) -> None:
        self._db = db
        self._users = user_repo

    async def execute(self, body: RefreshRequest) -> tuple[str, str, int]:
        if getattr(_settings.features, "feature_auth_disabled", False):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Auth disabled",
            )
        payload = verify_token(body.refresh_token, require_type="refresh")
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token",
            )
        # Используем UserRepository поверх сырого select; совместимость с текущей моделью
        # (репозиторий уже обёрнут над SQLAlchemy).
        user = await self._users.get_by_id(UUID(user_id))
        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive",
            )
        access = create_access_token(user.id, user.email, user.role or "user")
        refresh = create_refresh_token(user.id)
        return access, refresh, _expires_in_seconds()

