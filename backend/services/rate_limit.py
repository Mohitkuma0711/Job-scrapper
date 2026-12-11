from __future__ import annotations

import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


from backend.config import get_settings


@dataclass(frozen=True)
class RateLimitRule:
    limit: int
    window_seconds: int


DEFAULT_RULE = RateLimitRule(limit=120, window_seconds=60)
AUTH_RULE = RateLimitRule(limit=8, window_seconds=60)
HEAVY_RULE = RateLimitRule(limit=12, window_seconds=300)
HEAVY_PATHS = {
    "/api/jobs/discover",
    "/api/applications/prepare",
    "/api/applications/auto-apply",
    "/api/resume/upload",
    "/api/resume",
}
_DEFAULT_PRUNE_INTERVAL_SECONDS = 60.0


class InMemoryRateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app,
        *,
        trusted_proxy: bool | None = None,
        prune_interval_seconds: float = _DEFAULT_PRUNE_INTERVAL_SECONDS,
    ):
        super().__init__(app)
        self.requests: dict[str, Deque[float]] = defaultdict(deque)
        self._trusted_proxy = trusted_proxy
        self._prune_interval_seconds = prune_interval_seconds
        self._last_prune = time.monotonic()

    async def dispatch(self, request: Request, call_next):
        if request.url.path in {"/health", "/api/health", "/"}:
            return await call_next(request)

        rule = self._rule_for(request)
        key = self._key_for(request, rule)
        now = time.monotonic()
        if now - self._last_prune >= self._prune_interval_seconds:
            self._prune_stale(now)

        bucket = self.requests[key]
        while bucket and now - bucket[0] > rule.window_seconds:
            bucket.popleft()

        if len(bucket) >= rule.limit:
            retry_after = max(1, int(rule.window_seconds - (now - bucket[0])))
            return JSONResponse(
                status_code=429,
                content={
                    "detail": "Too many requests. Please wait before trying again.",
                    "retryAfterSeconds": retry_after,
                },
                headers={"Retry-After": str(retry_after)},
            )

        bucket.append(now)
        return await call_next(request)

    def _prune_stale(self, now: float) -> None:
        self._last_prune = now
        for existing_key in list(self.requests):
            bucket = self.requests[existing_key]
            try:
                window_seconds = float(existing_key.rsplit(":", 1)[-1])
            except ValueError:
                window_seconds = DEFAULT_RULE.window_seconds
            while bucket and now - bucket[0] > window_seconds:
                bucket.popleft()
            if not bucket:
                del self.requests[existing_key]

    def _is_trusted_proxy(self) -> bool:
        if self._trusted_proxy is not None:
            return self._trusted_proxy
        return bool(get_settings().trusted_proxy)

    def _rule_for(self, request: Request) -> RateLimitRule:
        path = request.url.path
        if path.startswith("/api/auth/"):
            return AUTH_RULE
        if request.method != "GET" and path in HEAVY_PATHS:
            return HEAVY_RULE
        return DEFAULT_RULE

    def _key_for(self, request: Request, rule: RateLimitRule) -> str:
        forwarded_for = request.headers.get("x-forwarded-for", "") if self._is_trusted_proxy() else ""
        if forwarded_for:
            entries = [part.strip() for part in forwarded_for.split(",") if part.strip()]
            client_ip = entries[-1] if entries else (request.client.host if request.client else "unknown")
        elif request.client:
            client_ip = request.client.host
        else:
            client_ip = "unknown"
        return f"{client_ip}:{request.method}:{request.url.path}:{rule.limit}:{rule.window_seconds}"
