"""YubHub public search API (https://api.yubhub.co/search).

Read-only endpoints require no key. The search payload carries employer,
location and pay; the per-job stats endpoint supplies the description, skills
and posting date used for resume matching.
"""
from __future__ import annotations

from typing import Any, Optional

from backend.models.job import NormalizedJob
from backend.services.job_normalizer import (
    clean_text,
    experience_label,
    normalize_employment_type,
    normalize_posted_date,
    normalize_remote_mode,
    salary_label,
    strip_html,
)

from .base import JobProvider, ProviderUnavailable

SEARCH_URL = "https://api.yubhub.co/search"
DETAIL_URL = "https://api.yubhub.co/stats/job/{job_id}"

_COUNTRY_CODES = {
    "india": "IN",
    "united states": "US",
    "usa": "US",
    "united states of america": "US",
    "united kingdom": "GB",
    "uk": "GB",
    "great britain": "GB",
    "canada": "CA",
    "germany": "DE",
    "france": "FR",
    "australia": "AU",
    "netherlands": "NL",
    "spain": "ES",
    "italy": "IT",
    "ireland": "IE",
    "sweden": "SE",
    "switzerland": "CH",
    "poland": "PL",
    "portugal": "PT",
    "belgium": "BE",
    "austria": "AT",
    "japan": "JP",
    "singapore": "SG",
    "united arab emirates": "AE",
    "uae": "AE",
    "brazil": "BR",
    "mexico": "MX",
    "south africa": "ZA",
    "new zealand": "NZ",
}
_LEVEL_KEYWORDS = (
    (("entry", "fresher", "junior", "graduate", "0-2", "0–2"), "entry"),
    (("mid", "intermediate"), "mid"),
    (("senior",), "senior"),
    (("lead", "staff", "principal"), "staff"),
    (("director", "executive", "head of"), "executive"),
)


def _country_code(location: str) -> Optional[str]:
    text = clean_text(location, max_length=200).casefold()
    if not text:
        return None
    if len(text) == 2 and text.isalpha():
        return text.upper()
    for name, code in _COUNTRY_CODES.items():
        if name in text:
            return code
    return None


def _experience_level(value: str) -> Optional[str]:
    text = clean_text(value, max_length=80).casefold()
    if not text:
        return None
    for keywords, level in _LEVEL_KEYWORDS:
        if any(keyword in text for keyword in keywords):
            return level
    return None


class YubHubProvider(JobProvider):
    name = "yubhub"
    label = "YubHub"

    async def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[NormalizedJob]:
        limit = self._job_limit(filters)
        params: dict[str, Any] = {"perPage": max(1, min(limit, 50)), "page": 1}
        if query.strip():
            params["q"] = query.strip()

        place = clean_text(location, max_length=120)
        remote_search = place.casefold() in {"remote", "worldwide", "anywhere"}
        if remote_search:
            params["arrangement"] = "remote"
        level = _experience_level(str(filters.get("experienceLevel") or ""))
        if level:
            params["level"] = level

        attempts = [params]
        if place and not remote_search:
            country = _country_code(place)
            if country:
                attempts = [{**params, "country": country}]
            else:
                attempts = [{**params, "city": place}, params]

        items: list[Any] = []
        for attempt in attempts:
            payload = await self._get_json(SEARCH_URL, params=attempt)
            data = payload.get("data") if isinstance(payload, dict) else None
            found = data.get("jobs") if isinstance(data, dict) else None
            if not isinstance(found, list):
                raise ProviderUnavailable(f"{self.label} returned an unreadable response.")
            if found:
                items = found
                break

        detail_limit = max(0, int(self.config.get("detail_limit", limit)))
        jobs: list[NormalizedJob] = []
        detailed = 0

        for item in items:
            if len(jobs) >= limit:
                break
            if not isinstance(item, dict):
                continue
            detail: dict[str, Any] = {}
            job_id = item.get("id")
            if job_id and detailed < detail_limit:
                try:
                    payload = await self._get_json(DETAIL_URL.format(job_id=str(job_id)))
                except ProviderUnavailable:
                    payload = None
                if isinstance(payload, dict):
                    detailed += 1
                    data = payload.get("data")
                    if isinstance(data, dict):
                        detail = data

            job = self._normalize(item, detail)
            if job is not None:
                jobs.append(job)

        return jobs

    def _normalize(self, item: dict[str, Any], detail: dict[str, Any]) -> Optional[NormalizedJob]:
        title = self._text(item.get("title"), max_length=400)
        company = self._text(item.get("company") or detail.get("company"), max_length=200)
        application_url = self._text(item.get("source_url") or detail.get("source_url"), max_length=1000)
        if not title or not company or not application_url.startswith(("http://", "https://")):
            return None

        description = strip_html(detail.get("description"))
        skills = detail.get("skills") or {}
        required = skills.get("required") if isinstance(skills, dict) else skills
        preferred = skills.get("preferred") if isinstance(skills, dict) else []
        skill_values: list[str] = []
        for value in list(required or []) + list(preferred or []):
            text = clean_text(value, max_length=60)
            if text and text.casefold() not in {existing.casefold() for existing in skill_values}:
                skill_values.append(text)

        experience = experience_label(
            preset=None if not item.get("experience_level") else str(item.get("experience_level")).title(),
        )
        if not experience and detail.get("experience_level"):
            experience = str(detail.get("experience_level")).title()

        salary = salary_label(
            detail.get("salary_min") or _range_min(item.get("salary_range")),
            detail.get("salary_max") or _range_max(item.get("salary_range")),
            detail.get("salary_currency") or _range_currency(item.get("salary_range")),
            detail.get("salary_period"),
            preset=item.get("salary_range") if not detail.get("salary_min") and not detail.get("salary_max") else None,
        )

        posted = normalize_posted_date(detail.get("posted_at")) or normalize_posted_date(item.get("enriched_at"))
        arrangement = detail.get("work_arrangement") or item.get("work_arrangement")
        job_type = detail.get("job_type") or ""

        try:
            return NormalizedJob(
                job_id=str(detail.get("id") or item.get("id") or application_url),
                title=title,
                company=company,
                location=self._text(item.get("location") or _detail_location(detail), max_length=300),
                description=description,
                experience=experience,
                employment_type=normalize_employment_type(job_type),
                salary=salary,
                posted_date=posted,
                application_url=application_url,
                job_url=application_url,
                source=self.label,
                remote_mode=normalize_remote_mode(arrangement),
                skills=skill_values[:20],
            )
        except (ValueError, TypeError):
            return None


def _detail_location(detail: dict[str, Any]) -> str:
    parts = [
        clean_text(detail.get("address_locality"), max_length=80),
        clean_text(detail.get("address_region"), max_length=80),
        clean_text(detail.get("address_country"), max_length=80),
    ]
    return ", ".join(part for part in parts if part)


def _range_min(value: Any) -> Any:
    text = clean_text(value, max_length=120)
    if not text or "–" not in text and "-" not in text:
        return None
    return text.replace("–", "-").split("-")[0].strip()


def _range_max(value: Any) -> Any:
    text = clean_text(value, max_length=120)
    if not text or "–" not in text and "-" not in text:
        return None
    return text.replace("–", "-").split("-")[-1].strip()


def _range_currency(value: Any) -> Optional[str]:
    text = clean_text(value, max_length=120).upper()
    for code in ("USD", "GBP", "EUR", "INR", "CAD", "AUD", "CHF"):
        if code in text:
            return code
    return None
