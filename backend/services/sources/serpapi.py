from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from .base import Job, JobSource, get_env_value


class SerpApiSource(JobSource):
    name = "serpapi"

    def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[Job]:
        key_env = self.config.get("api_key_env", "SERPAPI_API_KEY")
        api_key = get_env_value(key_env)
        if not api_key:
            raise RuntimeError(f"SerpAPI is enabled but {key_env} is not configured.")

        search_params = {
            "engine": "google_jobs",
            "q": query,
            "location": location,
            "api_key": api_key,
        }
        jobs = []
        max_results = int(self.config.get("max_results", 10))
        max_pages = int(self.config.get("max_pages", 1))
        for _ in range(max_pages):
            search_query = self.request(
                "https://serpapi.com/search.json",
                params=search_params,
            ).json()
            for item in search_query.get("jobs_results", []):
                extensions = item.get("detected_extensions") or {}
                job = self.make_job(
                    title=item.get("title"),
                    company=item.get("company_name"),
                    location=item.get("location") or location,
                    link=item.get("share_link") or _first_apply_link(item),
                    description=item.get("description"),
                    posted=extensions.get("posted_at"),
                    salary=extensions.get("salary"),
                    job_type=extensions.get("schedule_type"),
                )
                if job:
                    jobs.append(job)
                    if len(jobs) >= max_results:
                        break
            if len(jobs) >= max_results:
                break
            token = (search_query.get("serpapi_pagination") or {}).get("next_page_token")
            if not token:
                break
            search_params["next_page_token"] = token

        domains = self.config.get("site_domains", [])
        for domain in domains:
            if len(jobs) >= max_results:
                break
            site_query = f'site:{domain} "{query}" "{location}"'.strip()
            result = self.request(
                "https://serpapi.com/search.json",
                params={
                    "engine": "google",
                    "q": site_query,
                    "api_key": api_key,
                    "num": max(1, max_results - len(jobs)),
                },
            ).json()
            for item in result.get("organic_results", []):
                link_url = item.get("link")
                if not link_url:
                    continue
                parsed_host = urlparse(link_url).netloc.lower()
                if not (parsed_host == domain or parsed_host.endswith(f".{domain}")):
                    continue
                job = self.make_job(
                    title=item.get("title"),
                    company=_company_from_result(item.get("title", ""), domain),
                    location=location,
                    link=link_url,
                    description=item.get("snippet"),
                    posted=item.get("date"),
                )
                if job:
                    job.source = f"SerpAPI ({domain})"
                    jobs.append(job)
                    if len(jobs) >= max_results:
                        break
        return jobs[:max_results]


def _first_apply_link(item: dict[str, Any]) -> str:
    options = item.get("apply_options") or []
    return options[0].get("link", "") if options else ""


def _company_from_result(title: str, domain: str) -> str:
    before, separator, after = title.partition(" at ")
    if separator:
        return after.strip()
    before, separator, after = title.partition(" - ")
    return after.strip() if separator else domain
