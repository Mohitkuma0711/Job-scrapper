from __future__ import annotations

import asyncio
import hmac
import logging
import secrets
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.config import get_settings
from backend.database import get_database
from backend.integrations.gmail.gmail_oauth import (
    GmailOAuthError,
    authorization_url,
    create_oauth_state,
    encrypt_refresh_token,
    exchange_authorization_code,
    gmail_is_configured,
    nonce_hash,
    read_oauth_state,
    revoke_google_token,
    state_expiry,
    verified_google_email,
)
from backend.services.notification_service import dispatch_pending_notifications
from backend.services.security import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["gmail"])


class NotificationPreferencesUpdate(BaseModel):
    enabled: bool = Field(alias="enabled")

    model_config = ConfigDict(populate_by_name=True, extra="forbid")


def _gmail_status(user: dict) -> dict:
    connection = user.get("gmailConnection") or {}
    configured = gmail_is_configured()
    connected = bool(
        configured
        and connection.get("email")
        and connection.get("refreshTokenEncrypted")
        and not connection.get("requiresReauth")
    )
    return {
        "configured": configured,
        "connected": connected,
        "email": connection.get("email"),
        "requiresReauth": bool(connection.get("requiresReauth")),
        "notificationsEnabled": bool(user.get("applicationNotificationsEnabled")),
        "scope": "gmail.send",
    }


@router.get("/integrations/gmail/status")
async def gmail_status(current_user: dict = Depends(get_current_user)) -> dict:
    return _gmail_status(current_user)


@router.post("/integrations/gmail/connect")
async def gmail_connect(current_user: dict = Depends(get_current_user)) -> dict:
    if not gmail_is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Gmail connection is not configured on the server.",
        )
    expiry = state_expiry()
    nonce = secrets.token_urlsafe(32)
    state = create_oauth_state(str(current_user["_id"]), nonce, expiry)
    db = get_database()
    await db.users.update_one(
        {"_id": str(current_user["_id"])},
        {
            "$set": {
                "gmailOAuthStateHash": nonce_hash(nonce),
                "gmailOAuthStateExpiresAt": expiry,
                "updatedAt": datetime.now(timezone.utc),
            }
        },
    )
    return {"authorizationUrl": authorization_url(state)}


@router.get("/integrations/gmail/callback")
async def gmail_callback(
    state: Optional[str] = Query(default=None, max_length=2048),
    code: Optional[str] = Query(default=None, max_length=4096),
    error: Optional[str] = Query(default=None, max_length=128),
):
    if not state or not gmail_is_configured():
        return _frontend_redirect("error", "invalid_state")

    db = get_database()
    try:
        state_payload = read_oauth_state(state)
        user_id = state_payload["sub"]
        user = await db.users.find_one({"_id": user_id})
        stored_hash = (user or {}).get("gmailOAuthStateHash")
        stored_expiry = (user or {}).get("gmailOAuthStateExpiresAt")
        expiry_value = _parse_datetime(stored_expiry)
        if (
            not user
            or not isinstance(stored_hash, str)
            or not hmac.compare_digest(stored_hash, nonce_hash(state_payload["nonce"]))
            or expiry_value is None
            or expiry_value <= datetime.now(timezone.utc)
        ):
            return _frontend_redirect("error", "invalid_state")

        consumed = await db.users.update_one_if(
            {"_id": user_id},
            {"gmailOAuthStateHash": stored_hash},
            {
                "gmailOAuthStateHash": None,
                "gmailOAuthStateExpiresAt": None,
                "updatedAt": datetime.now(timezone.utc),
            },
        )
        if not consumed:
            return _frontend_redirect("error", "invalid_state")
        if error or not code:
            return _frontend_redirect("error", "access_denied")

        tokens = await asyncio.to_thread(exchange_authorization_code, code)
        email = await asyncio.to_thread(verified_google_email, tokens["access_token"])
        refresh_token = tokens.get("refresh_token")
        existing_connection = user.get("gmailConnection") or {}
        if refresh_token:
            encrypted_refresh_token = encrypt_refresh_token(refresh_token, user_id)
        elif str(existing_connection.get("email") or "").casefold() == email.casefold():
            encrypted_refresh_token = existing_connection.get("refreshTokenEncrypted")
        else:
            encrypted_refresh_token = None
        if not encrypted_refresh_token:
            return _frontend_redirect("error", "missing_refresh_token")

        connection = {
            "email": email,
            "refreshTokenEncrypted": encrypted_refresh_token,
            "connectedAt": datetime.now(timezone.utc),
            "requiresReauth": False,
            "scope": "gmail.send",
        }
        await db.users.update_one(
            {"_id": user_id},
            {"$set": {"gmailConnection": connection, "updatedAt": datetime.now(timezone.utc)}},
        )
        user["gmailConnection"] = connection
        if user.get("applicationNotificationsEnabled"):
            await dispatch_pending_notifications(db, user)
    except GmailOAuthError as exc:
        logger.warning("Gmail OAuth callback failed (%s).", type(exc).__name__)
        return _frontend_redirect("error", "authorization_failed")
    except (KeyError, TypeError, ValueError):
        logger.warning("Gmail OAuth callback received an invalid response.")
        return _frontend_redirect("error", "authorization_failed")
    return _frontend_redirect("connected")


@router.delete("/integrations/gmail/disconnect")
async def gmail_disconnect(current_user: dict = Depends(get_current_user)) -> dict:
    db = get_database()
    existing_connection = current_user.get("gmailConnection") or {}
    encrypted_refresh_token = existing_connection.get("refreshTokenEncrypted")
    if encrypted_refresh_token:
        await asyncio.to_thread(
            revoke_google_token,
            encrypted_refresh_token,
            str(current_user["_id"]),
        )
    await db.users.update_one(
        {"_id": str(current_user["_id"])},
        {
            "$set": {
                "gmailConnection": None,
                "applicationNotificationsEnabled": False,
                "updatedAt": datetime.now(timezone.utc),
            }
        },
    )
    return {"gmail": {"configured": gmail_is_configured(), "connected": False, "email": None, "notificationsEnabled": False}}


@router.patch("/settings/notifications")
async def update_notification_preferences(
    payload: NotificationPreferencesUpdate,
    current_user: dict = Depends(get_current_user),
) -> dict:
    connection = current_user.get("gmailConnection") or {}
    if payload.enabled and (
        not gmail_is_configured()
        or not connection.get("email")
        or not connection.get("refreshTokenEncrypted")
        or connection.get("requiresReauth")
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Connect a verified Gmail account before enabling application email notifications.",
        )
    db = get_database()
    await db.users.update_one(
        {"_id": str(current_user["_id"])},
        {
            "$set": {
                "applicationNotificationsEnabled": payload.enabled,
                "updatedAt": datetime.now(timezone.utc),
            }
        },
    )
    current_user["applicationNotificationsEnabled"] = payload.enabled
    if payload.enabled:
        await dispatch_pending_notifications(db, current_user)
    return {"gmail": _gmail_status(current_user)}


def _frontend_redirect(result: str, reason: Optional[str] = None) -> RedirectResponse:
    settings = get_settings()
    query = {"gmail": result}
    if reason:
        query["reason"] = reason
    destination = f"{settings.frontend_base_url.rstrip('/')}/dashboard?{urlencode(query)}"
    return RedirectResponse(destination, status_code=status.HTTP_303_SEE_OTHER)


def _parse_datetime(value) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return None
