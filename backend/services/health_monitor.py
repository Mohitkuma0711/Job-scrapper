from __future__ import annotations

import asyncio
from contextlib import suppress
from datetime import datetime, timezone

from backend.database import get_database


class HealthMonitor:
    """Periodically verifies the dependency that makes API requests possible."""

    def __init__(self, interval_seconds: int = 50):
        self.interval_seconds = interval_seconds
        self._task: asyncio.Task | None = None
        self._snapshot = {"status": "starting", "database": "unknown", "checkedAt": None}

    async def start(self) -> None:
        await self.check()
        self._task = asyncio.create_task(self._run(), name="jobsdeck-health-monitor")

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        with suppress(asyncio.CancelledError):
            await self._task
        self._task = None

    async def check(self) -> dict:
        try:
            async with get_database().pool.acquire() as connection:
                await asyncio.wait_for(connection.fetchval("SELECT 1"), timeout=10)
            self._snapshot = {
                "status": "ok",
                "database": "ok",
                "checkedAt": datetime.now(timezone.utc).isoformat(),
            }
        except Exception:
            self._snapshot = {
                "status": "degraded",
                "database": "unavailable",
                "checkedAt": datetime.now(timezone.utc).isoformat(),
            }
        return dict(self._snapshot)

    def snapshot(self) -> dict:
        return dict(self._snapshot)

    async def _run(self) -> None:
        while True:
            await asyncio.sleep(self.interval_seconds)
            await self.check()
