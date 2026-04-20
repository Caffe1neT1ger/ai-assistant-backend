"""Эндпоинты чата (6.1–6.4: сессии, сообщения, streaming SSE, настройки)."""
import json
import logging
import re
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import (
    MAX_SESSIONS_PER_USER,
    get_current_user,
    get_db,
    get_session_by_id_for_user,
    get_session_for_user,
)
from app.core.config import get_settings
from app.di import get_agent_config_repository, get_send_message_use_case
from app.application.ports.repositories import AgentConfigRepository
from app.application.use_cases.chat import SendMessageUseCase
from shared.core.agents_loader import get_cached_master_file
from shared.models.agent import RoutingRule
from shared.models.chat import ChatSession, Message
from shared.models.user import User
from shared.schemas.chat import (
    MessageListResponse,
    MessageResponse,
    SendMessageRequest,
    SendMessageResponse,
    SessionCreate,
    SessionListResponse,
    SessionResponse,
    SessionSettingsResponse,
    SessionSettingsUpdate,
    SessionUpdate,
)

router = APIRouter()
logger = logging.getLogger(__name__)

MASTER_AGENT_ID = "agent-master"


async def get_max_master_additional_prompt_length(
    agent_repo: AgentConfigRepository = Depends(get_agent_config_repository),
) -> int:
    """Лимит символов для доп. промпта Master-agent: из config агента или env (ТЗ п.8)."""
    master = await agent_repo.get_by_agent_id(MASTER_AGENT_ID)
    if master and isinstance(getattr(master, "config", None), dict):
        cfg = master.config
        val = cfg.get("max_additional_prompt_length")
        if val is not None:
            try:
                n = int(val)
                if 100 <= n <= 5000:
                    return n
            except (TypeError, ValueError):
                pass
    return get_settings().chat.max_master_additional_prompt_length


def _session_to_response(s: ChatSession) -> SessionResponse:
    # В БД часть полей nullable (миграция 001); SessionResponse ожидает конкретные типы
    title = s.title if s.title is not None and s.title != "" else "Новая сессия"
    is_active = s.is_active if s.is_active is not None else True
    context_size = s.context_size if s.context_size is not None else 5
    streaming = s.streaming if s.streaming is not None else False
    now = datetime.now(timezone.utc)
    created_at = s.created_at if s.created_at is not None else now
    updated_at = s.updated_at if s.updated_at is not None else now
    memory_mode = getattr(s, "memory_mode", None) or "simple"
    return SessionResponse(
        id=s.id,
        user_id=s.user_id,
        title=title,
        is_active=is_active,
        temperature=s.temperature,
        top_p=s.top_p,
        system_prompt=s.system_prompt,
        master_additional_prompt=getattr(s, "master_additional_prompt", None),
        model=s.model,
        context_size=context_size,
        streaming=streaming,
        is_favorite=getattr(s, "is_favorite", False),
        memory_mode=memory_mode,
        created_at=created_at,
        updated_at=updated_at,
    )


@router.get("/sessions", response_model=SessionListResponse)
async def list_sessions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Список сессий текущего пользователя; пагинация, сортировка по updated_at (6.1)."""
    count_result = await db.execute(
        select(func.count()).select_from(ChatSession).where(ChatSession.user_id == current_user.id)
    )
    total = count_result.scalar() or 0
    offset = (page - 1) * page_size
    result = await db.execute(
        select(ChatSession)
        .where(ChatSession.user_id == current_user.id)
        .order_by(ChatSession.is_favorite.desc(), ChatSession.updated_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    sessions = result.scalars().all()
    pages = (total + page_size - 1) // page_size if page_size else 0
    return SessionListResponse(
        items=[_session_to_response(s) for s in sessions],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.post("/sessions", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(
    body: SessionCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Создание сессии; лимит 50 на пользователя (ТЗ п.8, 6.1)."""
    count_result = await db.execute(
        select(func.count()).select_from(ChatSession).where(ChatSession.user_id == current_user.id)
    )
    if (count_result.scalar() or 0) >= MAX_SESSIONS_PER_USER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Session limit reached (max {MAX_SESSIONS_PER_USER} per user)",
        )
    raw_title = (body.title or "Новая сессия").strip()
    title = raw_title[:150] if raw_title else "Новая сессия"
    session = ChatSession(
        user_id=current_user.id,
        title=title,
    )
    db.add(session)
    await db.flush()
    await db.refresh(session)
    return _session_to_response(session)


@router.get("/sessions/{session_id}", response_model=SessionResponse)
async def get_session(
    session: ChatSession = Depends(get_session_for_user),
):
    """Одна сессия (проверка принадлежности) (6.1)."""
    return _session_to_response(session)


@router.patch("/sessions/{session_id}", response_model=SessionResponse)
async def update_session(
    body: SessionUpdate,
    session: ChatSession = Depends(get_session_for_user),
    db: AsyncSession = Depends(get_db),
):
    """Обновление title и настроек сессии (6.1)."""
    if body.title is not None:
        raw_title = body.title.strip()
        session.title = (raw_title[:150] if raw_title else "Новая сессия")
    if body.is_favorite is not None:
        session.is_favorite = body.is_favorite
    if body.temperature is not None:
        session.temperature = body.temperature
    if body.top_p is not None:
        session.top_p = body.top_p
    if body.system_prompt is not None:
        session.system_prompt = body.system_prompt
    if body.model is not None:
        session.model = body.model
    if body.context_size is not None:
        session.context_size = body.context_size
    if body.streaming is not None:
        session.streaming = body.streaming
    if body.memory_mode is not None:
        session.memory_mode = body.memory_mode
    await db.commit()
    await db.refresh(session)
    return _session_to_response(session)


@router.post("/sessions/{session_id}/memory/clear", status_code=status.HTTP_204_NO_CONTENT)
async def clear_memory(
    session: ChatSession = Depends(get_session_for_user),
    db: AsyncSession = Depends(get_db),
):
    """Очистить память: следующий запрос будет без контекста (план 4.3)."""
    session.skip_context_once = True
    await db.commit()
    return None


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session: ChatSession = Depends(get_session_for_user),
    db: AsyncSession = Depends(get_db),
):
    """Удаление сессии (6.1)."""
    await db.delete(session)
    return None


@router.get("/sessions/{session_id}/messages", response_model=MessageListResponse)
async def list_messages(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    session: ChatSession = Depends(get_session_for_user),
):
    """Сообщения сессии; пагинация, порядок по created_at; проверка прав (6.2)."""
    count_result = await db.execute(
        select(func.count()).select_from(Message).where(Message.session_id == session.id)
    )
    total = count_result.scalar() or 0
    offset = (page - 1) * page_size
    result = await db.execute(
        select(Message)
        .where(Message.session_id == session.id)
        .order_by(Message.created_at.asc())
        .offset(offset)
        .limit(page_size)
    )
    messages = result.scalars().all()
    pages = (total + page_size - 1) // page_size if page_size else 0
    return MessageListResponse(
        items=[MessageResponse.from_orm_message(m) for m in messages],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.post("/messages", response_model=SendMessageResponse)
async def send_message(
    body: SendMessageRequest,
    current_user: User = Depends(get_current_user),
    use_case: SendMessageUseCase = Depends(get_send_message_use_case),
):
    """Отправка сообщения: сохранение user, вызов агента (по agent_id или заглушка), сохранение assistant (6.2)."""
    assistant_text, _user_msg, assistant_msg = await use_case.execute(
        session_id=body.session_id,
        user_id=current_user.id,
        message=body.message,
        agent_id=body.agent_id,
        options=body.options or None,
    )
    return SendMessageResponse(
        message_id=assistant_msg.id,
        role="assistant",
        content=assistant_text,
        session_id=assistant_msg.session_id,
        metadata=getattr(assistant_msg, "metadata_", None),
    )


def _stream_stub_chunks(message: str, agent_id: str | None):
    """Заглушка: отдаём ответ по кускам для теста SSE (6.3)."""
    full = f"Stream: {message}"
    if agent_id:
        full = f"[{agent_id}] {full}"
    parts = [full[:4], full[4:8]] if len(full) >= 8 else [full]
    for part in parts:
        yield f"event: message\ndata: {json.dumps({'content': part, 'done': False})}\n\n"
    yield f"event: done\ndata: {json.dumps({'done': True})}\n\n"


def _extract_content_from_sse_frame(frame: str) -> str | None:
    """Из SSE-фрейма event: message\\ndata: {...} извлекает content."""
    if "data: " not in frame or '"content"' not in frame:
        return None
    try:
        start = frame.index("data: ") + 6
        line = frame[start:].split("\n")[0].strip()
        data = json.loads(line)
        return data.get("content")
    except (ValueError, json.JSONDecodeError):
        return None


@router.post("/messages/stream")
async def send_message_stream(
    body: SendMessageRequest,
    current_user: User = Depends(get_current_user),
    use_case: SendMessageUseCase = Depends(get_send_message_use_case),
    db: AsyncSession = Depends(get_db),
):
    """
    Потоковая отправка (SSE).

    Архитектурно use case по‑прежнему дожидается полного ответа агента и сохраняет его в БД,
    но на уровне HTTP мы отдаём ответ по частям с небольшими паузами между чанками,
    чтобы пользователь видел постепенное появление текста.
    """
    assistant_text, _user_msg, assistant_msg = await use_case.execute(
        session_id=body.session_id,
        user_id=current_user.id,
        message=body.message,
        agent_id=body.agent_id,
        options=body.options or None,
    )
    # Явно фиксируем сохранённые user/assistant сообщения до начала стриминга,
    # чтобы при обрыве соединения история не терялась.
    try:
        await db.commit()
    except Exception:
        logger.exception("Failed to commit chat messages before streaming")
        raise
    text = assistant_text or ""
    meta = getattr(assistant_msg, "metadata_", None)
    # Более мелкие чанки и быстрая пауза для эффекта "как в ChatGPT"
    chunk_size = 40

    async def event_stream():
        import asyncio

        if not text:
            yield f"event: message\ndata: {json.dumps({'content': '', 'done': True})}\n\n"
        else:
            for i in range(0, len(text), chunk_size):
                part = text[i : i + chunk_size]
                done = i + chunk_size >= len(text)
                yield f"event: message\ndata: {json.dumps({'content': part, 'done': done})}\n\n"
                # Небольшая задержка для более плавного, но шустрого вывода
                await asyncio.sleep(0.015)
        done_payload: dict = {"done": True}
        if meta is not None:
            done_payload["metadata"] = meta
        yield f"event: done\ndata: {json.dumps(done_payload)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )


@router.get("/sessions/{session_id}/settings", response_model=SessionSettingsResponse)
async def get_session_settings(
    session: ChatSession = Depends(get_session_for_user),
):
    """Настройки сессии (6.4)."""
    return SessionSettingsResponse(
        temperature=session.temperature,
        top_p=session.top_p,
        system_prompt=session.system_prompt,
        master_additional_prompt=getattr(session, "master_additional_prompt", None),
        model=session.model,
        context_size=session.context_size,
        streaming=session.streaming,
        memory_mode=getattr(session, "memory_mode", "simple"),
    )


@router.patch("/sessions/{session_id}/settings", response_model=SessionSettingsResponse)
async def update_session_settings(
    body: SessionSettingsUpdate,
    session: ChatSession = Depends(get_session_for_user),
    db: AsyncSession = Depends(get_db),
    max_prompt_len: int = Depends(get_max_master_additional_prompt_length),
):
    """Обновление настроек сессии; лимит доп. промпта Master — из админки/env (6.4)."""
    if body.temperature is not None:
        session.temperature = body.temperature
    if body.top_p is not None:
        session.top_p = body.top_p
    if body.system_prompt is not None:
        sp = body.system_prompt
        if len(sp) > max_prompt_len:
            sp = sp[:max_prompt_len]
        session.system_prompt = sp
    if body.master_additional_prompt is not None:
        mp = body.master_additional_prompt
        if len(mp) > max_prompt_len:
            mp = mp[:max_prompt_len]
        session.master_additional_prompt = mp
    if body.model is not None:
        session.model = body.model
    if body.context_size is not None:
        session.context_size = body.context_size
    if body.streaming is not None:
        session.streaming = body.streaming
    if body.memory_mode is not None:
        session.memory_mode = body.memory_mode
    await db.commit()
    return SessionSettingsResponse(
        temperature=session.temperature,
        top_p=session.top_p,
        system_prompt=session.system_prompt,
        master_additional_prompt=getattr(session, "master_additional_prompt", None),
        model=session.model,
        context_size=session.context_size,
        streaming=session.streaming,
        memory_mode=getattr(session, "memory_mode", "simple"),
    )
