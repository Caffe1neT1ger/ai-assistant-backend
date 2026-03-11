"""
Единая точка конфигурации: реэкспорт из shared.core.config.
Вся конфигурация задаётся через .env и Pydantic Settings в shared/core/config.py.
"""
from shared.core.config import (
    AppSettings,
    get_settings,
)

__all__ = ["AppSettings", "get_settings"]
