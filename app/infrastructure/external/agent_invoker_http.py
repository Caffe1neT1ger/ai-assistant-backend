"""
HTTP-based implementation of AgentInvokerPort using internal_agent_client.

Responsible only for transport-level concerns; agent selection and routing
are handled in application layer.
"""

from typing import Any

from app.application.ports.agent_invoker import AgentInvokerPort
from app.application.ports.repositories import AgentConfigRepository
from app.core.config import get_settings
from app.domain.exceptions import (
    AgentNoServiceUrlError,
    AgentNotFoundError,
    InternalAgentUnavailableError,
    InternalSecretNotConfiguredError,
)
from shared.clients.internal_agent_client import (
    InternalAgentClientError,
    call_agent,
)


class HttpAgentInvoker(AgentInvokerPort):
    def __init__(self, agent_repo: AgentConfigRepository) -> None:
        self._agent_repo = agent_repo
        self._settings = get_settings()

    async def invoke(
        self,
        agent_id: str,
        message: str,
        options: dict | None = None,
    ) -> str:
        agent = await self._agent_repo.get_by_agent_id(agent_id)
        if not agent:
            raise AgentNotFoundError(f"Агент {agent_id} не найден или отключён.")
        config: dict[str, Any] = agent.config or {}
        service_url = config.get("service_url")
        if not service_url:
            raise AgentNoServiceUrlError(f"У агента {agent_id} не задан service_url.")

        secret = self._settings.internal_agents.internal_service_secret
        if not secret:
            raise InternalSecretNotConfiguredError("INTERNAL_SERVICE_SECRET не настроен.")

        timeout = float(config.get("timeout", getattr(agent, "timeout", 30)))
        # agent_id прокидывается во внутренний сервис (rag-agent, atlassian-agent и др.),
        # чтобы он мог при необходимости маршрутизировать запрос (например, Confluence vs Jira).
        payload = {"query": message, "context": [], "options": options or {}, "agent_id": agent_id}
        try:
            resp = await call_agent(service_url, payload, secret, timeout=timeout)
        except InternalAgentClientError as e:
            # 4xx/5xx или проблемы с токеном
            raise InternalAgentUnavailableError(
                f"Агент недоступен: {e!s}"
            ) from e
        except Exception as e:  # noqa: BLE001
            raise InternalAgentUnavailableError(
                f"Ошибка вызова агента: {e!s}"
            ) from e

        text = resp.get("response")
        if not isinstance(text, str) or not text:
            return "[Пустой ответ агента.]"
        return text

    async def invoke_full_response(
        self,
        agent_id: str,
        message: str,
        options: dict | None = None,
    ) -> dict:
        """Вызов агента с возвратом полного JSON (response, sources, metadata)."""
        agent = await self._agent_repo.get_by_agent_id(agent_id)
        if not agent:
            raise AgentNotFoundError(f"Агент {agent_id} не найден или отключён.")
        config: dict[str, Any] = agent.config or {}
        service_url = config.get("service_url")
        if not service_url:
            raise AgentNoServiceUrlError(f"У агента {agent_id} не задан service_url.")

        secret = self._settings.internal_agents.internal_service_secret
        if not secret:
            raise InternalSecretNotConfiguredError("INTERNAL_SERVICE_SECRET не настроен.")

        timeout = float(config.get("timeout", getattr(agent, "timeout", 30)))
        payload = {"query": message, "context": [], "options": options or {}, "agent_id": agent_id}
        try:
            return await call_agent(service_url, payload, secret, timeout=timeout)
        except InternalAgentClientError as e:
            raise InternalAgentUnavailableError(
                f"Агент недоступен: {e!s}"
            ) from e
        except Exception as e:  # noqa: BLE001
            raise InternalAgentUnavailableError(
                f"Ошибка вызова агента: {e!s}"
            ) from e

