from __future__ import annotations

import logging
import re
import time
from urllib.parse import parse_qs, urlparse

import requests

from backend.services.application_providers.base import ApplicationProvider

logger = logging.getLogger(__name__)
_SLUG_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,120}$")
_JOB_ID_PATTERN = re.compile(r"^[0-9]{1,20}$")
_SENSITIVE_PATTERN = re.compile(
    r"\b(age|birth|work authorization|work eligibility|authorization to work|legally authorized|"
    r"visa|sponsor|availability|consent|legal|disability|gender|race|ethnicity|veteran|sexual orientation)\b",
    re.IGNORECASE,
)


def _is_sensitive(label: str, key: str) -> bool:
    return bool(_SENSITIVE_PATTERN.search(f"{label} {key}".replace("_", " ")))


def _greenhouse_board_and_job_id(job_url: str) -> tuple[str, str] | None:
    parsed = urlparse(job_url)
    if parsed.scheme != "https" or parsed.hostname not in {
        "boards.greenhouse.io",
        "job-boards.greenhouse.io",
    }:
        return None

    segments = [segment for segment in parsed.path.split("/") if segment]
    board = segments[0] if segments else ""
    job_id = ""
    if len(segments) >= 3 and segments[1] == "jobs":
        job_id = segments[2]
    if not job_id:
        job_id = parse_qs(parsed.query).get("gh_jid", [""])[0]

    if not _SLUG_PATTERN.fullmatch(board) or not _JOB_ID_PATTERN.fullmatch(job_id):
        return None
    return board, job_id


def _questions_from_payload(payload: dict) -> list[dict]:
    questions: list[dict] = []
    for group in [*payload.get("questions", []), *payload.get("location_questions", [])]:
        for field in group.get("fields", []):
            key = str(field.get("name") or "").strip()[:120]
            field_type = str(field.get("type") or "input_text")
            if not key or field_type == "input_hidden":
                continue

            label = str(field.get("label") or key.replace("_", " ").title()).strip()[:250]
            raw_options = field.get("values")
            raw_options = raw_options[:100] if isinstance(raw_options, list) else []
            options = [
                {"value": str(item.get("value", "")), "label": str(item.get("label", item.get("value", "")))}
                for item in raw_options
                if isinstance(item, dict)
            ]
            questions.append(
                {
                    "key": key,
                    "label": label,
                    "type": field_type,
                    "required": bool(group.get("required")),
                    "options": options,
                    "sensitive": _is_sensitive(label, key),
                }
            )

    for item in payload.get("data_compliance", []):
        consent_type = str(item.get("type") or "legal")
        for field in ("processing", "retention"):
            key = f"requires_{field}_consent"
            if item.get(key):
                questions.append(
                    {
                        "key": f"consent_{consent_type}_{field}",
                        "label": f"Confirm {consent_type} {field} consent",
                        "type": "checkbox",
                        "required": True,
                        "options": [],
                        "sensitive": True,
                    }
                )
        if item.get("requires_consent") and not (
            item.get("requires_processing_consent") or item.get("requires_retention_consent")
        ):
            questions.append(
                {
                    "key": f"consent_{consent_type}",
                    "label": f"Confirm {consent_type} consent",
                    "type": "checkbox",
                    "required": True,
                    "options": [],
                    "sensitive": True,
                }
            )

    return questions[:80]


class GreenhouseApplicationProvider(ApplicationProvider):
    key = "greenhouse"
    label = "Greenhouse"
    submission_message = (
        "The public form can be prepared, but Greenhouse requires an employer-issued API key to submit. "
        "Continue on the employer website."
    )

    @property
    def application_url(self) -> str:
        return super().application_url

    def fetch_questions(self) -> list[dict]:
        identity = _greenhouse_board_and_job_id(self.job_url)
        if not identity:
            return []

        board, job_id = identity
        endpoint = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{job_id}"
        for attempt in range(2):
            try:
                response = requests.get(
                    endpoint,
                    params={"questions": "true"},
                    headers={"Accept": "application/json"},
                    timeout=(3, 8),
                )
                if response.status_code in {429, 500, 502, 503, 504} and attempt == 0:
                    time.sleep(0.25)
                    continue
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict):
                    return []
                return _questions_from_payload(payload)
            except requests.RequestException as exc:
                logger.warning(
                    "Greenhouse form schema unavailable for job %s (%s).",
                    job_id,
                    type(exc).__name__,
                )
                if attempt == 0 and isinstance(exc, (requests.Timeout, requests.ConnectionError)):
                    time.sleep(0.25)
                    continue
                return []
            except (ValueError, TypeError):
                logger.warning("Greenhouse returned an invalid form schema for job %s.", job_id)
                return []

        return []
