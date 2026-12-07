from __future__ import annotations

from typing import Any

from .base import Job, JobSource, get_env_value


class JoobleSource(JobSource):
    name = "jooble"

    def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[Job]:
        key_env = self.config.get("api_key_env", "JOOBLE_API_KEY")
        api_key = get_env_value(key_env)
        if not api_key:
            raise RuntimeError(f"Jooble is enabled but {key_env} is not configured.")

        jobs = []
        max_results = int(self.config.get("max_results", 10))
        for page in range(1, int(self.config.get("max_pages", 1)) + 1):
            payload = self.request(
                f"https://jooble.org/api/{api_key}",
                method="POST",
                json_body={
                    "keywords": query,
                    "location": location,
                    "page": page,
                },
                headers={"Content-Type": "application/json"},
            ).json()
            for item in payload.get("jobs", []):
                job = self.make_job(
                    title=item.get("title"),
                    company=item.get("company"),
                    location=item.get("location") or location,
                    link=item.get("link"),
                    description=item.get("snippet"),
                    posted=item.get("updated"),
                    salary=item.get("salary"),
                    job_type=item.get("type"),
                )
                if job:
                    jobs.append(job)
                    if len(jobs) >= max_results:
                        return jobs
        return jobs
