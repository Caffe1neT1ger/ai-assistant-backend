"""
Named constants (no magic numbers).
ТЗ п.8: лимит сессий; 6.4: ограничение system_prompt.
"""

# Лимит сессий на пользователя (ТЗ п.8)
MAX_SESSIONS_PER_USER: int = 50

# Максимальная длина system_prompt для сессии (6.4)
MAX_SYSTEM_PROMPT_LENGTH: int = 500
