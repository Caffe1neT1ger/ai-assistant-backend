"""
Общие фикстуры pytest.

Для интеграционных тестов (маркер integration) используется httpx.AsyncClient
вместо синхронного TestClient, чтобы запросы и приложение выполнялись в одном
event loop и не возникало конфликтов asyncpg (another operation in progress).

Фикстуры подготовки БД используют отдельный engine/session_factory, чтобы не
делить соединения с приложением во время запроса.
"""
# Включаем NullPool в shared.core.database до импорта app
import os
os.environ.setdefault("TESTING", "1")

from collections.abc import AsyncGenerator
from uuid import UUID

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.main import app
from shared.core.config import get_settings
from shared.core.security import hash_password
from shared.models.chat import ChatSession
from shared.models.user import User

# UUID для integration-тестов (пользователи и сессия чата)
INTEGRATION_USER_ID = UUID("00000000-0000-0000-0000-000000000001")
INTEGRATION_ADMIN_ID = UUID("00000000-0000-0000-0000-000000000002")
INTEGRATION_SESSION_ID = UUID("00000000-0000-0000-0000-000000000010")

# Отдельный engine для фикстур, чтобы не конфликтовать с пулом приложения
_settings = get_settings()
_fixture_engine = create_async_engine(
    _settings.database.url,
    pool_size=1,
    max_overflow=0,
)
_fixture_session_factory = async_sessionmaker(
    _fixture_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


@pytest.fixture
async def async_client() -> AsyncGenerator[httpx.AsyncClient, None]:
    """
    Async HTTP-клиент для вызова приложения в том же event loop.
    Использовать в интеграционных тестах вместо TestClient.
    """
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        yield client


@pytest.fixture
async def integration_db_user() -> AsyncGenerator[None, None]:
    """Создаёт пользователя и сессию чата с фиксированными UUID для integration-тестов (если ещё нет)."""
    async with _fixture_session_factory() as session:
        result = await session.execute(select(User).where(User.id == INTEGRATION_USER_ID))
        if result.scalar_one_or_none() is None:
            user = User(
                id=INTEGRATION_USER_ID,
                email="test@example.com",
                name="Test User",
                hashed_password=hash_password("password123"),
                role="user",
                is_active=True,
            )
            session.add(user)
            await session.commit()
        result = await session.execute(
            select(ChatSession).where(ChatSession.id == INTEGRATION_SESSION_ID)
        )
        if result.scalar_one_or_none() is None:
            chat_session = ChatSession(
                id=INTEGRATION_SESSION_ID,
                user_id=INTEGRATION_USER_ID,
                title="Test session",
            )
            session.add(chat_session)
            await session.commit()
    yield


@pytest.fixture
async def integration_db_admin() -> AsyncGenerator[None, None]:
    """Создаёт администратора с фиксированным UUID для integration-тестов (если ещё нет)."""
    async with _fixture_session_factory() as session:
        result = await session.execute(select(User).where(User.id == INTEGRATION_ADMIN_ID))
        if result.scalar_one_or_none() is None:
            user = User(
                id=INTEGRATION_ADMIN_ID,
                email="admin-integration@example.com",
                name="Test Admin",
                hashed_password=hash_password("adminpass123"),
                role="admin",
                is_active=True,
            )
            session.add(user)
            await session.commit()
    yield
