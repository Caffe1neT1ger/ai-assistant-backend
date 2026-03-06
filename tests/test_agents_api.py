"""Тесты API агентов (7.3): список по роли, детали, health."""
import sys
from pathlib import Path

_backend = Path(__file__).resolve().parent.parent
if str(_backend) not in sys.path:
    sys.path.insert(0, str(_backend))

import pytest
from fastapi.testclient import TestClient

from app.main import app
from shared.core.security import create_access_token
from tests.conftest import INTEGRATION_USER_ID

client = TestClient(app)


def _token(user_id: str | None = None, role: str = "user") -> str:
    uid = user_id or str(INTEGRATION_USER_ID)
    return create_access_token(uid, "test@example.com", role)


def test_agents_list_requires_auth():
    """GET /api/v1/agents без токена — 401 (7.3)."""
    r = client.get("/api/v1/agents")
    assert r.status_code == 401


def test_agents_get_requires_auth():
    """GET /api/v1/agents/{id} без токена — 401."""
    r = client.get("/api/v1/agents/agent-llm")
    assert r.status_code == 401


def test_agents_health_requires_auth():
    """GET /api/v1/agents/{id}/health без токена — 401."""
    r = client.get("/api/v1/agents/agent-llm/health")
    assert r.status_code == 401


@pytest.mark.integration
@pytest.mark.asyncio
async def test_agents_list_with_token_returns_items(async_client, integration_db_user):
    """GET /api/v1/agents с токеном — 200, items и total (7.3)."""
    token = _token(role="user")
    r = await async_client.get(
        "/api/v1/agents",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200
    data = r.json()
    assert "items" in data and "total" in data
    assert isinstance(data["items"], list)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_agents_get_by_id_and_health(async_client, integration_db_user):
    """GET /api/v1/agents/{id} и /health — 200 или 404/503 (7.3)."""
    token = _token(role="user")
    r = await async_client.get(
        "/api/v1/agents/agent-llm",
        headers={"Authorization": f"Bearer {token}"},
    )
    if r.status_code == 404:
        pytest.skip("Agent not in DB")
    assert r.status_code == 200
    data = r.json()
    assert data.get("id") == "agent-llm"
    r2 = await async_client.get(
        "/api/v1/agents/agent-llm/health",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r2.status_code in (200, 503)
