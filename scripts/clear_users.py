"""
Очистка таблицы пользователей.
Запуск: из корня backend с PYTHONPATH=/app
  python scripts/clear_users.py
  или в Docker: docker compose exec backend python scripts/clear_users.py
"""
import asyncio
import os
import sys

# Добавляем корень backend в path на случай запуска не из контейнера
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import delete

from shared.core.database import async_session_factory
from shared.models.user import User


async def main() -> None:
    async with async_session_factory() as session:
        await session.execute(delete(User))
        await session.commit()
        print("Все пользователи удалены из БД.")


if __name__ == "__main__":
    asyncio.run(main())

