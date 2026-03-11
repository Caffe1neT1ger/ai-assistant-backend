"""add indexes for chat_sessions, messages, audit_logs (план 3.2)

Revision ID: 004_indexes
Revises: 003_is_favorite
Create Date: 2026-03-10

Индексы по полям фильтрации и сортировки для оптимизации запросов.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "004_indexes"
down_revision: Union[str, None] = "003_is_favorite"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Чаты: список сессий по user_id с сортировкой по updated_at
    op.create_index(
        "idx_sessions_user_updated",
        "chat_sessions",
        ["user_id", "updated_at"],
        unique=False,
    )
    # Сообщения: выборка по session_id с сортировкой по created_at
    op.create_index(
        "idx_messages_session_created",
        "messages",
        ["session_id", "created_at"],
        unique=False,
    )
    # Аудит: фильтрация по action и resource_type в админке
    op.create_index("idx_audit_action", "audit_logs", ["action"], unique=False)
    op.create_index("idx_audit_resource_type", "audit_logs", ["resource_type"], unique=False)
    # Аудит: частый запрос по user_id + диапазон дат (created_at уже есть отдельно)
    op.create_index(
        "idx_audit_user_created",
        "audit_logs",
        ["user_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_audit_user_created", table_name="audit_logs")
    op.drop_index("idx_audit_resource_type", table_name="audit_logs")
    op.drop_index("idx_audit_action", table_name="audit_logs")
    op.drop_index("idx_messages_session_created", table_name="messages")
    op.drop_index("idx_sessions_user_updated", table_name="chat_sessions")
