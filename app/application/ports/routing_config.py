"""
Port for Master Agent routing config (fallback agent id and rules).
Infrastructure implements from master_agent.json cache or DB.
"""

from typing import Protocol, runtime_checkable


class RoutingRuleDto:
    """Single rule for matching (no ORM dependency)."""

    __slots__ = ("agent_id", "keywords", "patterns", "priority")

    def __init__(
        self,
        agent_id: str,
        keywords: list[str],
        patterns: list[str],
        priority: int,
    ) -> None:
        self.agent_id = agent_id
        self.keywords = keywords
        self.patterns = patterns
        self.priority = priority


@runtime_checkable
class RoutingConfigPort(Protocol):
    """Provide fallback agent id and list of rules for Master routing."""

    def get_fallback_agent_id(self) -> str:
        """Fallback when no rule matches (e.g. agent-llm)."""
        ...

    def get_rules(self) -> list[RoutingRuleDto]:
        """Active rules (agent_id, keywords, patterns, priority). From cache or DB."""
        ...
