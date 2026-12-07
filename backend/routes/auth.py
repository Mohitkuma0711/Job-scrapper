from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, status

from backend.database import DuplicateRecordError, get_database
from backend.models.user import TokenResponse, UserCreate, UserLogin
from backend.services.security import (
    build_public_user,
    create_access_token,
    get_current_user,
    hash_password,
    sync_usage_if_needed,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _token_response(user_document: dict) -> TokenResponse:
    return TokenResponse(
        accessToken=create_access_token(user_document),
        user=build_public_user(user_document),
    )


@router.post("/signup", response_model=TokenResponse)
async def signup(payload: UserCreate) -> TokenResponse:
    email = str(payload.email).strip().lower()
    now = datetime.utcnow()
    user_document = {
        "name": payload.name.strip(),
        "email": email,
        "hashedPassword": hash_password(payload.password),
        "isPaid": True,
        "preferences": None,
        "resume": None,
        "usage": {"dailyCount": 0, "lastReset": date.today().isoformat()},
        "createdAt": now,
        "updatedAt": now,
    }

    try:
        result = await get_database().users.insert_one(user_document)
    except DuplicateRecordError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    user_document["_id"] = result.inserted_id
    return _token_response(user_document)


@router.post("/login", response_model=TokenResponse)
async def login(payload: UserLogin) -> TokenResponse:
    email = str(payload.email).strip().lower()
    user_document = await get_database().users.find_one({"email": email})

    if not user_document or not user_document.get("hashedPassword"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is incorrect.",
        )

    if not verify_password(payload.password, user_document["hashedPassword"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is incorrect.",
        )

    await sync_usage_if_needed(user_document)
    return _token_response(user_document)


@router.get("/me")
async def me(current_user: dict = Depends(get_current_user)) -> dict:
    await sync_usage_if_needed(current_user)
    return {"user": build_public_user(current_user).model_dump(by_alias=True)}
