from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Generator, Optional

_cache_lock = threading.Lock()


class SourceCache:
    def __init__(self, path: str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS source_cache (
                    cache_key TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    expires_at REAL NOT NULL
                )
                """
            )

    def get(self, cache_key: str) -> Optional[list[dict[str, Any]]]:
        with _cache_lock, self._connect() as connection:
            row = connection.execute(
                "SELECT payload, expires_at FROM source_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
            if row is None:
                return None
            payload, expires_at = row
            if expires_at <= time.time():
                connection.execute("DELETE FROM source_cache WHERE cache_key = ?", (cache_key,))
                return None
            return json.loads(payload)

    def set(self, cache_key: str, jobs: list[dict[str, Any]], ttl_seconds: int) -> None:
        with _cache_lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO source_cache(cache_key, payload, expires_at)
                VALUES (?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    payload = excluded.payload,
                    expires_at = excluded.expires_at
                """,
                (cache_key, json.dumps(jobs, ensure_ascii=False), time.time() + ttl_seconds),
            )

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        connection = sqlite3.connect(self.path, timeout=10)
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
