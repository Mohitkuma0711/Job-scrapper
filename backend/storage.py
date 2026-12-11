from __future__ import annotations

import logging
import threading
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

import requests

from backend.config import get_settings

logger = logging.getLogger(__name__)

_ready_buckets: set[tuple[str, str]] = set()
_bucket_lock = threading.Lock()
_MAX_RESUME_SIZE = 10 * 1024 * 1024
_RESUME_MIME_TYPES = [
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
]


class ResumeStorageError(RuntimeError):
    pass


def _storage_headers(service_key: str) -> dict[str, str]:
    return {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
    }


def _ensure_private_bucket(base_url: str, bucket: str, service_key: str) -> None:
    bucket_key = (base_url, bucket)
    if bucket_key in _ready_buckets:
        return

    with _bucket_lock:
        if bucket_key in _ready_buckets:
            return

        headers = _storage_headers(service_key)
        bucket_url = f"{base_url}/storage/v1/bucket/{quote(bucket, safe='')}"
        response = requests.get(bucket_url, headers=headers, timeout=15)
        if response.status_code == 404:
            response = requests.post(
                f"{base_url}/storage/v1/bucket",
                headers=headers,
                json={
                    "id": bucket,
                    "name": bucket,
                    "public": False,
                    "file_size_limit": _MAX_RESUME_SIZE,
                    "allowed_mime_types": _RESUME_MIME_TYPES,
                },
                timeout=15,
            )
            if response.status_code == 409:
                response = requests.get(bucket_url, headers=headers, timeout=15)
            else:
                response.raise_for_status()
                _ready_buckets.add(bucket_key)
                return
        else:
            response.raise_for_status()

        bucket_settings = response.json()
        if bucket_settings.get("public") is not False:
            raise ResumeStorageError(
                "The Supabase resume bucket must be private. Make it private before uploading resumes."
            )
        allowed = bucket_settings.get("allowed_mime_types") or []
        if allowed and not set(_RESUME_MIME_TYPES).issubset(set(allowed)):
            update = requests.put(
                bucket_url,
                headers=headers,
                json={
                    "id": bucket,
                    "name": bucket,
                    "public": False,
                    "file_size_limit": _MAX_RESUME_SIZE,
                    "allowed_mime_types": _RESUME_MIME_TYPES,
                },
                timeout=15,
            )
            update.raise_for_status()
        _ready_buckets.add(bucket_key)


def _storage_target() -> tuple[str, str, str]:
    settings = get_settings()
    base_url = (settings.supabase_url or "").rstrip("/")
    service_key = settings.supabase_service_role_key
    bucket = settings.supabase_storage_bucket
    if not base_url or not service_key:
        raise ResumeStorageError(
            "Supabase Storage is not configured. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY."
        )
    return base_url, service_key, bucket


def _quoted_object_path(object_name: str) -> str:
    segments = [quote(segment, safe="") for segment in str(object_name).split("/") if segment]
    if not segments:
        raise ResumeStorageError("The stored resume path is empty.")
    return "/".join(segments)


def delete_resume_file(object_name: str) -> None:
    if not object_name:
        return
    base_url, service_key, bucket = _storage_target()
    try:
        response = requests.delete(
            f"{base_url}/storage/v1/object/{quote(bucket, safe='')}/{_quoted_object_path(object_name)}",
            headers=_storage_headers(service_key),
            timeout=30,
        )
        # A missing object already satisfies the caller's intent to delete it.
        if response.status_code != 404:
            response.raise_for_status()
    except ResumeStorageError:
        raise
    except (requests.RequestException, ValueError) as exc:
        logger.error(
            "Supabase Storage delete failed (type=%s, status=%s).",
            type(exc).__name__,
            getattr(getattr(exc, "response", None), "status_code", "unknown"),
        )
        raise ResumeStorageError("Supabase Storage could not delete the resume file.") from exc


def create_resume_signed_url(object_name: str, expires_in: int = 300) -> str:
    if not object_name:
        raise ResumeStorageError("The stored resume path is empty.")
    base_url, service_key, bucket = _storage_target()
    try:
        response = requests.post(
            f"{base_url}/storage/v1/object/sign/{quote(bucket, safe='')}/{_quoted_object_path(object_name)}",
            headers=_storage_headers(service_key),
            json={"expiresIn": int(expires_in)},
            timeout=15,
        )
        response.raise_for_status()
        signed_path = (response.json() or {}).get("signedURL") or ""
    except ResumeStorageError:
        raise
    except (requests.RequestException, ValueError) as exc:
        logger.error(
            "Supabase Storage signing failed (type=%s, status=%s).",
            type(exc).__name__,
            getattr(getattr(exc, "response", None), "status_code", "unknown"),
        )
        raise ResumeStorageError("Supabase Storage could not create a download link.") from exc
    if not signed_path:
        raise ResumeStorageError("Supabase Storage returned an empty download link.")
    return f"{base_url}/storage/v1{signed_path}" if signed_path.startswith("/") else signed_path


def upload_resume_file(user_id: str, filename: str, content_type: str, file_bytes: bytes) -> str:
    settings = get_settings()
    base_url = (settings.supabase_url or "").rstrip("/")
    service_key = settings.supabase_service_role_key
    bucket = settings.supabase_storage_bucket
    if not base_url or not service_key:
        raise ResumeStorageError(
            "Supabase Storage is not configured. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY."
        )

    object_name = (
        f"resumes/{quote(str(user_id), safe='')}/{uuid4().hex}/"
        f"{quote(Path(filename).name, safe='')}"
    )
    headers = {
        **_storage_headers(service_key),
        "Content-Type": content_type,
        "x-upsert": "false",
    }

    try:
        _ensure_private_bucket(base_url, bucket, service_key)
        response = requests.post(
            f"{base_url}/storage/v1/object/{quote(bucket, safe='')}/{object_name}",
            headers=headers,
            data=file_bytes,
            timeout=30,
        )
        response.raise_for_status()
    except ResumeStorageError:
        raise
    except (requests.RequestException, ValueError) as exc:
        logger.error(
            "Supabase Storage upload failed (type=%s, status=%s).",
            type(exc).__name__,
            getattr(getattr(exc, "response", None), "status_code", "unknown"),
        )
        raise ResumeStorageError("Supabase Storage could not save the resume file.") from exc

    return object_name
