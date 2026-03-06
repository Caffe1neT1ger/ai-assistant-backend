"""Эндпоинты админки (4.5 require_admin; 15.1, 15.2 — agents, routing-rules CRUD)."""
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user, require_admin
from app.application.use_cases.admin import (
    AdminCreateAgentUseCase,
    AdminCreateRoutingRuleUseCase,
    AdminDeleteAgentUseCase,
    AdminDeleteRoutingRuleUseCase,
    AdminDisableAgentUseCase,
    AdminEnableAgentUseCase,
    AdminGetAgentUseCase,
    AdminGetRoutingRuleUseCase,
    AdminListAgentsUseCase,
    AdminListAuditLogsUseCase,
    AdminListRoutingRulesUseCase,
    AdminListUsersUseCase,
    AdminUpdateAgentUseCase,
    AdminUpdateRoutingRuleUseCase,
    AdminUpdateUserUseCase,
)
from app.di import (
    get_admin_create_agent_use_case,
    get_admin_create_routing_rule_use_case,
    get_admin_delete_agent_use_case,
    get_admin_delete_routing_rule_use_case,
    get_admin_disable_agent_use_case,
    get_admin_enable_agent_use_case,
    get_admin_get_agent_use_case,
    get_admin_get_routing_rule_use_case,
    get_admin_list_agents_use_case,
    get_admin_list_audit_logs_use_case,
    get_admin_list_routing_rules_use_case,
    get_admin_list_users_use_case,
    get_admin_update_agent_use_case,
    get_admin_update_routing_rule_use_case,
    get_admin_update_user_use_case,
)
from app.domain.exceptions import AgentProtectedError
from app.infrastructure.persistence.database import get_db
from app.schemas.admin import (
    AdminAgentCreate,
    AdminAgentUpdate,
    AdminUserListResponse,
    AdminUserUpdate,
    AdminRoutingRuleCreate,
    AdminRoutingRuleUpdate,
)
from shared.models.user import User

from app.services.audit import log_action

router = APIRouter()


@router.get("/users", response_model=AdminUserListResponse)
async def admin_list_users(
    current_user_payload: dict = Depends(require_admin),
    use_case: AdminListUsersUseCase = Depends(get_admin_list_users_use_case),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    role: str | None = Query(None, description="Фильтр по роли"),
    email: str | None = Query(None, description="Поиск по email (contains)"),
):
    _ = current_user_payload  # ensure require_admin executed
    return await use_case.execute(offset=offset, limit=limit, role=role, email=email)


@router.patch("/users/{id}")
async def admin_update_user(
    id: UUID,
    body: AdminUserUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_user),
    _: dict = Depends(require_admin),
    use_case: AdminUpdateUserUseCase = Depends(get_admin_update_user_use_case),
):
    """Смена роли и статуса пользователя (только для admin/super_admin)."""
    try:
        result = await use_case.execute(
            target_user_id=id,
            acting_user=current_admin,
            role=body.role,
            is_active=body.is_active,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    await log_action(
        db=db,
        user_id=current_admin.id,
        action="admin_update_user",
        resource_type="user",
        resource_id=id,
        details={
            "changed_fields": {
                k: v
                for k, v in {
                    "role": body.role,
                    "is_active": body.is_active,
                }.items()
                if v is not None
            }
        },
        request=request,
    )
    await db.commit()

    return result


@router.get("/audit-logs")
async def admin_list_audit_logs(
    current_user: dict = Depends(require_admin),
    use_case: AdminListAuditLogsUseCase = Depends(get_admin_list_audit_logs_use_case),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    user_id: UUID | None = Query(None, description="Фильтр по user_id"),
    action: str | None = Query(None, description="Фильтр по действию"),
    resource_type: str | None = Query(None, description="Фильтр по типу ресурса"),
    created_from: datetime | None = Query(None, description="Дата/время от (ISO)"),
    created_to: datetime | None = Query(None, description="Дата/время до (ISO)"),
):
    """Список записей аудита с пагинацией и фильтрами."""
    _ = current_user
    return await use_case.execute(
        offset=offset,
        limit=limit,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        created_from=created_from,
        created_to=created_to,
    )


# --- Agents (15.1) ---
@router.get("/agents")
async def admin_list_agents(
    current_user: dict = Depends(require_admin),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    use_case: AdminListAgentsUseCase = Depends(get_admin_list_agents_use_case),
):
    """Список всех агентов (включая отключённые) из БД."""
    return await use_case.execute(offset=offset, limit=limit)


@router.get("/agents/{id}")
async def admin_get_agent(
    id: UUID,
    current_user: dict = Depends(require_admin),
    use_case: AdminGetAgentUseCase = Depends(get_admin_get_agent_use_case),
):
    """Агент по UUID (id = agent_configs.id)."""
    out = await use_case.execute(id)
    if out is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
    return out


@router.post("/agents")
async def admin_create_agent(
    body: AdminAgentCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    acting_user: User = Depends(get_current_user),
    _: dict = Depends(require_admin),
    use_case: AdminCreateAgentUseCase = Depends(get_admin_create_agent_use_case),
):
    """Создать агента."""
    try:
        payload = body.model_dump()
        out = await use_case.execute(payload)
        await log_action(
            db=db,
            user_id=acting_user.id,
            action="agent_create",
            resource_type="agent",
            resource_id=UUID(out["id"]) if isinstance(out.get("id"), str) else out.get("id"),
            details={"agent_id": out.get("agent_id")},
            request=request,
        )
        await db.commit()
        return out
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.patch("/agents/{id}")
async def admin_update_agent(
    id: UUID,
    body: AdminAgentUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    acting_user: User = Depends(get_current_user),
    _: dict = Depends(require_admin),
    use_case: AdminUpdateAgentUseCase = Depends(get_admin_update_agent_use_case),
):
    """Обновить агента (частичное обновление)."""
    payload = {k: v for k, v in body.model_dump().items() if v is not None}
    if not payload:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No fields to update")
    out = await use_case.execute(id, payload)
    if out is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
    await log_action(
        db=db,
        user_id=acting_user.id,
        action="agent_update",
        resource_type="agent",
        resource_id=id,
        details={"updated_fields": list(payload.keys())},
        request=request,
    )
    await db.commit()
    return out


@router.delete("/agents/{id}")
async def admin_delete_agent(
    id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    acting_user: User = Depends(get_current_user),
    _: dict = Depends(require_admin),
    use_case: AdminDeleteAgentUseCase = Depends(get_admin_delete_agent_use_case),
):
    """Удалить агента. Защищённых (is_protected) удалять нельзя — 403."""
    try:
        ok = await use_case.execute(id)
        if not ok:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
        await log_action(
            db=db,
            user_id=acting_user.id,
            action="agent_delete",
            resource_type="agent",
            resource_id=id,
            details={},
            request=request,
        )
        await db.commit()
        return {"deleted": True, "id": str(id)}
    except AgentProtectedError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=e.message)


@router.post("/agents/{id}/enable")
async def admin_enable_agent(
    id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    acting_user: User = Depends(get_current_user),
    _: dict = Depends(require_admin),
    use_case: AdminEnableAgentUseCase = Depends(get_admin_enable_agent_use_case),
):
    """Включить агента (is_enabled=true)."""
    out = await use_case.execute(id)
    if out is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
    await log_action(
        db=db,
        user_id=acting_user.id,
        action="agent_enable",
        resource_type="agent",
        resource_id=id,
        details={},
        request=request,
    )
    await db.commit()
    return out


@router.post("/agents/{id}/disable")
async def admin_disable_agent(
    id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    acting_user: User = Depends(get_current_user),
    _: dict = Depends(require_admin),
    use_case: AdminDisableAgentUseCase = Depends(get_admin_disable_agent_use_case),
):
    """Отключить агента (is_enabled=false)."""
    out = await use_case.execute(id)
    if out is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
    await log_action(
        db=db,
        user_id=acting_user.id,
        action="agent_disable",
        resource_type="agent",
        resource_id=id,
        details={},
        request=request,
    )
    await db.commit()
    return out


# --- Routing rules (15.2) ---
@router.get("/routing-rules")
async def admin_list_routing_rules(
    current_user: dict = Depends(require_admin),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    use_case: AdminListRoutingRulesUseCase = Depends(
        get_admin_list_routing_rules_use_case
    ),
):
    """Список всех правил маршрутизации."""
    return await use_case.execute(offset=offset, limit=limit)


@router.get("/routing-rules/{id}")
async def admin_get_routing_rule(
    id: UUID,
    current_user: dict = Depends(require_admin),
    use_case: AdminGetRoutingRuleUseCase = Depends(get_admin_get_routing_rule_use_case),
):
    """Правило по UUID."""
    out = await use_case.execute(id)
    if out is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Routing rule not found")
    return out


@router.post("/routing-rules")
async def admin_create_routing_rule(
    body: AdminRoutingRuleCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    acting_user: User = Depends(get_current_user),
    _: dict = Depends(require_admin),
    use_case: AdminCreateRoutingRuleUseCase = Depends(get_admin_create_routing_rule_use_case),
):
    """Создать правило. agent_id — UUID записи в agent_configs."""
    try:
        payload = body.model_dump()
        out = await use_case.execute(payload)
        rule_id = out.get("id")
        await log_action(
            db=db,
            user_id=acting_user.id,
            action="routing_rule_create",
            resource_type="routing_rule",
            resource_id=UUID(rule_id) if isinstance(rule_id, str) else rule_id,
            details={},
            request=request,
        )
        await db.commit()
        return out
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.patch("/routing-rules/{id}")
async def admin_update_routing_rule(
    id: UUID,
    body: AdminRoutingRuleUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    acting_user: User = Depends(get_current_user),
    _: dict = Depends(require_admin),
    use_case: AdminUpdateRoutingRuleUseCase = Depends(get_admin_update_routing_rule_use_case),
):
    """Обновить правило (частичное обновление)."""
    payload = {k: v for k, v in body.model_dump().items() if v is not None}
    if not payload:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No fields to update")
    out = await use_case.execute(id, payload)
    if out is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Routing rule not found")
    await log_action(
        db=db,
        user_id=acting_user.id,
        action="routing_rule_update",
        resource_type="routing_rule",
        resource_id=id,
        details={"updated_fields": list(payload.keys())},
        request=request,
    )
    await db.commit()
    return out


@router.delete("/routing-rules/{id}")
async def admin_delete_routing_rule(
    id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    acting_user: User = Depends(get_current_user),
    _: dict = Depends(require_admin),
    use_case: AdminDeleteRoutingRuleUseCase = Depends(get_admin_delete_routing_rule_use_case),
):
    """Удалить правило маршрутизации."""
    ok = await use_case.execute(id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Routing rule not found")
    await log_action(
        db=db,
        user_id=acting_user.id,
        action="routing_rule_delete",
        resource_type="routing_rule",
        resource_id=id,
        details={},
        request=request,
    )
    await db.commit()
    return {"deleted": True, "id": str(id)}
