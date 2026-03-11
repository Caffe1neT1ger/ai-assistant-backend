"""
Подключение к БД и async-сессия (2.4, 5.1).
asyncpg, пул из конфига, зависимость для эндпоинтов.
В тестах (TESTING=1) используется NullPool, чтобы избежать конфликтов asyncpg при переиспользовании соединений.
"""
import os
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from shared.core.config import get_settings
from shared.models.base import Base

# Импорт моделей для регистрации в Base.metadata (для Alembic и create_all)
from shared.models import (  # noqa: F401
    AgentConfig,
    AuthSession,
    AuditLog,
    ChatSession,
    Message,
    RoutingRule,
    User,
)

_settings = get_settings()
_use_null_pool = os.environ.get("TESTING") == "1"
if _use_null_pool:
    engine = create_async_engine(
        _settings.database.url,
        poolclass=NullPool,
    )
else:
    engine = create_async_engine(
        _settings.database.url,
        pool_size=_settings.database.pool_size,
        max_overflow=_settings.database.max_overflow,
        pool_timeout=getattr(_settings.database, "pool_timeout", 30),
        pool_recycle=getattr(_settings.database, "pool_recycle", 1800),
        pool_reset_on_return="rollback",
    )
async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Зависимость: сессия БД для эндпоинтов (yield, finally close)."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
