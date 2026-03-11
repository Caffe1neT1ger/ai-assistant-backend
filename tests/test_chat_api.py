"""
Тесты chat API (6.1–6.4): сессии, сообщения, stream SSE, настройки сессии.
Интеграционные тесты используют async_client и integration_db_user из conftest.
"""
import sys
from pathlib import Path

_backend = Path(__file__).resolve().parent.parent
if str(_backend) not in sys.path:
    sys.path.insert(0, str(_backend))

import pytest
from fastapi.testclient import TestClient

from app.main import app
from shared.core.security import create_access_token
from tests.conftest import INTEGRATION_SESSION_ID, INTEGRATION_USER_ID

client = TestClient(app)


def _token(user_id: str | None = None, role: str = "user") -> str:
    uid = user_id or str(INTEGRATION_USER_ID)
    return create_access_token(uid, "test@example.com", role)


def test_chat_sessions_require_auth():
    """GET /api/v1/chat/sessions без токена — 401."""
    r = client.get("/api/v1/chat/sessions")
    assert r.status_code == 401


@pytest.mark.integration
@pytest.mark.asyncio
async def test_chat_sessions_with_token_returns_pagination(async_client, integration_db_user):
    """GET /api/v1/chat/sessions с токеном — 200 и пагинация (6.1). Требует БД."""
    token = _token()
    r = await async_client.get(
        "/api/v1/chat/sessions",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200
    data = r.json()
    assert "items" in data and "total" in data and "page" in data and "pages" in data


def test_chat_post_message_requires_auth():
    """POST /api/v1/chat/messages без токена — 401."""
    r = client.post(
        "/api/v1/chat/messages",
        json={"session_id": "00000000-0000-0000-0000-000000000001", "message": "Hi"},
    )
    assert r.status_code == 401


@pytest.mark.integration
@pytest.mark.asyncio
async def test_chat_post_message_with_token_returns_assistant(
    async_client, integration_db_user
):
    """POST /api/v1/chat/messages с токеном и agent_id — 200, ответ ассистента (6.2). Вызов агента подменён на fake."""
    from app.di import get_agent_invoker

    def _fake_invoker_dep(agent_repo=None):
        return _FakeAgentInvoker()

    app.dependency_overrides[get_agent_invoker] = _fake_invoker_dep
    try:
        token = _token()
        r = await async_client.post(
            "/api/v1/chat/messages",
            json={
                "session_id": str(INTEGRATION_SESSION_ID),
                "message": "Привет",
                "agent_id": "agent-llm",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["role"] == "assistant"
        assert "content" in data
        assert "message_id" in data
        assert data["session_id"] == str(INTEGRATION_SESSION_ID)
        assert "E2E reply" in data["content"] or len(data["content"]) > 0
    finally:
        app.dependency_overrides.pop(get_agent_invoker, None)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_chat_post_message_nonexistent_session_404(
    async_client, integration_db_user
):
    """POST /api/v1/chat/messages с несуществующей сессией — 404 (6.2)."""
    from app.di import get_agent_invoker

    app.dependency_overrides[get_agent_invoker] = lambda agent_repo=None: _FakeAgentInvoker()
    try:
        token = _token()
        r = await async_client.post(
            "/api/v1/chat/messages",
            json={
                "session_id": "00000000-0000-0000-0000-000000000099",
                "message": "Hi",
                "agent_id": "agent-llm",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 404
    finally:
        app.dependency_overrides.pop(get_agent_invoker, None)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_get_nonexistent_session_returns_404(async_client, integration_db_user):
    """GET /api/v1/chat/sessions/{id} — чужая/несуществующая сессия 404 (6.1). Требует БД."""
    token = _token()
    r = await async_client.get(
        "/api/v1/chat/sessions/00000000-0000-0000-0000-000000000099",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 404


def test_chat_post_message_stream_requires_auth():
    """POST /api/v1/chat/messages/stream без токена — 401 (6.3)."""
    r = client.post(
        "/api/v1/chat/messages/stream",
        json={"session_id": "00000000-0000-0000-0000-000000000001", "message": "Hi"},
    )
    assert r.status_code == 401


def test_chat_get_session_settings_requires_auth():
    """GET /api/v1/chat/sessions/{id}/settings без токена — 401 (6.4)."""
    r = client.get("/api/v1/chat/sessions/00000000-0000-0000-0000-000000000001/settings")
    assert r.status_code == 401


def test_chat_patch_session_settings_requires_auth():
    """PATCH /api/v1/chat/sessions/{id}/settings без токена — 401 (6.4)."""
    r = client.patch(
        "/api/v1/chat/sessions/00000000-0000-0000-0000-000000000001/settings",
        json={"temperature": 0.7},
    )
    assert r.status_code == 401


class _FakeAgentInvoker:
    """Тестовый double AgentInvokerPort без HTTP — для интеграционных тестов chat (stream и send_message)."""

    async def invoke(
        self,
        agent_id: str,
        message: str,
        options: dict | None = None,
        context: list | None = None,
    ) -> str:
        return f"E2E reply to: {message}"

    async def invoke_full_response(
        self,
        agent_id: str,
        message: str,
        options: dict | None = None,
        context: list | None = None,
    ) -> dict:
        return {"response": f"E2E reply to: {message}", "metadata": {}}


@pytest.mark.integration
@pytest.mark.asyncio
async def test_chat_stream_returns_sse_and_done(async_client, integration_db_user):
    """POST /api/v1/chat/messages/stream с токеном — 200, text/event-stream, event message + done (6.3)."""
    from app.di import get_agent_invoker

    def _fake_agent_invoker_dep(agent_repo=None):
        return _FakeAgentInvoker()

    app.dependency_overrides[get_agent_invoker] = _fake_agent_invoker_dep
    try:
        token = _token()
        r = await async_client.post(
            "/api/v1/chat/messages/stream",
            json={"session_id": str(INTEGRATION_SESSION_ID), "message": "Hi"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 200
        assert "text/event-stream" in r.headers.get("content-type", "")
        text = r.text
        assert "event: message" in text and "event: done" in text
        assert "data:" in text
    finally:
        app.dependency_overrides.pop(get_agent_invoker, None)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_chat_get_and_patch_session_settings(async_client, integration_db_user):
    """GET/PATCH /api/v1/chat/sessions/{id}/settings — 200, system_prompt макс 500 (6.4)."""
    token = _token()
    sid = str(INTEGRATION_SESSION_ID)
    r = await async_client.get(
        f"/api/v1/chat/sessions/{sid}/settings",
        headers={"Authorization": f"Bearer {token}"},
    )
    if r.status_code == 404:
        pytest.skip("Session not found")
    assert r.status_code == 200
    data = r.json()
    assert "temperature" in data and "streaming" in data and "context_size" in data
    long_prompt = "x" * 600
    r2 = await async_client.patch(
        f"/api/v1/chat/sessions/{sid}/settings",
        json={"system_prompt": long_prompt},
        headers={"Authorization": f"Bearer {token}"},
    )
    if r2.status_code == 404:
        pytest.skip("Session not found")
    assert r2.status_code == 200
    assert len(r2.json().get("system_prompt", "") or "") <= 500
