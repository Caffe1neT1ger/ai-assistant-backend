"""
Конфигурация окружения через Pydantic Settings.
По project-specs/2.1_ENV_VARS.md и 2.4_Примеры_env_по_контейнерам.md.
"""

from __future__ import annotations

from functools import lru_cache
from typing import List

import json
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _parse_cors_origins(v: str | List[str]) -> List[str]:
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
    model_config = SettingsConfigDict(env_prefix="DATABASE_", extra="ignore")
    url: str = "postgresql+asyncpg://admin:password@localhost:5432/ai_agent_db"
    pool_size: int = 10
    max_overflow: int = 20
    pool_timeout: int = 30
    pool_recycle: int = 1800


class RedisSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="REDIS_", extra="ignore")
    url: str = "redis://localhost:6379/0"
    cache_ttl: int = 300


class RabbitMQSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RABBITMQ_", extra="ignore")
    url: str = "amqp://guest:guest@localhost:5672/"


class SecuritySettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")
    secret_key: str = "change-in-production-min-32-chars"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    algorithm: str | None = Field(default=None, validation_alias="ALGORITHM")

    @property
    def effective_algorithm(self) -> str:
        return (self.algorithm or self.jwt_algorithm).strip() or "HS256"


class CORSSettings(BaseSettings):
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


# Список моделей Cloud.ru FM по умолчанию (если CLOUDRU_FM_MODELS не задан)
DEFAULT_FM_MODELS = [
    "openai/gpt-oss-120b",
    "ai-sage/GigaChat3-10B-A1.8B",
    "GigaChat/GigaChat-2-Max",
    "Qwen/Qwen3-Coder-480B-A35B-Instruct",
]


class CloudRuFMSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CLOUDRU_FM_", extra="ignore")
    api_url: str = "https://nmfw.cloud.ru/v1"
    api_key: str = ""
    # Список моделей для выбора в UI (через запятую в env), иначе DEFAULT_FM_MODELS
    models: str | None = None


class CloudRuRAGSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CLOUDRU_RAG_", extra="ignore")
    api_url: str = "https://rag.api.cloud.ru/v2"
    auth_url: str = "https://iam.api.cloud.ru/iam/v1"
    key_id: str = ""
    secret: str = ""


class InternalAgentsSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")
    atlassian_agent_url: str = "http://atlassian-agent:8001"
    rag_service_url: str = "http://rag-agent:8002"
    internal_service_secret: str = Field("", validation_alias="INTERNAL_SERVICE_SECRET")


class APIGatewaySettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="API_", extra="ignore")
    host: str = "0.0.0.0"
    port: int = 8000
    workers: int = 4
    debug: bool = False


class RateLimitSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")
    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = 60
    rate_limit_burst: int = 10
    rate_limit_guest: int = 10
    rate_limit_user: int = 60
    rate_limit_admin: int = 200


class FeatureFlagsSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")
    feature_auth_disabled: bool = False
    feature_streaming_enabled: bool = True


class ChatSettings(BaseSettings):
    """ТЗ п.8: лимит доп. промпта Master-agent настраивается в админке / env."""
    model_config = SettingsConfigDict(extra="ignore")
    max_master_additional_prompt_length: int = Field(
        500, ge=100, le=5000, validation_alias="MAX_MASTER_ADDITIONAL_PROMPT_LENGTH"
    )


class AppSettings(BaseSettings):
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
        if self.environment != "production":
            return
        if len(self.security.secret_key) < 32:
            raise ValueError("В production SECRET_KEY не менее 32 символов.")
        if self.features.feature_auth_disabled:
            raise ValueError("В production FEATURE_AUTH_DISABLED должно быть false.")


@lru_cache
def get_settings() -> AppSettings:
    return AppSettings()
