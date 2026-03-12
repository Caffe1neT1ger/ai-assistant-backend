"""add mfa_verified flag to auth_sessions

Revision ID: 009_auth_session_mfa_verified
Revises: 008_add_mfa_fields_to_users
Create Date: 2026-03-11

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "009_auth_session_mfa_verified"
down_revision: Union[str, None] = "008_add_mfa_fields_to_users"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Добавляем флаг подтверждения MFA для сессии.
    op.add_column(
        "auth_sessions",
        sa.Column("mfa_verified", sa.Boolean(), nullable=True),
    )
    # Для существующих сессий считаем MFA подтверждённой (обратная совместимость).
    op.execute("UPDATE auth_sessions SET mfa_verified = TRUE WHERE mfa_verified IS NULL")
    op.alter_column("auth_sessions", "mfa_verified", nullable=False)


def downgrade() -> None:
    op.drop_column("auth_sessions", "mfa_verified")

