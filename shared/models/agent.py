"""Модели AgentConfig и RoutingRule (5.1). Типы агентов: план 1.1."""
import uuid
from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from shared.models.base import Base

# Четыре типа агентов (обязательное поле type в API)
AGENT_TYPE_MASTER = "master-agent"
AGENT_TYPE_LLM = "llm-agent"
AGENT_TYPE_EXTERNAL_RAG = "external-rag-agent"
AGENT_TYPE_EXTERNAL_AI = "external-ai-agent"
AGENT_TYPES = (AGENT_TYPE_MASTER, AGENT_TYPE_LLM, AGENT_TYPE_EXTERNAL_RAG, AGENT_TYPE_EXTERNAL_AI)


def normalize_agent_type(value: str | None) -> str:
    """Маппинг старых значений type в новые четыре типа."""
    if not value:
        return AGENT_TYPE_EXTERNAL_AI
    v = (value or "").strip().lower()
    if v in ("master", "master-agent"):
        return AGENT_TYPE_MASTER
    if v in ("llm", "llm-agent"):
        return AGENT_TYPE_LLM
    if v in ("rag", "external-rag", "external-rag-agent"):
        return AGENT_TYPE_EXTERNAL_RAG
    return AGENT_TYPE_EXTERNAL_AI


class AgentConfig(Base):
    __tablename__ = "agent_configs"

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    agent_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Один из AGENT_TYPES: master-agent | llm-agent | external-rag-agent | external-ai-agent
    agent_type: Mapped[str] = mapped_column(String(50), nullable=False, default=AGENT_TYPE_EXTERNAL_AI)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    is_protected: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    icon: Mapped[str | None] = mapped_column(String(50), nullable=True)
    category: Mapped[str | None] = mapped_column(String(50), nullable=True)
    capabilities: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    required_roles: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    agent_metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    timeout: Mapped[int] = mapped_column(Integer, default=30)
    rate_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    routing_rules: Mapped[list["RoutingRule"]] = relationship(
        "RoutingRule", back_populates="agent", cascade="all, delete-orphan"
    )


class RoutingRule(Base):
    __tablename__ = "routing_rules"

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    agent_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("agent_configs.id"), nullable=False
    )
    keywords: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    patterns: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    confidence_threshold: Mapped[float] = mapped_column(Float, default=0.7)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    agent: Mapped["AgentConfig"] = relationship(
        "AgentConfig", back_populates="routing_rules"
    )
