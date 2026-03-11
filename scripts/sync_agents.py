"""
Принудительная синхронизация агентов из config/agents.json в БД.
Обновляет service_url и остальные поля — устраняет «localhost» в URL после смены окружения.

Запуск:
  docker compose exec backend python scripts/sync_agents.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.core.database import async_session_factory
from shared.core.agents_loader import sync_agents_to_db, _config_dir


async def main() -> None:
    config_dir = _config_dir()
    print(f"Config dir: {config_dir}")
    print(f"Agents file: {config_dir / 'agents.json'}")
    async with async_session_factory() as db:
        await sync_agents_to_db(db, config_dir=config_dir)
    print("Sync completed. Restart backend if it is already running, or send a message again.")


if __name__ == "__main__":
    asyncio.run(main())
