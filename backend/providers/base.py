"""Shared async HTTP foundation for every job provider."""
from __future__ import annotations

import asyncio
import logging
import random
import time
from abc import ABC, abstractmethod
from typing import Any, Optional
from urllib.parse import urlparse

import httpx

from backend.models.job import NormalizedJob
from backend.services.job_normalizer import clean_text

logger = logging.getLogger(__name__)

DEFAULT_USER_AGENT = "ResumeAutoApplyJobSearch/1.0"
RETRYABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}

_host_locks: dict[str, asyncio.Lock] = {}
_host_last_request: dict[str, float] = {}


class ProviderUnavailable(RuntimeError):
    """Raised when a provider cannot return data after its retry budget."""


def _lock_for(host: str) -> asyncio.Lock:
    lock = _host_locks.get(host)
    if lock is None:
        lock = asyncio.Lock()
        _host_locks[host] = lock
    return lock


async def _respect_host_interval(host: str, interval: float) -> None:
    if interval <= 0:
        return
    async with _lock_for(host):
        now = time.monotonic()
        previous = _host_last_request.get(host, 0.0)
        delay = interval - (now - previous)
        if delay > 0:
            await asyncio.sleep(delay + random.uniform(0.0, 0.1))
        _host_last_request[host] = time.monotonic()


def _retry_after_seconds(response: Optional[httpx.Response]) -> Optional[float]:
    if response is None:
        return None
    value = response.headers.get("Retry-After")
    if not value:
        return None
    try:
        return min(max(float(value), 0.0), 30.0)
    except ValueError:
        return None


class JobProvider(ABC):
    """Base class: concurrent-safe HTTPX calls with timeouts and backoff."""

    name: str = "unknown"
    label: str = "unknown"

    def __init__(self, config: Optional[dict[str, Any]] = None, global_config: Optional[dict[str, Any]] = None):
        self.config = dict(config or {})
        self.global_config = dict(global_config or {})

    @property
    def enabled(self) -> bool:
        return bool(self.config.get("enabled", True))

    @property
    def timeout_seconds(self) -> float:
        return float(self.config.get("timeout_seconds", self.global_config.get("timeout_seconds", 8)))

    @property
    def retries(self) -> int:
        return int(self.config.get("retries", self.global_config.get("retries", 2)))

    @property
    def min_interval_seconds(self) -> float:
        return float(self.config.get("min_interval_seconds", self.global_config.get("min_interval_seconds", 0.4)))

    @property
    def max_results(self) -> int:
        return max(1, int(self.config.get("max_results", 10)))

    def headers(self) -> dict[str, str]:
        headers = {"User-Agent": DEFAULT_USER_AGENT, "Accept": "application/json"}
        headers.update(self.config.get("headers") or {})
        return headers

    @abstractmethod
    async def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[NormalizedJob]:
        """Return normalized jobs for the given search."""

    async def _request(
        self,
        url: str,
        *,
        params: Optional[dict[str, Any]] = None,
        headers: Optional[dict[str, str]] = None,
        accept: str = "json",
    ) -> httpx.Response:
        host = urlparse(url).netloc.lower()
        request_headers = self.headers()
        if headers:
            request_headers.update(headers)
        if accept == "json":
            request_headers["Accept"] = "application/json, text/plain, */*"

        request_timeout = httpx.Timeout(self.timeout_seconds, connect=min(self.timeout_seconds, 5.0))
        last_error: Optional[Exception] = None

        async with httpx.AsyncClient(timeout=request_timeout, follow_redirects=True) as client:
            for attempt in range(self.retries + 1):
                await _respect_host_interval(host, self.min_interval_seconds)
                try:
                    response = await client.get(url, params=params, headers=request_headers)
                except httpx.HTTPError as exc:
                    last_error = exc
                    if attempt >= self.retries:
                        break
                    await asyncio.sleep(self._backoff_delay(attempt))
                    continue

                if response.status_code in RETRYABLE_STATUS and attempt < self.retries:
                    last_error = ProviderUnavailable(f"{self.label} answered HTTP {response.status_code}.")
                    delay = _retry_after_seconds(response)
                    await asyncio.sleep(delay if delay is not None else self._backoff_delay(attempt))
                    continue

                if response.status_code >= 400:
                    raise ProviderUnavailable(f"{self.label} answered HTTP {response.status_code}.")
                return response

        logger.warning("%s request failed after retries (%s)", self.name, type(last_error).__name__ if last_error else "unknown")
        raise ProviderUnavailable(f"{self.label} is temporarily unavailable.") from last_error

    async def _get_json(self, url: str, *, params: Optional[dict[str, Any]] = None, headers: Optional[dict[str, str]] = None) -> Any:
        response = await self._request(url, params=params, headers=headers, accept="json")
        try:
            return response.json()
        except ValueError as exc:
            raise ProviderUnavailable(f"{self.label} returned an unreadable response.") from exc

    async def _get_text(self, url: str, *, params: Optional[dict[str, Any]] = None, headers: Optional[dict[str, str]] = None) -> str:
        request_headers = dict(headers or {})
        request_headers.setdefault("Accept", "application/xml, text/xml, application/rss+xml, text/plain, */*")
        response = await self._request(url, params=params, headers=request_headers, accept="text")
        return response.text

    @staticmethod
    def _backoff_delay(attempt: int) -> float:
        return min(0.5 * (2**attempt), 8.0) + random.uniform(0.05, 0.3)

    def _job_limit(self, filters: Optional[dict[str, Any]] = None) -> int:
        requested = int((filters or {}).get("max_results") or 0)
        if requested > 0:
            return min(requested, self.max_results)
        return self.max_results

    @staticmethod
    def _text(value: Any, max_length: int = 20000) -> str:
        return clean_text(value, max_length=max_length)
