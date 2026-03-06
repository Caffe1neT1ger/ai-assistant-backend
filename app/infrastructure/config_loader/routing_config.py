"""
RoutingConfigPort implementation based on cached master_agent.json.

Uses shared.core.agents_loader.get_cached_master_file to avoid duplicating
JSON parsing logic while refactoring.
"""

from app.application.ports.routing_config import RoutingConfigPort, RoutingRuleDto
from shared.core.agents_loader import get_cached_master_file


class CachedFileRoutingConfig(RoutingConfigPort):
    def get_fallback_agent_id(self) -> str:
        master = get_cached_master_file()
        if not master:
            return "agent-llm"
        return master.routing.fallback_agent

    def get_rules(self) -> list[RoutingRuleDto]:
        master = get_cached_master_file()
        if not master or not master.rules:
            return []
        return [
            RoutingRuleDto(
                agent_id=r.agent_id,
                keywords=r.keywords or [],
                patterns=r.patterns or [],
                priority=r.priority or 0,
            )
            for r in master.rules
        ]

