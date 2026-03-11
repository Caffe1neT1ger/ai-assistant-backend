"""
HTTP-based implementation of AgentInvokerPort using internal_agent_client.

Responsible only for transport-level concerns; agent selection and routing
are handled in application layer.
"""

import logging
from typing import Any

logger = logging.getLogger(__name__)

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
        context: list[dict] | None = None,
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
        ctx = context if context is not None else []
        payload = {"query": message, "context": ctx, "options": options or {}, "agent_id": agent_id}
        logger.info("Calling agent %s at %s", agent_id, service_url)
        try:
            resp = await call_agent(service_url, payload, secret, timeout=timeout)
        except InternalAgentClientError as e:
            logger.warning("Agent %s unreachable: %s (url=%s)", agent_id, e, service_url)
            raise InternalAgentUnavailableError(
                f"Агент недоступен: {e!s}"
            ) from e
        except Exception as e:  # noqa: BLE001
            logger.warning("Agent %s call failed: %s (url=%s)", agent_id, e, service_url)
            raise InternalAgentUnavailableError(
                f"Ошибка вызова агента: {e!s} (url={service_url})"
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
        context: list[dict] | None = None,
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
        ctx = context if context is not None else []
        payload = {"query": message, "context": ctx, "options": options or {}, "agent_id": agent_id}
        logger.info("Calling agent %s at %s (full_response)", agent_id, service_url)
        try:
            return await call_agent(service_url, payload, secret, timeout=timeout)
        except InternalAgentClientError as e:
            logger.warning("Agent %s unreachable: %s (url=%s)", agent_id, e, service_url)
            raise InternalAgentUnavailableError(
                f"Агент недоступен: {e!s}"
            ) from e
        except Exception as e:  # noqa: BLE001
            logger.warning("Agent %s call failed: %s (url=%s)", agent_id, e, service_url)
            raise InternalAgentUnavailableError(
                f"Ошибка вызова агента: {e!s} (url={service_url})"
            ) from e

