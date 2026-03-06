"""
ORM models re-export for infrastructure layer.

Keeps a single source of truth in shared.models while allowing
application/infrastructure code to depend on app.infrastructure namespace.
"""

from shared.models import (  # noqa: F401
    AgentConfig,
    AuditLog,
    Base,
    ChatSession,
    Message,
    RoutingRule,
    User,
)

__all__ = [
    "Base",
    "User",
    "ChatSession",
    "Message",
    "AgentConfig",
    "RoutingRule",
    "AuditLog",
]

