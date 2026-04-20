"""
Точка входа FastAPI (раздел 3).
Роутеры: /api/v1/auth, chat, agents, users, admin.
Health, CORS, обработка ошибок, rate limit по 3.1 и 2.1, Prometheus-метрики /metrics.
"""
import logging
import subprocess
import sys
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, make_asgi_app

from app.api.v1 import api_router
from app.domain.exceptions import (
    AgentNotFoundError,
    AgentNoServiceUrlError,
    InternalAgentUnavailableError,
    InternalSecretNotConfiguredError,
    SessionNotFoundError,
)
from shared.core.config import get_settings
from shared.core.database import async_session_factory
from shared.core.agents_loader import sync_agents_to_db, _config_dir
from shared.core.seed import seed_admin
from shared.core.logging_config import configure_logging, request_id_ctx

logger = logging.getLogger(__name__)
settings = get_settings()

configure_logging(log_format=settings.log_format, log_level=settings.log_level)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Старт: миграции БД, сидинг админа (идемпотентно), синхронизация агентов из config в БД (7.2)."""
    logger.info("Application startup: running migrations and seed...")
    # Применяем миграции (в т.ч. 008 — mfa_enabled/mfa_secret), иначе логин даёт 500
    app_dir = Path(__file__).resolve().parent.parent
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(app_dir),
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0:
            logger.warning(
                "Alembic upgrade head failed (code=%s): stdout=%s stderr=%s",
                proc.returncode,
                proc.stdout or "",
                proc.stderr or "",
            )
        else:
            logger.info("Alembic migrations applied")
    except Exception as e:
        logger.warning("Migrations on startup failed: %s", e)
    try:
        async with async_session_factory() as db:
            await seed_admin(db)
    except Exception as e:
        logger.warning("Seed admin on startup failed: %s", e)
    try:
        async with async_session_factory() as db:
            await sync_agents_to_db(db, config_dir=_config_dir())
    except Exception as e:
        logger.warning("Agents sync on startup failed: %s", e)
    yield
    # shutdown: nothing


OPENAPI_TAGS = [
    {"name": "auth", "description": "Аутентификация: регистрация, вход, обновление токена, выход."},
    {"name": "chat", "description": "Чат: сессии, сообщения, потоковая выдача, настройки сессии."},
    {"name": "agents", "description": "Агенты: список по роли, детали, health, список моделей (llm/rag)."},
    {"name": "users", "description": "Пользователи: профиль, обновление данных."},
    {"name": "admin", "description": "Админ-панель: CRUD агентов и правил маршрутизации (только admin/super_admin)."},
]

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "**API Gateway** единой точки входа. "
        "Аутентификация (JWT), чат-сессии и сообщения, список агентов и вызов Master Agent. "
        "Документация по разделам: auth, chat, agents, users, admin. "
        "Swagger UI: `/docs`, ReDoc: `/redoc`."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    openapi_tags=OPENAPI_TAGS,
    lifespan=lifespan,
)


# Prometheus metrics: HTTP requests count and latency
REQUEST_COUNT = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status_code"],
)
REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
)

# CORS (3.2, 2.1)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors.get_origins_list(),
    allow_credentials=settings.cors.allow_credentials,
    allow_methods=settings.cors.allow_methods or ["GET", "POST", "PUT", "DELETE", "PATCH"],
    allow_headers=settings.cors.allow_headers or ["Authorization", "Content-Type", "X-Request-ID"],
)

app.include_router(api_router)


# Формат ошибки по 3.1
def error_response(status_code: int, error: str, message: str, details: dict | None = None) -> JSONResponse:
    body: dict[str, Any] = {"error": error, "message": message}
    if details is not None:
        body["details"] = details
    return JSONResponse(status_code=status_code, content=body)


@app.exception_handler(SessionNotFoundError)
async def session_not_found_domain(request: Request, exc: SessionNotFoundError) -> JSONResponse:
    return error_response(status.HTTP_404_NOT_FOUND, "NOT_FOUND", exc.message)


@app.exception_handler(InternalAgentUnavailableError)
async def internal_agent_unavailable(request: Request, exc: InternalAgentUnavailableError) -> JSONResponse:
    logger.warning("Internal agent unavailable: %s", exc.message)
    return error_response(status.HTTP_503_SERVICE_UNAVAILABLE, "SERVICE_UNAVAILABLE", exc.message)


@app.exception_handler(InternalSecretNotConfiguredError)
async def internal_secret_missing(request: Request, exc: InternalSecretNotConfiguredError) -> JSONResponse:
    logger.error("INTERNAL_SERVICE_SECRET not configured: %s", exc.message)
    return error_response(status.HTTP_503_SERVICE_UNAVAILABLE, "SERVICE_UNAVAILABLE", exc.message)


@app.exception_handler(AgentNotFoundError)
async def agent_not_found_domain(request: Request, exc: AgentNotFoundError) -> JSONResponse:
    return error_response(status.HTTP_404_NOT_FOUND, "NOT_FOUND", exc.message)


@app.exception_handler(AgentNoServiceUrlError)
async def agent_no_service_url(request: Request, exc: AgentNoServiceUrlError) -> JSONResponse:
    return error_response(status.HTTP_502_BAD_GATEWAY, "BAD_GATEWAY", exc.message)


@app.exception_handler(404)
async def not_found_handler(request: Request, exc: Exception) -> JSONResponse:
    return error_response(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Resource not found")


@app.exception_handler(500)
async def internal_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Internal error: %s", exc)
    return error_response(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "INTERNAL_ERROR",
        "Internal server error",
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled exception: %s", exc)
    return error_response(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "INTERNAL_ERROR",
        "Internal server error",
    )


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    """X-Request-ID для трейсинга (3.3); прокидывается в структурированные логи."""
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    token = request_id_ctx.set(request_id)
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        request_id_ctx.reset(token)


@app.middleware("http")
async def prometheus_metrics_middleware(request: Request, call_next):
    """Сбор базовых HTTP-метрик для Prometheus (метод, путь, статус, латентность)."""
    start = time.perf_counter()
    response = await call_next(request)
    duration = time.perf_counter() - start
    path = request.url.path
    method = request.method
    status_code = response.status_code
    try:
        REQUEST_COUNT.labels(method=method, path=path, status_code=str(status_code)).inc()
        REQUEST_LATENCY.labels(method=method, path=path).observe(duration)
    except Exception:
        # Метрики не должны ломать боевой трафик
        pass
    return response


# Rate limit: зависимость или middleware — по 3.4 возвращаем 429 и Retry-After
# Упрощённо: middleware, проверяющий Redis (если RATE_LIMIT_ENABLED). При отсутствии Redis — пропуск.
try:
    from shared.core.rate_limit import rate_limit_middleware
    app.middleware("http")(rate_limit_middleware)
except Exception:
    pass  # rate_limit модуль может быть добавлен ниже


@app.get("/health", status_code=200)
async def health() -> dict:
    """GET /health — 200 и статус (3.1)."""
    return {"status": "ok", "version": settings.app_version}


@app.get("/health/ready", status_code=200)
async def health_ready() -> dict:
    """GET /health/ready — готовность к приёму трафика."""
    return {"status": "ready"}


# Prometheus /metrics endpoint (для scrape Prometheus)
metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)
