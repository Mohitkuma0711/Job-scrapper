from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any
from urllib.parse import quote

from .base import Job, JobSource, display_name_from_slug

logger = logging.getLogger(__name__)


class GreenhouseSource(JobSource):
    name = "greenhouse"

    def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[Job]:
        slugs = self.config.get("company_slugs", [])
        company_limit = int(self.config.get("max_companies", 20))
        max_results = int(self.config.get("max_results", 10))
        query_terms = {part.lower() for part in query.split() if len(part) > 2}
        location_terms = {part.lower() for part in location.split() if len(part) > 1}

        def fetch_board(slug: str) -> list[Job]:
            try:
                payload = self.request(
                    f"https://boards-api.greenhouse.io/v1/boards/{quote(slug, safe='')}/jobs",
                    params={"content": "true"},
                ).json()
            except Exception as exc:
                logger.warning("Greenhouse board %s failed (%s)", slug, type(exc).__name__)
                return []

            board_jobs = []
            for item in payload.get("jobs", []):
                departments = ", ".join(
                    department.get("name", "")
                    for department in item.get("departments", [])
                    if department.get("name")
                )
                text = " ".join(
                    str(item.get(key, "")) for key in ("title", "content", departments)
                ).lower()
                if query_terms and not any(term in text for term in query_terms):
                    continue
                location_data = item.get("location") or {}
                job_location = str(location_data.get("name") or "")
                if (
                    location_terms
                    and job_location
                    and "remote" not in job_location.lower()
                    and not any(term in job_location.lower() for term in location_terms)
                ):
                    continue
                job = self.make_job(
                    title=item.get("title"),
                    company=display_name_from_slug(slug),
                    location=job_location or location,
                    link=item.get("absolute_url"),
                    description=item.get("content"),
                    posted=item.get("updated_at"),
                    job_type=departments,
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
