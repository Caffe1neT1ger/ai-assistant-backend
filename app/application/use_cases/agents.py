"""
Agents use cases: list agents by role, get agent details, health check.
"""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import HTTPException, status

from app.application.ports.repositories import AgentConfigRepository
from shared.clients.internal_agent_client import (
    InternalAgentClientError,
    get_agent_models,
)
from shared.models.agent import AgentConfig
from shared.schemas.agents_config import AgentDetailResponse, AgentListItem

HEALTH_TIMEOUT = 5.0


def _agent_visible_for_role(agent: AgentConfig, role: str) -> bool:
    roles = agent.required_roles
    if not roles:
        return True
    return (role or "guest").lower() in [r.lower() for r in roles]


class ListAgentsUseCase:
    def __init__(self, agent_repo: AgentConfigRepository) -> None:
        self._agents = agent_repo

    async def execute(self, role: str) -> dict[str, Any]:
        agents = await self._agents.list_enabled()
        role_lower = (role or "user").lower()
        items = [
            AgentListItem(
                id=a.agent_id,
                name=a.name,
                type=a.agent_type or "external",
                description=a.description,
                icon=a.icon,
                category=a.category,
            )
            for a in agents
            if _agent_visible_for_role(a, role_lower)
        ]
        return {"items": items, "total": len(items)}


class GetAgentUseCase:
    def __init__(self, agent_repo: AgentConfigRepository) -> None:
        self._agents = agent_repo

    async def execute(self, agent_id: str, role: str) -> AgentDetailResponse:
        agent = await self._agents.get_by_agent_id(agent_id)
        if not agent:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found"
            )
        if not _agent_visible_for_role(agent, (role or "user").lower()):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Agent not available for your role",
            )
        return AgentDetailResponse(
            id=agent.agent_id,
            name=agent.name,
            type=agent.agent_type or "external",
            description=agent.description,
            icon=agent.icon,
            category=agent.category,
            is_enabled=agent.is_enabled,
            config=agent.config,
        )


class GetAgentHealthUseCase:
    def __init__(self, agent_repo: AgentConfigRepository) -> None:
        self._agents = agent_repo

    async def execute(self, agent_id: str, role: str) -> dict[str, Any]:
        agent = await self._agents.get_by_agent_id(agent_id)
        if not agent:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found"
            )
        if not _agent_visible_for_role(agent, (role or "user").lower()):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Agent not available for your role",
            )
        service_url = None
        timeout_sec = HEALTH_TIMEOUT
        if agent.config and isinstance(agent.config, dict):
            service_url = agent.config.get("service_url")
            timeout_sec = min(HEALTH_TIMEOUT, agent.config.get("timeout", 30) or 30)
        if not service_url:
            return {
                "status": "ok",
                "agent_id": agent_id,
                "message": "In-process or no service_url",
            }
        url = service_url.rstrip("/") + "/health"
        try:
            async with httpx.AsyncClient(timeout=timeout_sec) as client:
                r = await client.get(url)
                if r.status_code == 200:
                    return {"status": "ok", "agent_id": agent_id}
                return {
                    "status": "unhealthy",
                    "agent_id": agent_id,
                    "status_code": r.status_code,
                }
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Agent unreachable: {service_url}",
            )


class GetAgentModelsUseCase:
    """Список моделей агента (только для llm/rag — вызывается GET service_url/models)."""

    def __init__(self, agent_repo: AgentConfigRepository) -> None:
        self._agents = agent_repo

    async def execute(
        self,
        agent_id: str,
        role: str,
        internal_secret: str,
    ) -> list[str]:
        agent = await self._agents.get_by_agent_id(agent_id)
        if not agent:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Agent not found",
            )
        if not _agent_visible_for_role(agent, (role or "user").lower()):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Agent not available for your role",
            )
        agent_type = (agent.agent_type or "").lower()
        if agent_type not in ("llm", "rag"):
            return []
        if not agent.config or not isinstance(agent.config, dict):
            return []
        service_url = agent.config.get("service_url")
        if not service_url:
            return []
        if not internal_secret:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Internal service secret not configured",
            )
        try:
            return await get_agent_models(service_url, internal_secret)
        except InternalAgentClientError as e:
            raise HTTPException(
                status_code=e.status_code or status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=e.response_body or str(e),
            )

