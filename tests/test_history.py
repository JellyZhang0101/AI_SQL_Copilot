from pathlib import Path

from src.ai_sql_copilot.history import QueryHistoryStore
from src.ai_sql_copilot.models import QueryResult, QueryTrace


def test_history_store_success_failure_and_clear(tmp_path: Path):
    store = QueryHistoryStore(tmp_path / "history.db")
    result = QueryResult(
        question="多少订单？",
        generated_sql="SELECT COUNT(*) AS order_count FROM orders",
        executed_sql="SELECT * FROM (SELECT COUNT(*) AS order_count FROM orders) x LIMIT 500",
        explanation="统计订单数",
        row_count=1,
        columns=["order_count"],
        referenced_tables=["orders"],
        trace=QueryTrace(total_ms=12.5),
    )
    store.add_success("db123", result)
    store.add_failure(
        "db123",
        "删除订单",
        error_type="validation_error",
        error_message="blocked",
    )

    rows = store.list_recent()
    assert len(rows) == 2
    assert rows[0]["success"] == 0
    assert rows[1]["success"] == 1
    assert "result" not in rows[1]
    assert rows[1]["provider"] == "unknown"
    assert rows[1]["total_tokens"] == 0

    store.clear()
    assert store.list_recent() == []


def test_history_store_migrates_v02_schema(tmp_path: Path):
    import sqlite3

    path = tmp_path / "old_history.db"
    with sqlite3.connect(path) as connection:
        connection.execute(
            """
            CREATE TABLE query_history (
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
                error_message TEXT
            )
            """
        )
    store = QueryHistoryStore(path)
    result = QueryResult(
        question="count",
        generated_sql="SELECT 1",
        executed_sql="SELECT * FROM (SELECT 1) x LIMIT 1",
        explanation="",
    )
    store.add_success("db", result)
    row = store.list_recent(1)[0]
    assert row["prompt_version"] == "unknown"
    assert row["cache_hit"] == 0
