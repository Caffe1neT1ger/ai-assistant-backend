"""
Database session helpers for infrastructure layer.

Thin re-export over shared.core.database to avoid duplication and
keep Alembic configuration unchanged during refactor.
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.database import async_session_factory, get_db as _shared_get_db

__all__ = ["AsyncSession", "async_session_factory", "get_db"]


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency-compatible wrapper for shared.core.database.get_db.

    Kept to be the single entrypoint for DB sessions inside the
    Clean Architecture wiring (repositories and DI).
    """
    async for session in _shared_get_db():
        yield session

