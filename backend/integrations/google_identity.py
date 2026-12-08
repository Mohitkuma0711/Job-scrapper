from __future__ import annotations

from typing import Optional

from google.auth.exceptions import GoogleAuthError, TransportError
from google.auth.transport.requests import Request
from google.oauth2 import id_token
from pydantic import BaseModel, ConfigDict, EmailStr, Field, ValidationError


class GoogleIdentityVerificationError(Exception):
    pass


class GoogleIdentityUnavailableError(Exception):
    pass


class VerifiedGoogleIdentity(BaseModel):
    subject: str = Field(alias="sub", min_length=1, max_length=255)
    email: EmailStr
    name: Optional[str] = Field(default=None, max_length=200)

    model_config = ConfigDict(extra="ignore")


def verify_google_identity(credential: str, audience: str) -> VerifiedGoogleIdentity:
    google_request = Request()

    def request_with_timeout(url, method="GET", body=None, headers=None, **kwargs):
        return google_request(
            url,
            method=method,
            body=body,
            headers=headers,
            timeout=5,
            **kwargs,
        )

    try:
        claims = id_token.verify_oauth2_token(
            credential,
            request_with_timeout,
            audience=audience,
        )
    except TransportError as exc:
        raise GoogleIdentityUnavailableError from exc
    except (GoogleAuthError, ValueError) as exc:
        raise GoogleIdentityVerificationError from exc

    if claims.get("iss") not in {"accounts.google.com", "https://accounts.google.com"}:
        raise GoogleIdentityVerificationError
    if claims.get("email_verified") is not True:
        raise GoogleIdentityVerificationError

    try:
        return VerifiedGoogleIdentity.model_validate(claims)
    except ValidationError as exc:
        raise GoogleIdentityVerificationError from exc
