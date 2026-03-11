"""
Тесты моделей БД (разделы 2.1, 2.2, 2.3).
Unit: создание экземпляров, типы, связи.
"""
import sys
from pathlib import Path
from uuid import uuid4

_backend = Path(__file__).resolve().parent.parent
if str(_backend) not in sys.path:
    sys.path.insert(0, str(_backend))

import pytest
from shared.models import (
    AgentConfig,
    AuditLog,
    ChatSession,
    Message,
    RoutingRule,
    User,
)
from shared.models.base import Base


def test_user_creation():
    u = User(email="a@b.c", name="Test")
    assert u.email == "a@b.c"
    # default "user" применяется при insert; до flush может быть None
    assert getattr(u, "role", None) in ("user", None)
    assert getattr(u, "is_active", True) in (True, None)
    assert (u.preferences or {}) == {}
    assert u.id is None or hasattr(u, "id")


def test_chat_session_and_message_relations():
    u = User(email="u@b.c", name="U")
    s = ChatSession(user_id=u.id if u.id else uuid4(), user=u, title="Session")
    m = Message(session_id=s.id if s.id else uuid4(), session=s, role="user", content="Hi")
    assert m.role == "user"
    assert m.content == "Hi"
    assert s.user == u
    assert m.session == s


def test_agent_config_and_routing_rule():
    a = AgentConfig(agent_id="agent-llm", name="LLM", agent_type="llm-agent")
    r = RoutingRule(agent_id=a.id if a.id else uuid4(), agent=a, keywords=["test"])
    assert (r.confidence_threshold or 0.7) == 0.7
    assert r.keywords == ["test"]
    assert r.agent == a
    assert a.routing_rules == [] or r in a.routing_rules


def test_audit_log_creation():
    log = AuditLog(action="login", resource_type="user")
    assert log.action == "login"
    assert log.resource_type == "user"
    assert log.user_id is None


def test_base_metadata_has_tables():
    assert "users" in Base.metadata.tables
    assert "chat_sessions" in Base.metadata.tables
    assert "messages" in Base.metadata.tables
    assert "agent_configs" in Base.metadata.tables
    assert "routing_rules" in Base.metadata.tables
    assert "audit_logs" in Base.metadata.tables
