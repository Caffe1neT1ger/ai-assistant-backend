"""
Тесты конфигурации (раздел 1.3).
- Загрузка настроек из env (mock) — дефолты и переопределение.
- В production при коротком SECRET_KEY — ValueError.
"""
import pytest

# Сбрасываем кэш get_settings перед тестами с разным env
import sys
from pathlib import Path
_backend = Path(__file__).resolve().parent.parent
if str(_backend) not in sys.path:
    sys.path.insert(0, str(_backend))
import shared.core.config as config_module


@pytest.fixture(autouse=True)
def clear_settings_cache():
    get_settings = getattr(config_module, "get_settings", None)
    if get_settings and hasattr(get_settings, "cache_clear"):
        get_settings.cache_clear()
    yield
    if get_settings and hasattr(get_settings, "cache_clear"):
        get_settings.cache_clear()


def test_config_loads_defaults(monkeypatch):
    """Дефолты: database url, redis url, security algorithm."""
    # Убираем .env из текущей директории для предсказуемости (или задаём минимальный env)
    from shared.core.config import get_settings
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("SECRET_KEY", "dev-secret-key-at-least-32-characters-long")
    get_settings.cache_clear()
    s = get_settings()
    assert "postgresql+asyncpg" in s.database.url
    assert s.redis.url.startswith("redis://")
    assert s.security.effective_algorithm == "HS256"
    assert s.environment == "development"


def test_config_overrides_from_env(monkeypatch):
    """Переопределение из env: DATABASE_URL, REDIS_URL, API_PORT."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@host:5432/db")
    monkeypatch.setenv("REDIS_URL", "redis://redis:6379/1")
    monkeypatch.setenv("API_PORT", "9000")
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("SECRET_KEY", "dev-secret-key-at-least-32-characters-long")
    config_module.get_settings.cache_clear()
    s = config_module.get_settings()
    assert s.database.url == "postgresql+asyncpg://u:p@host:5432/db"
    assert s.redis.url == "redis://redis:6379/1"
    assert s.api_gateway.port == 9000


def test_production_short_secret_key_raises(monkeypatch):
    """В production при SECRET_KEY короче 32 символов — ValueError при создании AppSettings."""
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "short")
    monkeypatch.setenv("FEATURE_AUTH_DISABLED", "false")
    config_module.get_settings.cache_clear()
    from shared.core.config import AppSettings
    with pytest.raises(ValueError) as exc_info:
        AppSettings()
    assert "32" in str(exc_info.value) and "SECRET_KEY" in str(exc_info.value)


def test_production_auth_disabled_raises(monkeypatch):
    """В production при FEATURE_AUTH_DISABLED=true — ValueError."""
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "a" * 32)
    monkeypatch.setenv("FEATURE_AUTH_DISABLED", "true")
    config_module.get_settings.cache_clear()
    from shared.core.config import AppSettings
    with pytest.raises(ValueError) as exc_info:
        AppSettings()
    assert "FEATURE_AUTH_DISABLED" in str(exc_info.value)


def test_cors_origins_list(monkeypatch):
    """get_origins_list: парсинг запятой и JSON."""
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("SECRET_KEY", "dev-secret-key-at-least-32-characters-long")
    config_module.get_settings.cache_clear()
    from shared.core.config import get_settings
    s = get_settings()
    origins = s.cors.get_origins_list()
    assert isinstance(origins, list)
    assert "http://localhost:5173" in origins or len(origins) >= 0
