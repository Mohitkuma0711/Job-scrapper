"""Normalization helpers shared by every job provider.

Nothing in this module invents data: absent fields stay empty/None and are
never replaced with guesses.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from html import unescape
from typing import Any, Optional

_WHITESPACE_RE = re.compile(r"\s+")
_TAG_RE = re.compile(r"<[^>]+>")
_EMPLOYMENT_TYPE_MAP = {
    "full_time": "Full Time",
    "full-time": "Full Time",
    "fulltime": "Full Time",
    "full time": "Full Time",
    "permanent": "Full Time",
    "part_time": "Part Time",
    "part-time": "Part Time",
    "parttime": "Part Time",
    "part time": "Part Time",
    "contract": "Contract",
    "contractor": "Contract",
    "temporary": "Temporary",
    "internship": "Internship",
    "intern": "Internship",
    "freelance": "Freelance",
    "freelancer": "Freelance",
    "seasonal": "Seasonal",
}
_REMOTE_MODE_MAP = {
    "remote": "Remote",
    "fully_remote": "Remote",
    "hybrid": "Hybrid",
    "onsite": "On-site",
    "on_site": "On-site",
    "on-site": "On-site",
    "office": "On-site",
}
_PERIOD_MULTIPLIERS = {"hour": 1, "day": 8, "week": 40, "month": 160, "year": 2080}


def clean_text(value: Any, max_length: int = 20000) -> str:
    """Strip markup and collapse whitespace without inventing content."""
    if value is None:
        return ""
    text = unescape(str(value))
    if "<" in text and ">" in text:
        text = _TAG_RE.sub(" ", text)
    text = _WHITESPACE_RE.sub(" ", text).strip()
    return text[:max_length]


def strip_html(value: Any, max_length: int = 20000) -> str:
    return clean_text(value, max_length=max_length)


def normalize_employment_type(value: Any) -> str:
    text = clean_text(value, max_length=80)
    if not text:
        return ""
    return _EMPLOYMENT_TYPE_MAP.get(text.casefold(), text.title() if text.isupper() else text)


def normalize_remote_mode(value: Any) -> Optional[str]:
    text = clean_text(value, max_length=40)
    if not text:
        return None
    return _REMOTE_MODE_MAP.get(text.casefold().replace(" ", "_"), text.title())


def normalize_posted_date(value: Any) -> Optional[str]:
    """Return an ISO-8601 date/datetime string when the provider supplied one."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        seconds = float(value) / 1000 if float(value) > 1e11 else float(value)
        try:
            return datetime.fromtimestamp(seconds, tz=timezone.utc).isoformat()
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, datetime):
        moment = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return moment.astimezone(timezone.utc).isoformat()

    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    for candidate in (text, text.replace(" ", "T")):
        try:
            parsed = datetime.fromisoformat(candidate)
        except ValueError:
            continue
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat()
    try:
        parsed = datetime.strptime(text[:10], "%Y-%m-%d")
    except ValueError:
        return None
    return parsed.replace(tzinfo=timezone.utc).isoformat()


def salary_label(
    minimum: Any = None,
    maximum: Any = None,
    currency: Any = None,
    period: Any = None,
    preset: Any = None,
) -> Optional[str]:
    """Format pay exactly as the provider stated it; never estimate."""
    if preset:
        text = clean_text(preset, max_length=200)
        if text:
            return text

    def _amount(value: Any) -> Optional[float]:
        if value in (None, ""):
            return None
        try:
            return float(str(value).replace(",", ""))
        except (TypeError, ValueError):
            return None

    low = _amount(minimum)
    high = _amount(maximum)
    if low is None and high is None:
        return None

    code = clean_text(currency, max_length=8).upper()
    symbol = {"USD": "$", "INR": "₹", "GBP": "£", "EUR": "€", "AUD": "A$", "CAD": "C$"}.get(code, "")
    prefix = symbol if symbol else (f"{code} " if code else "")

    def _render(value: float) -> str:
        return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.2f}"

    if low is not None and high is not None and low != high:
        body = f"{prefix}{_render(low)}–{prefix}{_render(high)}"
    elif low is not None:
        body = f"{prefix}{_render(low)}"
    else:
        body = f"{prefix}{_render(high)}"

    period_text = clean_text(period, max_length=20).casefold()
    suffix = {
        "hour": "/hour",
        "hourly": "/hour",
        "day": "/day",
        "daily": "/day",
        "week": "/week",
        "weekly": "/week",
        "month": "/month",
        "monthly": "/month",
        "year": "/year",
        "yearly": "/year",
        "annual": "/year",
        "annually": "/year",
    }.get(period_text, "")
    return f"{body}{suffix}"


def experience_label(min_years: Any = None, max_years: Any = None, preset: Any = None) -> str:
    text = clean_text(preset, max_length=120)
    if text:
        return text

    def _years(value: Any) -> Optional[float]:
        if value in (None, ""):
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    low = _years(min_years)
    high = _years(max_years)
    if low is None and high is None:
        return ""
    if low is not None and high is not None and low != high:
        return f"{_render_years(low)}–{_render_years(high)} yrs"
    value = low if low is not None else high
    if value == 0:
        return "Fresher"
    return f"{_render_years(value)}+ yrs" if high is None else f"{_render_years(value)} yrs"


def _render_years(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


def truncate(value: Any, max_length: int) -> str:
    text = clean_text(value, max_length=max_length)
    if len(text) == max_length:
        return text[: max_length - 1].rstrip() + "…"
    return text


def first_non_empty(*values: Any) -> str:
    for value in values:
        text = clean_text(value, max_length=500)
        if text:
            return text
    return ""


def to_pipeline_record(job: Any) -> dict[str, Any]:
    """Convert a NormalizedJob (or compatible object) into the pipeline dict."""
    if hasattr(job, "to_pipeline_record"):
        return job.to_pipeline_record()
    raise TypeError("to_pipeline_record expects a NormalizedJob instance")
