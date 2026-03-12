"""add mfa_enabled and mfa_secret to users

Revision ID: 008_add_mfa_fields_to_users
Revises: 007_memory_mode_and_bookmarks
Create Date: 2026-03-11

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "008_add_mfa_fields_to_users"
down_revision: Union[str, None] = "007_memory_bookmarks"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("mfa_enabled", sa.Boolean(), nullable=True))
    op.add_column("users", sa.Column("mfa_secret", sa.String(length=64), nullable=True))
    op.execute("UPDATE users SET mfa_enabled = FALSE WHERE mfa_enabled IS NULL")
    op.alter_column("users", "mfa_enabled", nullable=False)


def downgrade() -> None:
    op.drop_column("users", "mfa_secret")
    op.drop_column("users", "mfa_enabled")

