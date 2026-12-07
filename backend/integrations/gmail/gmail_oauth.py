from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import requests
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from backend.config import Settings, get_settings

GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"
IDENTITY_SCOPES = ("openid", "email")
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"


class GmailOAuthError(RuntimeError):
    pass


def gmail_is_configured(settings: Settings | None = None) -> bool:
    config = settings or get_settings()
    if not all(
        (
            config.gmail_client_id,
            config.gmail_client_secret,
            config.gmail_redirect_uri,
            config.gmail_token_encryption_key,
            config.jwt_secret_key,
        )
    ):
        return False
    try:
        _encryption_key(config)
    except GmailOAuthError:
        return False
    return True


def create_oauth_state(user_id: str, nonce: str, expires_at: datetime, settings: Settings | None = None) -> str:
    config = settings or get_settings()
    if not config.jwt_secret_key:
        raise GmailOAuthError("Gmail OAuth state signing is not configured.")
    payload = {
        "sub": user_id,
        "nonce": nonce,
        "exp": int(expires_at.timestamp()),
    }
    encoded_payload = _b64url(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    signature = hmac.new(
        _state_signing_key(config),
        encoded_payload.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{encoded_payload}.{_b64url(signature)}"


def read_oauth_state(state: str, settings: Settings | None = None) -> dict[str, Any]:
    config = settings or get_settings()
    if not config.jwt_secret_key:
        raise GmailOAuthError("Gmail OAuth state signing is not configured.")
    try:
        encoded_payload, encoded_signature = state.split(".", 1)
        expected_signature = hmac.new(
            _state_signing_key(config),
            encoded_payload.encode("ascii"),
            hashlib.sha256,
        ).digest()
        if not hmac.compare_digest(expected_signature, _b64url_decode(encoded_signature)):
            raise GmailOAuthError("The Gmail authorization state is invalid.")
        payload = json.loads(_b64url_decode(encoded_payload))
        if not isinstance(payload, dict) or int(payload.get("exp", 0)) <= int(datetime.now(timezone.utc).timestamp()):
            raise GmailOAuthError("The Gmail authorization state has expired.")
        if not all(isinstance(payload.get(key), str) and payload[key] for key in ("sub", "nonce")):
            raise GmailOAuthError("The Gmail authorization state is invalid.")
        return payload
    except GmailOAuthError:
        raise
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        raise GmailOAuthError("The Gmail authorization state is invalid.") from exc


def authorization_url(state: str, settings: Settings | None = None) -> str:
    config = settings or get_settings()
    if not gmail_is_configured(config):
        raise GmailOAuthError("Gmail integration is not configured on the server.")
    query = urlencode(
        {
            "client_id": config.gmail_client_id,
            "redirect_uri": config.gmail_redirect_uri,
            "response_type": "code",
            "scope": " ".join((*IDENTITY_SCOPES, GMAIL_SEND_SCOPE)),
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
            "state": state,
        }
    )
    return f"{AUTHORIZE_URL}?{query}"


def exchange_authorization_code(code: str, settings: Settings | None = None) -> dict:
    config = settings or get_settings()
    if not gmail_is_configured(config):
        raise GmailOAuthError("Gmail integration is not configured on the server.")
    try:
        response = requests.post(
            TOKEN_URL,
            data={
                "code": code,
                "client_id": config.gmail_client_id,
                "client_secret": config.gmail_client_secret,
                "redirect_uri": config.gmail_redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=(4, 20),
        )
        response.raise_for_status()
        token_data = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise GmailOAuthError("Google could not complete Gmail authorization.") from exc
    if not isinstance(token_data, dict) or not token_data.get("access_token"):
        raise GmailOAuthError("Google returned an invalid Gmail authorization response.")
    granted_scopes = set(str(token_data.get("scope") or "").split())
    if granted_scopes and GMAIL_SEND_SCOPE not in granted_scopes:
        raise GmailOAuthError("Gmail send permission was not granted.")
    return token_data


def verified_google_email(access_token: str) -> str:
    try:
        response = requests.get(
            USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=(4, 15),
        )
        response.raise_for_status()
        identity = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise GmailOAuthError("Google could not verify the connected Gmail address.") from exc
    email = identity.get("email") if isinstance(identity, dict) else None
    if not isinstance(email, str) or not email or identity.get("email_verified") is not True:
        raise GmailOAuthError("Google did not verify the connected email address.")
    return email.strip().lower()


def revoke_google_token(encrypted_token: str, user_id: str) -> bool:
    try:
        token = decrypt_refresh_token(encrypted_token, user_id)
        response = requests.post(REVOKE_URL, data={"token": token}, timeout=(4, 10))
        if response.status_code in {200, 400}:
            return True
        logging.getLogger(__name__).warning(
            "Gmail token revocation was not confirmed (HTTP %s).",
            response.status_code,
        )
        return False
    except (GmailOAuthError, requests.RequestException) as exc:
        logging.getLogger(__name__).warning("Gmail token revocation was not confirmed (%s).", type(exc).__name__)
        return False


def encrypt_refresh_token(token: str, user_id: str, settings: Settings | None = None) -> str:
    key = _encryption_key(settings)
    nonce = secrets.token_bytes(12)
    associated_data = f"jobsdeck:gmail:refresh:{user_id}".encode("utf-8")
    ciphertext = AESGCM(key).encrypt(nonce, token.encode("utf-8"), associated_data)
    return _b64url(nonce + ciphertext)


def decrypt_refresh_token(encrypted_token: str, user_id: str, settings: Settings | None = None) -> str:
    key = _encryption_key(settings)
    try:
        payload = _b64url_decode(encrypted_token)
        nonce, ciphertext = payload[:12], payload[12:]
        associated_data = f"jobsdeck:gmail:refresh:{user_id}".encode("utf-8")
        return AESGCM(key).decrypt(nonce, ciphertext, associated_data).decode("utf-8")
    except (binascii.Error, InvalidTag, ValueError, UnicodeDecodeError) as exc:
        raise GmailOAuthError("The stored Gmail credential could not be decrypted.") from exc


def _encryption_key(settings: Settings | None) -> bytes:
    config = settings or get_settings()
    encoded_key = config.gmail_token_encryption_key
    if not encoded_key:
        raise GmailOAuthError("Gmail token encryption is not configured.")
    try:
        key = _b64url_decode(encoded_key)
    except (binascii.Error, ValueError, TypeError) as exc:
        raise GmailOAuthError("The Gmail token encryption key is invalid.") from exc
    if len(key) != 32:
        raise GmailOAuthError("The Gmail token encryption key must decode to 32 bytes.")
    return key


def state_expiry() -> datetime:
    return datetime.now(timezone.utc) + timedelta(minutes=10)


def nonce_hash(nonce: str) -> str:
    return hashlib.sha256(nonce.encode("utf-8")).hexdigest()


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _b64url_decode(value: str) -> bytes:
    return base64.b64decode(
        value + "=" * (-len(value) % 4),
        altchars=b"-_",
        validate=True,
    )


def _state_signing_key(settings: Settings) -> bytes:
    return hmac.new(
        settings.jwt_secret_key.encode("utf-8"),
        b"jobsdeck:gmail-oauth-state:v1",
        hashlib.sha256,
    ).digest()
