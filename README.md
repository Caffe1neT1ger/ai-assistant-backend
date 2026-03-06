# Backend (API Gateway)

FastAPI-приложение: единая точка входа для аутентификации, чата, агентов и админки. Взаимодействует с PostgreSQL, Redis, RabbitMQ и сервисами-агентами по HTTP.

---

## Требования

- Python 3.11+
- PostgreSQL 15+, Redis 7+, RabbitMQ 3.12+ (локально или через Docker)

---

## Установка и переменные окружения

1. Создать виртуальное окружение и установить зависимости:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate   # Windows
   pip install -r requirements.txt
   ```

2. Скопировать пример конфигурации и задать переменные:
   ```bash
   cp .env.example .env
   ```
   Ключевые переменные (подробнее — в `../ai-agent-docs/project-specs/2_НАСТРОЙКА_ОКРУЖЕНИЯ/2.1_ENV_VARS.md` и `../ai-agent-docs/docs/`):
   - `SECRET_KEY` — не менее 32 символов в production
   - `INTERNAL_SERVICE_SECRET` — общий секрет для вызова агентов (X-Internal-Token)
   - `DATABASE_URL` — PostgreSQL (async)
   - `REDIS_URL` — для кэша и rate limiting
   - `API_CORS_ORIGINS` — разрешённые origins для frontend

---

## Запуск

Из корня репозитория:

```bash
# При первом запуске — миграции
alembic upgrade head

# Сервер разработки
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- API и Swagger: http://localhost:8000/docs  
- Health: http://localhost:8000/health  
- Метрики Prometheus: http://localhost:8000/metrics  

При запуске через Docker см. корневой `README.md` и `docker-compose.yml`.

---

## Тесты

- Юнит-тесты (без БД):  
  `python -m pytest tests/ -v -m "not integration" --tb=short`
- Интеграционные (с БД/Redis):  
  `python -m pytest tests/ -v -m integration --tb=short`
- Все тесты:  
  `python -m pytest tests/ -v --tb=short`
- Покрытие и HTML-отчёт: см. [docs/operations/TESTING_AND_DEPLOYMENT_PLAN.md](../ai-agent-docs/docs/operations/TESTING_AND_DEPLOYMENT_PLAN.md), раздел 2.1 (каталог `tests/report/`).

---

## Структура (кратко)

- `app/main.py` — точка входа FastAPI, middleware, health, /metrics  
- `app/api/v1/` — роутеры auth, chat, agents, users, admin  
- `app/application/use_cases/` — сценарии (логин, чат, админка)  
- `app/application/ports/` — интерфейсы репозиториев и вызова агентов  
- `app/infrastructure/` — реализация (БД, HTTP-клиент агентов, загрузка конфигов)  
- `shared/` — общие модули (config, security, database, models, schemas), используются и в backend, и в сервисах при необходимости  

Подробная архитектура: [docs/architecture/ARCHITECTURE_BACKEND.md](../ai-agent-docs/docs/architecture/ARCHITECTURE_BACKEND.md).
