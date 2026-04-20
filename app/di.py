"""
Dependency injection wiring for Clean Architecture layers.

Provides factories for repositories, routing service, agent invoker
and use cases to be injected into FastAPI routers.
"""

from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Depends

from app.application.ports.agent_invoker import AgentInvokerPort
from app.application.ports.repositories import (
    AgentConfigRepository,
    AuditLogRepository,
    MessageBookmarkRepository,
    MessageRepository,
    SessionRepository,
    UserRepository,
    RoutingRuleRepository,
)
from app.application.services.master_routing import MasterRoutingService
from app.application.use_cases.chat import SendMessageUseCase
from app.application.use_cases.auth import (
    LoginUseCase,
    RefreshUseCase,
    RegisterUseCase,
    MFAVerifyUseCase,
)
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
from app.application.use_cases.agents import (
    GetAgentHealthUseCase,
    GetAgentModelsUseCase,
    GetAgentUseCase,
    ListAgentsUseCase,
)
from app.application.use_cases.users import UpdateMeUseCase
from app.infrastructure.external.agent_invoker_http import HttpAgentInvoker
from app.infrastructure.persistence.database import get_db
from app.infrastructure.persistence.repositories import (
    SqlAlchemyAgentConfigRepository,
    SqlAlchemyAuditLogRepository,
    SqlAlchemyMessageBookmarkRepository,
    SqlAlchemyMessageRepository,
    SqlAlchemyRoutingRuleRepository,
    SqlAlchemySessionRepository,
    SqlAlchemyUserRepository,
)


def get_session_repository(db: AsyncSession = Depends(get_db)) -> SessionRepository:
    return SqlAlchemySessionRepository(db)


def get_message_repository(db: AsyncSession = Depends(get_db)) -> MessageRepository:
    return SqlAlchemyMessageRepository(db)


def get_user_repository(db: AsyncSession = Depends(get_db)) -> UserRepository:
    return SqlAlchemyUserRepository(db)


def get_agent_config_repository(db: AsyncSession = Depends(get_db)) -> AgentConfigRepository:
    return SqlAlchemyAgentConfigRepository(db)


def get_routing_rule_repository(db: AsyncSession = Depends(get_db)) -> RoutingRuleRepository:
    return SqlAlchemyRoutingRuleRepository(db)


def get_audit_log_repository(db: AsyncSession = Depends(get_db)) -> AuditLogRepository:
    return SqlAlchemyAuditLogRepository(db)


def get_message_bookmark_repository(db: AsyncSession = Depends(get_db)) -> MessageBookmarkRepository:
    return SqlAlchemyMessageBookmarkRepository(db)


def get_master_routing_service(
    rule_repo: RoutingRuleRepository = Depends(get_routing_rule_repository),
) -> MasterRoutingService:
    return MasterRoutingService(rule_repo=rule_repo)


def get_agent_invoker(
    agent_repo: AgentConfigRepository = Depends(get_agent_config_repository),
) -> AgentInvokerPort:
    return HttpAgentInvoker(agent_repo)


def get_send_message_use_case(
    session_repo: SessionRepository = Depends(get_session_repository),
    message_repo: MessageRepository = Depends(get_message_repository),
    routing_service: MasterRoutingService = Depends(get_master_routing_service),
    agent_invoker: AgentInvokerPort = Depends(get_agent_invoker),
    agent_repo: AgentConfigRepository = Depends(get_agent_config_repository),
    bookmark_repo: MessageBookmarkRepository = Depends(get_message_bookmark_repository),
) -> SendMessageUseCase:
    return SendMessageUseCase(
        session_repo=session_repo,
        message_repo=message_repo,
        routing_service=routing_service,
        agent_invoker=agent_invoker,
        agent_repo=agent_repo,
        bookmark_repo=bookmark_repo,
    )


# Auth use cases


def get_register_use_case(
    db: AsyncSession = Depends(get_db),
    user_repo: UserRepository = Depends(get_user_repository),
) -> RegisterUseCase:
    return RegisterUseCase(db=db, user_repo=user_repo)


def get_login_use_case(
    db: AsyncSession = Depends(get_db),
    user_repo: UserRepository = Depends(get_user_repository),
) -> LoginUseCase:
    return LoginUseCase(db=db, user_repo=user_repo)


def get_refresh_use_case(
    db: AsyncSession = Depends(get_db),
    user_repo: UserRepository = Depends(get_user_repository),
) -> RefreshUseCase:
    return RefreshUseCase(db=db, user_repo=user_repo)


def get_mfa_verify_use_case(
    db: AsyncSession = Depends(get_db),
    user_repo: UserRepository = Depends(get_user_repository),
) -> MFAVerifyUseCase:
    return MFAVerifyUseCase(db=db, user_repo=user_repo)


# Agents use cases


def get_list_agents_use_case(
    agent_repo: AgentConfigRepository = Depends(get_agent_config_repository),
) -> ListAgentsUseCase:
    return ListAgentsUseCase(agent_repo)


def get_get_agent_use_case(
    agent_repo: AgentConfigRepository = Depends(get_agent_config_repository),
) -> GetAgentUseCase:
    return GetAgentUseCase(agent_repo)


def get_agent_health_use_case(
    agent_repo: AgentConfigRepository = Depends(get_agent_config_repository),
) -> GetAgentHealthUseCase:
    return GetAgentHealthUseCase(agent_repo)


def get_agent_models_use_case(
    agent_repo: AgentConfigRepository = Depends(get_agent_config_repository),
) -> GetAgentModelsUseCase:
    return GetAgentModelsUseCase(agent_repo)


def get_admin_list_agents_use_case(
    agent_repo: AgentConfigRepository = Depends(get_agent_config_repository),
) -> AdminListAgentsUseCase:
    return AdminListAgentsUseCase(agent_repo)


def get_admin_list_users_use_case(
    user_repo: UserRepository = Depends(get_user_repository),
) -> AdminListUsersUseCase:
    return AdminListUsersUseCase(user_repo)


def get_admin_list_routing_rules_use_case(
    rule_repo: RoutingRuleRepository = Depends(get_routing_rule_repository),
) -> AdminListRoutingRulesUseCase:
    return AdminListRoutingRulesUseCase(rule_repo)


def get_admin_list_audit_logs_use_case(
    audit_repo: AuditLogRepository = Depends(get_audit_log_repository),
) -> AdminListAuditLogsUseCase:
    return AdminListAuditLogsUseCase(audit_repo)


def get_admin_get_agent_use_case(
    agent_repo: AgentConfigRepository = Depends(get_agent_config_repository),
) -> AdminGetAgentUseCase:
    return AdminGetAgentUseCase(agent_repo)


def get_admin_create_agent_use_case(
    agent_repo: AgentConfigRepository = Depends(get_agent_config_repository),
) -> AdminCreateAgentUseCase:
    return AdminCreateAgentUseCase(agent_repo)


def get_admin_update_agent_use_case(
    agent_repo: AgentConfigRepository = Depends(get_agent_config_repository),
    rule_repo: RoutingRuleRepository = Depends(get_routing_rule_repository),
) -> AdminUpdateAgentUseCase:
    return AdminUpdateAgentUseCase(agent_repo, rule_repo)


def get_admin_delete_agent_use_case(
    agent_repo: AgentConfigRepository = Depends(get_agent_config_repository),
) -> AdminDeleteAgentUseCase:
    return AdminDeleteAgentUseCase(agent_repo)


def get_admin_enable_agent_use_case(
    agent_repo: AgentConfigRepository = Depends(get_agent_config_repository),
    rule_repo: RoutingRuleRepository = Depends(get_routing_rule_repository),
) -> AdminEnableAgentUseCase:
    return AdminEnableAgentUseCase(agent_repo, rule_repo)


def get_admin_disable_agent_use_case(
    agent_repo: AgentConfigRepository = Depends(get_agent_config_repository),
    rule_repo: RoutingRuleRepository = Depends(get_routing_rule_repository),
) -> AdminDisableAgentUseCase:
    return AdminDisableAgentUseCase(agent_repo, rule_repo)


def get_admin_get_routing_rule_use_case(
    rule_repo: RoutingRuleRepository = Depends(get_routing_rule_repository),
) -> AdminGetRoutingRuleUseCase:
    return AdminGetRoutingRuleUseCase(rule_repo)


def get_admin_create_routing_rule_use_case(
    rule_repo: RoutingRuleRepository = Depends(get_routing_rule_repository),
    agent_repo: AgentConfigRepository = Depends(get_agent_config_repository),
) -> AdminCreateRoutingRuleUseCase:
    return AdminCreateRoutingRuleUseCase(rule_repo, agent_repo)


def get_admin_update_routing_rule_use_case(
    rule_repo: RoutingRuleRepository = Depends(get_routing_rule_repository),
) -> AdminUpdateRoutingRuleUseCase:
    return AdminUpdateRoutingRuleUseCase(rule_repo)


def get_admin_delete_routing_rule_use_case(
    rule_repo: RoutingRuleRepository = Depends(get_routing_rule_repository),
) -> AdminDeleteRoutingRuleUseCase:
    return AdminDeleteRoutingRuleUseCase(rule_repo)


# Users use cases


def get_update_me_use_case(
    db: AsyncSession = Depends(get_db),
    user_repo: UserRepository = Depends(get_user_repository),
) -> UpdateMeUseCase:
    return UpdateMeUseCase(db=db, user_repo=user_repo)


def get_admin_update_user_use_case(
    db: AsyncSession = Depends(get_db),
    user_repo: UserRepository = Depends(get_user_repository),
) -> AdminUpdateUserUseCase:
    return AdminUpdateUserUseCase(db=db, user_repo=user_repo)


