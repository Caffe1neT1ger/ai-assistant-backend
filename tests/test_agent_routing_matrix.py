"""
Интеграционные проверки маршрутов агентов: прямой agent_id, master (правила в БД после sync из master_agent.json),
fallback на LLM route с делегированием или без. HTTP к агентам подменяется MatrixFakeAgentInvoker.

Требуют БД и синхронизированные записи agent_configs (фикстура synced_agents_in_db).

Запуск:
  pytest tests/test_agent_routing_matrix.py -v -m integration
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

_backend = Path(__file__).resolve().parent.parent
if str(_backend) not in sys.path:
    sys.path.insert(0, str(_backend))

import pytest
from app.di import get_agent_invoker
from app.main import app
from shared.core.security import create_access_token
from tests.conftest import INTEGRATION_SESSION_ID, INTEGRATION_USER_ID
from tests.matrix_invoker import MatrixFakeAgentInvoker


def _token() -> str:
    return create_access_token(str(INTEGRATION_USER_ID), "matrix@test.local", "user")


def _parse_sse_done_metadata(body: str) -> dict | None:
    """Извлекает metadata из первого event: done в SSE-теле."""
    if "event: done" not in body:
        return None
    idx = body.find("event: done")
    rest = body[idx:]
    for line in rest.split("\n"):
        line = line.strip()
        if line.startswith("data:"):
            raw = line[5:].strip()
            try:
                payload = json.loads(raw)
                return payload.get("metadata")
            except json.JSONDecodeError:
                return None
    return None


@pytest.fixture
async def synced_agents_in_db(integration_db_user):
    """Поднимает agent_configs и routing_rules из config/agents.json + master_agent.json."""
    from shared.core.agents_loader import _config_dir, sync_agents_to_db

    from tests.conftest import _fixture_session_factory

    async with _fixture_session_factory() as db:
        await sync_agents_to_db(db, config_dir=_config_dir())
    yield


@pytest.mark.integration
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("agent_id", "expected_path"),
    [
        ("agent-llm", ["agent-llm"]),
        ("agent-rag", ["agent-rag"]),
        ("agent-atlassian", ["agent-atlassian"]),
        ("agent-web-search", ["agent-web-search"]),
        ("agent-fstec-kb", ["agent-fstec-kb"]),
    ],
    ids=["direct-llm", "direct-rag", "direct-atlassian", "direct-web", "direct-fstec"],
)
async def test_direct_agent_routing_path(
    async_client,
    synced_agents_in_db,
    agent_id: str,
    expected_path: list[str],
):
    """Прямой выбор агента: routing_path = один элемент (без префикса master)."""
    invoker = MatrixFakeAgentInvoker()
    app.dependency_overrides[get_agent_invoker] = lambda agent_repo=None: invoker
    try:
        r = await async_client.post(
            "/api/v1/chat/messages",
            json={
                "session_id": str(INTEGRATION_SESSION_ID),
                "message": "тест прямого вызова",
                "agent_id": agent_id,
            },
            headers={"Authorization": f"Bearer {_token()}"},
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("metadata") is not None
        assert data["metadata"]["routing_path"] == expected_path
        assert data["metadata"]["agent_id"] == expected_path[-1]
        assert invoker.calls[-1]["fn"] == "invoke"
        assert invoker.calls[-1]["agent_id"] == agent_id
    finally:
        app.dependency_overrides.pop(get_agent_invoker, None)


@pytest.mark.integration
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("message", "expected_final", "expected_path"),
    [
        (
            "покажи документ из базы знаний про регламент",
            "agent-rag",
            ["agent-master", "agent-rag"],
        ),
        (
            "открой тикет JIRA-42 в jira",
            "agent-atlassian",
            ["agent-master", "agent-atlassian"],
        ),
        (
            "сделай веб-поиск актуальных новостей",
            "agent-web-search",
            ["agent-master", "agent-web-search"],
        ),
    ],
    ids=["master-rag", "master-atlassian", "master-web"],
)
async def test_master_rules_routing_path(
    async_client,
    synced_agents_in_db,
    message: str,
    expected_final: str,
    expected_path: list[str],
):
    """Master: пустой agent_id, правила из файла → префикс agent-master в пути."""
    invoker = MatrixFakeAgentInvoker()
    app.dependency_overrides[get_agent_invoker] = lambda agent_repo=None: invoker
    try:
        r = await async_client.post(
            "/api/v1/chat/messages",
            json={
                "session_id": str(INTEGRATION_SESSION_ID),
                "message": message,
            },
            headers={"Authorization": f"Bearer {_token()}"},
        )
        assert r.status_code == 200, r.text
        data = r.json()
        meta = data.get("metadata") or {}
        assert meta.get("routing_path") == expected_path
        assert meta.get("agent_id") == expected_final
        assert invoker.calls[-1]["agent_id"] == expected_final
    finally:
        app.dependency_overrides.pop(get_agent_invoker, None)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_master_explicit_agent_master_same_as_empty(
    async_client,
    synced_agents_in_db,
):
    """Явный agent-master эквивалентен авто-выбору для правил."""
    msg = "нужен документ из регламента"
    paths: list[list[str] | None] = []

    for agent_param in (None, "agent-master"):
        invoker = MatrixFakeAgentInvoker()
        app.dependency_overrides[get_agent_invoker] = lambda ar=None, i=invoker: i
        try:
            body: dict = {
                "session_id": str(INTEGRATION_SESSION_ID),
                "message": msg,
            }
            if agent_param is not None:
                body["agent_id"] = agent_param
            r = await async_client.post(
                "/api/v1/chat/messages",
                json=body,
                headers={"Authorization": f"Bearer {_token()}"},
            )
            assert r.status_code == 200, r.text
            m = (r.json().get("metadata") or {}).get("routing_path")
            paths.append(m)
        finally:
            app.dependency_overrides.pop(get_agent_invoker, None)

    assert paths[0] == paths[1] == ["agent-master", "agent-rag"]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_master_fallback_route_no_delegate(async_client, synced_agents_in_db):
    """Нет совпадений с правилами → fallback agent-llm, route без делегирования."""
    invoker = MatrixFakeAgentInvoker(route_delegate_to=None)
    app.dependency_overrides[get_agent_invoker] = lambda agent_repo=None: invoker
    try:
        r = await async_client.post(
            "/api/v1/chat/messages",
            json={
                "session_id": str(INTEGRATION_SESSION_ID),
                "message": "xyzabc_no_rule_match_12345",
            },
            headers={"Authorization": f"Bearer {_token()}"},
        )
        assert r.status_code == 200, r.text
        meta = r.json().get("metadata") or {}
        assert meta["routing_path"] == ["agent-master", "agent-llm"]
        assert meta["agent_id"] == "agent-llm"
        # только route (invoke_full_response), без второго HTTP invoke к подагенту
        assert any(c["fn"] == "invoke_full_response" for c in invoker.calls)
        assert not any(c["fn"] == "invoke" for c in invoker.calls)
    finally:
        app.dependency_overrides.pop(get_agent_invoker, None)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_master_fallback_route_delegate_to_rag(async_client, synced_agents_in_db):
    """Fallback на route, LLM возвращает делегирование на agent-rag → второй invoke."""
    invoker = MatrixFakeAgentInvoker(route_delegate_to="agent-rag")
    app.dependency_overrides[get_agent_invoker] = lambda agent_repo=None: invoker
    try:
        r = await async_client.post(
            "/api/v1/chat/messages",
            json={
                "session_id": str(INTEGRATION_SESSION_ID),
                "message": "qqq_no_keyword_match_delegate_999",
            },
            headers={"Authorization": f"Bearer {_token()}"},
        )
        assert r.status_code == 200, r.text
        meta = r.json().get("metadata") or {}
        assert meta["routing_path"] == ["agent-master", "agent-llm", "agent-rag"]
        assert meta["agent_id"] == "agent-rag"
        invoke_targets = [c["agent_id"] for c in invoker.calls if c["fn"] == "invoke"]
        assert "agent-rag" in invoke_targets
    finally:
        app.dependency_overrides.pop(get_agent_invoker, None)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_master_rule_priority_atlassian_over_rag(async_client, synced_agents_in_db):
    """Два правила совпали: выше priority (Atlassian 20 > RAG 10)."""
    invoker = MatrixFakeAgentInvoker()
    app.dependency_overrides[get_agent_invoker] = lambda agent_repo=None: invoker
    try:
        r = await async_client.post(
            "/api/v1/chat/messages",
            json={
                "session_id": str(INTEGRATION_SESSION_ID),
                "message": "jira тикет и документ регламента вместе",
            },
            headers={"Authorization": f"Bearer {_token()}"},
        )
        assert r.status_code == 200, r.text
        meta = r.json().get("metadata") or {}
        assert meta["agent_id"] == "agent-atlassian"
        assert meta["routing_path"] == ["agent-master", "agent-atlassian"]
    finally:
        app.dependency_overrides.pop(get_agent_invoker, None)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_stream_done_includes_metadata(async_client, synced_agents_in_db):
    """SSE: финальный event done содержит metadata с routing_path."""
    invoker = MatrixFakeAgentInvoker()
    app.dependency_overrides[get_agent_invoker] = lambda agent_repo=None: invoker
    try:
        r = await async_client.post(
            "/api/v1/chat/messages/stream",
            json={
                "session_id": str(INTEGRATION_SESSION_ID),
                "message": "stream test routing metadata",
                "agent_id": "agent-llm",
            },
            headers={"Authorization": f"Bearer {_token()}"},
        )
        assert r.status_code == 200
        meta = _parse_sse_done_metadata(r.text)
        assert meta is not None
        assert meta.get("routing_path") == ["agent-llm"]
    finally:
        app.dependency_overrides.pop(get_agent_invoker, None)
