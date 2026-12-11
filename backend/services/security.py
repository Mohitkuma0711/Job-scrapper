from __future__ import annotations

import asyncio
from datetime import date, datetime, timezone
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.database import DuplicateRecordError, get_database
from backend.supabase_auth import (
    SupabaseAuthUnavailableError,
    SupabaseTokenError,
    verify_supabase_access_token,
)
from backend.models.user import UsageSnapshot, UserPublic

bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized_exception() -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")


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
            {"$set": {"usage": usage, "updatedAt": datetime.now(timezone.utc)}},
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
        "name": user_document.get("name") or str(user_document.get("email", "")).split("@", 1)[0],
        "email": user_document["email"],
        "isPaid": True,
        "planName": "All Access",
        "preferences": user_document.get("preferences"),
        "hasResume": bool(resume.get("text")),
        "usage": usage,
        "createdAt": _iso(user_document.get("createdAt")),
    }
    return UserPublic.model_validate(payload)


async def _get_or_create_user(claims: dict) -> dict:
    user_id = claims.get("id")
    email = claims.get("email")
    if not isinstance(user_id, str) or not user_id or not isinstance(email, str) or not email.strip():
        raise _unauthorized_exception()

    normalized_email = email.strip().lower()
    metadata = claims.get("user_metadata") if isinstance(claims.get("user_metadata"), dict) else {}
    name = str(metadata.get("name") or claims.get("name") or normalized_email.split("@", 1)[0]).strip()[:100]
    users = get_database().users
    user_document = await users.find_one({"_id": user_id})

    if user_document is None:
        now = datetime.now(timezone.utc)
        user_document = {
            "_id": user_id,
            "name": name or "JobsDeck user",
            "email": normalized_email,
            "isPaid": True,
            "preferences": None,
            "resume": None,
            "usage": {"dailyCount": 0, "lastReset": date.today().isoformat()},
            "createdAt": now,
            "updatedAt": now,
        }
        try:
            await users.insert_one(user_document)
        except DuplicateRecordError as exc:
            existing = await users.find_one({"_id": user_id})
            if existing is None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="This email is already linked to another account.",
                ) from exc
            user_document = existing
        return user_document

    updates = {}
    if user_document.get("email") != normalized_email:
        updates["email"] = normalized_email
    previous_name = str(user_document.get("name") or "")
    if claims.get("name") and (
        not previous_name
        or previous_name == str(user_document.get("email", "")).split("@", 1)[0]
    ):
        updates["name"] = name
    if updates:
        updates["updatedAt"] = datetime.now(timezone.utc)
        try:
            await users.update_one({"_id": user_id}, {"$set": updates})
        except DuplicateRecordError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This email is already linked to another account.",
            ) from exc
        user_document.update(updates)
    return user_document


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> dict:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized_exception()

    try:
        claims = await asyncio.to_thread(verify_supabase_access_token, credentials.credentials)
    except SupabaseTokenError as exc:
        raise _unauthorized_exception() from exc
    except SupabaseAuthUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase authentication is temporarily unavailable.",
        ) from exc
    return await _get_or_create_user(claims)
