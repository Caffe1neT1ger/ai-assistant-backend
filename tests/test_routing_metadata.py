"""Юнит-тесты вспомогательных функций маршрута агентов в metadata ответа."""
import pytest

from app.application.use_cases.chat import (
    _assistant_message_metadata,
    _used_master_routing,
)


def test_used_master_routing():
    assert _used_master_routing(None) is True
    assert _used_master_routing("agent-master") is True
    assert _used_master_routing("agent-rag") is False
    assert _used_master_routing("agent-llm") is False


def test_assistant_message_metadata_shape():
    m = _assistant_message_metadata("agent-rag", ["agent-master", "agent-rag"])
    assert m["agent_id"] == "agent-rag"
    assert m["routing_path"] == ["agent-master", "agent-rag"]
    assert m["used_agents"] == ["agent-master", "agent-rag"]


def test_assistant_message_metadata_llm_delegate():
    m = _assistant_message_metadata("agent-rag", ["agent-master", "agent-llm", "agent-rag"])
    assert m["agent_id"] == "agent-rag"
    assert len(m["routing_path"]) == 3
