from __future__ import annotations

from typing import Any

from .base import Job, JobSource


class HimalayasSource(JobSource):
    name = "himalayas"

    def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[Job]:
        jobs = []
        max_pages = int(self.config.get("max_pages", 1))
        max_results = int(self.config.get("max_results", 10))
        page_size = max(20, max_results)
        for page in range(max_pages):
            payload = self.request(
                "https://himalayas.app/jobs/api",
                params={"limit": page_size, "offset": page * page_size},
            ).json()
            items = payload.get("jobs", []) if isinstance(payload, dict) else payload
            if not isinstance(items, list):
                break
            query_terms = {part.lower() for part in query.split() if len(part) > 2}
            for item in items:
                searchable = " ".join(
                    str(item.get(key, "")) for key in ("title", "description", "excerpt")
                ).lower()
                if query_terms and not any(term in searchable for term in query_terms):
                    continue
                job = self.make_job(
                    title=item.get("title"),
                    company=item.get("companyName") or item.get("company_name"),
                    location=item.get("location") or "Remote",
                    link=item.get("applicationLink") or item.get("application_url") or item.get("url"),
                    description=item.get("description") or item.get("excerpt"),
                    posted=item.get("pubDate") or item.get("publishedAt"),
                    salary=item.get("salary"),
                    job_type=item.get("employmentType") or item.get("type"),
                )
                if job:
                    jobs.append(job)
                    if len(jobs) >= max_results:
                        return jobs
            if not items:
                break
        return jobs
