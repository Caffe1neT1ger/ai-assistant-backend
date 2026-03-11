"""
Port for invoking an agent by agent_id (delegation to external service).
Infrastructure implements this via HTTP (internal_agent_client).
"""

from typing import Protocol, runtime_checkable


@runtime_checkable
class AgentInvokerPort(Protocol):
    """Invoke agent by agent_id; returns response text or raises domain errors."""

    async def invoke(
        self,
        agent_id: str,
        message: str,
        options: dict | None = None,
        context: list[dict] | None = None,
    ) -> str:
        """
        Call agent (by service_url from config); return assistant response text.
        Raises: AgentNotFoundError, AgentNoServiceUrlError,
                InternalSecretNotConfiguredError, InternalAgentUnavailableError
        """
        ...

    async def invoke_full_response(
        self,
        agent_id: str,
        message: str,
        options: dict | None = None,
        context: list[dict] | None = None,
    ) -> dict:
        """
        Call agent and return full JSON body (response, sources, metadata).
        Used e.g. for agent-llm in route mode to read metadata.route.
        """
        ...

