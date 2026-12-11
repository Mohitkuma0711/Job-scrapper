import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from backend.services.health_monitor import HealthMonitor


class _FakeAcquire:
    def __init__(self, connection):
        self.connection = connection

    async def __aenter__(self):
        return self.connection

    async def __aexit__(self, *_):
        return None


class HealthMonitorTests(unittest.TestCase):
    def test_check_marks_ok_when_database_responds(self):
        connection = SimpleNamespace(fetchval=AsyncMock(return_value=1))
        fake_db = SimpleNamespace(pool=SimpleNamespace(acquire=lambda: _FakeAcquire(connection)))
        monitor = HealthMonitor(interval_seconds=60)

        with patch("backend.services.health_monitor.get_database", return_value=fake_db):
            snapshot = asyncio.run(monitor.check())

        self.assertEqual(snapshot["status"], "ok")
        self.assertEqual(snapshot["database"], "ok")
        self.assertIsNotNone(snapshot["checkedAt"])
        self.assertEqual(monitor.snapshot(), snapshot)
        connection.fetchval.assert_awaited_once_with("SELECT 1")

    def test_check_marks_degraded_when_database_fails(self):
        connection = SimpleNamespace(fetchval=AsyncMock(side_effect=RuntimeError("db down")))
        fake_db = SimpleNamespace(pool=SimpleNamespace(acquire=lambda: _FakeAcquire(connection)))
        monitor = HealthMonitor(interval_seconds=60)

        with patch("backend.services.health_monitor.get_database", return_value=fake_db):
            snapshot = asyncio.run(monitor.check())

        self.assertEqual(snapshot["status"], "degraded")
        self.assertEqual(snapshot["database"], "unavailable")
        self.assertIsNotNone(snapshot["checkedAt"])

    def test_start_and_stop_manage_background_task(self):
        connection = SimpleNamespace(fetchval=AsyncMock(return_value=1))
        fake_db = SimpleNamespace(pool=SimpleNamespace(acquire=lambda: _FakeAcquire(connection)))
        monitor = HealthMonitor(interval_seconds=60)

        async def run():
            await monitor.start()
            self.assertIsNotNone(monitor._task)
            self.assertEqual(monitor.snapshot()["status"], "ok")
            await monitor.stop()
            self.assertIsNone(monitor._task)

        with patch("backend.services.health_monitor.get_database", return_value=fake_db):
            asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
