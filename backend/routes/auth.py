import asyncio
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status

from backend.config import get_settings
from backend.database import DuplicateRecordError, get_database
from backend.integrations.google_identity import (
    GoogleIdentityUnavailableError,
    GoogleIdentityVerificationError,
    VerifiedGoogleIdentity,
    verify_google_identity,
)
from backend.models.user import GoogleSignInRequest, TokenResponse, UserCreate, UserLogin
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


async def _link_google_identity(user_document: dict, identity: VerifiedGoogleIdentity) -> dict:
    linked_subject = user_document.get("googleSub")
    if linked_subject and linked_subject != identity.subject:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email address is linked to a different Google account.",
        )
    if not linked_subject:
        now = datetime.now(timezone.utc)
        await get_database().users.update_one(
            {"_id": user_document["_id"]},
            {"$set": {"googleSub": identity.subject, "updatedAt": now}},
        )
        user_document["googleSub"] = identity.subject
        user_document["updatedAt"] = now
    return user_document


async def _get_or_create_google_user(identity: VerifiedGoogleIdentity) -> dict:
    db = get_database()
    email = str(identity.email).strip().lower()
    user_document = await db.users.find_one({"googleSub": identity.subject})
    if user_document:
        return user_document

    user_document = await db.users.find_one({"email": email})
    if user_document:
        return await _link_google_identity(user_document, identity)

    now = datetime.now(timezone.utc)
    user_document = {
        "name": (identity.name or email.split("@", 1)[0]).strip()[:100] or "Google user",
        "email": email,
        "googleSub": identity.subject,
        "isPaid": True,
        "preferences": None,
        "resume": None,
        "usage": {"dailyCount": 0, "lastReset": date.today().isoformat()},
        "createdAt": now,
        "updatedAt": now,
    }
    try:
        result = await db.users.insert_one(user_document)
    except DuplicateRecordError:
        user_document = await db.users.find_one({"email": email})
        if not user_document:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A matching account was created concurrently. Please try again.",
            )
        return await _link_google_identity(user_document, identity)

    user_document["_id"] = result.inserted_id
    return user_document


@router.post("/google", response_model=TokenResponse)
async def google_sign_in(payload: GoogleSignInRequest) -> TokenResponse:
    client_id = get_settings().google_client_id
    if not client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google sign-in is not configured on the server.",
        )

    try:
        identity = await asyncio.to_thread(
            verify_google_identity,
            payload.credential,
            client_id,
        )
    except GoogleIdentityVerificationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google sign-in could not be verified.",
        ) from exc
    except GoogleIdentityUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google sign-in verification is temporarily unavailable.",
        ) from exc

    user_document = await _get_or_create_google_user(identity)
    await sync_usage_if_needed(user_document)
    return _token_response(user_document)


@router.get("/me")
async def me(current_user: dict = Depends(get_current_user)) -> dict:
    await sync_usage_if_needed(current_user)
    return {"user": build_public_user(current_user).model_dump(by_alias=True)}
