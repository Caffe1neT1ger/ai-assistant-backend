"""
Создание пользователя с ролью admin.
Запуск: из корня backend с PYTHONPATH=/app
  python scripts/create_admin.py
  или в Docker: docker compose exec backend python scripts/create_admin.py
"""
import asyncio
import os
import sys

# Добавляем корень backend в path на случай запуска не из контейнера
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select

from shared.core.database import async_session_factory
from shared.core.security import hash_password
from shared.models.user import User

ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin_dev@cloud.ru")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "Admin123!")
ADMIN_NAME = os.environ.get("ADMIN_NAME", "Administrator")


async def main() -> None:
    async with async_session_factory() as session:
        result = await session.execute(select(User).where(User.email == ADMIN_EMAIL))
        user = result.scalar_one_or_none()
        if user:
            user.hashed_password = hash_password(ADMIN_PASSWORD)
            user.role = "admin"
            user.name = user.name or ADMIN_NAME
            session.add(user)
            await session.commit()
            print(f"Обновлён существующий пользователь: {ADMIN_EMAIL}, роль установлена admin.")
        else:
            user = User(
                email=ADMIN_EMAIL,
                hashed_password=hash_password(ADMIN_PASSWORD),
                name=ADMIN_NAME,
                role="admin",
            )
            session.add(user)
            await session.commit()
            await session.refresh(user)
            print(f"Создан администратор: {ADMIN_EMAIL}")
        print()
        print("--- Учётные данные администратора ---")
        print(f"  Логин:   {ADMIN_EMAIL}")
        print(f"  Пароль:  {ADMIN_PASSWORD}")
        print("--------------------------------------")
        print("  Админ-панель: http://localhost:8005/admin (после входа на /login)")


if __name__ == "__main__":
    asyncio.run(main())
