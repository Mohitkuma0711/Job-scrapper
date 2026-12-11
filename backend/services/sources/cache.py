from __future__ import annotations

import json
import threading
import time
from typing import Any, Optional


class SourceCache:
    MAX_ENTRIES = 1000

    def __init__(self):
        self._entries: dict[str, tuple[float, list[dict[str, Any]]]] = {}
        self._lock = threading.Lock()

    def get(self, cache_key: str) -> Optional[list[dict[str, Any]]]:
        with self._lock:
            entry = self._entries.get(cache_key)
            if entry is None:
                return None
            expires_at, payload = entry
            if expires_at <= time.time():
                self._entries.pop(cache_key, None)
                return None
            return json.loads(json.dumps(payload, ensure_ascii=False))

    def set(self, cache_key: str, jobs: list[dict[str, Any]], ttl_seconds: int) -> None:
        payload = json.loads(json.dumps(jobs, ensure_ascii=False))
        with self._lock:
            now = time.time()
            expired_keys = [
                key for key, (expires_at, _) in self._entries.items() if expires_at <= now
            ]
            for key in expired_keys:
                self._entries.pop(key, None)
            while len(self._entries) >= self.MAX_ENTRIES and cache_key not in self._entries:
                self._entries.pop(next(iter(self._entries)))
            self._entries[cache_key] = (now + ttl_seconds, payload)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
