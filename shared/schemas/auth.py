"""Схемы для auth API (3.1, 8.1)."""
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    name: str | None = None
    password: str = Field(..., min_length=8)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    """refresh_token опционален: при использовании HttpOnly cookie бэкенд берёт токен из cookie."""
    refresh_token: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # секунды
    mfa_required: bool = False


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    name: str | None
    role: str
    is_active: bool
    mfa_enabled: bool


class MFASetupResponse(BaseModel):
    """Ответ при инициализации MFA: секрет для привязки в приложении-аутентификаторе."""

    secret: str


class MFAVerifyRequest(BaseModel):
    code: str = Field(..., min_length=4, max_length=12)


class UpdateMeRequest(BaseModel):
    name: str | None = None
    preferences: dict | None = None  # theme, language, agent_defaults
