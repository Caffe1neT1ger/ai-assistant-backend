from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.persistence.models import AuditLog


async def log_action(
    *,
    db: AsyncSession | None,
    user_id: UUID | None,
    action: str,
    resource_type: str | None = None,
    resource_id: UUID | None = None,
    details: dict[str, Any] | None = None,
    request: Request | None = None,
) -> None:
    """
    Запись события аудита.

    В details не должно быть паролей, токенов и другой чувствительной информации.
    """
    if db is None:
        return

    ip_address: str | None = None
    user_agent: str | None = None
    if request is not None:
        client = request.client
        if client is not None:
            ip_address = client.host
        user_agent = request.headers.get("user-agent")

    log = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.add(log)

