# API v1 routers
from fastapi import APIRouter

from app.api.v1 import admin, agents, auth, chat, users

api_router = APIRouter(prefix="/api/v1", tags=["api"])

api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(chat.router, prefix="/chat", tags=["chat"])
api_router.include_router(agents.router, prefix="/agents", tags=["agents"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(admin.router, prefix="/admin", tags=["admin"])
