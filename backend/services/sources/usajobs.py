from __future__ import annotations

from typing import Any

from .base import Job, JobSource, get_env_value


class USAJobsSource(JobSource):
    name = "usajobs"

    def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[Job]:
        key_env = self.config.get("api_key_env", "USAJOBS_API_KEY")
        email_env = self.config.get("email_env", "USAJOBS_EMAIL")
        api_key = get_env_value(key_env)
        email = get_env_value(email_env)
        if not api_key or not email:
            raise RuntimeError(f"USAJOBS is enabled but {key_env}/{email_env} are not configured.")

        max_pages = int(self.config.get("max_pages", 1))
        page_size = int(self.config.get("max_results", 10))
        jobs = []
        for page in range(1, max_pages + 1):
            payload = self.request(
                "https://data.usajobs.gov/api/search",
                params={
                    "Keyword": query,
                    "LocationName": location,
                    "ResultsPerPage": page_size,
                    "Page": page,
                },
                headers={
                    "Host": "data.usajobs.gov",
                    "User-Agent": email,
                    "Authorization-Key": api_key,
                },
            ).json()
            items = (
                payload.get("SearchResult", {})
                .get("SearchResultItems", [])
            )
            for item in items:
                descriptor = item.get("MatchedObjectDescriptor", {})
                details = descriptor.get("UserArea", {}).get("Details", {})
                remuneration = descriptor.get("PositionRemuneration") or []
                job = self.make_job(
                    title=descriptor.get("PositionTitle"),
                    company=descriptor.get("OrganizationName"),
                    location=descriptor.get("PositionLocationDisplay") or location,
                    link=descriptor.get("PositionURI"),
                    description=details.get("JobSummary") or details.get("MajorDuties"),
                    posted=descriptor.get("PublicationStartDate"),
                    salary=_salary_text(remuneration),
                    job_type=details.get("JobSchedule"),
                )
                if job:
                    jobs.append(job)
        return jobs[: page_size * max_pages]


def _salary_text(remuneration: list[dict[str, Any]]) -> str:
    if not remuneration:
        return ""
    first = remuneration[0]
    minimum = first.get("MinimumRange")
    maximum = first.get("MaximumRange")
    currency = first.get("RateIntervalCode") or ""
    return f"{currency} {minimum or ''}-{maximum or ''}".strip()
