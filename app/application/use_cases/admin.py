"""
Admin use cases (15.1, 15.2): CRUD агентов и правил маршрутизации.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.application.ports.repositories import (
    AgentConfigRepository,
    AuditLogRepository,
    RoutingRuleRepository,
    UserRepository,
)
from app.domain.exceptions import AgentProtectedError
from app.infrastructure.persistence.models import AuditLog
from shared.models.agent import AGENT_TYPE_LLM, AGENT_TYPE_MASTER
from shared.models.user import User


class AdminListAgentsUseCase:
    """GET /admin/agents — все агенты (включая отключённые)."""

    def __init__(self, agent_repo: AgentConfigRepository) -> None:
        self._repo = agent_repo

    async def execute(
        self, *, offset: int = 0, limit: int = 100
    ) -> dict[str, Any]:
        items, total = await self._repo.list_all(offset=offset, limit=limit)
        return {
            "items": [
                {
                    "id": str(a.id),
                    "agent_id": a.agent_id,
                    "name": a.name,
                    "type": a.agent_type,
                    "description": a.description,
                    "is_enabled": a.is_enabled,
                    "is_protected": getattr(a, "is_protected", False),
                    "category": a.category,
                    "required_roles": a.required_roles,
                    "config": a.config,
                    "timeout": getattr(a, "timeout", 30),
                }
                for a in items
            ],
            "total": total,
        }


class AdminListUsersUseCase:
    """GET /admin/users — список пользователей."""

    def __init__(self, user_repo: UserRepository) -> None:
        self._repo = user_repo

    async def execute(
        self,
        *,
        offset: int = 0,
        limit: int = 50,
        role: str | None = None,
        email: str | None = None,
    ) -> dict[str, Any]:
        users, total = await self._repo.list_users(
            offset=offset, limit=limit, role=role, email=email
        )
        return {
            "items": [
                {
                    "id": str(u.id),
                    "email": u.email,
                    "name": u.name,
                    "role": u.role,
                    "is_active": u.is_active,
                    "created_at": u.created_at,
                }
                for u in users
            ],
            "total": total,
        }


class AdminListRoutingRulesUseCase:
    """GET /admin/routing-rules — все правила маршрутизации."""

    def __init__(self, rule_repo: RoutingRuleRepository) -> None:
        self._repo = rule_repo

    async def execute(
        self, *, offset: int = 0, limit: int = 100
    ) -> dict[str, Any]:
        items, total = await self._repo.list_all(offset=offset, limit=limit)
        return {
            "items": [
                {
                    "id": str(rule.id),
                    "agent_id": str(agent.id),
                    "agent_agent_id": agent.agent_id,
                    "keywords": rule.keywords or [],
                    "patterns": rule.patterns or [],
                    "priority": rule.priority or 0,
                    "is_active": getattr(rule, "is_active", True),
                }
                for rule, agent in items
            ],
            "total": total,
        }


class AdminGetAgentUseCase:
    """GET /admin/agents/{id} — агент по UUID."""

    def __init__(self, agent_repo: AgentConfigRepository) -> None:
        self._repo = agent_repo

    async def execute(self, id: UUID) -> dict[str, Any] | None:
        agent = await self._repo.get_by_id(id)
        if not agent:
            return None
        return {
            "id": str(agent.id),
            "agent_id": agent.agent_id,
            "name": agent.name,
            "type": agent.agent_type,
            "description": agent.description,
            "is_enabled": agent.is_enabled,
            "is_protected": getattr(agent, "is_protected", False),
            "category": agent.category,
            "required_roles": agent.required_roles,
            "config": agent.config,
            "timeout": getattr(agent, "timeout", 30),
        }


class AdminCreateAgentUseCase:
    """POST /admin/agents."""

    def __init__(self, agent_repo: AgentConfigRepository) -> None:
        self._repo = agent_repo

    async def execute(self, payload: dict[str, Any]) -> dict[str, Any]:
        existing = await self._repo.get_by_agent_id_any(payload["agent_id"])
        if existing:
            raise ValueError(f"Agent with agent_id {payload['agent_id']!r} already exists")
        agent_type = payload.get("agent_type")
        if agent_type in (AGENT_TYPE_MASTER, AGENT_TYPE_LLM):
            n = await self._repo.count_by_agent_type(agent_type)
            if n >= 1:
                raise ValueError(
                    "Only one master-agent and one llm-agent are allowed in the system."
                )
        agent = await self._repo.create_agent(
            agent_id=payload["agent_id"],
            name=payload["name"],
            description=payload.get("description"),
            agent_type=payload["agent_type"],
            is_enabled=payload.get("is_enabled", True),
            is_protected=payload.get("is_protected", False),
            category=payload.get("category"),
            required_roles=payload.get("required_roles"),
            config=payload.get("config"),
            timeout=payload.get("timeout", 30),
        )
        return {
            "id": str(agent.id),
            "agent_id": agent.agent_id,
            "name": agent.name,
            "is_enabled": agent.is_enabled,
        }


class AdminUpdateAgentUseCase:
    """PATCH /admin/agents/{id}."""

    def __init__(
        self,
        agent_repo: AgentConfigRepository,
        rule_repo: RoutingRuleRepository,
    ) -> None:
        self._repo = agent_repo
        self._rule_repo = rule_repo

    @staticmethod
    def _extract_delegate_ids(config: Any) -> set[str]:
        if not isinstance(config, dict):
            return set()
        raw = config.get("delegate_agent_ids")
        if not isinstance(raw, list):
            return set()
        return {
            str(item).strip()
            for item in raw
            if isinstance(item, str) and str(item).strip()
        }

    async def execute(self, id: UUID, payload: dict[str, Any]) -> dict[str, Any] | None:
        agent = await self._repo.get_by_id(id)
        if not agent:
            return None
        prev_delegate_ids = self._extract_delegate_ids(getattr(agent, "config", None))
        if "agent_type" in payload and payload["agent_type"] is not None:
            new_type = payload["agent_type"]
            if new_type in (AGENT_TYPE_MASTER, AGENT_TYPE_LLM):
                n = await self._repo.count_by_agent_type(new_type, exclude_id=id)
                if n >= 1:
                    raise ValueError(
                        "Only one master-agent and one llm-agent are allowed in the system."
                    )
        was_enabled = agent.is_enabled
        for key in (
            "name",
            "description",
            "agent_type",
            "is_enabled",
            "is_protected",
            "category",
            "required_roles",
            "config",
            "timeout",
        ):
            if key in payload and payload[key] is not None:
                setattr(agent, key, payload[key])
        await self._repo.update_agent(agent)

        # Для Master Agent: если агент исключён из delegate_agent_ids,
        # деактивируем все routing rules, связанные с этим агентом.
        if getattr(agent, "agent_id", None) == "agent-master":
            next_delegate_ids = self._extract_delegate_ids(getattr(agent, "config", None))
            removed_delegate_ids = prev_delegate_ids - next_delegate_ids
            for removed_agent_id in removed_delegate_ids:
                removed_agent = await self._repo.get_by_agent_id_any(removed_agent_id)
                if removed_agent:
                    await self._rule_repo.set_rules_active_for_agent(
                        removed_agent.id, is_active=False
                    )

            # Если delegate_agent_ids передан явно в payload — считаем это
            # источником истины для делегирования и выключаем правила у всех
            # агентов, не входящих в этот список.
            payload_config = payload.get("config")
            if isinstance(payload_config, dict) and "delegate_agent_ids" in payload_config:
                active_rule_dtos = await self._rule_repo.list_active_routing_dtos()
                for dto in active_rule_dtos:
                    delegated_agent_id = getattr(dto, "agent_id", None)
                    if not delegated_agent_id:
                        continue
                    if delegated_agent_id not in next_delegate_ids:
                        delegated_agent = await self._repo.get_by_agent_id_any(delegated_agent_id)
                        if delegated_agent:
                            await self._rule_repo.set_rules_active_for_agent(
                                delegated_agent.id, is_active=False
                            )

        if "is_enabled" in payload and payload["is_enabled"] is not None:
            if was_enabled and not agent.is_enabled:
                await self._rule_repo.set_rules_active_for_agent(agent.id, is_active=False)
            elif not was_enabled and agent.is_enabled:
                await self._rule_repo.set_rules_active_for_agent(agent.id, is_active=True)
        return {"id": str(agent.id), "agent_id": agent.agent_id, "is_enabled": agent.is_enabled}


class AdminDeleteAgentUseCase:
    """DELETE /admin/agents/{id}. Защищённых не удаляем (15.1)."""

    def __init__(self, agent_repo: AgentConfigRepository) -> None:
        self._repo = agent_repo

    async def execute(self, id: UUID) -> bool:
        agent = await self._repo.get_by_id(id)
        if not agent:
            return False
        if getattr(agent, "is_protected", False):
            raise AgentProtectedError("Cannot delete protected agent")
        await self._repo.delete_agent(agent)
        return True


class AdminEnableAgentUseCase:
    """POST /admin/agents/{id}/enable."""

    def __init__(
        self,
        agent_repo: AgentConfigRepository,
        rule_repo: RoutingRuleRepository,
    ) -> None:
        self._repo = agent_repo
        self._rule_repo = rule_repo

    async def execute(self, id: UUID) -> dict[str, Any] | None:
        agent = await self._repo.get_by_id(id)
        if not agent:
            return None
        agent.is_enabled = True
        await self._repo.update_agent(agent)
        await self._rule_repo.set_rules_active_for_agent(agent.id, is_active=True)
        return {"id": str(agent.id), "agent_id": agent.agent_id, "is_enabled": True}


class AdminDisableAgentUseCase:
    """POST /admin/agents/{id}/disable."""

    def __init__(
        self,
        agent_repo: AgentConfigRepository,
        rule_repo: RoutingRuleRepository,
    ) -> None:
        self._repo = agent_repo
        self._rule_repo = rule_repo

    async def execute(self, id: UUID) -> dict[str, Any] | None:
        agent = await self._repo.get_by_id(id)
        if not agent:
            return None
        agent.is_enabled = False
        await self._repo.update_agent(agent)
        await self._rule_repo.set_rules_active_for_agent(agent.id, is_active=False)
        return {"id": str(agent.id), "agent_id": agent.agent_id, "is_enabled": False}


# --- Routing rules CRUD ---
class AdminGetRoutingRuleUseCase:
    """GET /admin/routing-rules/{id}."""

    def __init__(self, rule_repo: RoutingRuleRepository) -> None:
        self._repo = rule_repo

    async def execute(self, id: UUID) -> dict[str, Any] | None:
        rule = await self._repo.get_rule_by_id(id)
        if not rule:
            return None
        return {
            "id": str(rule.id),
            "agent_id": str(rule.agent_id),
            "keywords": rule.keywords or [],
            "patterns": rule.patterns or [],
            "priority": rule.priority or 0,
            "confidence_threshold": getattr(rule, "confidence_threshold", 0.7),
            "is_active": getattr(rule, "is_active", True),
        }


class AdminCreateRoutingRuleUseCase:
    """POST /admin/routing-rules."""

    def __init__(self, rule_repo: RoutingRuleRepository, agent_repo: AgentConfigRepository) -> None:
        self._rule_repo = rule_repo
        self._agent_repo = agent_repo

    async def execute(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            agent_uuid = UUID(payload["agent_id"])
        except (ValueError, TypeError):
            raise ValueError("Invalid agent_id UUID")
        agent = await self._agent_repo.get_by_id(agent_uuid)
        if not agent:
            raise ValueError("Agent not found")
        rule = await self._rule_repo.create_rule(
            agent_id=agent_uuid,
            keywords=payload.get("keywords") or [],
            patterns=payload.get("patterns") or [],
            priority=payload.get("priority", 0),
            confidence_threshold=payload.get("confidence_threshold", 0.7),
            is_active=payload.get("is_active", True),
        )
        return {
            "id": str(rule.id),
            "agent_id": str(rule.agent_id),
            "keywords": rule.keywords,
            "patterns": rule.patterns,
            "priority": rule.priority,
            "is_active": rule.is_active,
        }


class AdminUpdateRoutingRuleUseCase:
    """PATCH /admin/routing-rules/{id}."""

    def __init__(self, rule_repo: RoutingRuleRepository) -> None:
        self._repo = rule_repo

    async def execute(self, id: UUID, payload: dict[str, Any]) -> dict[str, Any] | None:
        rule = await self._repo.get_rule_by_id(id)
        if not rule:
            return None
        for key in ("keywords", "patterns", "priority", "confidence_threshold", "is_active"):
            if key in payload and payload[key] is not None:
                setattr(rule, key, payload[key])
        await self._repo.update_rule(rule)
        return {"id": str(rule.id), "priority": rule.priority, "is_active": getattr(rule, "is_active", True)}


class AdminDeleteRoutingRuleUseCase:
    """DELETE /admin/routing-rules/{id}."""

    def __init__(self, rule_repo: RoutingRuleRepository) -> None:
        self._repo = rule_repo

    async def execute(self, id: UUID) -> bool:
        rule = await self._repo.get_rule_by_id(id)
        if not rule:
            return False
        await self._repo.delete_rule(rule)
        return True


class AdminListAuditLogsUseCase:
    """GET /admin/audit-logs — просмотр аудита."""

    def __init__(self, audit_repo: AuditLogRepository) -> None:
        self._repo = audit_repo

    async def execute(
        self,
        *,
        offset: int = 0,
        limit: int = 100,
        user_id: UUID | None = None,
        action: str | None = None,
        resource_type: str | None = None,
        created_from: Any | None = None,
        created_to: Any | None = None,
    ) -> dict[str, Any]:
        items, total = await self._repo.list_logs(
            offset=offset,
            limit=limit,
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            created_from=created_from,
            created_to=created_to,
        )
        return {
            "items": [
                {
                    "id": str(log.id),
                    "user_id": str(log.user_id) if getattr(log, "user_id", None) else None,
                    "action": log.action,
                    "resource_type": log.resource_type,
                    "resource_id": str(log.resource_id)
                    if getattr(log, "resource_id", None)
                    else None,
                    "details": log.details,
                    "ip_address": log.ip_address,
                    "user_agent": log.user_agent,
                    "created_at": log.created_at,
                }
                for log in items
            ],
            "total": total,
        }


class AdminUpdateUserUseCase:
    """PATCH /admin/users/{id} — смена роли и статуса."""

    def __init__(self, db, user_repo: UserRepository) -> None:
        self._db = db
        self._repo = user_repo

    async def execute(
        self,
        *,
        target_user_id: UUID,
        acting_user: User,
        role: str | None = None,
        is_active: bool | None = None,
    ) -> dict[str, Any] | None:
        user = await self._repo.get_by_id(target_user_id)
        if not user:
            return None

        # Нельзя понизить или отключить себя ниже admin
        if user.id == acting_user.id:
            if role is not None and role not in ("admin", "super_admin"):
                raise ValueError("Cannot downgrade own role below admin")
            if is_active is False:
                raise ValueError("Cannot deactivate own account")

        if role is not None:
            user.role = role
        if is_active is not None:
            user.is_active = is_active

        await self._repo.update(user)
        await self._db.commit()
        await self._db.refresh(user)

        return {
            "id": str(user.id),
            "email": user.email,
            "name": user.name,
            "role": user.role,
            "is_active": user.is_active,
        }
