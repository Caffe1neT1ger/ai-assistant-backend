"""memory_mode, skip_context_once, message_bookmarks (план 4.3)."""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "007_memory_bookmarks"
down_revision: Union[str, None] = "006_agent_types"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "chat_sessions",
        sa.Column("memory_mode", sa.String(20), nullable=False, server_default=sa.text("'simple'")),
    )
    op.add_column(
        "chat_sessions",
        sa.Column("skip_context_once", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "message_bookmarks",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("label", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["message_id"], ["messages.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["chat_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_message_bookmarks_session_id", "message_bookmarks", ["session_id"], unique=False)


def downgrade() -> None:
    op.drop_index("idx_message_bookmarks_session_id", table_name="message_bookmarks")
    op.drop_table("message_bookmarks")
    op.drop_column("chat_sessions", "skip_context_once")
    op.drop_column("chat_sessions", "memory_mode")
