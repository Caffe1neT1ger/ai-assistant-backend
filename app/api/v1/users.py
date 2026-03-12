"""Эндпоинты пользователей (4.4, 5.1): GET/PATCH /users/me."""
from fastapi import APIRouter, Depends

from app.api.v1.deps import get_current_user
from app.application.use_cases.users import UpdateMeUseCase
from app.di import get_update_me_use_case
from shared.models.user import User
from shared.schemas.auth import UpdateMeRequest, UserResponse

router = APIRouter()


def _user_to_response(user: User) -> UserResponse:
    return UserResponse(
        id=str(user.id),
        email=user.email,
        name=user.name,
        role=user.role or "user",
        is_active=user.is_active,
        mfa_enabled=user.mfa_enabled,
    )


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """Текущий пользователь (из БД по токену)."""
    return _user_to_response(current_user)


@router.patch("/me", response_model=UserResponse)
async def update_me(
    body: UpdateMeRequest,
    current_user: User = Depends(get_current_user),
    use_case: UpdateMeUseCase = Depends(get_update_me_use_case),
):
    """Обновление name и preferences (5.1)."""
    user = await use_case.execute(current_user=current_user, body=body)
    return _user_to_response(user)
