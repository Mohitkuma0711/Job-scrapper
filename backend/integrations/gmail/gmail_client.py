from __future__ import annotations

import base64
import logging
import time
from email.message import EmailMessage
from email.utils import formataddr
from typing import Optional

import requests

from backend.config import get_settings
from backend.integrations.gmail.gmail_oauth import (
    TOKEN_URL,
    GmailOAuthError,
    decrypt_refresh_token,
)

logger = logging.getLogger(__name__)
GMAIL_SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"


class GmailAuthorizationError(RuntimeError):
    pass


class GmailDeliveryError(RuntimeError):
    def __init__(self, message: str, *, retry_safe: bool, unknown: bool = False):
        super().__init__(message)
        self.retry_safe = retry_safe
        self.unknown = unknown


def send_gmail_message(
    user_id: str,
    connection: dict,
    subject: str,
    text_body: str,
    html_body: str,
    idempotency_key: str,
) -> str:
    email_address = connection.get("email")
    encrypted_refresh_token = connection.get("refreshTokenEncrypted")
    if not email_address or not encrypted_refresh_token:
        raise GmailAuthorizationError("The Gmail connection is incomplete.")

    access_token = _refresh_access_token(user_id, encrypted_refresh_token)
    message = _build_message(email_address, subject, text_body, html_body, idempotency_key)

    for attempt in range(3):
        try:
            response = requests.post(
                GMAIL_SEND_URL,
                headers={"Authorization": f"Bearer {access_token}"},
                json={"raw": base64.urlsafe_b64encode(message.as_bytes()).decode("ascii").rstrip("=")},
                timeout=(4, 20),
            )
        except requests.RequestException as exc:
            logger.warning("Gmail send response was not received (%s).", type(exc).__name__)
            raise GmailDeliveryError(
                "Gmail delivery could not be verified; retry is disabled to avoid a duplicate message.",
                retry_safe=False,
                unknown=True,
            ) from exc

        if response.status_code == 401:
            if attempt == 0:
                access_token = _refresh_access_token(user_id, encrypted_refresh_token)
                continue
            raise GmailAuthorizationError("Google rejected the Gmail authorization.")
        if response.status_code == 429:
            if attempt < 2:
                time.sleep(_retry_delay(response.headers.get("Retry-After")))
                continue
            raise GmailDeliveryError("Gmail rate-limited the message; it is safe to retry later.", retry_safe=True)
        if response.status_code == 403 and _is_rate_limited(response):
            if attempt < 2:
                time.sleep(_retry_delay(response.headers.get("Retry-After")))
                continue
            raise GmailDeliveryError("Gmail rate-limited the message; it is safe to retry later.", retry_safe=True)
        if response.status_code >= 500:
            logger.warning("Gmail returned an ambiguous server error (HTTP %s).", response.status_code)
            raise GmailDeliveryError(
                "Gmail did not confirm delivery; retry is disabled to avoid a duplicate message.",
                retry_safe=False,
                unknown=True,
            )
        if response.status_code >= 400:
            logger.warning("Gmail rejected a confirmation message (HTTP %s).", response.status_code)
            raise GmailDeliveryError("Gmail rejected the confirmation message.", retry_safe=False)

        try:
            response_payload = response.json()
            message_id = response_payload.get("id")
        except (ValueError, AttributeError) as exc:
            raise GmailDeliveryError(
                "Gmail accepted the request without a verifiable message ID.",
                retry_safe=False,
                unknown=True,
            ) from exc
        if not isinstance(message_id, str) or not message_id:
            raise GmailDeliveryError(
                "Gmail accepted the request without a verifiable message ID.",
                retry_safe=False,
                unknown=True,
            )
        return message_id

    raise GmailDeliveryError("Gmail rate-limited the message; it is safe to retry later.", retry_safe=True)


def _refresh_access_token(user_id: str, encrypted_refresh_token: str) -> str:
    settings = get_settings()
    if not settings.gmail_client_id or not settings.gmail_client_secret:
        raise GmailAuthorizationError("Gmail OAuth is not configured.")
    try:
        refresh_token = decrypt_refresh_token(encrypted_refresh_token, user_id)
    except GmailOAuthError as exc:
        raise GmailAuthorizationError("The Gmail authorization needs to be reconnected.") from exc
    try:
        response = requests.post(
            TOKEN_URL,
            data={
                "client_id": settings.gmail_client_id,
                "client_secret": settings.gmail_client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
            timeout=(4, 20),
        )
        if response.status_code >= 400:
            try:
                error_code = response.json().get("error")
            except (ValueError, AttributeError):
                error_code = None
            if error_code == "invalid_grant":
                raise GmailAuthorizationError("The Gmail authorization expired or was revoked.")
            raise GmailDeliveryError("Google temporarily rejected Gmail authorization.", retry_safe=True)
        access_token = response.json().get("access_token")
    except GmailAuthorizationError:
        raise
    except requests.RequestException as exc:
        raise GmailDeliveryError("Google authorization is temporarily unavailable.", retry_safe=True) from exc
    except (ValueError, AttributeError) as exc:
        raise GmailDeliveryError("Google returned an invalid authorization response.", retry_safe=False) from exc
    if not isinstance(access_token, str) or not access_token:
        raise GmailAuthorizationError("Google did not issue a Gmail access token.")
    return access_token


def _build_message(
    email_address: str,
    subject: str,
    text_body: str,
    html_body: str,
    idempotency_key: str,
) -> EmailMessage:
    message = EmailMessage()
    message["To"] = email_address
    message["From"] = formataddr(("JobsDeck", email_address))
    message["Subject"] = " ".join(subject.replace("\r", " ").replace("\n", " ").split())[:250]
    message["Message-ID"] = f"<{idempotency_key}@jobsdeck.app>"
    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")
    return message


def _retry_delay(value: Optional[str]) -> float:
    try:
        return min(max(float(value or 1), 0.1), 4.0)
    except ValueError:
        return 1.0


def _is_rate_limited(response) -> bool:
    try:
        payload = response.json()
        errors = payload.get("error", {}).get("errors", [])
        reasons = {str(item.get("reason", "")) for item in errors if isinstance(item, dict)}
    except (ValueError, AttributeError):
        return False
    return bool(reasons & {"rateLimitExceeded", "userRateLimitExceeded", "quotaExceeded"})
