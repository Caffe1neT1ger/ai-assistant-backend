"""Временно отключает MFA у пользователя по email (для смоук-тестов на dev)."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import update

from shared.core.database import async_session_factory
from shared.models.user import User

EMAIL = os.environ.get("ADMIN_EMAIL", "admin@cloud.ru")


async def main() -> None:
    async with async_session_factory() as session:
        await session.execute(
            update(User)
            .where(User.email == EMAIL)
            .values(mfa_enabled=False, mfa_secret=None)
        )
        await session.commit()
    print(f"MFA отключён для {EMAIL}")


if __name__ == "__main__":
    asyncio.run(main())
