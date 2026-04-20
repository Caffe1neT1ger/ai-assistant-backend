"""
Принудительная синхронизация агентов из config/agents.json в БД.
Обновляет service_url и остальные поля — устраняет «localhost» в URL после смены окружения.

Запуск из каталога ai-agent-backend (чтобы подхватился .env):
  python scripts/sync_agents.py

Внутри Docker (БД по имени postgres — как в compose):
  docker compose exec backend python scripts/sync_agents.py

С хоста Windows/Linux при PostgreSQL в Docker: в .env задайте порт проброса, например:
  DATABASE_URL=postgresql+asyncpg://admin:password@localhost:5433/digital_assistant
(в compose обычно 5433:5432; хост postgres из контейнера недоступен с машины разработчика.)
"""
import asyncio
import os
import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parent.parent
os.chdir(_BACKEND_ROOT)
sys.path.insert(0, str(_BACKEND_ROOT))

from shared.core.database import async_session_factory
from shared.core.agents_loader import sync_agents_to_db, _config_dir

_CONN_HINT = """
Не удалось подключиться к PostgreSQL.

• Убедитесь, что контейнер с БД запущен: docker compose up -d postgres
• Запуск скрипта на хосте: в ai-agent-backend/.env укажите доступ с хоста, например:
    DATABASE_URL=postgresql+asyncpg://admin:password@localhost:5433/digital_assistant
  (порт 5433 — проброс из docker-compose; имя хоста postgres работает только внутри сети Docker.)
• Надёжный вариант без правки URL на хосте:
    docker compose exec backend python scripts/sync_agents.py
"""


async def main() -> None:
    config_dir = _config_dir()
    print(f"Config dir: {config_dir}")
    print(f"Agents file: {config_dir / 'agents.json'}")
    try:
        async with async_session_factory() as db:
            await sync_agents_to_db(db, config_dir=config_dir)
    except Exception as e:
        err: BaseException | None = e
        while err is not None:
            if isinstance(err, (ConnectionRefusedError, TimeoutError, OSError)):
                print(_CONN_HINT, file=sys.stderr)
                print(f"Ошибка: {e!r}", file=sys.stderr)
                raise SystemExit(1) from e
            err = getattr(err, "__cause__", None) or getattr(err, "orig", None)
        raise
    print("Sync completed. Restart backend if it is already running, or send a message again.")


if __name__ == "__main__":
    asyncio.run(main())
