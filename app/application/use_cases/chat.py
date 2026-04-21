"""
Chat-related use cases: send message with optional Master routing.
При fallback на agent-llm используется LLM Router (mode=route): выбор подагента или прямой ответ.
"""

from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from app.application.ports.agent_invoker import AgentInvokerPort
from app.application.ports.repositories import (
    AgentConfigRepository,
    MessageBookmarkRepository,
    MessageRepository,
    SessionRepository,
)
from app.application.services.master_routing import MasterRoutingService
from app.domain.exceptions import SessionNotFoundError
from shared.schemas.chat import CONTEXT_MESSAGES_LIMIT_MAX

DELEGATEABLE_MASTER_IDS = {"agent-master", "agent-llm"}

# Убираем из ответа мусор вроде "[agent-web-search]" или обрезанный "[agent-w" от модели в route-режиме
_AGENT_PREFIX_RE = re.compile(r"^\s*\[agent-[a-z0-9\-]*\]?\s*", re.IGNORECASE)


def _sanitize_assistant_response(text: str) -> str:
    """Удаляет ведущий префикс [agent-...] из ответа; если после этого пусто — возвращает заглушку."""
    if not (text or "").strip():
        return ""
    cleaned = _AGENT_PREFIX_RE.sub("", text).strip()
    if len(cleaned) < 2:
        return "Ответ агента не удалось получить."
    return cleaned


def _assistant_message_metadata(final_agent_id: str, routing_path: list[str]) -> dict[str, Any]:
    """Метаданные ответа ассистента: финальный агент, полный маршрут, used_agents = routing_path (совместимость)."""
    return {
        "agent_id": final_agent_id,
        "routing_path": routing_path,
        "used_agents": routing_path,
    }


def _used_master_routing(requested_agent_id: str | None) -> bool:
    """True, если выбор агента шёл через правила master (пустой agent_id или явный agent-master)."""
    return requested_agent_id is None or requested_agent_id == "agent-master"


class SendMessageUseCase:
    """
    Orchestrates:
    - load session for user
    - save user message
    - resolve agent (explicit or via MasterRoutingService)
    - if fallback agent-llm: call LLM in route mode, then delegate or use response
    - else call AgentInvokerPort
    - save assistant message
    """

    def __init__(
        self,
        session_repo: SessionRepository,
        message_repo: MessageRepository,
        routing_service: MasterRoutingService,
        agent_invoker: AgentInvokerPort,
        agent_repo: AgentConfigRepository,
        bookmark_repo: MessageBookmarkRepository | None = None,
    ) -> None:
        self._session_repo = session_repo
        self._message_repo = message_repo
        self._routing = routing_service
        self._invoker = agent_invoker
        self._agent_repo = agent_repo
        self._bookmark_repo = bookmark_repo

    def _delegateable_agents_for_route(
        self, agents: list[Any], allowed_agent_ids: set[str] | None = None
    ) -> list[dict]:
        """Список агентов с service_url, кроме master/llm, для mode=route."""
        out: list[dict] = []
        for a in agents:
            aid = getattr(a, "agent_id", None) or (a.get("agent_id") if isinstance(a, dict) else None)
            if not aid or aid in DELEGATEABLE_MASTER_IDS:
                continue
            if allowed_agent_ids is not None and aid not in allowed_agent_ids:
                continue
            name = getattr(a, "name", None) or (a.get("name") if isinstance(a, dict) else None) or aid
            description = (
                getattr(a, "description", None)
                or (a.get("description") if isinstance(a, dict) else None)
                or ""
            )
            category = getattr(a, "category", None) or (a.get("category") if isinstance(a, dict) else None) or ""
            cfg = getattr(a, "config", None) or (a.get("config") if isinstance(a, dict) else {}) or {}
            if cfg.get("service_url"):
                short_desc = f"{name}. {description}".strip(". ").strip()
                if category:
                    short_desc = f"{short_desc}. Категория: {category}".strip()
                out.append({"id": aid, "description": short_desc[:280]})
        return out

    async def _build_effective_options(
        self, session: Any, agent_id: str, options: dict | None
    ) -> dict:
        """Собирает options: system_prompt агента + сессии; max_tokens, temperature, model из конфига агента (чтобы ответ не обрезался)."""
        agent = await self._agent_repo.get_by_agent_id(agent_id)
        config = (agent.config or {}) if agent else {}
        base = config.get("default_system_prompt") or ""
        user_part = (getattr(session, "system_prompt", None) or "").strip()
        if user_part:
            base = (base.strip() + "\n\n" + user_part).strip() if base else user_part
        out = dict(options or {})
        if base:
            out["system_prompt"] = base
        # Передаём max_tokens/temperature/model из конфига агента, чтобы LLM и др. не обрезали ответ
        if config.get("max_tokens") is not None:
            out.setdefault("max_tokens", config["max_tokens"])
        if config.get("temperature") is not None:
            out.setdefault("temperature", config["temperature"])
        if config.get("default_model"):
            out.setdefault("model", config["default_model"])
        return out

    def _build_context(self, messages: list[Any]) -> list[dict]:
        """Сборка контекста для агента: список {role, content} (план 4.2)."""
        return [{"role": getattr(m, "role", "user"), "content": getattr(m, "content", "") or ""} for m in messages]

    async def _resolve_delegateable_agent_ids(self) -> set[str]:
        """
        Возвращает список agent_id, доступных для делегирования из Master Agent.

        Приоритет:
        1) `agent-master.config.delegate_agent_ids` (если явно настроен список)
        2) активные правила маршрутизации (обратная совместимость)
        """
        master_agent = await self._agent_repo.get_by_agent_id("agent-master")
        master_config = (master_agent.config or {}) if master_agent else {}
        configured_ids = master_config.get("delegate_agent_ids")
        if isinstance(configured_ids, list):
            cleaned = {
                str(item).strip()
                for item in configured_ids
                if isinstance(item, str) and str(item).strip()
            }
            if cleaned:
                return cleaned
        return await self._routing.list_delegateable_agent_ids()

    async def execute(
        self,
        *,
        session_id: UUID,
        user_id: UUID,
        message: str,
        agent_id: str | None,
        options: dict | None,
    ) -> tuple[str, Any, Any]:
        requested_agent_id = agent_id
        session = await self._session_repo.get_by_id_and_user(session_id, user_id)
        if not session:
            raise SessionNotFoundError("Session not found")

        # План 4.3: «Очистить память» — следующий запрос без контекста
        if getattr(session, "skip_context_once", False):
            context = []
            session.skip_context_once = False
            await self._session_repo.update(session)
        else:
            memory_mode = getattr(session, "memory_mode", None) or "simple"
            context_limit = min(
                max(0, getattr(session, "context_size", None) or 5),
                CONTEXT_MESSAGES_LIMIT_MAX,
            )
            context = []
            if memory_mode == "bookmarks" and self._bookmark_repo:
                # План 4.3: контекст = помеченные сообщения (по created_at)
                bm_ids = await self._bookmark_repo.list_message_ids(session_id)
                if bm_ids:
                    messages = await self._message_repo.list_by_ids(session_id, bm_ids)
                    context = self._build_context(messages)
                # при отсутствии закладок контекст пустой
            elif context_limit > 0:
                total = await self._message_repo.count_by_session(session_id)
                offset = max(0, total - context_limit)
                recent = await self._message_repo.list_by_session(
                    session_id, offset=offset, limit=context_limit
                )
                context = self._build_context(recent)

        user_msg = await self._message_repo.create(
            session_id=session.id,
            role="user",
            content=message,
            metadata_=None,
        )

        target_agent_id: str | None = agent_id
        if not target_agent_id or target_agent_id == "agent-master":
            target_agent_id = await self._routing.resolve_agent_id(message)

        assistant_text: str
        msg_metadata: dict | None = None
        if not target_agent_id:
            assistant_text = (
                "Сообщение получено. (Укажите agent_id или используйте agent-master для авто-выбора агента.)"
            )
            msg_metadata = None
        elif target_agent_id == "agent-llm":
            # LLM Router: вызвать agent-llm в mode=route, по metadata.route делегировать или взять ответ
            # Master Agent: только дополняем системный промпт из конфига, не заменяем целиком
            master_agent = await self._agent_repo.get_by_agent_id("agent-master")
            master_prompt = ""
            if master_agent and getattr(master_agent, "config", None):
                master_prompt = (master_agent.config or {}).get("default_system_prompt") or ""
            extra = (getattr(session, "master_additional_prompt", None) or "").strip()
            if extra:
                master_prompt = (master_prompt.strip() + "\n\n" + extra).strip() or master_prompt
            all_enabled = await self._agent_repo.list_enabled()
            allowed_delegate_ids = await self._resolve_delegateable_agent_ids()
            delegateable = self._delegateable_agents_for_route(
                all_enabled, allowed_agent_ids=allowed_delegate_ids
            )
            llm_agent = await self._agent_repo.get_by_agent_id("agent-llm")
            llm_config = (llm_agent.config or {}) if llm_agent else {}
            # Если делегировать некому, по умолчанию отвечает сам LLM Agent.
            if not delegateable:
                effective_opts = await self._build_effective_options(
                    session, "agent-llm", options
                )
                assistant_text = await self._invoker.invoke(
                    "agent-llm", message, effective_opts, context=context
                )
                mp = _used_master_routing(requested_agent_id)
                path = ["agent-master", "agent-llm"] if mp else ["agent-llm"]
                msg_metadata = _assistant_message_metadata("agent-llm", path)
                assistant_msg = await self._message_repo.create(
                    session_id=session.id,
                    role="assistant",
                    content=assistant_text,
                    metadata_=msg_metadata,
                )
                return assistant_text, user_msg, assistant_msg
            route_options = {
                **(options or {}),
                "mode": "route",
                "agents": delegateable,
                "system_prompt": master_prompt,
                "max_tokens": llm_config.get("max_tokens", 4096),
                "temperature": llm_config.get("temperature", 0.3),
            }
            try:
                full = await self._invoker.invoke_full_response(
                    "agent-llm", message, route_options, context=context
                )
                route = (full.get("metadata") or {}).get("route") or {}
                chosen_id = route.get("agent_id")
                if chosen_id and delegateable and any(d.get("id") == chosen_id for d in delegateable):
                    effective_opts = await self._build_effective_options(
                        session, chosen_id, options
                    )
                    assistant_text = await self._invoker.invoke(
                        chosen_id, message, effective_opts, context=context
                    )
                    mp = _used_master_routing(requested_agent_id)
                    path = (
                        ["agent-master", "agent-llm", chosen_id]
                        if mp
                        else ["agent-llm", chosen_id]
                    )
                    msg_metadata = _assistant_message_metadata(chosen_id, path)
                else:
                    raw = (full.get("response") or "").strip() or ""
                    assistant_text = _sanitize_assistant_response(raw) or "[Пустой ответ LLM.]"
                    mp = _used_master_routing(requested_agent_id)
                    path = ["agent-master", "agent-llm"] if mp else ["agent-llm"]
                    msg_metadata = _assistant_message_metadata("agent-llm", path)
            except Exception:
                # при ошибке route-вызова — прямой answer через agent-llm
                effective_opts = await self._build_effective_options(
                    session, "agent-llm", options
                )
                assistant_text = await self._invoker.invoke(
                    "agent-llm", message, effective_opts, context=context
                )
                mp = _used_master_routing(requested_agent_id)
                path = ["agent-master", "agent-llm"] if mp else ["agent-llm"]
                msg_metadata = _assistant_message_metadata("agent-llm", path)
        else:
            effective_opts = await self._build_effective_options(
                session, target_agent_id, options
            )
            raw = await self._invoker.invoke(
                target_agent_id, message, effective_opts, context=context
            )
            assistant_text = _sanitize_assistant_response(raw or "")
            if not assistant_text:
                assistant_text = "[Пустой ответ агента.]"
            mp = _used_master_routing(requested_agent_id)
            path = (
                ["agent-master", target_agent_id]
                if mp
                else [target_agent_id]
            )
            msg_metadata = _assistant_message_metadata(target_agent_id, path)

        assistant_msg = await self._message_repo.create(
            session_id=session.id,
            role="assistant",
            content=assistant_text,
            metadata_=msg_metadata,
        )
        return assistant_text, user_msg, assistant_msg

