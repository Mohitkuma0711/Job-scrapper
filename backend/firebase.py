from __future__ import annotations

import json
import os
from typing import Optional

from google.auth.credentials import AnonymousCredentials, Credentials
from google.oauth2 import service_account

from backend.config import get_settings


def firebase_credentials(emulator_variable: str) -> Optional[Credentials]:
    if os.getenv(emulator_variable):
        return AnonymousCredentials()

    service_account_json = get_settings().firebase_service_account_json
    if not service_account_json:
        return None

    try:
        account_info = json.loads(service_account_json)
        return service_account.Credentials.from_service_account_info(
            account_info,
            scopes=["https://www.googleapis.com/auth/cloud-platform"],
        )
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise RuntimeError(
            "FIREBASE_SERVICE_ACCOUNT_JSON must contain valid service-account JSON."
        ) from exc
