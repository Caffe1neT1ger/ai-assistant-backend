"""add is_favorite to chat_sessions

Revision ID: 003_is_favorite
Revises: 002_add_master_additional_prompt
Create Date: 2026-03-03
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "003_is_favorite"
down_revision: Union[str, None] = "002_add_master_additional_prompt"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "chat_sessions",
        sa.Column("is_favorite", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("chat_sessions", "is_favorite")
