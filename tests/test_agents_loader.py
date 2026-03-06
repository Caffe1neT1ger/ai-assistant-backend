"""Тесты загрузки agents.json и master_agent.json (7.1) и синхронизации с БД (7.2)."""
import sys
from pathlib import Path

_backend = Path(__file__).resolve().parent.parent
if str(_backend) not in sys.path:
    sys.path.insert(0, str(_backend))

import pytest
from shared.core.agents_loader import (
    clear_agents_cache,
    get_cached_agents_file,
    get_cached_master_file,
    load_agents_file,
    load_master_agent_file,
)
from shared.schemas.agents_config import AgentsFile, MasterAgentFile


@pytest.fixture(autouse=True)
def _clear_cache():
    clear_agents_cache()
    yield
    clear_agents_cache()


def test_load_agents_file_from_config_dir():
    """Загрузка валидного agents.json из backend/config (7.1)."""
    data = load_agents_file()
    assert isinstance(data, AgentsFile)
    assert len(data.agents) >= 1
    ids = [a.id for a in data.agents]
    assert "agent-master" in ids or "agent-llm" in ids
    for a in data.agents:
        assert a.name
        assert a.agent_type


def test_load_master_agent_file_from_config_dir():
    """Загрузка валидного master_agent.json (7.1)."""
    data = load_master_agent_file()
    assert isinstance(data, MasterAgentFile)
    assert data.routing.fallback_agent
    assert data.routing.confidence_threshold >= 0
    for r in data.rules:
        assert r.agent_id
        assert isinstance(r.keywords, list)
        assert isinstance(r.patterns, list)


def test_get_cached_agents_file():
    """Кэш возвращает тот же объект (7.1)."""
    a1 = get_cached_agents_file()
    a2 = get_cached_agents_file()
    assert a1 is not None
    assert a1 is a2


def test_get_cached_master_file():
    """Кэш master (7.1)."""
    m1 = get_cached_master_file()
    m2 = get_cached_master_file()
    assert m1 is not None
    assert m1 is m2


def test_invalid_json_raises(tmp_path):
    """Невалидный JSON — исключение при загрузке (7.1)."""
    bad = tmp_path / "agents.json"
    bad.write_text("not json")
    with pytest.raises(Exception):
        load_agents_file(bad)
