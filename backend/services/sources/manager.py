from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import unicodedata
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qsl, quote, quote_plus, urlencode, urlsplit, urlunsplit

import yaml

from .adzuna import AdzunaSource
from .arbeitnow import ArbeitnowSource
from .ashby import AshbySource
from .base import Job, JobSource, get_env_value
from .cache import SourceCache
from .companies import load_company_slugs
from .greenhouse import GreenhouseSource
from .hackernews import HackerNewsHiringSource
from .himalayas import HimalayasSource
from .jooble import JoobleSource
from .lever import LeverSource
from .remoteok import RemoteOKSource
from .remotive import RemotiveSource
from .serpapi import SerpApiSource
from .usajobs import USAJobsSource
from .weworkremotely import WeWorkRemotelySource

logger = logging.getLogger(__name__)
_BACKEND_DIR = Path(__file__).resolve().parents[2]
SOURCE_TYPES: dict[str, type[JobSource]] = {
    "adzuna": AdzunaSource,
    "jooble": JoobleSource,
    "remotive": RemotiveSource,
    "remoteok": RemoteOKSource,
    "weworkremotely": WeWorkRemotelySource,
    "himalayas": HimalayasSource,
    "arbeitnow": ArbeitnowSource,
    "hackernews": HackerNewsHiringSource,
    "greenhouse": GreenhouseSource,
    "lever": LeverSource,
    "ashby": AshbySource,
    "serpapi": SerpApiSource,
    "usajobs": USAJobsSource,
}
_shared_source_cache = SourceCache()


class JobSourceManager:
    def __init__(self, config_path: Path | None = None, cache: SourceCache | None = None):
        self.config_path = config_path or (_BACKEND_DIR / "job_sources.yaml")
        self.config = load_source_config(self.config_path)
        self.global_config = self.config.get("global", {})
        # Managers are created per API request. Keep one process-wide cache so
        # repeat searches reuse source responses during the configured TTL.
        self.cache = cache or _shared_source_cache

    async def fetch_legacy_source(
        self,
        name: str,
        fetcher: Callable[[dict[str, Any], int], list[dict[str, Any]]],
        preferences: dict[str, Any],
        max_results: int,
    ) -> tuple[list[dict[str, Any]], str, dict[str, int]]:
        source_config = self.config.get("legacy_sources", {}).get(name, {})
        label = source_config.get("label", name)
        if not source_config.get("enabled", False):
            return [], "", {label: 0}

        query = str(preferences.get("jobRole", ""))
        location = str(preferences.get("location", ""))
        filters = {
            "max_results": max_results,
            "jobType": preferences.get("jobType", ""),
            "experienceLevel": preferences.get("experienceLevel", ""),
        }
        cache_key = _cache_key(name, [(query, location)], filters)
        try:
            cached = self.cache.get(cache_key)
        except Exception as exc:
            logger.warning("%s cache read failed (%s)", label, type(exc).__name__)
            cached = None
        if cached is not None:
            return cached, "", {label: len(cached)}

        timeout = float(self.global_config.get("total_timeout_seconds", 45))
        try:
            jobs = await asyncio.wait_for(
                asyncio.to_thread(fetcher, preferences, max_results),
                timeout=timeout,
            )
        except Exception as exc:
            logger.warning("%s legacy source failed (%s)", label, type(exc).__name__)
            return [], f"{label} is temporarily unavailable.", {label: 0}

        ttl = int(
            source_config.get(
                "cache_ttl_seconds", self.global_config.get("cache_ttl_seconds", 600)
            )
        )
        try:
            self.cache.set(cache_key, jobs, ttl)
        except Exception as exc:
            logger.warning("%s cache write failed (%s)", label, type(exc).__name__)
        return jobs, "", {label: len(jobs)}

    async def fetch_all(
        self,
        query: str,
        location: str,
        filters: dict[str, Any],
    ) -> tuple[list[dict[str, Any]], list[str], dict[str, int]]:
        configs = self.config.get("sources", {})
        concurrency = int(self.global_config.get("max_concurrent_sources", 10))
        semaphore = asyncio.Semaphore(max(concurrency, 1))
        tasks = []
        errors: list[str] = []
        counts: dict[str, int] = {}
        for name, source_config in configs.items():
            if not _source_is_enabled(source_config):
                continue
            if name not in SOURCE_TYPES:
                label = source_config.get("label", name)
                logger.warning("%s is enabled but has no adapter.", label)
                errors.append(f"{label} is not available in this build.")
                counts[label] = 0
                continue
            tasks.append(
                self._fetch_source(name, source_config, query, location, filters, semaphore)
            )
        results = await asyncio.gather(*tasks, return_exceptions=True)

        jobs: list[dict[str, Any]] = []
        for result in results:
            if isinstance(result, Exception):
                logger.warning("Job source manager task failed (%s)", type(result).__name__)
                errors.append("A job source failed; other sources continued.")
                continue
            source_jobs, source_error, source_count = result
            jobs.extend(source_jobs)
            counts.update(source_count)
            if source_error:
                errors.append(source_error)
        return dedupe_jobs(jobs), errors, counts

    async def _fetch_source(
        self,
        name: str,
        source_config: dict[str, Any],
        query: str,
        location: str,
        filters: dict[str, Any],
        semaphore: asyncio.Semaphore,
    ) -> tuple[list[dict[str, Any]], str, dict[str, int]]:
        async with semaphore:
            source_type = SOURCE_TYPES[name]
            config = dict(source_config)
            company_config = {
                "company_slugs_file": source_config.get(
                    "company_slugs_file", "backend/company_slugs.json"
                )
            }
            config["company_slugs"] = load_company_slugs(company_config).get(name, [])
            source = source_type(config, self.global_config)
            query_templates = source_config.get("queries", self.global_config.get("query_templates", ["{query}"]))
            location_templates = source_config.get(
                "locations", self.global_config.get("location_templates", ["{location}"])
            )
            searches = [
                (template.format(query=query, location=location), place.format(query=query, location=location))
                for template in query_templates
                for place in location_templates
            ]
            request_filters = {
                **filters,
                "max_results": int(source_config.get("max_results", 10)),
                "max_pages": int(source_config.get("max_pages", 1)),
            }
            cache_key = _cache_key(name, searches, request_filters)
            try:
                cached = self.cache.get(cache_key)
            except Exception as exc:
                logger.warning("%s cache read failed (%s)", name, type(exc).__name__)
                cached = None

            if cached is not None:
                label = source_config.get("label", name)
                return cached, "", {label: len(cached)}

            timeout = float(self.global_config.get("total_timeout_seconds", 45))
            try:
                source_jobs = await asyncio.wait_for(
                    asyncio.to_thread(_fetch_searches, source, searches, request_filters),
                    timeout=timeout,
                )
            except Exception as exc:
                logger.warning("%s source failed (%s)", name, type(exc).__name__)
                return [], f"{source_config.get('label', name)} is temporarily unavailable.", {
                    source_config.get("label", name): 0
                }

            records = [job.to_record() for job in source_jobs]
            ttl = int(source_config.get("cache_ttl_seconds", self.global_config.get("cache_ttl_seconds", 600)))
            try:
                self.cache.set(cache_key, records, ttl)
            except Exception as exc:
                logger.warning("%s cache write failed (%s)", name, type(exc).__name__)

            label = source_config.get("label", name)
            return records, "", {label: len(records)}


def _fetch_searches(
    source: JobSource,
    searches: list[tuple[str, str]],
    filters: dict[str, Any],
) -> list[Job]:
    jobs = []
    for query, location in searches:
        jobs.extend(source.fetch(query, location, filters))
        if len(jobs) >= filters["max_results"]:
            break
    return jobs[: filters["max_results"]]


def _source_is_enabled(source_config: dict[str, Any]) -> bool:
    """Enable paid/official adapters automatically when their credentials exist."""
    setting = source_config.get("enabled", False)
    if setting != "auto":
        return bool(setting)

    key_config = source_config.get("api_key_env")
    if isinstance(key_config, str):
        return bool(get_env_value(key_config))
    if isinstance(key_config, dict):
        return bool(key_config) and all(get_env_value(str(name)) for name in key_config.values())
    return False


def dedupe_jobs(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique_jobs = []
    seen_urls: set[str] = set()
    seen_identity: set[tuple[str, str, str]] = set()
    for job in jobs:
        link = _normalize_url(str(job.get("link", "")))
        identity = tuple(
            _normalize_text(str(job.get(field, ""))) for field in ("title", "company", "location")
        )
        if (link and link in seen_urls) or (identity[0] and identity[1] and identity in seen_identity):
            continue
        if link:
            seen_urls.add(link)
        if identity[0] and identity[1]:
            seen_identity.add(identity)
        unique_jobs.append(job)
    return unique_jobs


_ROLE_ALIASES = {
    "sde": {"software", "engineer", "developer", "backend", "frontend", "fullstack", "full-stack"},
    "software engineer": {"software", "engineer", "developer", "backend", "frontend", "fullstack", "full-stack"},
    "software developer": {"software", "engineer", "developer", "backend", "frontend", "fullstack", "full-stack"},
    "data analyst": {"data", "analyst", "analytics", "business-intelligence", "bi"},
    "data scientist": {"data", "scientist", "machine-learning", "ml", "analytics"},
}


def filter_jobs_for_search(jobs: list[dict[str, Any]], query: str, location: str) -> list[dict[str, Any]]:
    """Keep listings whose role and location match the user's explicit search."""
    normalized_query = _normalize_text(query)
    query_terms = {term for term in normalized_query.split() if len(term) > 1}
    role_terms = _ROLE_ALIASES.get(normalized_query, query_terms)
    normalized_location = _normalize_text(location)
    location_terms = {
        term for term in normalized_location.split() if len(term) > 1 and term not in {"india", "remote"}
    }
    remote_search = normalized_location in {"remote", "worldwide", "anywhere"}

    filtered = []
    for job in jobs:
        title_terms = set(_normalize_text(str(job.get("title", ""))).split())
        description_terms = set(_normalize_text(str(job.get("description", ""))).split())
        job_location = _normalize_text(str(job.get("location", "")))

        role_matches = not role_terms or bool(role_terms & title_terms)
        if not role_matches and query_terms:
            # A listing can use a different title while clearly naming every
            # requested role term in its description.
            role_matches = query_terms.issubset(description_terms)
        if not role_matches:
            continue

        if not remote_search and location_terms:
            location_matches = any(term in job_location.split() for term in location_terms)
            worldwide_remote = "worldwide" in job_location
            if not location_matches and not worldwide_remote:
                continue
        filtered.append(job)
    return filtered


def select_jobs_for_matching(jobs: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for job in jobs:
        grouped.setdefault(str(job.get("source", "")), []).append(job)

    selected = []
    sources = list(grouped.values())
    index = 0
    while len(selected) < limit:
        added = False
        for source_jobs in sources:
            if index < len(source_jobs):
                selected.append(source_jobs[index])
                added = True
                if len(selected) >= limit:
                    break
        if not added:
            break
        index += 1
    return selected


def external_search_links(config: dict[str, Any], query: str, location: str) -> list[dict[str, str]]:
    external_config = config.get("external_search", {})
    if not external_config.get("enabled", False) or not (query.strip() or location.strip()):
        return []
    query_slug = quote("-".join(query.split()), safe="-")
    location_slug = quote("-".join(location.split()), safe="-")
    query_value = quote_plus(query)
    location_value = quote_plus(location)
    links = []
    for site in external_config.get("sites", []):
        template = site.get("template", "")
        url = template.format(
            query=query_value,
            location=location_value,
            query_slug=query_slug,
            location_slug=location_slug,
        )
        links.append({"name": site["name"], "url": url})
    return links


def load_source_config(config_path: Path | None = None) -> dict[str, Any]:
    path = config_path or (_BACKEND_DIR / "job_sources.yaml")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _normalize_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", normalized).split())


def _normalize_url(value: str) -> str:
    if not value:
        return ""
    parsed = urlsplit(value.strip())
    query = [
        (key, val)
        for key, val in parse_qsl(parsed.query, keep_blank_values=True)
        if not key.casefold().startswith("utm_") and key.casefold() not in {"ref", "source"}
    ]
    return urlunsplit(
        (
            parsed.scheme.casefold(),
            parsed.netloc.casefold(),
            parsed.path.rstrip("/"),
            urlencode(sorted(query)),
            "",
        )
    )


def _cache_key(name: str, searches: list[tuple[str, str]], filters: dict[str, Any]) -> str:
    payload = json.dumps(
        {"source": name, "searches": searches, "filters": filters},
        sort_keys=True,
        ensure_ascii=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _backend_path(value: str) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    if path.parts and path.parts[0] == "backend":
        path = Path(*path.parts[1:])
    return _BACKEND_DIR / path
