"""agent_types: четыре типа агентов, NOT NULL

План 1.1: master-agent | llm-agent | external-rag-agent | external-ai-agent.
Миграция заполняет существующие записи по текущему agent_type, затем NOT NULL.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "006_agent_types"
down_revision: Union[str, None] = "005_auth_sessions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _normalize(t: str | None) -> str:
    if not t:
        return "external-ai-agent"
    v = (t or "").strip().lower()
    if v in ("master", "master-agent"):
        return "master-agent"
    if v in ("llm", "llm-agent"):
        return "llm-agent"
    if v in ("rag", "external-rag", "external-rag-agent"):
        return "external-rag-agent"
    return "external-ai-agent"


def upgrade() -> None:
    conn = op.get_bind()
    # SQLite не поддерживает UPDATE ... FROM с подзапросом так же как PostgreSQL.
    # Используем обычный SELECT + UPDATE в цикле для совместимости.
    if conn.dialect.name == "sqlite":
        r = conn.execute(sa.text("SELECT id, agent_type FROM agent_configs"))
        rows = r.fetchall()
        for (pk, old_type) in rows:
            new_type = _normalize(old_type)
            conn.execute(
                sa.text("UPDATE agent_configs SET agent_type = :v WHERE id = :id"),
                {"v": new_type, "id": pk},
            )
    else:
        # PostgreSQL: один UPDATE с CASE
        op.execute(
            sa.text("""
            UPDATE agent_configs
            SET agent_type = CASE
                WHEN LOWER(TRIM(COALESCE(agent_type, ''))) IN ('master', 'master-agent') THEN 'master-agent'
                WHEN LOWER(TRIM(COALESCE(agent_type, ''))) IN ('llm', 'llm-agent') THEN 'llm-agent'
                WHEN LOWER(TRIM(COALESCE(agent_type, ''))) IN ('rag', 'external-rag', 'external-rag-agent') THEN 'external-rag-agent'
                ELSE 'external-ai-agent'
            END
            """)
        )
    op.alter_column(
        "agent_configs",
        "agent_type",
        existing_type=sa.String(50),
        nullable=False,
        server_default=sa.text("'external-ai-agent'"),
    )


def downgrade() -> None:
    op.alter_column(
        "agent_configs",
        "agent_type",
        existing_type=sa.String(50),
        nullable=True,
        server_default=None,
    )
