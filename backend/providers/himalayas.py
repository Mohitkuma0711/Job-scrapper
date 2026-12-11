"""Himalayas public jobs API (https://himalayas.app/jobs/api)."""
from __future__ import annotations

import re
from typing import Any

from backend.models.job import NormalizedJob
from backend.services.job_normalizer import (
    normalize_employment_type,
    normalize_posted_date,
    salary_label,
    strip_html,
)

from .base import JobProvider

API_URL = "https://himalayas.app/jobs/api"
_CAMEL_SPLIT = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def _terms(value: str) -> set[str]:
    return {part.casefold() for part in re.split(r"[^\w+#.]+", value or "") if len(part) > 2}


class HimalayasProvider(JobProvider):
    name = "himalayas"
    label = "Himalayas"

    async def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[NormalizedJob]:
        limit = self._job_limit(filters)
        max_pages = max(1, int(self.config.get("max_pages", 2)))
        page_size = max(20, min(limit, 100))
        query_terms = _terms(query)
        location_terms = _terms(location)

        jobs: list[NormalizedJob] = []
        cursor: str | None = None
        seen_pages = 0

        while seen_pages < max_pages and len(jobs) < limit:
            params: dict[str, Any] = {"limit": page_size}
            if cursor:
                params["cursor"] = cursor
            payload = await self._get_json(API_URL, params=params)
            if not isinstance(payload, dict):
                break
            items = payload.get("jobs")
            if not isinstance(items, list) or not items:
                break

            for item in items:
                if not isinstance(item, dict):
                    continue
                if len(jobs) >= limit:
                    break
                job = self._normalize(item, query_terms, location_terms)
                if job is not None:
                    jobs.append(job)

            seen_pages += 1
            cursor = payload.get("nextCursor")
            if not cursor:
                break

        return jobs

    def _normalize(self, item: dict[str, Any], query_terms: set[str], location_terms: set[str]) -> NormalizedJob | None:
        title = self._text(item.get("title"), max_length=400)
        company = self._text(item.get("companyName") or item.get("company_name"), max_length=200)
        if not title or not company:
            return None

        description = strip_html(item.get("description")) or self._text(item.get("excerpt"), max_length=4000)
        excerpt = self._text(item.get("excerpt"), max_length=1000)
        searchable = f"{title} {description} {excerpt}".casefold()

        if query_terms and not any(term in searchable for term in query_terms):
            return None

        restrictions = item.get("locationRestrictions") or item.get("location_restrictions") or []
        if isinstance(restrictions, list) and restrictions:
            job_location = ", ".join(self._text(value, max_length=80) for value in restrictions if value)
        else:
            job_location = ""
        if location_terms and job_location:
            location_blob = job_location.casefold()
            if not any(term in location_blob for term in location_terms):
                return None
        if not job_location:
            job_location = "Remote"

        application_url = self._text(
            item.get("applicationLink") or item.get("application_url") or item.get("url"),
            max_length=1000,
        )
        if not application_url.startswith(("http://", "https://")):
            return None

        seniority = item.get("seniority") or []
        if isinstance(seniority, list):
            experience = ", ".join(self._text(value, max_length=40) for value in seniority if value)
        else:
            experience = self._text(seniority, max_length=120)

        categories = item.get("categories") or []
        skills = [self._text(value, max_length=60) for value in categories if value][:20] if isinstance(categories, list) else []

        job_id = self._text(item.get("guid") or item.get("id"), max_length=255) or application_url

        try:
            return NormalizedJob(
                job_id=job_id,
                title=title,
                company=company,
                location=job_location,
                description=description,
                experience=experience,
                employment_type=normalize_employment_type(item.get("employmentType") or item.get("employment_type")),
                salary=salary_label(
                    item.get("minSalary"),
                    item.get("maxSalary"),
                    item.get("currency"),
                    item.get("salaryPeriod") or item.get("salary_period"),
                ),
                posted_date=normalize_posted_date(item.get("pubDate") or item.get("publishedAt")),
                application_url=application_url,
                job_url=application_url,
                source=self.label,
                remote_mode="Remote" if job_location == "Remote" else None,
                skills=skills,
            )
        except (ValueError, TypeError):
            return None
