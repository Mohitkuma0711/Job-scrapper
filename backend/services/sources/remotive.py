from __future__ import annotations

from typing import Any

from .base import Job, JobSource


class RemotiveSource(JobSource):
    name = "remotive"

    def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[Job]:
        response = self.request(
            "https://remotive.com/api/remote-jobs",
            params={"search": query, "limit": int(self.config.get("max_results", 10))},
        ).json()
        jobs = []
        for item in response.get("jobs", []):
            job = self.make_job(
                title=item.get("title"),
                company=item.get("company_name"),
                location=item.get("candidate_required_location") or "Remote",
                link=item.get("url"),
                description=item.get("description"),
                posted=item.get("publication_date"),
                salary=item.get("salary"),
                job_type=item.get("job_type"),
            )
            if job:
                jobs.append(job)
        return jobs[: int(self.config.get("max_results", 10))]
