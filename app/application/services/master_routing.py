"""
Master routing service (Application layer).

Selects agent_id based on keywords/patterns and priority from RoutingConfigPort.
Replicates current behaviour from app.api.v1.chat._resolve_master_agent.
"""

from __future__ import annotations

import re
from typing import Iterable

from app.application.ports.routing_config import RoutingConfigPort, RoutingRuleDto


class MasterRoutingService:
    def __init__(self, config: RoutingConfigPort) -> None:
        self._config = config

    def resolve_agent_id(self, message: str) -> str:
        """
        Return agent_id based on rules or fallback.

        - Match if any keyword is a substring (case-insensitive) OR any regex matches.
        - If multiple rules match, pick one with highest priority.
        - If none match, return fallback from config.
        """
        rules: Iterable[RoutingRuleDto] = self._config.get_rules()
        fallback = self._config.get_fallback_agent_id()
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

