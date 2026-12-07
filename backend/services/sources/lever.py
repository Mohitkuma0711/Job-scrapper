from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any
from urllib.parse import quote

from .base import Job, JobSource, display_name_from_slug

logger = logging.getLogger(__name__)


class LeverSource(JobSource):
    name = "lever"

    def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[Job]:
        slugs = self.config.get("company_slugs", [])
        company_limit = int(self.config.get("max_companies", 20))
        max_results = int(self.config.get("max_results", 10))
        query_terms = {part.lower() for part in query.split() if len(part) > 2}
        location_terms = {part.lower() for part in location.split() if len(part) > 1}

        def fetch_board(slug: str) -> list[Job]:
            try:
                payload = self.request(
                    f"https://api.lever.co/v0/postings/{quote(slug, safe='')}",
                    params={"mode": "json"},
                ).json()
            except Exception as exc:
                logger.warning("Lever board %s failed (%s)", slug, type(exc).__name__)
                return []

            board_jobs = []
            if not isinstance(payload, list):
                return board_jobs
            for item in payload:
                categories = item.get("categories") or {}
                text = " ".join(
                    str(item.get(key, "")) for key in ("text", "descriptionPlain")
                ).lower()
                if query_terms and not any(term in text for term in query_terms):
                    continue
                job_location = str(categories.get("location") or "")
                if (
                    location_terms
                    and job_location
                    and "remote" not in job_location.lower()
                    and not any(term in job_location.lower() for term in location_terms)
                ):
                    continue
                salary_range = item.get("salaryRange") or {}
                salary = _salary_text(salary_range)
                job = self.make_job(
                    title=item.get("text"),
                    company=display_name_from_slug(slug),
                    location=job_location or location,
                    link=item.get("hostedUrl") or item.get("applyUrl"),
                    description=item.get("descriptionPlain") or item.get("description"),
                    posted=item.get("createdAt"),
                    salary=salary,
                    job_type=categories.get("commitment"),
                )
                if job:
                    board_jobs.append(job)
            return board_jobs

        jobs = []
        with ThreadPoolExecutor(max_workers=8) as executor:
            futures = [executor.submit(fetch_board, slug) for slug in slugs[:company_limit]]
            for future in as_completed(futures):
                jobs.extend(future.result())
                if len(jobs) >= max_results:
                    break
        return jobs[:max_results]


def _salary_text(value: dict[str, Any]) -> str:
    minimum = value.get("min")
    maximum = value.get("max")
    currency = value.get("currency") or ""
    if minimum is None and maximum is None:
        return ""
    return f"{currency} {minimum or ''}-{maximum or ''}".strip()
