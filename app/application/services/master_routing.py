"""
Master routing service (Application layer).

Выбор agent_id по ключевым словам/regex и приоритету. Правила читаются из БД
(`routing_rules` + `agent_configs`): учитываются только активные правила (`is_active`)
и включённые агенты (`is_enabled`). Fallback — из кэша `master_agent.json`.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from shared.core.agents_loader import get_cached_master_file

if TYPE_CHECKING:
    from app.application.ports.repositories import RoutingRuleRepository


class MasterRoutingService:
    def __init__(self, rule_repo: RoutingRuleRepository) -> None:
        self._rule_repo = rule_repo

    def _fallback_agent_id(self) -> str:
        master = get_cached_master_file()
        if master and master.routing and master.routing.fallback_agent:
            return master.routing.fallback_agent
        return "agent-llm"

    async def resolve_agent_id(self, message: str) -> str:
        """
        Вернуть agent_id по правилам из БД или fallback.

        Совпадение: подстрока keyword (без учёта регистра) ИЛИ совпадение regex.
        При нескольких правилах — максимальный priority.
        """
        rules = await self._rule_repo.list_active_routing_dtos()
        fallback = self._fallback_agent_id()
        msg_lower = message.lower()
        candidates: list[tuple[int, str]] = []
        for r in rules:
            keywords = r.keywords or []
            patterns = r.patterns or []
            keyword_ok = any(kw.lower() in msg_lower for kw in keywords if kw)
            pattern_ok = False
            for pat in patterns:
                if not pat:
                    continue
                try:
                    if re.search(pat, message, re.IGNORECASE):
                        pattern_ok = True
                        break
                except re.error:
                    continue
            if keyword_ok or pattern_ok:
                candidates.append((r.priority, r.agent_id))
        if not candidates:
            return fallback
        candidates.sort(key=lambda x: -x[0])
        return candidates[0][1]

    async def list_delegateable_agent_ids(self) -> set[str]:
        """
        Возвращает набор agent_id, разрешённых для делегирования Master/LLM.

        Источник — активные правила маршрутизации из БД. Если правила для агента
        отключены, агент не должен попадать в LLM route-mode делегирование.
        """
        rules = await self._rule_repo.list_active_routing_dtos()
        return {r.agent_id for r in rules if r.agent_id}
