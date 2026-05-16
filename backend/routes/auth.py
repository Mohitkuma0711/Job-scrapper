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


@router.post("/signup", response_model=TokenResponse)
async def signup(payload: UserCreate) -> TokenResponse:
    db = get_database()

    user_document = {
        "name": payload.name.strip(),
        "email": payload.email.lower(),
        "hashedPassword": hash_password(payload.password),
        "isPaid": True,
        "preferences": None,
        "resume": None,
        "usage": {"dailyCount": 0, "lastReset": date.today().isoformat()},
        "createdAt": datetime.utcnow(),
        "updatedAt": datetime.utcnow(),
    }

    try:
        result = await db.users.insert_one(user_document)
    except DuplicateRecordError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account already exists for this email.")

    created_user = await db.users.find_one({"_id": result.inserted_id})
    token = create_access_token(str(result.inserted_id))
    return TokenResponse(accessToken=token, tokenType="bearer", user=build_public_user(created_user))


@router.post("/login", response_model=TokenResponse)
async def login(payload: UserLogin) -> TokenResponse:
    db = get_database()
    user_document = await db.users.find_one({"email": payload.email.lower()})

    if not user_document or not verify_password(payload.password, user_document["hashedPassword"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    await sync_usage_if_needed(user_document)
    token = create_access_token(str(user_document["_id"]))
    return TokenResponse(accessToken=token, tokenType="bearer", user=build_public_user(user_document))


@router.get("/me")
async def me(current_user: dict = Depends(get_current_user)) -> dict:
    await sync_usage_if_needed(current_user)
    return {"user": build_public_user(current_user).model_dump(by_alias=True)}
