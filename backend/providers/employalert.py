"""EmployAlert public jobs API (https://employalert.com/api/public/v1/jobs).

A read-only, key-free API documented at https://employalert.com/developers.
Search returns a short summary; the per-job endpoint returns the full
description, responsibilities, qualifications and skills.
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

SEARCH_URL = "https://employalert.com/api/public/v1/jobs"
DETAIL_URL = "https://employalert.com/api/public/v1/jobs/{job_id}"

_JOB_TYPE_MAP = {
    "full-time": "full-time",
    "full time": "full-time",
    "fulltime": "full-time",
    "part-time": "part-time",
    "part time": "part-time",
    "internship": "internship",
    "intern": "internship",
    "contract": "contract",
    "temporary": "temporary",
    "freelance": "freelance",
}
_WORK_MODE_MAP = {
    "remote": "remote",
    "hybrid": "hybrid",
    "onsite": "onsite",
    "on-site": "onsite",
    "on site": "onsite",
}
_UNUSABLE_COMPANIES = {"", "confidential", "unknown", "n/a", "na", "none"}
_COUNTRY_PLACES = {
    "india",
    "worldwide",
    "anywhere",
    "usa",
    "united states",
    "united states of america",
    "uk",
    "united kingdom",
    "canada",
    "australia",
    "germany",
    "france",
    "spain",
    "italy",
    "netherlands",
    "singapore",
    "uae",
    "united arab emirates",
    "japan",
    "brazil",
    "mexico",
    "south africa",
    "new zealand",
    "ireland",
    "sweden",
    "switzerland",
    "poland",
}


def _is_country(place: str) -> bool:
    """EmployAlert lists Indian jobs only; country-level input never matches a city."""
    return place.casefold() in _COUNTRY_PLACES


def _mapped(value: Any, mapping: dict[str, str]) -> Optional[str]:
    text = clean_text(value, max_length=60).casefold()
    if not text:
        return None
    return mapping.get(text)


class EmployAlertProvider(JobProvider):
    name = "employalert"
    label = "EmployAlert"

    async def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[NormalizedJob]:
        limit = self._job_limit(filters)
        params: dict[str, Any] = {
            "per_page": max(1, min(limit, 20)),
            "page": max(1, int(filters.get("page") or 1)),
        }
        if query.strip():
            params["q"] = query.strip()

        place = clean_text(location, max_length=120)
        remote_search = place.casefold() in {"remote", "worldwide", "anywhere"}
        if remote_search:
            params["work_mode"] = "remote"

        job_type = _mapped(filters.get("jobType"), _JOB_TYPE_MAP)
        if job_type:
            params["job_type"] = job_type
        work_mode = _mapped(filters.get("workMode") or filters.get("work_mode"), _WORK_MODE_MAP)
        if work_mode:
            params["work_mode"] = work_mode

        attempts: list[dict[str, Any]] = [params]
        if place and not remote_search and not _is_country(place):
            attempts = [{**params, "city": place}, params]

        items: list[Any] = []
        payload: Any = None
        for attempt in attempts:
            payload = await self._get_json(SEARCH_URL, params=attempt)
            if not isinstance(payload, dict):
                raise ProviderUnavailable(f"{self.label} returned an unreadable response.")
            results = payload.get("results")
            if not isinstance(results, list):
                raise ProviderUnavailable(f"{self.label} returned an unreadable response.")
            if results:
                items = results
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
                    detail = payload

            job = self._normalize(item, detail)
            if job is not None:
                jobs.append(job)

        return jobs

    def _normalize(self, item: dict[str, Any], detail: dict[str, Any]) -> Optional[NormalizedJob]:
        title = self._text(item.get("title"), max_length=400)
        company = _company(item.get("hiring"))
        application_url = self._text(
            detail.get("apply_url") or item.get("apply_url"),
            max_length=1000,
        )
        listing_url = self._text(detail.get("url") or item.get("url"), max_length=1000)
        if not title or not company or not application_url.startswith(("http://", "https://")):
            return None

        location_block = item.get("location") if isinstance(item.get("location"), dict) else {}
        city = clean_text(location_block.get("city"), max_length=80)
        state = clean_text(location_block.get("state"), max_length=80)
        country = clean_text(location_block.get("country"), max_length=80)
        job_location = ", ".join(part for part in (city, state, country) if part)

        salary_block = item.get("salary") if isinstance(item.get("salary"), dict) else {}
        experience_block = item.get("experience") if isinstance(item.get("experience"), dict) else {}

        description = strip_html(detail.get("description")) or strip_html(item.get("summary"))
        skills = detail.get("skills") or []
        if not isinstance(skills, list):
            skills = []
        preferred = detail.get("skills_preferred") or []
        if isinstance(preferred, list):
            skills = [*skills, *preferred]

        remote_flag = location_block.get("remote")
        remote_mode = normalize_remote_mode(item.get("work_mode"))
        if remote_mode is None and remote_flag is True:
            remote_mode = "Remote"

        try:
            return NormalizedJob(
                job_id=str(item.get("id") or listing_url or application_url),
                title=title,
                company=company,
                location=job_location,
                description=description,
                experience=experience_label(
                    experience_block.get("min_years"),
                    experience_block.get("max_years"),
                    experience_block.get("label"),
                ),
                employment_type=normalize_employment_type(item.get("job_type")),
                salary=salary_label(
                    salary_block.get("min"),
                    salary_block.get("max"),
                    salary_block.get("currency"),
                    salary_block.get("period"),
                    salary_block.get("label"),
                ),
                posted_date=normalize_posted_date(item.get("posted_date") or detail.get("posted_date")),
                application_url=application_url,
                job_url=listing_url or None,
                source=self.label,
                remote_mode=remote_mode,
                skills=[clean_text(value, max_length=60) for value in skills if value][:20],
            )
        except (ValueError, TypeError):
            return None


def _company(hiring: Any) -> str:
    if not isinstance(hiring, dict):
        return ""
    for key in ("name", "display", "employer"):
        value = clean_text(hiring.get(key), max_length=200)
        if value.casefold() not in _UNUSABLE_COMPANIES:
            return value
    return ""
