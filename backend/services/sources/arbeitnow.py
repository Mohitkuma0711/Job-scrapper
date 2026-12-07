from __future__ import annotations

from typing import Any

from .base import Job, JobSource


class ArbeitnowSource(JobSource):
    name = "arbeitnow"

    def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[Job]:
        query_terms = {part.lower() for part in query.split() if len(part) > 2}
        max_results = int(self.config.get("max_results", 10))
        max_pages = int(self.config.get("max_pages", 1))
        jobs = []
        for page in range(1, max_pages + 1):
            payload = self.request(
                "https://www.arbeitnow.com/api/job-board-api",
                params={"page": page},
            ).json()
            for item in payload.get("data", []):
                searchable = " ".join(
                    str(item.get(key, "")) for key in ("title", "description", "tags")
                ).lower()
                if query_terms and not any(term in searchable for term in query_terms):
                    continue
                job = self.make_job(
                    title=item.get("title"),
                    company=item.get("company_name"),
                    location=item.get("location") or ("Remote" if item.get("remote") else ""),
                    link=item.get("url"),
                    description=item.get("description"),
                    posted=item.get("created_at"),
                    job_type="Remote" if item.get("remote") else "",
                )
                if job:
                    jobs.append(job)
                    if len(jobs) >= max_results:
                        return jobs
        return jobs
