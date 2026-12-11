"""Server-side verification for Supabase Auth access tokens."""

from __future__ import annotations

from typing import Any

import requests

from backend.config import get_settings


class SupabaseTokenError(RuntimeError):
    """Raised when a bearer token is missing, invalid, or expired."""


class SupabaseAuthUnavailableError(RuntimeError):
    """Raised when the Supabase Auth API cannot be reached."""


def verify_supabase_access_token(token: str) -> dict[str, Any]:
    """Ask Supabase Auth to validate a user access token and return its user."""
    settings = get_settings()
    base_url = (settings.supabase_url or "").rstrip("/")
    service_key = settings.supabase_service_role_key
    if not base_url or not service_key:
        raise SupabaseAuthUnavailableError(
            "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required for Supabase authentication."
        )

    try:
        response = requests.get(
            f"{base_url}/auth/v1/user",
            headers={"apikey": service_key, "Authorization": f"Bearer {token}"},
            timeout=10,
        )
    except requests.RequestException as exc:
        raise SupabaseAuthUnavailableError("Supabase token verification is unavailable.") from exc

    if response.status_code in (400, 401, 403):
        raise SupabaseTokenError("Supabase access token is invalid.")
    if response.status_code >= 500:
        raise SupabaseAuthUnavailableError("Supabase token verification is unavailable.")
    if not response.ok:
        raise SupabaseAuthUnavailableError("Supabase token verification failed.")

    try:
        user = response.json()
    except ValueError as exc:
        raise SupabaseAuthUnavailableError("Supabase returned an invalid authentication response.") from exc
    if not isinstance(user, dict):
        raise SupabaseTokenError("Supabase access token is invalid.")
    return user
