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


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    name: str | None
    role: str
    is_active: bool


class UpdateMeRequest(BaseModel):
    name: str | None = None
    preferences: dict | None = None  # theme, language, agent_defaults
