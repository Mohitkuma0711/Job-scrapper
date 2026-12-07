from __future__ import annotations

from typing import Any

from .base import Job, JobSource, get_env_value


class AdzunaSource(JobSource):
    name = "adzuna"

    def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[Job]:
        env_names = self.config.get("api_key_env", {})
        app_id = get_env_value(env_names.get("app_id", "ADZUNA_APP_ID"))
        app_key = get_env_value(env_names.get("app_key", "ADZUNA_APP_KEY"))
        if not app_id or not app_key:
            raise RuntimeError("Adzuna is enabled but ADZUNA_APP_ID/ADZUNA_APP_KEY are not configured.")

        countries = self.config.get("countries", ["in"])
        max_pages = int(self.config.get("max_pages", 1))
        max_results = int(self.config.get("max_results", 10))
        page_size = max(1, max_results // max(len(countries), 1))
        jobs = []
        for country in countries:
            for page in range(1, max_pages + 1):
                payload = self.request(
                    f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}",
                    params={
                        "app_id": app_id,
                        "app_key": app_key,
                        "results_per_page": page_size,
                        "what": query,
                        "where": location,
                        "content-type": "application/json",
                    },
                ).json()
                for item in payload.get("results", []):
                    job = self.make_job(
                        title=item.get("title"),
                        company=(item.get("company") or {}).get("display_name"),
                        location=(item.get("location") or {}).get("display_name") or location,
                        link=item.get("redirect_url"),
                        description=item.get("description"),
                        posted=item.get("created"),
                        salary=_format_salary(item),
                        job_type=item.get("contract_type"),
                    )
                    if job:
                        jobs.append(job)
                        if len(jobs) >= max_results:
                            return jobs
        return jobs[:max_results]


def _format_salary(item: dict[str, Any]) -> str:
    minimum = item.get("salary_min")
    maximum = item.get("salary_max")
    currency = item.get("salary_currency") or ""
    if minimum is None and maximum is None:
        return ""
    return f"{currency} {minimum or ''}-{maximum or ''}".strip()
