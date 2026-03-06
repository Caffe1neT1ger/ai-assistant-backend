"""Зависимости API: текущий пользователь из БД, RBAC (4.4, 4.5), сессия чата (6.1)."""
from uuid import UUID

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.database import get_db
from shared.core.security import get_current_user_payload, require_role
from shared.models.chat import ChatSession
from shared.models.user import User


async def get_current_user(
    db: AsyncSession = Depends(get_db),
    payload: dict = Depends(get_current_user_payload),
) -> User:
    """Текущий пользователь из БД по sub из токена; при отсутствии — 401."""
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
        )
    try:
        user_uuid = UUID(str(user_id))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
        )
    result = await db.execute(select(User).where(User.id == user_uuid))
    user = result.scalar_one_or_none()  # type: ignore[union-attr]
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User inactive")
    return user


# Роли по плану 4.5: guest < user < admin < super_admin
require_user = require_role("user")
require_admin = require_role("admin")

# Лимит сессий на пользователя (ТЗ п.8)
MAX_SESSIONS_PER_USER = 50


async def get_session_for_user(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ChatSession:
    """Сессия по id (из path); проверка принадлежности текущему пользователю; иначе 404."""
    return await _get_session_by_id_for_user(session_id, db, current_user)


async def get_session_by_id_for_user(
    session_id: UUID, db: AsyncSession, user: User
) -> ChatSession:
    """Загрузка сессии по id с проверкой владельца (для POST /messages и т.д.); иначе 404."""
    result = await db.execute(
        select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.user_id == user.id,
        )
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return session


async def _get_session_by_id_for_user(
    session_id: UUID, db: AsyncSession, user: User
) -> ChatSession:
    return await get_session_by_id_for_user(session_id, db, user)
