from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

from .base import Job, JobSource, clean_text


class WeWorkRemotelySource(JobSource):
    name = "weworkremotely"

    def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[Job]:
        query_terms = {part.lower() for part in query.split() if len(part) > 2}
        max_results = int(self.config.get("max_results", 10))
        jobs = []
        for feed_url in self.config.get("feeds", []):
            root = ET.fromstring(self.request(feed_url).content)
            for item in root.findall(".//item"):
                title_text = clean_text(item.findtext("title"))
                description = clean_text(item.findtext("description"))
                searchable = f"{title_text} {description}".lower()
                if query_terms and not any(term in searchable for term in query_terms):
                    continue
                title, company = _split_title(title_text)
                job = self.make_job(
                    title=title,
                    company=company,
                    location="Remote",
                    link=item.findtext("link"),
                    description=description,
                    posted=item.findtext("pubDate"),
                    job_type="Remote",
                )
                if job:
                    jobs.append(job)
                if len(jobs) >= max_results:
                    return jobs
        return jobs


def _split_title(value: str) -> tuple[str, str]:
    company, separator, title = value.partition(":")
    if separator:
        return title.strip(), company.strip()
    return value, "We Work Remotely listing"
