"""
Загрузка agents.json и master_agent.json, кэш в памяти (7.1).
Синхронизация с БД AgentConfig / RoutingRule (7.2); защищённые агенты не удаляются.
"""
import logging
import os
from pathlib import Path
from uuid import UUID
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.models.agent import AgentConfig, normalize_agent_type, RoutingRule
from shared.schemas.agents_config import (
    AgentFromJson,
    AgentsFile,
    MasterAgentFile,
    RoutingRuleFromJson,
)

logger = logging.getLogger(__name__)


def _config_dir() -> Path:
    """Каталог config: CONFIG_DIR из env (в Docker — /app/config) или рядом с backend."""
    env_dir = os.environ.get("CONFIG_DIR")
    if env_dir:
        return Path(env_dir)
    p = Path(__file__).resolve().parent.parent.parent
    return p / "config"


_cache: dict[str, Any] = {}


def load_agents_file(path: Path | None = None) -> AgentsFile:
    """Читает agents.json в Pydantic; при ошибке — исключение (7.1)."""
    path = path or _config_dir() / "agents.json"
    raw = path.read_text(encoding="utf-8")
    return AgentsFile.model_validate_json(raw)


def load_master_agent_file(path: Path | None = None) -> MasterAgentFile:
    """Читает master_agent.json в Pydantic (7.1)."""
    path = path or _config_dir() / "master_agent.json"
    raw = path.read_text(encoding="utf-8")
    return MasterAgentFile.model_validate_json(raw)


def get_cached_agents_file() -> AgentsFile | None:
    """Возвращает закэшированный AgentsFile или None."""
    if "agents" not in _cache:
        try:
            _cache["agents"] = load_agents_file()
        except Exception:
            return None
    return _cache.get("agents")


def get_cached_master_file() -> MasterAgentFile | None:
    """Возвращает закэшированный MasterAgentFile или None."""
    if "master" not in _cache:
        try:
            _cache["master"] = load_master_agent_file()
        except Exception:
            return None
    return _cache.get("master")


def clear_agents_cache() -> None:
    """Сброс кэша (для тестов или перезагрузки)."""
    _cache.clear()


async def sync_agents_to_db(db: AsyncSession, config_dir: Path | None = None) -> None:
    """
    Запись/обновление AgentConfig и RoutingRule из agents.json и master_agent.json (7.2).
    Всегда читает файлы с диска (не кэш), чтобы при старте в БД попадали актуальные service_url.
    Защищённые агенты (is_protected) не удаляем. Остальных не трогаем — только upsert по agent_id.
    """
    base = config_dir or _config_dir()
    agents_path = base / "agents.json"
    try:
        agents_data = load_agents_file(agents_path)
    except Exception as e:
        logger.error("Agents sync skipped: cannot load %s: %s", agents_path, e)
        return
    master_path = base / "master_agent.json"
    try:
        master_data = load_master_agent_file(master_path)
    except Exception:
        master_data = None
    logger.info("Syncing agents from %s (%d agents)", agents_path, len(agents_data.agents))

    # agent_id (string) -> AgentConfig.id (UUID)
    agent_id_to_uuid: dict[str, str] = {}

    for a in agents_data.agents:
        row = await db.execute(
            select(AgentConfig).where(AgentConfig.agent_id == a.id)
        )
        existing = row.scalar_one_or_none()
        timeout = 30
        if a.config and isinstance(a.config.get("timeout"), (int, float)):
            timeout = int(a.config["timeout"])
        if existing:
            existing.name = a.name
            existing.description = a.description
            existing.agent_type = normalize_agent_type(a.agent_type)
            existing.is_enabled = a.is_enabled
            existing.category = a.category
            existing.required_roles = a.required_roles
            existing.config = a.config
            existing.icon = a.icon
            existing.version = a.version
            existing.capabilities = a.capabilities
            existing.timeout = timeout
            # is_protected не перезаписываем из файла при обновлении — оставляем как есть
            agent_id_to_uuid[a.id] = str(existing.id)
        else:
            new_agent = AgentConfig(
                agent_id=a.id,
                name=a.name,
                description=a.description,
                agent_type=normalize_agent_type(a.agent_type),
                is_enabled=a.is_enabled,
                is_protected=a.is_protected,
                category=a.category,
                required_roles=a.required_roles,
                config=a.config,
                icon=a.icon,
                version=a.version,
                capabilities=a.capabilities,
                timeout=timeout,
            )
            db.add(new_agent)
            await db.flush()
            agent_id_to_uuid[a.id] = str(new_agent.id)

    if not master_data or not master_data.rules:
        await db.commit()
        logger.info("Agents synced: %d agents (no routing rules)", len(agents_data.agents))
        return

    # Удаляем только те правила, которые привязаны к агентам из файла и которых нет в rules
    # Упрощённо: для каждого agent_id из rules делаем upsert; старые правила для этих агентов можно заменить.
    # Удаляем старые правила только для тех агентов, которые есть в master_agent.json
    for agent_id in {r.agent_id for r in master_data.rules}:
        config_uuid = agent_id_to_uuid.get(agent_id)
        if not config_uuid:
            continue
        existing_rules = await db.execute(
            select(RoutingRule).where(RoutingRule.agent_id == UUID(config_uuid))
        )
        for old in existing_rules.scalars().all():
            await db.delete(old)
    await db.flush()

    for rule in master_data.rules:
        config_uuid = agent_id_to_uuid.get(rule.agent_id)
        if not config_uuid:
            continue
        rr = RoutingRule(
            agent_id=UUID(config_uuid),
            keywords=rule.keywords,
            patterns=rule.patterns,
            priority=rule.priority,
            confidence_threshold=rule.confidence_threshold or master_data.routing.confidence_threshold,
            is_active=True,
        )
        db.add(rr)
    await db.commit()
    logger.info("Agents synced: %d agents, routing rules updated", len(agents_data.agents))
