"""
Аутентификация и авторизация по 8.1 JWT.
Argon2 для паролей; JWT access/refresh; verify_token; get_current_user; require_role.
"""
from datetime import datetime, timedelta, timezone
import secrets
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext

from shared.core.config import get_settings

try:
    import pyotp  # type: ignore[import]
except Exception:  # pragma: no cover - optional dependency fallback
    pyotp = None

# Argon2 по плану 4.1 и ТЗ
pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")

http_bearer = HTTPBearer(auto_error=False)

_settings = get_settings()


def hash_password(password: str) -> str:
    """Хэширование пароля (Argon2)."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str | None) -> bool:
    """Проверка пароля."""
    if not hashed_password:
        return False
    return pwd_context.verify(plain_password, hashed_password)


def generate_mfa_secret() -> str:
    """
    Генерирует секрет для TOTP-MFA.
    Если pyotp недоступен, возвращает случайную hex-строку (для отладки).
    """
    if pyotp is not None:
        return pyotp.random_base32()  # type: ignore[no-any-return]
    return secrets.token_hex(16)


def verify_mfa_code(secret: str | None, code: str | None) -> bool:
    """Проверяет TOTP-код для заданного секрета; при отсутствии pyotp всегда False."""
    if pyotp is None or not secret or not code:
        return False
    try:
        totp = pyotp.TOTP(secret)  # type: ignore[call-arg]
        # Допускаем небольшое окно по времени
        return bool(totp.verify(code, valid_window=1))
    except Exception:
        return False


def create_access_token(
    user_id: str | UUID,
    email: str,
    role: str = "user",
    expires_delta: timedelta | None = None,
) -> str:
    """Access token: sub, email, role, type=access, exp, iat (8.1)."""
    now = datetime.now(timezone.utc)
    exp = now + (
        expires_delta or timedelta(minutes=_settings.security.access_token_expire_minutes)
    )
    to_encode = {
        "sub": str(user_id),
        "email": email,
        "role": role,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(
        to_encode,
        _settings.security.secret_key,
        algorithm=_settings.security.effective_algorithm,
    )


def create_refresh_token(user_id: str | UUID) -> str:
    """Refresh token: sub, type=refresh, exp, iat (8.1)."""
    now = datetime.now(timezone.utc)
    exp = now + timedelta(days=_settings.security.refresh_token_expire_days)
    to_encode = {
        "sub": str(user_id),
        "type": "refresh",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(
        to_encode,
        _settings.security.secret_key,
        algorithm=_settings.security.effective_algorithm,
    )


def verify_token(token: str, require_type: str | None = None) -> dict:
    """
    Проверка JWT; при require_type проверяется type (access/refresh).
    При ошибке — HTTPException 401.
    """
    try:
        payload = jwt.decode(
            token,
            _settings.security.secret_key,
            algorithms=[_settings.security.effective_algorithm],
        )
        token_type = payload.get("type")
        if token_type not in ("access", "refresh"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type",
            )
        if require_type and token_type != require_type:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Expected {require_type} token",
            )
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
        )


def get_current_user_payload(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(http_bearer),
) -> dict:
    """Токен из HttpOnly cookie (access_token) или из заголовка Authorization. Только access."""
    token = request.cookies.get(_settings.security.access_cookie_name)
    if not token and credentials:
        token = credentials.credentials
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    payload = verify_token(token, require_type="access")
    if payload.get("sub") is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
        )
    return payload


# Иерархия ролей для RBAC (8.1): guest < user < admin < super_admin
ROLE_ORDER = {"guest": 0, "user": 1, "admin": 2, "super_admin": 3}


def require_role(required_role: str):
    """Зависимость: текущий пользователь должен иметь роль не ниже required_role; иначе 403."""

    async def _check(
        current_user: dict = Depends(get_current_user_payload),
    ) -> dict:
        user_role = (current_user.get("role") or "guest").lower()
        req = required_role.lower()
        if ROLE_ORDER.get(user_role, -1) < ROLE_ORDER.get(req, 0):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user

    return _check
