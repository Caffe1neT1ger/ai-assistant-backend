"""
Auth use cases: register, login, refresh.

Refresh только на сервере (AuthSession); access в HttpOnly cookie; клиент не получает refresh.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.ports.repositories import UserRepository
from app.core.config import get_settings
from shared.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from shared.models.auth_session import AuthSession
from shared.models.user import User
from shared.schemas.auth import LoginRequest, RegisterRequest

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
    def __init__(self, db: AsyncSession, user_repo: UserRepository) -> None:
        self._db = db
        self._users = user_repo

    async def execute(self, body: LoginRequest) -> tuple[str, str, int, UUID]:
        """Возвращает (access_token, session_id, expires_in, user_id). Refresh не отдаём клиенту."""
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
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(days=_settings.security.refresh_token_expire_days)
        session = AuthSession(user_id=user.id, expires_at=expires_at)
        self._db.add(session)
        await self._db.flush()
        session_id = str(session.id)
        return access, session_id, _expires_in_seconds(), user.id


class RefreshUseCase:
    def __init__(self, db: AsyncSession, user_repo: UserRepository) -> None:
        self._db = db
        self._users = user_repo

    async def execute(self, session_id: str) -> tuple[str, int]:
        """По session_id из HttpOnly cookie выдаём новый access. Refresh на клиент не отдаём."""
        if getattr(_settings.features, "feature_auth_disabled", False):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Auth disabled",
            )
        try:
            session_uuid = UUID(session_id)
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid session",
            )
        result = await self._db.execute(
            select(AuthSession).where(
                AuthSession.id == session_uuid,
                AuthSession.expires_at > datetime.now(timezone.utc),
            )
        )
        session = result.scalar_one_or_none()
        if not session:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired or invalid",
            )
        user = await self._users.get_by_id(session.user_id)
        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive",
            )
        access = create_access_token(user.id, user.email, user.role or "user")
        return access, _expires_in_seconds()

