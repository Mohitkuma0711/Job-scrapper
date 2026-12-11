"""Duplicate detection across job providers.

Two listings are treated as the same job when their normalized application URL
matches, or when title, company and location all match after normalization.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable, Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TRACKING_PARAM_PREFIXES = ("utm_",)
_TRACKING_PARAMS = {"ref", "source", "fbclid", "gclid", "mc_cid", "mc_eid"}


def normalize_text(value: Any) -> str:
    normalized = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", normalized).split())


def normalize_url(value: Any) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    if not raw.startswith(("http://", "https://")):
        return ""
    parsed = urlsplit(raw)
    query = [
        (key, val)
        for key, val in parse_qsl(parsed.query, keep_blank_values=True)
        if not key.casefold().startswith(_TRACKING_PARAM_PREFIXES)
        and key.casefold() not in _TRACKING_PARAMS
    ]
    return urlunsplit(
        (
            parsed.scheme.casefold(),
            parsed.netloc.casefold(),
            parsed.path.rstrip("/"),
            urlencode(sorted(query)),
            "",
        )
    )


def job_identity(job: Any) -> tuple[str, str, str]:
    if isinstance(job, dict):
        getter = job.get
    else:
        getter = lambda key, default=None: getattr(job, key, default)  # noqa: E731
    return (
        normalize_text(getter("title", "")),
        normalize_text(getter("company", "")),
        normalize_text(getter("location", "")),
    )


def job_link(job: Any) -> str:
    if isinstance(job, dict):
        return normalize_url(job.get("link") or job.get("applicationUrl") or job.get("application_url") or "")
    return normalize_url(job.listing_link or job.apply_link)


def is_duplicate(job: Any, seen_links: set[str], seen_identities: set[tuple[str, str, str]]) -> bool:
    link = job_link(job)
    identity = job_identity(job)
    if link and link in seen_links:
        return True
    if identity[0] and identity[1] and identity in seen_identities:
        return True
    return False


def remember(job: Any, seen_links: set[str], seen_identities: set[tuple[str, str, str]]) -> None:
    link = job_link(job)
    identity = job_identity(job)
    if link:
        seen_links.add(link)
    if identity[0] and identity[1]:
        seen_identities.add(identity)


def dedupe(jobs: Iterable[Any]) -> list[Any]:
    """Drop repeated listings while preserving first-seen order."""
    seen_links: set[str] = set()
    seen_identities: set[tuple[str, str, str]] = set()
    unique: list[Any] = []
    for job in jobs:
        if is_duplicate(job, seen_links, seen_identities):
            continue
        remember(job, seen_links, seen_identities)
        unique.append(job)
    return unique


def dedupe_records(jobs: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Dictionary/pipeline variant of :func:`dedupe`."""
    return list(dedupe(jobs))


def merge(*groups: Iterable[Any]) -> list[Any]:
    combined: list[Any] = []
    for group in groups:
        combined.extend(group)
    return dedupe(combined)


def find_existing(job: Any, existing: Optional[Iterable[Any]]) -> Optional[Any]:
    """Return the stored listing that represents the same job, if any."""
    if not existing:
        return None
    link = job_link(job)
    identity = job_identity(job)
    for candidate in existing:
        if link and link == job_link(candidate):
            return candidate
        if identity[0] and identity[1] and identity == job_identity(candidate):
            return candidate
    return None
