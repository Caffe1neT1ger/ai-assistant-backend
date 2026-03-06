"""
User-related use cases: update current user profile.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.application.ports.repositories import UserRepository
from shared.models.user import User
from shared.schemas.auth import UpdateMeRequest


class UpdateMeUseCase:
    def __init__(self, db: AsyncSession, user_repo: UserRepository) -> None:
        self._db = db
        self._users = user_repo

    async def execute(self, current_user: User, body: UpdateMeRequest) -> User:
        if body.name is not None:
            current_user.name = body.name
        if body.preferences is not None:
            current_user.preferences = {
                **(current_user.preferences or {}),
                **body.preferences,
            }
        await self._db.flush()
        return current_user

