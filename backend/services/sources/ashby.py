from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any
from urllib.parse import quote

from .base import Job, JobSource, display_name_from_slug

logger = logging.getLogger(__name__)


class AshbySource(JobSource):
    name = "ashby"

    def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[Job]:
        slugs = self.config.get("company_slugs", [])
        company_limit = int(self.config.get("max_companies", 20))
        max_results = int(self.config.get("max_results", 10))
        query_terms = {part.lower() for part in query.split() if len(part) > 2}
        location_terms = {part.lower() for part in location.split() if len(part) > 1}

        def fetch_board(slug: str) -> list[Job]:
            try:
                payload = self.request(
                    f"https://api.ashbyhq.com/posting-api/job-board/{quote(slug, safe='')}"
                ).json()
            except Exception as exc:
                logger.warning("Ashby board %s failed (%s)", slug, type(exc).__name__)
                return []

            board_jobs = []
            for item in payload.get("jobs", []):
                text = " ".join(
                    str(item.get(key, "")) for key in ("title", "descriptionPlain")
                ).lower()
                if query_terms and not any(term in text for term in query_terms):
                    continue
                job_location = str(item.get("location") or "")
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
                    link=item.get("jobUrl") or item.get("applyUrl"),
                    description=item.get("descriptionPlain") or item.get("descriptionHtml"),
                    posted=item.get("publishedAt"),
                    salary=item.get("compensation"),
                    job_type=item.get("employmentType"),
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
