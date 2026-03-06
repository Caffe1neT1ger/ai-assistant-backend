"""Схемы запросов/ответов Admin API (15.1, 15.2)."""
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


# --- Users ---
class AdminUserListItem(BaseModel):
    id: UUID
    email: str  # строка из БД (могут быть .local и др.); для ввода используйте EmailStr в других схемах
    name: str | None = None
    role: str
    is_active: bool
    created_at: datetime


class AdminUserListResponse(BaseModel):
    items: list[AdminUserListItem]
    total: int


class AdminUserUpdate(BaseModel):
    role: str | None = Field(
        None,
        description="guest | user | admin | super_admin",
    )
    is_active: bool | None = None


# --- Agents ---
class AdminAgentCreate(BaseModel):
    """POST /admin/agents."""

    agent_id: str = Field(..., min_length=1, max_length=100)
    name: str = Field(..., min_length=1, max_length=100)
    description: str | None = None
    agent_type: str | None = Field(None, max_length=50)
    is_enabled: bool = True
    is_protected: bool = False
    category: str | None = Field(None, max_length=50)
    required_roles: list[str] | None = None
    config: dict | None = None
    timeout: int = Field(30, ge=1, le=300)


class AdminAgentUpdate(BaseModel):
    """PATCH /admin/agents/{id}."""

    name: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = None
    agent_type: str | None = Field(None, max_length=50)
    is_enabled: bool | None = None
    is_protected: bool | None = None
    category: str | None = Field(None, max_length=50)
    required_roles: list[str] | None = None
    config: dict | None = None
    timeout: int | None = Field(None, ge=1, le=300)


# --- Routing rules ---
class AdminRoutingRuleCreate(BaseModel):
    """POST /admin/routing-rules. agent_id — UUID записи agent_configs."""

    agent_id: str = Field(..., description="UUID агента (agent_configs.id)")
    keywords: list[str] = Field(default_factory=list)
    patterns: list[str] = Field(default_factory=list)
    priority: int = 0
    confidence_threshold: float = Field(0.7, ge=0.0, le=1.0)
    is_active: bool = True


class AdminRoutingRuleUpdate(BaseModel):
    """PATCH /admin/routing-rules/{id}."""

    keywords: list[str] | None = None
    patterns: list[str] | None = None
    priority: int | None = None
    confidence_threshold: float | None = Field(None, ge=0.0, le=1.0)
    is_active: bool | None = None
