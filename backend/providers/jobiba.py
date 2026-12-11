"""Jobiba public jobs API (https://jobiba.com/api/v1/jobs).

The search endpoint returns titles, locations and pay but no employer name or
description, so the provider cross-references Jobiba's public RSS word feeds
and JSON feed (both carry `company`) and then reads each listing's detail
endpoint for the full description. Jobs whose employer cannot be resolved from
those published fields are dropped rather than guessed.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any, Optional

from backend.models.job import NormalizedJob
from backend.services.job_normalizer import (
    clean_text,
    normalize_employment_type,
    normalize_posted_date,
    normalize_remote_mode,
    salary_label,
    strip_html,
)

from .base import JobProvider, ProviderUnavailable

SEARCH_URL = "https://jobiba.com/api/v1/jobs"
DETAIL_URL = "https://jobiba.com/api/v1/jobs/{slug}"
RSS_URL = "https://jobiba.com/rss/jobs/{token}"
FEED_URL = "https://jobiba.com/feed.json"

_JOB_TYPE_MAP = {
    "full-time": "FULL_TIME",
    "full_time": "FULL_TIME",
    "fulltime": "FULL_TIME",
    "part-time": "PART_TIME",
    "part_time": "PART_TIME",
    "internship": "INTERNSHIP",
    "intern": "INTERNSHIP",
    "contract": "CONTRACT",
    "freelance": "FREELANCE",
}
_EXPERIENCE_LEVEL_MAP = {
    "entry_level": "Entry level",
    "mid_level": "Mid level",
    "senior_level": "Senior level",
    "lead_level": "Lead",
    "executive_level": "Executive",
}


def _rss_tokens(*values: Any, limit: int = 2) -> list[str]:
    tokens: list[str] = []
    for value in values:
        for word in re.findall(r"[a-z0-9]+", str(value or "").casefold()):
            if len(word) < 3 or word in tokens:
                continue
            tokens.append(word)
            if len(tokens) >= limit:
                return tokens
    return tokens


class JobibaProvider(JobProvider):
    name = "jobiba"
    label = "Jobiba"

    async def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[NormalizedJob]:
        limit = self._job_limit(filters)
        payload = await self._get_json(SEARCH_URL, params=self._search_params(query, location, filters, limit))
        if not isinstance(payload, dict):
            raise ProviderUnavailable(f"{self.label} returned an unreadable response.")

        items = payload.get("jobs")
        if not isinstance(items, list):
            return []

        lookup = await self._build_company_lookup(query, location, items)

        jobs: list[NormalizedJob] = []
        detail_limit = max(0, int(self.config.get("detail_limit", 6)))
        detailed = 0

        for item in items:
            if len(jobs) >= limit:
                break
            if not isinstance(item, dict):
                continue
            entry = lookup.get(str(item.get("url") or "").rstrip("/"))
            if not entry:
                continue

            detail: dict[str, Any] = {}
            if detailed < detail_limit:
                slug = item.get("slug")
                if slug:
                    try:
                        detail = await self._get_json(DETAIL_URL.format(slug=str(slug)))
                    except ProviderUnavailable:
                        detail = {}
                    if isinstance(detail, dict):
                        detailed += 1
                    else:
                        detail = {}

            job = self._normalize(item, entry, detail)
            if job is not None:
                jobs.append(job)

        return jobs

    def _search_params(self, query: str, location: str, filters: dict[str, Any], limit: int) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": max(1, min(limit, 100))}
        if query.strip():
            params["q"] = query.strip()
        place = location.strip()
        if place:
            params["location"] = place
        job_type = str(filters.get("jobType") or "").strip().casefold()
        mapped_type = _JOB_TYPE_MAP.get(job_type)
        if mapped_type:
            params["type"] = mapped_type
        if place.casefold() in {"remote", "worldwide", "anywhere"}:
            params["remote"] = "REMOTE"
        return params

    async def _build_company_lookup(self, query: str, location: str, items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        lookup: dict[str, dict[str, Any]] = {}
        wanted = {str(item.get("url") or "").rstrip("/") for item in items if isinstance(item, dict)}

        token_limit = max(1, int(self.config.get("rss_tokens", 2)))
        for token in _rss_tokens(query, location, limit=token_limit):
            try:
                text = await self._get_text(RSS_URL.format(token=token))
            except ProviderUnavailable:
                continue
            self._merge_rss(text, lookup)
            if wanted and wanted.issubset(lookup.keys()):
                return lookup

        missing = wanted - set(lookup)
        if missing and bool(self.config.get("feed_fallback", True)):
            try:
                payload = await self._get_json(FEED_URL)
            except ProviderUnavailable:
                payload = None
            if isinstance(payload, dict):
                self._merge_feed(payload, lookup)
        return lookup

    @staticmethod
    def _merge_rss(text: str, lookup: dict[str, dict[str, Any]]) -> None:
        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            return
        for item in root.findall(".//item"):
            link = clean_text(item.findtext("link"), max_length=1000)
            if not link:
                continue
            company = clean_text(item.findtext("author"), max_length=200)
            if not company:
                continue
            entry = lookup.setdefault(link.rstrip("/"), {"company": company})
            entry.setdefault("company", company)
            entry.setdefault("description", strip_html(item.findtext("description")))
            entry.setdefault("posted_date", normalize_posted_date(item.findtext("pubDate")))

    @staticmethod
    def _merge_feed(payload: dict[str, Any], lookup: dict[str, dict[str, Any]]) -> None:
        jobs = payload.get("jobs")
        if not isinstance(jobs, list):
            return
        for item in jobs:
            if not isinstance(item, dict):
                continue
            link = clean_text(item.get("url"), max_length=1000).rstrip("/")
            company = clean_text(item.get("company"), max_length=200)
            if not link or not company:
                continue
            entry = lookup.setdefault(link, {"company": company})
            entry["company"] = company
            entry.setdefault("description", strip_html(item.get("description")))
            entry.setdefault("posted_date", normalize_posted_date(item.get("date_posted")))
            if item.get("skills") and not entry.get("skills"):
                skills = item.get("skills")
                if isinstance(skills, list):
                    entry["skills"] = [clean_text(value, max_length=60) for value in skills if value][:20]
            if item.get("salary_period") and not entry.get("salary_period"):
                entry["salary_period"] = item.get("salary_period")
            if item.get("employment_type") and not entry.get("employment_type"):
                entry["employment_type"] = item.get("employment_type")
            if item.get("remote_type") and not entry.get("remote_type"):
                entry["remote_type"] = item.get("remote_type")

    def _normalize(
        self,
        item: dict[str, Any],
        entry: dict[str, Any],
        detail: dict[str, Any],
    ) -> Optional[NormalizedJob]:
        title = self._text(item.get("title"), max_length=400)
        company = clean_text(entry.get("company"), max_length=200)
        application_url = self._text(item.get("applyUrl") or item.get("url"), max_length=1000)
        job_url = self._text(item.get("url"), max_length=1000)
        if not title or not company or not application_url.startswith(("http://", "https://")):
            return None

        description = strip_html(detail.get("description")) or clean_text(entry.get("description"), max_length=8000)
        skills = detail.get("skills") or entry.get("skills") or []
        if not isinstance(skills, list):
            skills = []

        posted = normalize_posted_date(detail.get("postedAt")) or normalize_posted_date(item.get("createdAt")) or entry.get("posted_date")
        experience_level = detail.get("experienceLevel") or item.get("experienceLevel")
        employment_type = detail.get("jobType") or item.get("jobType") or entry.get("employment_type")
        remote_type = detail.get("remoteType") or item.get("remoteType") or entry.get("remote_type")

        salary = salary_label(
            item.get("salaryMin"),
            item.get("salaryMax"),
            item.get("salaryCurrency"),
            entry.get("salary_period"),
        )

        try:
            return NormalizedJob(
                job_id=str(detail.get("id") or item.get("id") or item.get("slug") or job_url),
                title=title,
                company=company,
                location=self._text(item.get("location"), max_length=300),
                description=description,
                experience=_EXPERIENCE_LEVEL_MAP.get(str(experience_level or "").casefold(), clean_text(experience_level, max_length=120)),
                employment_type=normalize_employment_type(employment_type),
                salary=salary,
                posted_date=posted,
                application_url=application_url,
                job_url=job_url or None,
                source=self.label,
                remote_mode=normalize_remote_mode(remote_type),
                skills=[clean_text(value, max_length=60) for value in skills if value][:20],
            )
        except (ValueError, TypeError):
            return None
