"""Схемы для chat API (3.1, раздел 6)."""
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


# Пагинация по 3.1
class PaginatedParams(BaseModel):
    page: int = Field(1, ge=1, description="Номер страницы")
    page_size: int = Field(20, ge=1, le=100, description="Размер страницы")


# Сессии
MAX_SESSION_TITLE_LENGTH = 150


class SessionCreate(BaseModel):
    title: str | None = Field(
        "Новая сессия",
        max_length=MAX_SESSION_TITLE_LENGTH,
        description="Название сессии (до 150 символов)",
    )


CONTEXT_MESSAGES_LIMIT_MIN = 0
CONTEXT_MESSAGES_LIMIT_MAX = 50


class SessionUpdate(BaseModel):
    title: str | None = Field(
        None,
        max_length=MAX_SESSION_TITLE_LENGTH,
        description="Название сессии (до 150 символов)",
    )
    is_favorite: bool | None = None
    temperature: float | None = None
    top_p: float | None = None
    system_prompt: str | None = None
    model: str | None = None
    context_size: int | None = Field(None, ge=CONTEXT_MESSAGES_LIMIT_MIN, le=CONTEXT_MESSAGES_LIMIT_MAX)
    streaming: bool | None = None
    memory_mode: str | None = Field(None, pattern="^(simple|bookmarks)$")


class SessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    title: str
    is_active: bool
    temperature: float | None
    top_p: float | None
    system_prompt: str | None
    master_additional_prompt: str | None = None
    model: str | None
    context_size: int
    streaming: bool
    is_favorite: bool = False
    memory_mode: str = "simple"
    created_at: datetime
    updated_at: datetime


class SessionListResponse(BaseModel):
    items: list[SessionResponse]
    total: int
    page: int
    page_size: int
    pages: int


# Сообщения
class MessageResponse(BaseModel):
    id: UUID
    session_id: UUID
    role: str
    content: str
    metadata: dict | None = None
    created_at: datetime

    @classmethod
    def from_orm_message(cls, m) -> "MessageResponse":
        return cls(
            id=m.id,
            session_id=m.session_id,
            role=m.role,
            content=m.content,
            metadata=getattr(m, "metadata_", None),
            created_at=m.created_at,
        )


class MessageListResponse(BaseModel):
    items: list[MessageResponse]
    total: int
    page: int
    page_size: int
    pages: int


class SendMessageRequest(BaseModel):
    session_id: UUID
    message: str = Field(..., min_length=1)
    agent_id: str | None = None
    options: dict | None = Field(
        None,
        description="Параметры для агента: для RAG — retrieval_configuration, reranking_configuration, generation_configuration; для AI-агентов — temperature, max_tokens, system_prompt и др.",
    )


class SendMessageResponse(BaseModel):
    message_id: UUID
    role: str = "assistant"
    content: str
    session_id: UUID
    metadata: dict | None = Field(
        None,
        description="agent_id, routing_path, used_agents — маршрут вызова агентов",
    )


# 6.4 Настройки сессии (ТЗ п.8). Лимит доп. промпта настраивается в админке/env, макс. до 5000
MAX_SYSTEM_PROMPT_LENGTH = 500
MAX_SYSTEM_PROMPT_LENGTH_SCHEMA = 5000  # верхняя граница в API; бэкенд обрезает по настройке


class SessionSettingsResponse(BaseModel):
    temperature: float | None
    top_p: float | None
    system_prompt: str | None
    master_additional_prompt: str | None = None
    model: str | None
    context_size: int
    streaming: bool
    memory_mode: str = "simple"


class SessionSettingsUpdate(BaseModel):
    temperature: float | None = None
    top_p: float | None = None
    system_prompt: str | None = Field(None, max_length=MAX_SYSTEM_PROMPT_LENGTH_SCHEMA)
    master_additional_prompt: str | None = Field(
        None, max_length=MAX_SYSTEM_PROMPT_LENGTH_SCHEMA
    )
    model: str | None = None
    context_size: int | None = Field(None, ge=CONTEXT_MESSAGES_LIMIT_MIN, le=CONTEXT_MESSAGES_LIMIT_MAX)
    streaming: bool | None = None
    memory_mode: str | None = Field(None, pattern="^(simple|bookmarks)$")


class ModelsListResponse(BaseModel):
    """Список доступных моделей Cloud.ru FM для выбора в UI (llm-agent, rag-agent)."""
    models: list[str]
