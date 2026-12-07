from __future__ import annotations

from typing import Any

from .base import Job, JobSource


class RemoteOKSource(JobSource):
    name = "remoteok"

    def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[Job]:
        response = self.request(
            "https://remoteok.com/api",
            headers={"Accept": "application/json"},
        ).json()
        items = response[1:] if isinstance(response, list) and response else []
        query_terms = {part.lower() for part in query.split() if len(part) > 2}
        jobs = []
        for item in items:
            searchable = " ".join(
                str(item.get(key, "")) for key in ("position", "description", "tags")
            ).lower()
            if query_terms and not any(term in searchable for term in query_terms):
                continue
            job = self.make_job(
                title=item.get("position"),
                company=item.get("company"),
                location=item.get("location") or "Remote",
                link=item.get("url"),
                description=item.get("description"),
                posted=item.get("date"),
                salary=item.get("salary"),
                job_type=item.get("type"),
            )
            if job:
                jobs.append(job)
        return jobs[: int(self.config.get("max_results", 10))]
