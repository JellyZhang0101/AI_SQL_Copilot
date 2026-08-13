from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import QueryResult


class QueryHistoryStore:
    """Persist query metadata only; result rows and API keys are never stored."""

    _OPTIONAL_COLUMNS = {
        "provider": "TEXT NOT NULL DEFAULT 'unknown'",
        "model": "TEXT NOT NULL DEFAULT 'unknown'",
        "prompt_version": "TEXT NOT NULL DEFAULT 'unknown'",
        "cache_hit": "INTEGER NOT NULL DEFAULT 0",
        "total_tokens": "INTEGER NOT NULL DEFAULT 0",
    }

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
                CREATE TABLE IF NOT EXISTS query_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    database_id TEXT NOT NULL,
                    question TEXT NOT NULL,
                    generated_sql TEXT NOT NULL,
                    executed_sql TEXT NOT NULL,
                    row_count INTEGER NOT NULL,
                    repaired INTEGER NOT NULL,
                    total_ms REAL NOT NULL,
                    success INTEGER NOT NULL,
                    error_type TEXT,
                    error_message TEXT,
                    provider TEXT NOT NULL DEFAULT 'unknown',
                    model TEXT NOT NULL DEFAULT 'unknown',
                    prompt_version TEXT NOT NULL DEFAULT 'unknown',
                    cache_hit INTEGER NOT NULL DEFAULT 0,
                    total_tokens INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            existing = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(query_history)").fetchall()
            }
            for name, definition in self._OPTIONAL_COLUMNS.items():
                if name not in existing:
                    connection.execute(
                        f"ALTER TABLE query_history ADD COLUMN {name} {definition}"
                    )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_query_history_created_at ON query_history(created_at DESC)"
            )

    def add_success(self, database_id: str, result: QueryResult) -> int:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO query_history (
                    created_at, database_id, question, generated_sql, executed_sql,
                    row_count, repaired, total_ms, success, error_type, error_message,
                    provider, model, prompt_version, cache_hit, total_tokens
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, NULL, NULL, ?, ?, ?, ?, ?)
                """,
                (
                    datetime.now(timezone.utc).isoformat(),
                    database_id,
                    result.question,
                    result.generated_sql,
                    result.executed_sql,
                    result.row_count,
                    int(result.repaired),
                    result.trace.total_ms,
                    result.metadata.provider,
                    result.metadata.model,
                    result.metadata.prompt_version,
                    int(result.trace.cache_hits > 0),
                    result.trace.total_tokens,
                ),
            )
            return int(cursor.lastrowid)

    def add_failure(
        self,
        database_id: str,
        question: str,
        *,
        generated_sql: str = "",
        error_type: str,
        error_message: str,
        total_ms: float = 0.0,
        provider: str = "unknown",
        model: str = "unknown",
        prompt_version: str = "unknown",
    ) -> int:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO query_history (
                    created_at, database_id, question, generated_sql, executed_sql,
                    row_count, repaired, total_ms, success, error_type, error_message,
                    provider, model, prompt_version, cache_hit, total_tokens
                ) VALUES (?, ?, ?, ?, '', 0, 0, ?, 0, ?, ?, ?, ?, ?, 0, 0)
                """,
                (
                    datetime.now(timezone.utc).isoformat(),
                    database_id,
                    question,
                    generated_sql,
                    total_ms,
                    error_type,
                    error_message[:1000],
                    provider,
                    model,
                    prompt_version,
                ),
            )
            return int(cursor.lastrowid)

    def list_recent(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM query_history ORDER BY id DESC LIMIT ?", (int(limit),)
            ).fetchall()
        return [dict(row) for row in rows]

    def clear(self) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM query_history")
