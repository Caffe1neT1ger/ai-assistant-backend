"""
HTTP-клиент для вызова внутренних агентов (rag-agent, atlassian-agent, web-search-agent).
Заголовок X-Internal-Token, таймаут, retry (10.2, план контейнеры 2.2).
"""
import logging
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)

HEADER_INTERNAL_TOKEN = "X-Internal-Token"


class InternalAgentClientError(Exception):
    """Ошибка вызова внутреннего агента (сеть, 4xx/5xx)."""
    def __init__(self, message: str, status_code: int | None = None, response_body: str | None = None):
        self.status_code = status_code
        self.response_body = response_body
        super().__init__(message)


@retry(
    retry=retry_if_exception_type((httpx.ConnectError, httpx.TimeoutException)),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=0.5, min=1, max=10),
    reraise=True,
)
async def call_agent(
    service_url: str,
    payload: dict[str, Any],
    internal_secret: str,
    *,
    timeout: float = 30.0,
) -> dict[str, Any]:
    """
    POST к service_url с телом payload и заголовком X-Internal-Token.
    Ожидается JSON-ответ с полями response, sources (опционально), metadata (опционально).
    При 403 — InternalAgentClientError (неверный/отсутствующий токен).
    """
    url = service_url.rstrip("/") + "/process"
    headers = {HEADER_INTERNAL_TOKEN: internal_secret}
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(url, json=payload, headers=headers)
        if response.status_code == 403:
            raise InternalAgentClientError(
                "Forbidden: invalid or missing X-Internal-Token",
                status_code=403,
                response_body=response.text,
            )
        if response.status_code >= 400:
            body = (response.text or "").strip()
            snippet = body[:1200] if body else ""
            raise InternalAgentClientError(
                f"Agent HTTP {response.status_code} at {url}: {snippet}",
                status_code=response.status_code,
                response_body=body,
            )
        return response.json()


def build_headers(internal_secret: str) -> dict[str, str]:
    """Формирует заголовки для внутреннего вызова (для тестов и моков)."""
    return {HEADER_INTERNAL_TOKEN: internal_secret}


@retry(
    retry=retry_if_exception_type((httpx.ConnectError, httpx.TimeoutException)),
    stop=stop_after_attempt(2),
    wait=wait_exponential(multiplier=0.5, min=1, max=5),
    reraise=True,
)
async def get_agent_models(
    service_url: str,
    internal_secret: str,
    *,
    timeout: float = 15.0,
) -> list[str]:
    """
    GET service_url/models с X-Internal-Token.
    Возвращает список id моделей (ответ агента: {"models": ["id1", ...]}).
    """
    url = service_url.rstrip("/") + "/models"
    headers = {HEADER_INTERNAL_TOKEN: internal_secret}
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(url, headers=headers)
            if response.status_code == 403:
                raise InternalAgentClientError(
                    "Forbidden: invalid or missing X-Internal-Token",
                    status_code=403,
                    response_body=response.text,
                )
            response.raise_for_status()
            data = response.json()
    except (httpx.RequestError, httpx.HTTPStatusError) as exc:
        # Оборачиваем сетевые/HTTP ошибки в InternalAgentClientError,
        # чтобы use case мог корректно превратить их в HTTPException.
        logger.error("Error calling agent /models at %s: %s", url, exc)
        raise InternalAgentClientError(
            f"Failed to fetch models from agent: {exc}",
            status_code=getattr(exc.response, "status_code", None) if hasattr(exc, "response") else None,
            response_body=getattr(exc.response, "text", None) if hasattr(exc, "response") else None,
        ) from exc
    models = data.get("models")
    if not isinstance(models, list):
        return []
    return [str(m).strip() for m in models if m]
