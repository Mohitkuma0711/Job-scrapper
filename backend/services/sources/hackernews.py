from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from .base import Job, JobSource, clean_text

logger = logging.getLogger(__name__)


class HackerNewsHiringSource(JobSource):
    name = "hackernews"

    def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[Job]:
        story_response = self.request(
            "https://hn.algolia.com/api/v1/search_by_date",
            params={
                "query": "Who is hiring",
                "tags": "story",
                "hitsPerPage": 10,
            },
        ).json()
        stories = story_response.get("hits", [])
        story = next(
            (
                item
                for item in stories
                if "who is hiring" in str(item.get("title", "")).lower()
            ),
            None,
        )
        if not story:
            return []

        thread = self.request(f"https://hn.algolia.com/api/v1/items/{story['objectID']}").json()
        query_terms = {part.lower() for part in query.split() if len(part) > 2}
        location_terms = {part.lower() for part in location.split() if len(part) > 2}
        max_results = int(self.config.get("max_results", 10))
        jobs = []
        for item in _flatten_comments(thread.get("children", [])):
            html = item.get("text") or ""
            text = clean_text(html)
            searchable = text.lower()
            if query_terms and not all(term in searchable for term in query_terms):
                continue
            if location_terms and not any(term in searchable for term in location_terms):
                continue
            links = [
                anchor.get("href", "")
                for anchor in BeautifulSoup(html, "html.parser").select("a[href]")
            ]
            link = next(
                (url for url in links if urlparse(url).scheme in {"http", "https"} and "ycombinator.com" not in url),
                f"https://news.ycombinator.com/item?id={item.get('id')}",
            )
            parts = [part.strip() for part in text.split("|")]
            company = parts[0] if parts else ""
            title = parts[1] if len(parts) > 1 else f"Job opportunity at {company}"
            job = self.make_job(
                title=title,
                company=company,
                location=location or "See listing",
                link=link,
                description=text,
                posted=item.get("created_at"),
            )
            if job:
                jobs.append(job)
                if len(jobs) >= max_results:
                    break
        return jobs


def _flatten_comments(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    comments = []
    for item in items:
        if item.get("type") == "comment" and item.get("text"):
            comments.append(item)
        comments.extend(_flatten_comments(item.get("children", [])))
    return comments
