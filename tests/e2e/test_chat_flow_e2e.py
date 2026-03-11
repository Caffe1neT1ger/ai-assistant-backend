"""
E2E-сценарии чата: авторизация → сессии → отправка сообщения → ответ ассистента.
Требуют БД; вызов агента подменён на fake (без реального HTTP к агентам).
Запуск: pytest tests/e2e/test_chat_flow_e2e.py -v -m integration
"""
import sys
from pathlib import Path

_backend = Path(__file__).resolve().parent.parent.parent
if str(_backend) not in sys.path:
    sys.path.insert(0, str(_backend))

import pytest
from app.main import app
from app.di import get_agent_invoker
from shared.core.security import create_access_token
from tests.conftest import (
    async_client,
    integration_db_user,
    INTEGRATION_SESSION_ID,
    INTEGRATION_USER_ID,
)


class _FakeAgentInvoker:
    """Double агента для E2E без реального HTTP."""

    async def invoke(
        self,
        agent_id: str,
        message: str,
        options: dict | None = None,
        context: list | None = None,
    ) -> str:
        return f"[E2E] Ответ на: {message}"

    async def invoke_full_response(
        self,
        agent_id: str,
        message: str,
        options: dict | None = None,
        context: list | None = None,
    ) -> dict:
        return {"response": f"[E2E] Ответ на: {message}", "metadata": {}}


def _token(user_id=None, role="user"):
    uid = user_id or str(INTEGRATION_USER_ID)
    return create_access_token(uid, "e2e@test.local", role)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_e2e_chat_full_flow(async_client, integration_db_user):
    """
    Полный сценарий: список сессий → отправка сообщения → проверка ответа.
    """
    app.dependency_overrides[get_agent_invoker] = lambda agent_repo=None: _FakeAgentInvoker()
    try:
        token = _token()
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Список сессий
        r_sessions = await async_client.get("/api/v1/chat/sessions", headers=headers)
        assert r_sessions.status_code == 200
        data_sessions = r_sessions.json()
        assert "items" in data_sessions and "total" in data_sessions

        # 2. Отправка сообщения
        r_send = await async_client.post(
            "/api/v1/chat/messages",
            json={
                "session_id": str(INTEGRATION_SESSION_ID),
                "message": "E2E тест сообщения",
                "agent_id": "agent-llm",
            },
            headers=headers,
        )
        assert r_send.status_code == 200, r_send.text
        data_send = r_send.json()
        assert data_send["role"] == "assistant"
        assert "[E2E]" in data_send["content"] or len(data_send["content"]) > 0
        assert "message_id" in data_send

        # 3. Список сообщений сессии
        r_messages = await async_client.get(
            f"/api/v1/chat/sessions/{INTEGRATION_SESSION_ID}/messages",
            headers=headers,
        )
        assert r_messages.status_code == 200
        messages = r_messages.json()
        assert "items" in messages
        items = messages["items"]
        assert len(items) >= 2  # user + assistant
        roles = [m["role"] for m in items]
        assert "user" in roles and "assistant" in roles
    finally:
        app.dependency_overrides.pop(get_agent_invoker, None)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_e2e_chat_stream_flow(async_client, integration_db_user):
    """E2E: потоковая отправка (SSE) с fake-агентом."""
    app.dependency_overrides[get_agent_invoker] = lambda agent_repo=None: _FakeAgentInvoker()
    try:
        token = _token()
        r = await async_client.post(
            "/api/v1/chat/messages/stream",
            json={
                "session_id": str(INTEGRATION_SESSION_ID),
                "message": "Stream E2E",
                "agent_id": "agent-llm",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 200
        assert "text/event-stream" in r.headers.get("content-type", "")
        text = r.text
        assert "event: message" in text and "event: done" in text
    finally:
        app.dependency_overrides.pop(get_agent_invoker, None)
