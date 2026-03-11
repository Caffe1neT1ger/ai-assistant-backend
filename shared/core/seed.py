"""
Идемпотентный сидинг данных при старте приложения.
Гарантирует наличие одного администратора (из env ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_NAME).
"""
import logging
import os

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.security import hash_password
from shared.models.user import User

logger = logging.getLogger(__name__)

ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@cloud.ru")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "Admin123!")
ADMIN_NAME = os.environ.get("ADMIN_NAME", "Administrator")


async def seed_admin(db: AsyncSession) -> None:
    """
    Создаёт или обновляет одного администратора.
    Повторный вызов не создаёт дубликатов (идемпотентно).
    """
    result = await db.execute(select(User).where(User.email == ADMIN_EMAIL))
    user = result.scalar_one_or_none()
    if user:
        user.hashed_password = hash_password(ADMIN_PASSWORD)
        user.role = "admin"
        user.name = user.name or ADMIN_NAME
        if hasattr(user, "is_active"):
            user.is_active = True
        db.add(user)
        await db.commit()
        logger.info("Seed: admin user updated %s", ADMIN_EMAIL)
    else:
        kwargs: dict = {
            "email": ADMIN_EMAIL,
            "hashed_password": hash_password(ADMIN_PASSWORD),
            "name": ADMIN_NAME,
            "role": "admin",
        }
        if hasattr(User, "is_active"):
            kwargs["is_active"] = True
        user = User(**kwargs)
        db.add(user)
        await db.commit()
        logger.info("Seed: admin user created %s", ADMIN_EMAIL)
