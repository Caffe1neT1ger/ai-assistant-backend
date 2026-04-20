"""
Repository protocols (dependency inversion).
Use cases depend on these; infrastructure provides implementations.
"""

from typing import Any, Protocol, runtime_checkable
from uuid import UUID

from app.application.ports.routing_config import RoutingRuleDto


@runtime_checkable
class SessionRepository(Protocol):
    """Session persistence."""

    async def count_by_user_id(self, user_id: UUID) -> int:
        ...

    async def create(self, user_id: UUID, title: str) -> Any:
        ...

    async def get_by_id_and_user(self, session_id: UUID, user_id: UUID) -> Any | None:
        ...

    async def list_by_user(
        self,
        user_id: UUID,
        *,
        offset: int = 0,
        limit: int = 20,
        order_desc: bool = True,
    ) -> list[Any]:
        ...

    async def update(self, session: Any) -> None:
        ...

    async def delete(self, session: Any) -> None:
        ...


@runtime_checkable
class MessageRepository(Protocol):
    """Message persistence."""

    async def create(
        self,
        session_id: UUID,
        role: str,
        content: str,
        metadata_: dict | None = None,
    ) -> Any:
        ...

    async def count_by_session(self, session_id: UUID) -> int:
        ...

    async def list_by_session(
        self,
        session_id: UUID,
        *,
        offset: int = 0,
        limit: int = 20,
    ) -> list[Any]:
        ...

    async def list_by_ids(self, session_id: UUID, message_ids: list[UUID]) -> list[Any]:
        """Сообщения сессии с id из списка (для bookmarks), по created_at asc."""
        ...


@runtime_checkable
class MessageBookmarkRepository(Protocol):
    """Закладки на сообщения (план 4.3, memory_mode=bookmarks)."""

    async def list_message_ids(self, session_id: UUID) -> list[UUID]:
        ...

    async def add(self, session_id: UUID, message_id: UUID, label: str | None = None) -> None:
        ...

    async def remove(self, session_id: UUID, message_id: UUID) -> None:
        ...


@runtime_checkable
class UserRepository(Protocol):
    """User persistence."""

    async def get_by_id(self, user_id: UUID) -> Any | None:
        ...

    async def get_by_email(self, email: str) -> Any | None:
        ...

    async def create(
        self,
        email: str,
        hashed_password: str | None,
        name: str | None = None,
        role: str = "user",
    ) -> Any:
        ...

    async def update(self, user: Any) -> None:
        ...

    async def list_users(
        self,
        *,
        offset: int = 0,
        limit: int = 100,
        role: str | None = None,
        email: str | None = None,
    ) -> tuple[list[Any], int]:
        """List users with optional filters; returns (items, total)."""
        ...


@runtime_checkable
class AgentConfigRepository(Protocol):
    """Agent config persistence (read for routing and invoke; admin CRUD)."""

    async def get_by_agent_id(self, agent_id: str) -> Any | None:
        """Enabled agent by agent_id (string id from config)."""
        ...

    async def list_enabled(self) -> list[Any]:
        ...

    async def list_all(
        self, *, offset: int = 0, limit: int = 100
    ) -> tuple[list[Any], int]:
        """Все агенты для админки (включая отключённые); возвращает (items, total)."""
        ...

    async def get_by_id(self, id: UUID) -> Any | None:
        """Агент по первичному ключу (для admin PATCH/DELETE)."""
        ...

    async def get_by_agent_id_any(self, agent_id: str) -> Any | None:
        """Агент по agent_id без фильтра is_enabled (для admin)."""
        ...

    async def count_by_agent_type(self, agent_type: str, exclude_id: Any | None = None) -> int:
        """Количество агентов с данным типом (для ограничения один master, один llm). exclude_id — UUID агента, не учитывать при подсчёте (для PATCH)."""
        ...

    async def create_agent(self, **kwargs: Any) -> Any:
        """Создать запись AgentConfig; возвращает созданный объект."""
        ...

    async def update_agent(self, agent: Any) -> None:
        """Обновить запись агента."""
        ...

    async def delete_agent(self, agent: Any) -> None:
        """Удалить запись агента."""
        ...


@runtime_checkable
class RoutingRuleRepository(Protocol):
    """Routing rules with linked agent (for Master Agent and admin)."""

    async def list_active_rules_with_agents(self) -> list[tuple[Any, Any]]:
        """List (RoutingRule, AgentConfig) for is_active rules, joined with agent."""
        ...

    async def list_active_routing_dtos(self) -> list[RoutingRuleDto]:
        """Правила для Master: is_active у правила и is_enabled у агента; приоритет по убыванию."""
        ...

    async def set_rules_active_for_agent(
        self, agent_config_id: UUID, *, is_active: bool
    ) -> int:
        """Проставить is_active всем правилам с agent_id=agent_config_id. Число обновлённых правил."""
        ...

    async def list_all(
        self, *, offset: int = 0, limit: int = 100
    ) -> tuple[list[tuple[Any, Any]], int]:
        """Все правила для админки (rule, agent); возвращает (items, total)."""
        ...

    async def get_rule_by_id(self, id: UUID) -> Any | None:
        """Правило по первичному ключу (для admin PATCH/DELETE)."""
        ...

    async def create_rule(
        self,
        agent_id: UUID,
        keywords: list[str],
        patterns: list[str],
        priority: int = 0,
        confidence_threshold: float = 0.7,
        is_active: bool = True,
    ) -> Any:
        """Создать правило маршрутизации."""
        ...

    async def update_rule(self, rule: Any) -> None:
        """Обновить правило."""
        ...

    async def delete_rule(self, rule: Any) -> None:
        """Удалить правило."""
        ...


@runtime_checkable
class AuditLogRepository(Protocol):
    """Audit log persistence."""

    async def list_logs(
        self,
        *,
        offset: int = 0,
        limit: int = 100,
        user_id: UUID | None = None,
        action: str | None = None,
        resource_type: str | None = None,
        created_from: Any | None = None,
        created_to: Any | None = None,
    ) -> tuple[list[Any], int]:
        """List audit logs with optional filters; returns (items, total)."""
        ...
