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
    MessageRepository,
    SessionRepository,
)
from app.application.services.master_routing import MasterRoutingService
from app.domain.exceptions import SessionNotFoundError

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
    ) -> None:
        self._session_repo = session_repo
        self._message_repo = message_repo
        self._routing = routing_service
        self._invoker = agent_invoker
        self._agent_repo = agent_repo

    def _delegateable_agents_for_route(self, agents: list[Any]) -> list[dict]:
        """Список агентов с service_url, кроме master и llm, для mode=route."""
        out: list[dict] = []
        for a in agents:
            aid = getattr(a, "agent_id", None) or (a.get("agent_id") if isinstance(a, dict) else None)
            if not aid or aid in DELEGATEABLE_MASTER_IDS:
                continue
            cfg = getattr(a, "config", None) or (a.get("config") if isinstance(a, dict) else {}) or {}
            if cfg.get("service_url"):
                out.append({"id": aid})
        return out

    async def _build_effective_options(
        self, session: Any, agent_id: str, options: dict | None
    ) -> dict:
        """Собирает options с system_prompt: default_system_prompt агента + system_prompt сессии (ТЗ п.3)."""
        agent = await self._agent_repo.get_by_agent_id(agent_id)
        base = ""
        if agent and getattr(agent, "config", None):
            base = (agent.config or {}).get("default_system_prompt") or ""
        user_part = (getattr(session, "system_prompt", None) or "").strip()
        if user_part:
            base = (base.strip() + "\n\n" + user_part).strip() if base else user_part
        out = dict(options or {})
        if base:
            out["system_prompt"] = base
        return out

    async def execute(
        self,
        *,
        session_id: UUID,
        user_id: UUID,
        message: str,
        agent_id: str | None,
        options: dict | None,
    ) -> tuple[str, Any, Any]:
        session = await self._session_repo.get_by_id_and_user(session_id, user_id)
        if not session:
            raise SessionNotFoundError("Session not found")

        user_msg = await self._message_repo.create(
            session_id=session.id,
            role="user",
            content=message,
            metadata_=None,
        )

        target_agent_id: str | None = agent_id
        if not target_agent_id or target_agent_id == "agent-master":
            target_agent_id = self._routing.resolve_agent_id(message)

        assistant_text: str
        msg_metadata: dict | None = None
        if not target_agent_id:
            assistant_text = (
                "Сообщение получено. (Укажите agent_id или используйте agent-master для авто-выбора агента.)"
            )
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
            delegateable = self._delegateable_agents_for_route(all_enabled)
            route_options = {
                **(options or {}),
                "mode": "route",
                "agents": delegateable,
                "system_prompt": master_prompt,
            }
            try:
                full = await self._invoker.invoke_full_response(
                    "agent-llm", message, route_options
                )
                route = (full.get("metadata") or {}).get("route") or {}
                chosen_id = route.get("agent_id")
                if chosen_id and delegateable and any(d.get("id") == chosen_id for d in delegateable):
                    effective_opts = await self._build_effective_options(
                        session, chosen_id, options
                    )
                    assistant_text = await self._invoker.invoke(
                        chosen_id, message, effective_opts
                    )
                    # В metadata.agent_id сохраняем фактического исполнителя,
                    # а в used_agents — цепочку маршрутизации (router + агент).
                    msg_metadata = {
                        "agent_id": chosen_id,
                        "used_agents": ["agent-llm", chosen_id],
                    }
                else:
                    raw = (full.get("response") or "").strip() or ""
                    assistant_text = _sanitize_assistant_response(raw) or "[Пустой ответ LLM.]"
                    msg_metadata = {"agent_id": "agent-llm"}
            except Exception:
                # при ошибке route-вызова — прямой answer через agent-llm
                effective_opts = await self._build_effective_options(
                    session, "agent-llm", options
                )
                assistant_text = await self._invoker.invoke(
                    "agent-llm", message, effective_opts
                )
                msg_metadata = {"agent_id": "agent-llm"}
        else:
            effective_opts = await self._build_effective_options(
                session, target_agent_id, options
            )
            raw = await self._invoker.invoke(
                target_agent_id, message, effective_opts
            )
            assistant_text = _sanitize_assistant_response(raw or "")
            if not assistant_text:
                assistant_text = "[Пустой ответ агента.]"
            msg_metadata = {"agent_id": target_agent_id}

        assistant_msg = await self._message_repo.create(
            session_id=session.id,
            role="assistant",
            content=assistant_text,
            metadata_=msg_metadata,
        )
        return assistant_text, user_msg, assistant_msg

