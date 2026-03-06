"""Эндпоинты агентов (7.3): список по роли, детали, health, models."""
import logging

from fastapi import APIRouter, Depends

from app.api.v1.deps import get_current_user
from app.application.use_cases.agents import (
    GetAgentHealthUseCase,
    GetAgentModelsUseCase,
    GetAgentUseCase,
    ListAgentsUseCase,
)
from app.core.config import get_settings
from app.di import (
    get_agent_health_use_case,
    get_agent_models_use_case,
    get_get_agent_use_case,
    get_list_agents_use_case,
)
from shared.models.user import User
from shared.schemas.agents_config import AgentDetailResponse, AgentListItem

logger = logging.getLogger(__name__)
router = APIRouter()

@router.get("", response_model=dict)
async def list_agents(
    current_user: User = Depends(get_current_user),
    use_case: ListAgentsUseCase = Depends(get_list_agents_use_case),
):
    """GET /api/v1/agents — список агентов по роли (7.3)."""
    role = (current_user.role or "user").lower()
    return await use_case.execute(role)


@router.get("/{agent_id}", response_model=AgentDetailResponse)
async def get_agent(
  agent_id: str,
  current_user: User = Depends(get_current_user),
  use_case: GetAgentUseCase = Depends(get_get_agent_use_case),
):
    """GET /api/v1/agents/{id} — одна запись, если доступна по роли (7.3)."""
    role = (current_user.role or "user").lower()
    return await use_case.execute(agent_id, role)


@router.get("/{agent_id}/health")
async def get_agent_health(
  agent_id: str,
  current_user: User = Depends(get_current_user),
  use_case: GetAgentHealthUseCase = Depends(get_agent_health_use_case),
):
    """GET /api/v1/agents/{id}/health — проверка доступности (7.3): внешний — HTTP GET service_url/health."""
    role = (current_user.role or "user").lower()
    return await use_case.execute(agent_id, role)


@router.get(
    "/{agent_id}/models",
    summary="Список моделей агента",
    response_model=dict,
    responses={200: {"description": "Список id моделей Cloud.ru FM"}, 403: {"description": "Нет доступа"}, 404: {"description": "Агент не найден"}, 503: {"description": "Сервис агента недоступен"}},
)
async def get_agent_models(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    use_case: GetAgentModelsUseCase = Depends(get_agent_models_use_case),
):
    """Возвращает список доступных моделей для агента. Поддерживается только для **llm** и **rag** агентов: запрос проксируется в сервис агента (GET service_url/models), который запрашивает актуальный список у Cloud.ru FM (GET /v1/models)."""
    role = (current_user.role or "user").lower()
    settings = get_settings()
    secret = settings.internal_agents.internal_service_secret
    models_list = await use_case.execute(agent_id, role, secret)
    return {"models": models_list}
