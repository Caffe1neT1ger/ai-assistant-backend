"""
SQLAlchemy-based repository implementations.

These implement Protocols from app.application.ports.repositories and are used
by application use cases via dependency inversion.
"""

from typing import Any, Sequence
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.ports.repositories import (
    AgentConfigRepository,
    AuditLogRepository,
    MessageBookmarkRepository,
    MessageRepository,
    RoutingRuleRepository,
    SessionRepository,
    UserRepository,
)
from app.application.ports.routing_config import RoutingRuleDto
from app.infrastructure.persistence import models


class SqlAlchemySessionRepository(SessionRepository):
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def count_by_user_id(self, user_id: UUID) -> int:
        result = await self._db.execute(
            select(func.count()).select_from(models.ChatSession).where(
                models.ChatSession.user_id == user_id
            )
        )
        return int(result.scalar() or 0)

    async def create(self, user_id: UUID, title: str) -> Any:
        session = models.ChatSession(user_id=user_id, title=title)
        self._db.add(session)
        await self._db.flush()
        await self._db.refresh(session)
        return session

    async def get_by_id_and_user(self, session_id: UUID, user_id: UUID) -> Any | None:
        result = await self._db.execute(
            select(models.ChatSession).where(
                models.ChatSession.id == session_id,
                models.ChatSession.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_by_user(
        self,
        user_id: UUID,
        *,
        offset: int = 0,
        limit: int = 20,
        order_desc: bool = True,
    ) -> list[Any]:
        query = select(models.ChatSession).where(
            models.ChatSession.user_id == user_id
        )
        if order_desc:
            query = query.order_by(models.ChatSession.updated_at.desc())
        result = await self._db.execute(query.offset(offset).limit(limit))
        sessions: Sequence[Any] = result.scalars().all()
        return list(sessions)

    async def update(self, session: Any) -> None:
        # SQLAlchemy tracks changes; flush on commit in get_db.
        self._db.add(session)

    async def delete(self, session: Any) -> None:
        await self._db.delete(session)


class SqlAlchemyMessageRepository(MessageRepository):
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def create(
        self,
        session_id: UUID,
        role: str,
        content: str,
        metadata_: dict | None = None,
    ) -> Any:
        msg = models.Message(
            session_id=session_id,
            role=role,
            content=content,
            metadata_=metadata_ or None,
        )
        self._db.add(msg)
        await self._db.flush()
        await self._db.refresh(msg)
        return msg

    async def count_by_session(self, session_id: UUID) -> int:
        result = await self._db.execute(
            select(func.count()).select_from(models.Message).where(
                models.Message.session_id == session_id
            )
        )
        return int(result.scalar() or 0)

    async def list_by_session(
        self,
        session_id: UUID,
        *,
        offset: int = 0,
        limit: int = 20,
    ) -> list[Any]:
        result = await self._db.execute(
            select(models.Message)
            .where(models.Message.session_id == session_id)
            .order_by(models.Message.created_at.asc(), models.Message.id.asc())
            .offset(offset)
            .limit(limit)
        )
        messages: Sequence[Any] = result.scalars().all()
        return list(messages)

    async def list_by_ids(self, session_id: UUID, message_ids: list[UUID]) -> list[Any]:
        if not message_ids:
            return []
        result = await self._db.execute(
            select(models.Message)
            .where(
                models.Message.session_id == session_id,
                models.Message.id.in_(message_ids),
            )
            .order_by(models.Message.created_at.asc())
        )
        messages: Sequence[Any] = result.scalars().all()
        return list(messages)


class SqlAlchemyMessageBookmarkRepository(MessageBookmarkRepository):
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def list_message_ids(self, session_id: UUID) -> list[UUID]:
        result = await self._db.execute(
            select(models.MessageBookmark.message_id).where(
                models.MessageBookmark.session_id == session_id
            )
        )
        return list(result.scalars().all())

    async def add(self, session_id: UUID, message_id: UUID, label: str | None = None) -> None:
        b = models.MessageBookmark(session_id=session_id, message_id=message_id, label=label)
        self._db.add(b)

    async def remove(self, session_id: UUID, message_id: UUID) -> None:
        result = await self._db.execute(
            select(models.MessageBookmark).where(
                models.MessageBookmark.session_id == session_id,
                models.MessageBookmark.message_id == message_id,
            )
        )
        row = result.scalar_one_or_none()
        if row:
            await self._db.delete(row)


class SqlAlchemyUserRepository(UserRepository):
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def get_by_id(self, user_id: UUID) -> Any | None:
        result = await self._db.execute(
            select(models.User).where(models.User.id == user_id)
        )
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> Any | None:
        result = await self._db.execute(
            select(models.User).where(models.User.email == email)
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        email: str,
        hashed_password: str | None,
        name: str | None = None,
        role: str = "user",
    ) -> Any:
        user = models.User(
            email=email,
            hashed_password=hashed_password,
            name=name,
            role=role,
        )
        self._db.add(user)
        await self._db.flush()
        await self._db.refresh(user)
        return user

    async def update(self, user: Any) -> None:
        self._db.add(user)

    async def list_users(
        self,
        *,
        offset: int = 0,
        limit: int = 100,
        role: str | None = None,
        email: str | None = None,
    ) -> tuple[list[Any], int]:
        query = select(models.User)
        count_query = select(func.count()).select_from(models.User)
        if role:
            query = query.where(models.User.role == role)
            count_query = count_query.where(models.User.role == role)
        if email:
            like_value = f"%{email}%"
            query = query.where(models.User.email.ilike(like_value))
            count_query = count_query.where(models.User.email.ilike(like_value))
        total_result = await self._db.execute(count_query)
        total = int(total_result.scalar() or 0)
        result = await self._db.execute(
            query.order_by(models.User.created_at.desc()).offset(offset).limit(limit)
        )
        users: Sequence[Any] = result.scalars().all()
        return list(users), total


class SqlAlchemyAgentConfigRepository(AgentConfigRepository):
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def get_by_agent_id(self, agent_id: str) -> Any | None:
        result = await self._db.execute(
            select(models.AgentConfig).where(
                models.AgentConfig.agent_id == agent_id,
                models.AgentConfig.is_enabled == True,  # noqa: E712
            )
        )
        return result.scalar_one_or_none()

    async def list_enabled(self) -> list[Any]:
        result = await self._db.execute(
            select(models.AgentConfig).where(models.AgentConfig.is_enabled == True)  # noqa: E712
        )
        agents: Sequence[Any] = result.scalars().all()
        return list(agents)

    async def list_all(
        self, *, offset: int = 0, limit: int = 100
    ) -> tuple[list[Any], int]:
        total_result = await self._db.execute(select(func.count()).select_from(models.AgentConfig))
        total = int(total_result.scalar() or 0)
        result = await self._db.execute(
            select(models.AgentConfig)
            .order_by(models.AgentConfig.agent_id.asc())
            .offset(offset)
            .limit(limit)
        )
        agents: Sequence[Any] = result.scalars().all()
        return list(agents), total

    async def get_by_id(self, id: UUID) -> Any | None:
        result = await self._db.execute(
            select(models.AgentConfig).where(models.AgentConfig.id == id)
        )
        return result.scalar_one_or_none()

    async def get_by_agent_id_any(self, agent_id: str) -> Any | None:
        result = await self._db.execute(
            select(models.AgentConfig).where(models.AgentConfig.agent_id == agent_id)
        )
        return result.scalar_one_or_none()

    async def count_by_agent_type(self, agent_type: str, exclude_id: Any | None = None) -> int:
        q = select(func.count()).select_from(models.AgentConfig).where(
            models.AgentConfig.agent_type == agent_type
        )
        if exclude_id is not None:
            q = q.where(models.AgentConfig.id != exclude_id)
        r = await self._db.execute(q)
        return int(r.scalar() or 0)

    async def create_agent(self, **kwargs: Any) -> Any:
        agent = models.AgentConfig(**kwargs)
        self._db.add(agent)
        await self._db.flush()
        await self._db.refresh(agent)
        return agent

    async def update_agent(self, agent: Any) -> None:
        self._db.add(agent)

    async def delete_agent(self, agent: Any) -> None:
        await self._db.delete(agent)


class SqlAlchemyRoutingRuleRepository(RoutingRuleRepository):
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def list_active_rules_with_agents(self) -> list[tuple[Any, Any]]:
        result = await self._db.execute(
            select(models.RoutingRule, models.AgentConfig)
            .join(models.AgentConfig, models.RoutingRule.agent_id == models.AgentConfig.id)
            .where(
                models.RoutingRule.is_active == True,  # noqa: E712
                models.AgentConfig.is_enabled == True,  # noqa: E712
            )
        )
        rows: Sequence[tuple[Any, Any]] = result.all()
        return list(rows)

    async def list_active_routing_dtos(self) -> list[RoutingRuleDto]:
        result = await self._db.execute(
            select(models.RoutingRule, models.AgentConfig)
            .join(models.AgentConfig, models.RoutingRule.agent_id == models.AgentConfig.id)
            .where(
                models.RoutingRule.is_active == True,  # noqa: E712
                models.AgentConfig.is_enabled == True,  # noqa: E712
            )
            .order_by(models.RoutingRule.priority.desc(), models.RoutingRule.id.asc())
        )
        out: list[RoutingRuleDto] = []
        for rule, agent in result.all():
            out.append(
                RoutingRuleDto(
                    agent_id=agent.agent_id,
                    keywords=list(rule.keywords or []),
                    patterns=list(rule.patterns or []),
                    priority=int(rule.priority or 0),
                )
            )
        return out

    async def set_rules_active_for_agent(
        self, agent_config_id: UUID, *, is_active: bool
    ) -> int:
        res = await self._db.execute(
            select(models.RoutingRule).where(
                models.RoutingRule.agent_id == agent_config_id
            )
        )
        rules = list(res.scalars().all())
        for rule in rules:
            rule.is_active = is_active
        if rules:
            await self._db.flush()
        return len(rules)

    async def list_all(
        self, *, offset: int = 0, limit: int = 100
    ) -> tuple[list[tuple[Any, Any]], int]:
        total_result = await self._db.execute(select(func.count()).select_from(models.RoutingRule))
        total = int(total_result.scalar() or 0)
        result = await self._db.execute(
            select(models.RoutingRule, models.AgentConfig)
            .join(models.AgentConfig, models.RoutingRule.agent_id == models.AgentConfig.id)
            .order_by(models.RoutingRule.priority.desc(), models.RoutingRule.id.asc())
            .offset(offset)
            .limit(limit)
        )
        rows: Sequence[tuple[Any, Any]] = result.all()
        return list(rows), total

    async def get_rule_by_id(self, id: UUID) -> Any | None:
        result = await self._db.execute(
            select(models.RoutingRule).where(models.RoutingRule.id == id)
        )
        return result.scalar_one_or_none()

    async def create_rule(
        self,
        agent_id: UUID,
        keywords: list[str],
        patterns: list[str],
        priority: int = 0,
        confidence_threshold: float = 0.7,
        is_active: bool = True,
    ) -> Any:
        rule = models.RoutingRule(
            agent_id=agent_id,
            keywords=keywords or [],
            patterns=patterns or [],
            priority=priority,
            confidence_threshold=confidence_threshold,
            is_active=is_active,
        )
        self._db.add(rule)
        await self._db.flush()
        await self._db.refresh(rule)
        return rule

    async def update_rule(self, rule: Any) -> None:
        self._db.add(rule)

    async def delete_rule(self, rule: Any) -> None:
        await self._db.delete(rule)


class SqlAlchemyAuditLogRepository(AuditLogRepository):
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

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
        query = select(models.AuditLog)
        count_query = select(func.count()).select_from(models.AuditLog)

        if user_id is not None:
            query = query.where(models.AuditLog.user_id == user_id)
            count_query = count_query.where(models.AuditLog.user_id == user_id)
        if action:
            query = query.where(models.AuditLog.action == action)
            count_query = count_query.where(models.AuditLog.action == action)
        if resource_type:
            query = query.where(models.AuditLog.resource_type == resource_type)
            count_query = count_query.where(
                models.AuditLog.resource_type == resource_type
            )
        if created_from is not None:
            query = query.where(models.AuditLog.created_at >= created_from)
            count_query = count_query.where(
                models.AuditLog.created_at >= created_from
            )
        if created_to is not None:
            query = query.where(models.AuditLog.created_at <= created_to)
            count_query = count_query.where(models.AuditLog.created_at <= created_to)

        total_result = await self._db.execute(count_query)
        total = int(total_result.scalar() or 0)

        result = await self._db.execute(
            query.order_by(models.AuditLog.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        logs: Sequence[Any] = result.scalars().all()
        return list(logs), total
