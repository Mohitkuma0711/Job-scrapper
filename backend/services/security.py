from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext

from backend.config import get_settings
from backend.database import get_database
from backend.models.user import UsageSnapshot, UserPublic

bearer_scheme = HTTPBearer(auto_error=False)
password_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


def _unauthorized_exception() -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")


def hash_password(password: str) -> str:
    return password_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return password_context.verify(password, password_hash)


def create_access_token(user_document: dict) -> str:
    settings = get_settings()
    if not settings.jwt_secret_key:
        raise HTTPException(status_code=503, detail="JWT_SECRET_KEY is not configured.")

    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    return jwt.encode(
        {"sub": str(user_document["_id"]), "exp": expires_at},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def ensure_usage_snapshot(user_document: dict) -> dict:
    usage = user_document.get("usage") or UsageSnapshot().model_dump(by_alias=True)
    today = date.today().isoformat()

    if usage.get("lastReset") != today:
        usage = {"dailyCount": 0, "lastReset": today}

    return usage


async def sync_usage_if_needed(user_document: dict) -> dict:
    usage = ensure_usage_snapshot(user_document)
    if usage != user_document.get("usage"):
        await get_database().users.update_one(
            {"_id": user_document["_id"]},
            {"$set": {"usage": usage, "updatedAt": datetime.utcnow()}},
        )
        user_document["usage"] = usage

    return usage


def _iso(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc).isoformat()
    return str(value)


def build_public_user(user_document: dict) -> UserPublic:
    usage = ensure_usage_snapshot(user_document)
    resume = user_document.get("resume") or {}
    payload = {
        "id": str(user_document["_id"]),
        "name": user_document["name"],
        "email": user_document["email"],
        "isPaid": True,
        "planName": "All Access",
        "preferences": user_document.get("preferences"),
        "hasResume": bool(resume.get("text")),
        "usage": usage,
        "createdAt": _iso(user_document.get("createdAt")),
    }
    return UserPublic.model_validate(payload)


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> dict:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized_exception()

    settings = get_settings()
    if not settings.jwt_secret_key:
        raise HTTPException(status_code=503, detail="JWT_SECRET_KEY is not configured.")

    try:
        claims = jwt.decode(
            credentials.credentials,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        user_id = claims.get("sub")
    except JWTError:
        raise _unauthorized_exception()

    if not user_id:
        raise _unauthorized_exception()

    user_document = await get_database().users.find_one({"_id": user_id})
    if not user_document:
        raise _unauthorized_exception()

    return user_document
