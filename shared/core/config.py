"""
Конфигурация окружения через Pydantic Settings.
По project-specs/2.1_ENV_VARS.md и 2.4_Примеры_env_по_контейнерам.md.
Валидация: в production SECRET_KEY не менее 32 символов, FEATURE_AUTH_DISABLED=false.
"""

from __future__ import annotations

from functools import lru_cache
from typing import List

import json
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _parse_cors_origins(v: str | List[str]) -> List[str]:
    """Парсит CORS origins: строка (через запятую или JSON-массив) или список."""
    if isinstance(v, list):
        return [x.strip() for x in v if x]
    s = (v or "").strip()
    if not s:
        return []
    if s.startswith("["):
        try:
            arr = json.loads(s)
            return [str(x).strip() for x in arr if x]
        except Exception:
            pass
    return [x.strip() for x in s.split(",") if x.strip()]


class DatabaseSettings(BaseSettings):
    """Настройки БД (2.1)."""
    model_config = SettingsConfigDict(env_prefix="DATABASE_", extra="ignore")
    url: str = "postgresql+asyncpg://admin:password@localhost:5432/ai_agent_db"
    pool_size: int = 10
    max_overflow: int = 20
    pool_timeout: int = 30
    pool_recycle: int = 1800


class RedisSettings(BaseSettings):
    """Настройки Redis (2.1)."""
    model_config = SettingsConfigDict(env_prefix="REDIS_", extra="ignore")
    url: str = "redis://localhost:6379/0"
    cache_ttl: int = 300


class RabbitMQSettings(BaseSettings):
    """Настройки RabbitMQ (2.1)."""
    model_config = SettingsConfigDict(env_prefix="RABBITMQ_", extra="ignore")
    url: str = "amqp://guest:guest@localhost:5672/"


class SecuritySettings(BaseSettings):
    """JWT и безопасность (2.1, 8.1). Access и session только в HttpOnly cookie; refresh только на сервере."""
    model_config = SettingsConfigDict(extra="ignore")
    secret_key: str = "change-in-production-min-32-chars"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    # Access token — только в HttpOnly cookie (клиент не читает)
    access_cookie_name: str = Field("access_token", validation_alias="ACCESS_COOKIE_NAME")
    access_cookie_http_only: bool = True
    access_cookie_secure: bool = False  # True в production (HTTPS)
    access_cookie_same_site: str = "lax"
    # Session cookie — идентификатор сессии для /refresh (refresh-токен не отдаём клиенту)
    session_cookie_name: str = Field("session_id", validation_alias="SESSION_COOKIE_NAME")
    session_cookie_http_only: bool = True
    session_cookie_secure: bool = False
    session_cookie_same_site: str = "lax"
    # Устаревшие имена (для обратной совместимости; refresh больше не в cookie)
    refresh_cookie_name: str = Field("refresh_token", validation_alias="REFRESH_COOKIE_NAME")
    refresh_cookie_http_only: bool = True
    refresh_cookie_secure: bool = False
    refresh_cookie_same_site: str = "lax"
    # ALGORITHM из .env (2.4)
    algorithm: str | None = Field(default=None, validation_alias="ALGORITHM")

    @property
    def effective_algorithm(self) -> str:
        return (self.algorithm or self.jwt_algorithm).strip() or "HS256"


class CORSSettings(BaseSettings):
    """CORS (2.1, 2.4)."""
    model_config = SettingsConfigDict(extra="ignore")
    api_cors_origins: str = Field("http://localhost:5173", validation_alias="API_CORS_ORIGINS")
    cors_origins: str | None = Field(None, validation_alias="CORS_ORIGINS")
    allow_credentials: bool = Field(True, validation_alias="CORS_ALLOW_CREDENTIALS")
    allow_methods: List[str] = Field(
        ["GET", "POST", "PUT", "DELETE", "PATCH"],
        validation_alias="CORS_ALLOW_METHODS",
    )
    allow_headers: List[str] = Field(
        ["Authorization", "Content-Type", "X-Request-ID"],
        validation_alias="CORS_ALLOW_HEADERS",
    )

    @field_validator("allow_methods", "allow_headers", mode="before")
    @classmethod
    def parse_list_from_env(cls, v: object) -> List[str]:
        if v is None:
            return []
        if isinstance(v, list):
            return [str(x).strip() for x in v if x]
        if isinstance(v, str):
            s = v.strip()
            if not s:
                return []
            if s.startswith("["):
                try:
                    return [str(x).strip() for x in json.loads(s) if x]
                except Exception:
                    return [x.strip() for x in s.split(",") if x.strip()]
            return [x.strip() for x in s.split(",") if x.strip()]
        return []

    def get_origins_list(self) -> List[str]:
        raw = self.cors_origins or self.api_cors_origins
        return _parse_cors_origins(raw)


class CloudRuFMSettings(BaseSettings):
    """Cloud.ru Foundation Models (2.1)."""
    model_config = SettingsConfigDict(env_prefix="CLOUDRU_FM_", extra="ignore")
    api_url: str = "https://nmfw.cloud.ru/v1"
    api_key: str = ""
    # Список моделей для выбора в UI (через запятую в env CLOUDRU_FM_MODELS)
    models: str | None = None


class CloudRuRAGSettings(BaseSettings):
    """Cloud.ru RAG (2.1); при вызове через rag-agent контейнер не используются напрямую в backend."""
    model_config = SettingsConfigDict(env_prefix="CLOUDRU_RAG_", extra="ignore")
    api_url: str = "https://rag.api.cloud.ru/v2"
    auth_url: str = "https://iam.api.cloud.ru/iam/v1"
    key_id: str = ""
    secret: str = ""


class InternalAgentsSettings(BaseSettings):
    """Секрет для вызова агентов; URL агентов берутся из БД (agent.config.service_url)."""
    model_config = SettingsConfigDict(extra="ignore")
    atlassian_agent_url: str = "http://atlassian-agent:8001"  # fallback для сида/примеров
    rag_service_url: str = "http://rag-agent:8002"  # fallback для сида/примеров
    internal_service_secret: str = Field("", validation_alias="INTERNAL_SERVICE_SECRET")


class APIGatewaySettings(BaseSettings):
    """API Gateway (2.1)."""
    model_config = SettingsConfigDict(env_prefix="API_", extra="ignore")
    host: str = "0.0.0.0"
    port: int = 8000
    workers: int = 4
    debug: bool = False


class RateLimitSettings(BaseSettings):
    """Rate limiting (2.1)."""
    model_config = SettingsConfigDict(extra="ignore")
    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = 60
    rate_limit_burst: int = 10
    rate_limit_guest: int = 10
    rate_limit_user: int = 60
    rate_limit_admin: int = 200


class FeatureFlagsSettings(BaseSettings):
    """Feature flags (2.1)."""
    model_config = SettingsConfigDict(extra="ignore")
    feature_auth_disabled: bool = False
    feature_streaming_enabled: bool = True


class ChatSettings(BaseSettings):
    """ТЗ п.8: лимит доп. промпта Master-agent (админка / env)."""
    model_config = SettingsConfigDict(extra="ignore")
    max_master_additional_prompt_length: int = Field(
        500, ge=100, le=5000, validation_alias="MAX_MASTER_ADDITIONAL_PROMPT_LENGTH"
    )


class AppSettings(BaseSettings):
    """Корневая конфигурация приложения."""
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
    app_name: str = "AI Agent System"
    app_version: str = "0.1.0"
    environment: str = "development"
    debug: bool = False
    log_level: str = "INFO"
    log_format: str = "json"

    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    rabbitmq: RabbitMQSettings = Field(default_factory=RabbitMQSettings)
    security: SecuritySettings = Field(default_factory=SecuritySettings)
    cors: CORSSettings = Field(default_factory=CORSSettings)
    cloudru_fm: CloudRuFMSettings = Field(default_factory=CloudRuFMSettings)
    cloudru_rag: CloudRuRAGSettings = Field(default_factory=CloudRuRAGSettings)
    internal_agents: InternalAgentsSettings = Field(default_factory=InternalAgentsSettings)
    api_gateway: APIGatewaySettings = Field(default_factory=APIGatewaySettings)
    rate_limit: RateLimitSettings = Field(default_factory=RateLimitSettings)
    features: FeatureFlagsSettings = Field(default_factory=FeatureFlagsSettings)
    chat: ChatSettings = Field(default_factory=ChatSettings)

    def model_post_init(self, __context) -> None:
        self._validate_production()

    def _validate_production(self) -> None:
        """В production: SECRET_KEY не менее 32 символов, FEATURE_AUTH_DISABLED=false (2.1)."""
        if self.environment != "production":
            return
        key = self.security.secret_key
        if len(key) < 32:
            raise ValueError(
                "В production SECRET_KEY должен быть не менее 32 символов. "
                f"Текущая длина: {len(key)}."
            )
        if self.features.feature_auth_disabled:
            raise ValueError(
                "В production FEATURE_AUTH_DISABLED должно быть false."
            )


@lru_cache
def get_settings() -> AppSettings:
    """Синглтон настроек (для dependency injection)."""
    return AppSettings()
