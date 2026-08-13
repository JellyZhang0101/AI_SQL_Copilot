from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class GenerationCache:
    """Content-addressed cache for model generations.

    Only a hash key and the structured model response are persisted. Raw questions,
    schemas and API credentials are deliberately not stored.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS generation_cache (
                    cache_key TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    last_accessed_at TEXT NOT NULL,
                    hit_count INTEGER NOT NULL DEFAULT 0
                )
                """
            )

    def get(self, cache_key: str) -> dict[str, Any] | None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload_json FROM generation_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
            if row is None:
                return None
            connection.execute(
                """
                UPDATE generation_cache
                SET hit_count = hit_count + 1, last_accessed_at = ?
                WHERE cache_key = ?
                """,
                (now, cache_key),
            )
        return json.loads(str(row["payload_json"]))

    def set(self, cache_key: str, payload: dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).isoformat()
        serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO generation_cache (
                    cache_key, payload_json, created_at, last_accessed_at, hit_count
                ) VALUES (?, ?, ?, ?, 0)
                ON CONFLICT(cache_key) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    last_accessed_at = excluded.last_accessed_at
                """,
                (cache_key, serialized, now, now),
            )

    def clear(self) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM generation_cache")

    def stats(self) -> dict[str, int]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS entries, COALESCE(SUM(hit_count), 0) AS hits FROM generation_cache"
            ).fetchone()
        return {"entries": int(row["entries"]), "hits": int(row["hits"])}
