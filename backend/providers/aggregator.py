"""Concurrent runner for the key-free async job providers.

Each enabled provider is fetched in parallel, cached for the configured TTL,
deduplicated across providers, and reported through a health record that the
`/api/jobs/providers/status` endpoint exposes.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from datetime import datetime, timezone
from typing import Any, Optional

from backend.models.job import ProviderHealth
from backend.services.duplicate_detector import dedupe_records
from backend.services.sources.cache import SourceCache
from backend.services.sources.manager import load_source_config

from .base import JobProvider, ProviderUnavailable
from .employalert import EmployAlertProvider
from .himalayas import HimalayasProvider
from .jobiba import JobibaProvider
from .yubhub import YubHubProvider

logger = logging.getLogger(__name__)

PROVIDER_TYPES: dict[str, type[JobProvider]] = {
    "himalayas": HimalayasProvider,
    "jobiba": JobibaProvider,
    "yubhub": YubHubProvider,
    "employalert": EmployAlertProvider,
}

_shared_provider_cache = SourceCache()


class ProviderAggregator:
    def __init__(
        self,
        config: Optional[dict[str, Any]] = None,
        cache: Optional[SourceCache] = None,
        config_path=None,
    ):
        self.config = config if config is not None else load_source_config(config_path)
        self.provider_configs: dict[str, Any] = self.config.get("aggregator_providers", {}) or {}
        self.global_config: dict[str, Any] = self.config.get("global", {}) or {}
        self.cache = cache or _shared_provider_cache
        self._health: dict[str, ProviderHealth] = {}
        self._latency: dict[str, float] = {}
        for name, provider_config in self.provider_configs.items():
            label = str((provider_config or {}).get("label") or name)
            self._health[name] = ProviderHealth(
                name=name,
                label=label,
                enabled=bool((provider_config or {}).get("enabled", True)),
            )

    def providers(self) -> list[tuple[str, dict[str, Any], type[JobProvider]]]:
        ready = []
        for name, provider_config in self.provider_configs.items():
            provider_type = PROVIDER_TYPES.get(name)
            if provider_type is None:
                logger.warning("%s is enabled but has no provider implementation.", name)
                continue
            if not (provider_config or {}).get("enabled", True):
                continue
            ready.append((name, provider_config or {}, provider_type))
        return ready

    async def fetch_all(
        self,
        query: str,
        location: str,
        filters: dict[str, Any],
    ) -> tuple[list[dict[str, Any]], list[str], dict[str, int]]:
        ready = self.providers()
        if not ready:
            return [], [], {}

        concurrency = int(self.global_config.get("max_concurrent_providers", self.global_config.get("max_concurrent_sources", 6)))
        semaphore = asyncio.Semaphore(max(concurrency, 1))
        tasks = [
            self._fetch_provider(name, config, provider_type, query, location, filters, semaphore)
            for name, config, provider_type in ready
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        jobs: list[dict[str, Any]] = []
        errors: list[str] = []
        counts: dict[str, int] = {}
        for result in results:
            if isinstance(result, Exception):
                logger.warning("Provider aggregator task failed (%s)", type(result).__name__)
                errors.append("A job source failed; other sources continued.")
                continue
            provider_jobs, provider_error, provider_count = result
            jobs.extend(provider_jobs)
            counts.update(provider_count)
            if provider_error:
                errors.append(provider_error)
        return dedupe_records(jobs), errors, counts

    async def _fetch_provider(
        self,
        name: str,
        provider_config: dict[str, Any],
        provider_type: type[JobProvider],
        query: str,
        location: str,
        filters: dict[str, Any],
        semaphore: asyncio.Semaphore,
    ) -> tuple[list[dict[str, Any]], str, dict[str, int]]:
        label = str(provider_config.get("label") or name)
        request_filters = {
            **filters,
            "max_results": int(provider_config.get("max_results", self.global_config.get("max_results", 8))),
        }
        cache_key = _cache_key(name, query, location, request_filters)

        async with semaphore:
            try:
                cached = self.cache.get(cache_key)
            except Exception as exc:
                logger.warning("%s cache read failed (%s)", label, type(exc).__name__)
                cached = None
            if cached is not None:
                self._record_success(name, len(cached), 0.0)
                return cached, "", {label: len(cached)}

            provider = provider_type(provider_config, self.global_config)
            timeout = float(self.global_config.get("total_timeout_seconds", 45))
            started = time.monotonic()
            try:
                normalized = await asyncio.wait_for(
                    provider.fetch(query, location, request_filters),
                    timeout=timeout,
                )
            except asyncio.TimeoutError:
                return self._record_failure(name, label, f"{label} timed out.")
            except ProviderUnavailable as exc:
                return self._record_failure(name, label, str(exc))
            except Exception as exc:
                logger.warning("%s provider failed (%s)", label, type(exc).__name__)
                return self._record_failure(name, label, f"{label} is temporarily unavailable.")

            latency_ms = (time.monotonic() - started) * 1000
            records = [job.to_pipeline_record() for job in normalized]
            ttl = int(provider_config.get("cache_ttl_seconds", self.global_config.get("cache_ttl_seconds", 600)))
            try:
                self.cache.set(cache_key, records, ttl)
            except Exception as exc:
                logger.warning("%s cache write failed (%s)", label, type(exc).__name__)

            self._record_success(name, len(records), latency_ms)
            return records, "", {label: len(records)}

    def _record_success(self, name: str, job_count: int, latency_ms: float) -> None:
        health = self._health.setdefault(name, ProviderHealth(name=name, label=name))
        health.available = True
        health.last_success_at = _now_iso()
        health.consecutive_failures = 0
        health.success_count += 1
        health.jobs_last_run = job_count
        if latency_ms > 0:
            previous = self._latency.get(name, latency_ms)
            self._latency[name] = previous * 0.6 + latency_ms * 0.4
            health.average_latency_ms = int(round(self._latency[name]))

    def _record_failure(self, name: str, label: str, message: str) -> tuple[list[dict[str, Any]], str, dict[str, int]]:
        health = self._health.setdefault(name, ProviderHealth(name=name, label=label))
        health.available = False
        health.last_error_at = _now_iso()
        health.last_error = message[:400]
        health.consecutive_failures += 1
        health.failure_count += 1
        health.jobs_last_run = 0
        logger.warning("%s failed (%s)", label, message)
        return [], message, {label: 0}

    def status(self) -> list[dict[str, Any]]:
        records = []
        for name, provider_config in self.provider_configs.items():
            health = self._health.get(name) or ProviderHealth(name=name, label=str(provider_config.get("label") or name))
            health.enabled = bool((provider_config or {}).get("enabled", True))
            records.append(health.model_dump())
        return records


def _cache_key(name: str, query: str, location: str, filters: dict[str, Any]) -> str:
    payload = json.dumps(
        {"source": f"provider:{name}", "query": query, "location": location, "filters": filters},
        sort_keys=True,
        ensure_ascii=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
