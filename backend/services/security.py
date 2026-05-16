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

# Use PBKDF2 to avoid local bcrypt backend incompatibilities during development.
password_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return password_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return password_context.verify(plain_password, hashed_password)


def create_access_token(user_id: str) -> str:
    settings = get_settings()
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {"sub": user_id, "exp": expires_at}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def _unauthorized_exception() -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")


def ensure_usage_snapshot(user_document: dict) -> dict:
    usage = user_document.get("usage") or UsageSnapshot().model_dump(by_alias=True)
    today = date.today().isoformat()

    if usage.get("lastReset") != today:
        usage = {"dailyCount": 0, "lastReset": today}

    return usage


async def sync_usage_if_needed(user_document: dict) -> dict:
    db = get_database()
    usage = ensure_usage_snapshot(user_document)

    if usage != user_document.get("usage"):
        await db.users.update_one(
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

    try:
        payload = jwt.decode(credentials.credentials, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        subject = payload.get("sub")
        if not subject:
            raise _unauthorized_exception()
    except (JWTError, ValueError):
        raise _unauthorized_exception()

    db = get_database()
    user_document = await db.users.find_one({"_id": subject})
    if not user_document:
        raise _unauthorized_exception()

    return user_document
