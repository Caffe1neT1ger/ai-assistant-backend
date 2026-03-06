"""
Domain exceptions (business rule violations, not found, unauthorized).
Mapped to HTTP in presentation layer (app.core.errors / exception handlers).
"""


class DomainError(Exception):
    """Base for domain errors."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class AgentNotFoundError(DomainError):
    """Агент не найден или отключён."""


class AgentNoServiceUrlError(DomainError):
    """У агента не задан service_url (или LLM без реализации)."""


class AgentProtectedError(DomainError):
    """Защищённого агента (is_protected) нельзя удалять (15.1)."""


class SessionNotFoundError(DomainError):
    """Сессия не найдена или не принадлежит пользователю."""


class SessionLimitReachedError(DomainError):
    """Достигнут лимит сессий на пользователя (ТЗ п.8)."""


class UserNotFoundError(DomainError):
    """Пользователь не найден."""


class UserInactiveError(DomainError):
    """Пользователь неактивен."""


class UnauthorizedAgentError(DomainError):
    """Агент недоступен для роли пользователя."""


class InternalAgentUnavailableError(DomainError):
    """Внутренний агент недоступен (сеть, 4xx/5xx)."""


class InternalSecretNotConfiguredError(DomainError):
    """INTERNAL_SERVICE_SECRET не настроен."""
