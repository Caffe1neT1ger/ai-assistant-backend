"""
Тесты Admin API (15.1, 15.2): users, audit-logs, agents, routing-rules.
Проверка прав (401 без токена, 403 для user) и структуры ответов.
Интеграционные тесты используют async_client и integration_db_admin из conftest.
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
from tests.conftest import INTEGRATION_ADMIN_ID, INTEGRATION_USER_ID

client = TestClient(app)


def _admin_token() -> str:
    return create_access_token(
        str(INTEGRATION_ADMIN_ID), "admin-integration@example.com", "admin"
    )


def _user_token() -> str:
    return create_access_token(
        str(INTEGRATION_USER_ID), "user@example.com", "user"
    )


def test_admin_users_without_token_401():
    """GET /api/v1/admin/users без токена — 401."""
    r = client.get("/api/v1/admin/users")
    assert r.status_code == 401


def test_admin_users_with_user_role_403():
    """GET /api/v1/admin/users с ролью user — 403."""
    r = client.get(
        "/api/v1/admin/users",
        headers={"Authorization": f"Bearer {_user_token()}"},
    )
    assert r.status_code == 403


def test_admin_agents_without_token_401():
    """GET /api/v1/admin/agents без токена — 401."""
    r = client.get("/api/v1/admin/agents")
    assert r.status_code == 401


def test_admin_agents_with_user_role_403():
    """GET /api/v1/admin/agents с ролью user — 403."""
    r = client.get(
        "/api/v1/admin/agents",
        headers={"Authorization": f"Bearer {_user_token()}"},
    )
    assert r.status_code == 403


def test_admin_audit_logs_without_token_401():
    """GET /api/v1/admin/audit-logs без токена — 401."""
    r = client.get("/api/v1/admin/audit-logs")
    assert r.status_code == 401


def test_admin_audit_logs_with_user_role_403():
    """GET /api/v1/admin/audit-logs с ролью user — 403."""
    r = client.get(
        "/api/v1/admin/audit-logs",
        headers={"Authorization": f"Bearer {_user_token()}"},
    )
    assert r.status_code == 403


@pytest.mark.integration
@pytest.mark.asyncio
async def test_admin_agents_with_admin_returns_structure(async_client, integration_db_admin):
    """GET /api/v1/admin/agents с ролью admin — 200, items + total (требует БД)."""
    r = await async_client.get(
        "/api/v1/admin/agents",
        headers={"Authorization": f"Bearer {_admin_token()}"},
        params={"limit": 10},
    )
    assert r.status_code == 200
    data = r.json()
    assert "items" in data
    assert "total" in data
    assert isinstance(data["items"], list)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_admin_users_with_admin_returns_structure(async_client, integration_db_admin):
    """GET /api/v1/admin/users с ролью admin — 200, items + total (требует БД)."""
    r = await async_client.get(
        "/api/v1/admin/users",
        headers={"Authorization": f"Bearer {_admin_token()}"},
        params={"limit": 5},
    )
    assert r.status_code == 200
    data = r.json()
    assert "items" in data
    assert "total" in data
    assert isinstance(data["items"], list)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_admin_audit_logs_with_admin_returns_structure(async_client, integration_db_admin):
    """GET /api/v1/admin/audit-logs с ролью admin — 200, items + total (требует БД)."""
    r = await async_client.get(
        "/api/v1/admin/audit-logs",
        headers={"Authorization": f"Bearer {_admin_token()}"},
        params={"limit": 5},
    )
    assert r.status_code == 200
    data = r.json()
    assert "items" in data
    assert "total" in data
    assert isinstance(data["items"], list)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_admin_patch_user_and_audit_log(async_client, integration_db_admin):
    """PATCH /admin/users/{id} (смена роли) и проверка записи в аудите (требует БД)."""
    # Меняем роль тестового user на user (идемпотентно) — только чтобы вызвать PATCH и запись аудита
    r = await async_client.patch(
        f"/api/v1/admin/users/{INTEGRATION_USER_ID}",
        headers={"Authorization": f"Bearer {_admin_token()}"},
        json={"role": "user"},
    )
    assert r.status_code == 200
    # В аудите должна появиться запись admin_update_user
    r2 = await async_client.get(
        "/api/v1/admin/audit-logs",
        headers={"Authorization": f"Bearer {_admin_token()}"},
        params={"action": "admin_update_user", "limit": 10},
    )
    assert r2.status_code == 200
    data = r2.json()
    assert data["total"] >= 1
    actions = [item["action"] for item in data["items"]]
    assert "admin_update_user" in actions
