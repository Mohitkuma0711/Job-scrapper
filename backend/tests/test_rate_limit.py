import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.services.rate_limit import (
    AUTH_RULE,
    HEAVY_RULE,
    InMemoryRateLimitMiddleware,
)


def _build_app(*, trusted_proxy: bool = False, prune_interval_seconds: float = 60.0) -> tuple[FastAPI, InMemoryRateLimitMiddleware]:
    app = FastAPI()
    holder: dict[str, InMemoryRateLimitMiddleware] = {}

    def middleware_factory(inner_app):
        instance = InMemoryRateLimitMiddleware(
            inner_app,
            trusted_proxy=trusted_proxy,
            prune_interval_seconds=prune_interval_seconds,
        )
        holder["mw"] = instance
        return instance

    app.add_middleware(middleware_factory)

    @app.get("/api/auth/me")
    async def auth_me():
        return {"ok": True}

    @app.post("/api/applications/prepare")
    async def prepare():
        return {"ok": True}

    @app.post("/api/applications/auto-apply")
    async def auto_apply():
        return {"ok": True}

    @app.get("/api/ping")
    async def ping():
        return {"ok": True}

    @app.get("/health")
    async def health():
        return {"ok": True}

    return app, holder


class RateLimitMiddlewareTests(unittest.TestCase):
    def test_heavy_rule_applies_to_prepare_and_auto_apply(self):
        app, _ = _build_app()
        with TestClient(app) as client:
            for path in ("/api/applications/prepare", "/api/applications/auto-apply"):
                for _ in range(HEAVY_RULE.limit):
                    self.assertEqual(client.post(path).status_code, 200)
                blocked = client.post(path)
                self.assertEqual(blocked.status_code, 429)
                self.assertIn("Retry-After", blocked.headers)

    def test_window_reset_allows_requests_again(self):
        app, _ = _build_app()
        clock = [100.0]
        with patch("backend.services.rate_limit.time.monotonic", side_effect=lambda: clock[0]):
            with TestClient(app) as client:
                for _ in range(AUTH_RULE.limit):
                    self.assertEqual(client.get("/api/auth/me").status_code, 200)
                self.assertEqual(client.get("/api/auth/me").status_code, 429)

                clock[0] += AUTH_RULE.window_seconds + 1
                self.assertEqual(client.get("/api/auth/me").status_code, 200)

    def test_prunes_stale_keys_from_memory(self):
        app, holder = _build_app(prune_interval_seconds=10.0)
        clock = [100.0]
        with patch("backend.services.rate_limit.time.monotonic", side_effect=lambda: clock[0]):
            with TestClient(app) as client:
                self.assertEqual(client.get("/api/auth/me").status_code, 200)
                self.assertEqual(len(holder["mw"].requests), 1)

                clock[0] += AUTH_RULE.window_seconds + 5
                self.assertEqual(client.get("/api/ping").status_code, 200)
                keys = list(holder["mw"].requests.keys())
                self.assertTrue(all("/api/auth/me" not in k for k in keys))
                self.assertTrue(any("/api/ping" in k for k in keys))

    def test_ignores_spoofed_forwarded_for_when_proxy_untrusted(self):
        app, _ = _build_app(trusted_proxy=False)
        with TestClient(app) as client:
            for i in range(AUTH_RULE.limit):
                res = client.get("/api/auth/me", headers={"X-Forwarded-For": f"203.0.113.{i}"})
                self.assertEqual(res.status_code, 200)
            blocked = client.get("/api/auth/me", headers={"X-Forwarded-For": "198.51.100.99"})
            self.assertEqual(blocked.status_code, 429)

    def test_uses_last_forwarded_for_entry_when_proxy_trusted(self):
        app, holder = _build_app(trusted_proxy=True)
        with TestClient(app) as client:
            for i in range(AUTH_RULE.limit):
                res = client.get(
                    "/api/auth/me",
                    headers={"X-Forwarded-For": f"10.0.0.{i}, 198.51.100.7"},
                )
                self.assertEqual(res.status_code, 200)
            # Same last proxy-appended IP is blocked even with a spoofed first entry
            blocked = client.get(
                "/api/auth/me",
                headers={"X-Forwarded-For": "203.0.113.55, 198.51.100.7"},
            )
            self.assertEqual(blocked.status_code, 429)
            # A different last proxy-appended IP is allowed
            other = client.get(
                "/api/auth/me",
                headers={"X-Forwarded-For": "203.0.113.55, 198.51.100.8"},
            )
            self.assertEqual(other.status_code, 200)
            self.assertTrue(any(k.startswith("198.51.100.7:") for k in holder["mw"].requests))


if __name__ == "__main__":
    unittest.main()
