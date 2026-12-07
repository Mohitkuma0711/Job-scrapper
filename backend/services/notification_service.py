from __future__ import annotations

import asyncio
import hashlib
import logging
from datetime import datetime, timezone

from backend.config import get_settings
from backend.integrations.gmail.gmail_client import (
    GmailAuthorizationError,
    GmailDeliveryError,
    send_gmail_message,
)
from backend.integrations.gmail.gmail_oauth import gmail_is_configured
from backend.services.email_template_service import render_application_confirmation

logger = logging.getLogger(__name__)
_RETRYABLE_FAILURE_STATES = {"EMAIL_PENDING", "EMAIL_FAILED"}
_MAX_NOTIFICATION_ATTEMPTS = 5


async def record_confirmed_submission(
    db,
    user: dict,
    application: dict,
    *,
    manual: bool = False,
    submission_reference: str | None = None,
) -> dict:
    expected_status = "MANUAL_REQUIRED" if manual else "SUBMITTING"
    now = datetime.now(timezone.utc)
    method = "manual_confirmed" if manual else str(application.get("submissionMethod") or "provider")
    key_material = "|".join(
        (
            str(application["_id"]),
            method,
            str(submission_reference or now.isoformat()),
        )
    )
    notification_key = hashlib.sha256(key_material.encode("utf-8")).hexdigest()
    history = _append_status_history(application, "SUBMITTED", now, "manual_confirmed" if manual else "provider_confirmed")
    updates = {
        "status": "SUBMITTED",
        "appliedAt": now,
        "submissionMethod": method,
        "submissionReference": submission_reference,
        "message": (
            "You confirmed that you completed this application on the employer website. JobsDeck did not submit it."
            if manual
            else "The application provider confirmed successful submission."
        ),
        "statusHistory": history,
        "notificationStatus": "EMAIL_PENDING",
        "notificationIdempotencyKey": notification_key,
        "emailMessageId": None,
        "emailSentAt": None,
        "emailError": None,
        "notificationRetrySafe": True,
        "notificationAttempts": 0,
        "updatedAt": now,
    }
    changed = await db.applications.update_one_if(
        {"_id": str(application["_id"]), "userId": str(user["_id"])},
        {"status": expected_status},
        updates,
    )
    stored = await db.applications.find_one(
        {"_id": str(application["_id"]), "userId": str(user["_id"])}
    )
    if not stored:
        raise RuntimeError("The application disappeared while recording its confirmed submission.")
    if changed:
        await db.jobs.update_one(
            {"_id": str(application.get("jobId")), "userId": str(user["_id"])},
            {"$set": {"applicationStatus": "SUBMITTED", "updatedAt": now}},
        )
        stored = await dispatch_application_notification(db, user, stored)
    return stored


async def dispatch_application_notification(
    db,
    user: dict,
    application: dict,
    *,
    retry: bool = False,
) -> dict:
    if application.get("status") != "SUBMITTED":
        return application

    notification_status = application.get("notificationStatus")
    expected_status = notification_status if retry else "EMAIL_PENDING"
    if expected_status not in _RETRYABLE_FAILURE_STATES or (retry and expected_status == "EMAIL_FAILED" and not application.get("notificationRetrySafe")):
        return application
    if notification_status == "EMAIL_SENT" or notification_status in {"EMAIL_SENDING", "EMAIL_UNKNOWN"}:
        return application

    connection = user.get("gmailConnection") or {}
    if (
        not user.get("applicationNotificationsEnabled")
        or not gmail_is_configured()
        or not connection.get("email")
        or not connection.get("refreshTokenEncrypted")
        or connection.get("requiresReauth")
    ):
        message = "Connect Gmail and enable application notifications to send this confirmation."
        await db.applications.update_one_if(
            {"_id": str(application["_id"]), "userId": str(user["_id"])},
            {"notificationStatus": "EMAIL_PENDING"},
            {"emailError": message, "updatedAt": datetime.now(timezone.utc)},
        )
        return await db.applications.find_one({"_id": str(application["_id"]), "userId": str(user["_id"])})

    if retry and expected_status == "EMAIL_FAILED":
        claim_expected = {"notificationStatus": "EMAIL_FAILED", "notificationRetrySafe": True}
    else:
        claim_expected = {"notificationStatus": "EMAIL_PENDING"}
    attempt_number = int(application.get("notificationAttempts") or 0) + 1
    claimed = await db.applications.update_one_if(
        {"_id": str(application["_id"]), "userId": str(user["_id"])},
        claim_expected,
        {
            "notificationStatus": "EMAIL_SENDING",
            "notificationAttempts": attempt_number,
            "notificationEmail": connection.get("email"),
            "emailError": None,
            "notificationRetrySafe": False,
            "updatedAt": datetime.now(timezone.utc),
        },
    )
    if not claimed:
        return await db.applications.find_one({"_id": str(application["_id"]), "userId": str(user["_id"])})

    subject, text_body, html_body = render_application_confirmation(
        user,
        application,
        manual=application.get("submissionMethod") == "manual_confirmed",
        frontend_url=get_settings().frontend_base_url,
    )
    notification_key = str(application.get("notificationIdempotencyKey") or "")
    try:
        message_id = await asyncio.to_thread(
            send_gmail_message,
            str(user["_id"]),
            connection,
            subject,
            text_body,
            html_body,
            notification_key,
        )
    except GmailAuthorizationError as exc:
        await _mark_gmail_reauthorization_required(db, user)
        await _finish_delivery(
            db,
            application,
            "EMAIL_FAILED",
            str(exc),
            retry_safe=True,
        )
    except GmailDeliveryError as exc:
        failure_state = "EMAIL_UNKNOWN" if exc.unknown else "EMAIL_FAILED"
        await _finish_delivery(
            db,
            application,
            failure_state,
            str(exc),
            retry_safe=exc.retry_safe,
        )
    else:
        await db.applications.update_one_if(
            {"_id": str(application["_id"]), "userId": str(user["_id"])},
            {"notificationStatus": "EMAIL_SENDING"},
            {
                "notificationStatus": "EMAIL_SENT",
                "emailMessageId": message_id,
                "emailSentAt": datetime.now(timezone.utc),
                "emailError": None,
                "notificationRetrySafe": False,
                "updatedAt": datetime.now(timezone.utc),
            },
        )
    return await db.applications.find_one({"_id": str(application["_id"]), "userId": str(user["_id"])})


async def retry_application_notification(db, user: dict, application: dict) -> dict:
    if application.get("status") != "SUBMITTED":
        raise ValueError("Only confirmed submissions can have their email notification retried.")
    if application.get("notificationStatus") not in _RETRYABLE_FAILURE_STATES:
        raise ValueError("This notification is not in a safely retryable state.")
    if application.get("notificationStatus") == "EMAIL_FAILED" and not application.get("notificationRetrySafe"):
        raise ValueError("This email outcome is not safe to retry because delivery may be ambiguous.")
    if int(application.get("notificationAttempts") or 0) >= _MAX_NOTIFICATION_ATTEMPTS:
        raise ValueError("The maximum number of safe email attempts has been reached.")
    return await dispatch_application_notification(db, user, application, retry=True)


async def dispatch_pending_notifications(db, user: dict) -> None:
    applications = await db.applications.find(
        {
            "userId": str(user["_id"]),
            "status": "SUBMITTED",
            "notificationStatus": "EMAIL_PENDING",
        }
    ).to_list(length=200)
    for application in applications:
        await dispatch_application_notification(db, user, application)


async def _finish_delivery(
    db,
    application: dict,
    state: str,
    error: str,
    *,
    retry_safe: bool,
) -> None:
    attempts = int(application.get("notificationAttempts") or 0)
    if retry_safe and attempts >= _MAX_NOTIFICATION_ATTEMPTS:
        retry_safe = False
        error = "The maximum number of safe email attempts has been reached."
    await db.applications.update_one_if(
        {"_id": str(application["_id"]), "userId": str(application["userId"])},
        {"notificationStatus": "EMAIL_SENDING"},
        {
            "notificationStatus": state,
            "emailError": error[:500],
            "notificationRetrySafe": retry_safe,
            "updatedAt": datetime.now(timezone.utc),
        },
    )


async def _mark_gmail_reauthorization_required(db, user: dict) -> None:
    connection = dict(user.get("gmailConnection") or {})
    connection["requiresReauth"] = True
    await db.users.update_one(
        {"_id": str(user["_id"])},
        {"$set": {"gmailConnection": connection, "updatedAt": datetime.now(timezone.utc)}},
    )


def _append_status_history(application: dict, next_status: str, now: datetime, event: str) -> list[dict]:
    existing = application.get("statusHistory", [])
    history = list(existing) if isinstance(existing, list) and all(isinstance(item, dict) for item in existing) else []
    history.append({"status": next_status, "at": now.isoformat(), "event": event})
    return history[-50:]
