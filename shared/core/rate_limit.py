"""
Rate limiting через Redis (3.4, 2.1).
При превышении — 429, заголовок Retry-After, тело по 3.1.
"""
import time
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from shared.core.config import get_settings

_settings = get_settings()
_redis_client = None


def _get_redis():
    global _redis_client
    if _redis_client is not None:
        return _redis_client
    if not getattr(_settings.rate_limit, "rate_limit_enabled", True):
        return None
    try:
        import redis.asyncio as redis_async
        _redis_client = redis_async.from_url(_settings.redis.url, decode_responses=True)
        return _redis_client
    except Exception:
        return None


async def rate_limit_middleware(request: Request, call_next: Callable) -> Response:
    """Middleware: лимит запросов в минуту по ключу (IP или user_id при наличии)."""
    if not getattr(_settings.rate_limit, "rate_limit_enabled", True):
        return await call_next(request)
    redis = _get_redis()
    if redis is None:
        return await call_next(request)

    path = request.url.path or ""
    # Базовый лимит по типу эндпоинта: auth / admin / остальное.
    if path.startswith("/api/v1/auth"):
        base_limit = getattr(_settings.rate_limit, "rate_limit_guest", 10) or 10
    elif path.startswith("/api/v1/admin"):
        base_limit = getattr(_settings.rate_limit, "rate_limit_admin", 200) or 200
    else:
        base_limit = getattr(_settings.rate_limit, "rate_limit_user", 60) or 60

    key = f"rl:{request.client.host if request.client else 'unknown'}:{path.split('/',3)[2] if path.startswith('/api') else 'misc'}"
    limit = base_limit
    window = 60  # 1 минута
    try:
        pipe = redis.pipeline()
        now = int(time.time())
        window_key = f"{key}:{now // window}"
        pipe.incr(window_key)
        pipe.expire(window_key, window * 2)
        results = await pipe.execute()
        count = results[0] or 0
        if count > limit:
            retry_after = window - (now % window)
            return Response(
                content='{"error":"RATE_LIMIT_EXCEEDED","message":"Rate limit exceeded","retry_after":%s}' % retry_after,
                status_code=429,
                media_type="application/json",
                headers={"Retry-After": str(retry_after)},
            )
    except Exception:
        pass  # при ошибке Redis пропускаем запрос
    return await call_next(request)
