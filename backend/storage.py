from __future__ import annotations

import logging
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

from google.api_core.exceptions import GoogleAPIError
from google.auth.exceptions import GoogleAuthError
from google.cloud import storage

from backend.config import get_settings
from backend.firebase import firebase_credentials

logger = logging.getLogger(__name__)


class ResumeStorageError(RuntimeError):
    pass


def upload_resume_file(user_id: str, filename: str, content_type: str, file_bytes: bytes) -> str:
    settings = get_settings()
    if not settings.firebase_project_id or not settings.firebase_storage_bucket:
        raise ResumeStorageError(
            "Firebase Storage is not configured. Set FIREBASE_PROJECT_ID and FIREBASE_STORAGE_BUCKET."
        )

    object_name = f"resumes/{quote(str(user_id), safe='')}/{uuid4().hex}/{Path(filename).name}"
    try:
        client = storage.Client(
            project=settings.firebase_project_id,
            credentials=firebase_credentials("STORAGE_EMULATOR_HOST"),
        )
        blob = client.bucket(settings.firebase_storage_bucket).blob(object_name)
        blob.upload_from_string(
            file_bytes,
            content_type=content_type,
            if_generation_match=0,
            timeout=30,
        )
    except (GoogleAPIError, GoogleAuthError, RuntimeError, ValueError) as exc:
        logger.error(
            "Firebase Storage upload failed (type=%s, status=%s).",
            type(exc).__name__,
            getattr(exc, "code", "unknown"),
        )
        raise ResumeStorageError("Firebase Storage could not save the resume file.") from exc

    return object_name
