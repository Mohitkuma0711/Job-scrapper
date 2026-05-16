from __future__ import annotations

import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


@dataclass(frozen=True)
class RateLimitRule:
    limit: int
    window_seconds: int


DEFAULT_RULE = RateLimitRule(limit=120, window_seconds=60)
AUTH_RULE = RateLimitRule(limit=8, window_seconds=60)
HEAVY_RULE = RateLimitRule(limit=12, window_seconds=300)


class InMemoryRateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self.requests: dict[str, Deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next):
        if request.url.path in {"/health", "/api/health", "/"}:
            return await call_next(request)

        rule = self._rule_for(request)
        key = self._key_for(request, rule)
        now = time.monotonic()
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

    def _rule_for(self, request: Request) -> RateLimitRule:
        path = request.url.path
        if path.startswith("/api/auth/"):
            return AUTH_RULE
        if request.method != "GET" and path in {
            "/api/jobs/discover",
            "/api/applications/auto-apply",
            "/api/resume/upload",
        }:
            return HEAVY_RULE
        return DEFAULT_RULE

    def _key_for(self, request: Request, rule: RateLimitRule) -> str:
        forwarded_for = request.headers.get("x-forwarded-for", "")
        if forwarded_for:
            client_ip = forwarded_for.split(",", 1)[0].strip()
        elif request.client:
            client_ip = request.client.host
        else:
            client_ip = "unknown"
        return f"{client_ip}:{request.method}:{request.url.path}:{rule.limit}:{rule.window_seconds}"
