from __future__ import annotations

import hashlib
import re
import sqlite3
import tempfile
import time
from pathlib import Path
from typing import BinaryIO

import pandas as pd


_IDENTIFIER_RE = re.compile(r"[^0-9a-zA-Z_]+")


class QueryTimeoutError(TimeoutError):
    """Raised when SQLite exceeds the configured execution budget."""


def sanitize_identifier(value: str, fallback: str = "uploaded_data") -> str:
    cleaned = _IDENTIFIER_RE.sub("_", value.strip()).strip("_").lower()
    if not cleaned:
        cleaned = fallback
    if cleaned[0].isdigit():
        cleaned = f"t_{cleaned}"
    return cleaned


def quote_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def csv_to_sqlite(uploaded_file: BinaryIO, table_name: str = "uploaded_data") -> Path:
    """Persist an uploaded CSV-like object as a temporary SQLite database."""

    dataframe = pd.read_csv(uploaded_file)
    if dataframe.empty and len(dataframe.columns) == 0:
        raise ValueError("CSV 文件没有可识别的列。")

    dataframe.columns = [sanitize_identifier(str(column), f"column_{index}") for index, column in enumerate(dataframe.columns)]
    safe_table = sanitize_identifier(table_name)

    runtime_dir = Path(tempfile.gettempdir()) / "ai_sql_copilot"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    temp_file = tempfile.NamedTemporaryFile(
        prefix="csv_", suffix=".db", dir=runtime_dir, delete=False
    )
    temp_file.close()
    db_path = Path(temp_file.name)

    with sqlite3.connect(db_path) as connection:
        dataframe.to_sql(safe_table, connection, if_exists="replace", index=False)

    return db_path


def bytes_to_sqlite(data: bytes) -> Path:
    if not data:
        raise ValueError("上传的 SQLite 文件为空。")

    runtime_dir = Path(tempfile.gettempdir()) / "ai_sql_copilot"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    temp_file = tempfile.NamedTemporaryFile(
        prefix="sqlite_", suffix=".db", dir=runtime_dir, delete=False
    )
    temp_file.write(data)
    temp_file.close()

    db_path = Path(temp_file.name)
    try:
        with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as connection:
            connection.execute("PRAGMA schema_version").fetchone()
    except sqlite3.DatabaseError as exc:
        db_path.unlink(missing_ok=True)
        raise ValueError("上传文件不是有效的 SQLite 数据库。") from exc
    return db_path


def database_fingerprint(db_path: str | Path) -> str:
    """Create a short stable identifier without storing database contents."""

    path = Path(db_path)
    stat = path.stat()
    payload = f"{path.name}:{stat.st_size}:{stat.st_mtime_ns}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:12]


def execute_readonly_query(
    db_path: str | Path,
    sql: str,
    *,
    timeout_seconds: float = 5.0,
) -> pd.DataFrame:
    """Execute SQL through a read-only SQLite connection with a hard time budget."""

    started_at = time.monotonic()
    path = Path(db_path).resolve()

    connection = sqlite3.connect(
        f"file:{path.as_posix()}?mode=ro", uri=True, timeout=timeout_seconds
    )
    timed_out = False
    try:
        connection.execute("PRAGMA query_only=ON")
        connection.execute("PRAGMA trusted_schema=OFF")

        def should_abort() -> int:
            nonlocal timed_out
            timed_out = time.monotonic() - started_at > timeout_seconds
            return int(timed_out)

        connection.set_progress_handler(should_abort, 5_000)
        try:
            return pd.read_sql_query(sql, connection)
        except Exception as exc:
            if timed_out or "interrupted" in str(exc).lower():
                raise QueryTimeoutError(
                    f"查询执行超过 {timeout_seconds:.1f} 秒，已被中断。"
                ) from exc
            raise
    finally:
        connection.close()
