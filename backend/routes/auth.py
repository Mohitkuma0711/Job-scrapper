from fastapi import APIRouter, Depends

from backend.services.security import build_public_user, get_current_user, sync_usage_if_needed

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/me")
async def me(current_user: dict = Depends(get_current_user)) -> dict:
    await sync_usage_if_needed(current_user)
    return {"user": build_public_user(current_user).model_dump(by_alias=True)}
