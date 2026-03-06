"""Тесты HTTP-клиента внутренних агентов: X-Internal-Token, 403 → исключение (10.2)."""
import sys
from pathlib import Path

_backend = Path(__file__).resolve().parent.parent
if str(_backend) not in sys.path:
    sys.path.insert(0, str(_backend))

import pytest
from unittest.mock import AsyncMock, patch

from shared.clients.internal_agent_client import (
    HEADER_INTERNAL_TOKEN,
    InternalAgentClientError,
    build_headers,
    call_agent,
)


def test_build_headers():
    """Заголовок X-Internal-Token присутствует и совпадает с переданным секретом."""
    h = build_headers("secret123")
    assert h.get(HEADER_INTERNAL_TOKEN) == "secret123"


@pytest.mark.asyncio
async def test_call_agent_sends_x_internal_token():
    """При вызове call_agent в запрос подставляется X-Internal-Token."""
    with patch("shared.clients.internal_agent_client.httpx.AsyncClient") as mock_client:
        mock_response = AsyncMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"response": "ok", "sources": [], "metadata": {}}
        mock_response.raise_for_status = lambda: None
        mock_post = AsyncMock(return_value=mock_response)
        mock_client.return_value.__aenter__.return_value.post = mock_post
        await call_agent(
            "http://localhost:8003",
            {"query": "test"},
            "my-secret",
            timeout=5.0,
        )
        call_kwargs = mock_post.call_args[1]
        assert call_kwargs["headers"].get(HEADER_INTERNAL_TOKEN) == "my-secret"


@pytest.mark.asyncio
async def test_call_agent_403_raises_internal_agent_client_error():
    """При 403 от агента — InternalAgentClientError (неверный/отсутствующий токен)."""
    with patch("shared.clients.internal_agent_client.httpx.AsyncClient") as mock_client:
        mock_response = AsyncMock()
        mock_response.status_code = 403
        mock_response.text = "Forbidden"
        mock_post = AsyncMock(return_value=mock_response)
        mock_client.return_value.__aenter__.return_value.post = mock_post
        with pytest.raises(InternalAgentClientError) as exc_info:
            await call_agent(
                "http://localhost:8003",
                {"query": "test"},
                "wrong-secret",
                timeout=5.0,
            )
        assert exc_info.value.status_code == 403
