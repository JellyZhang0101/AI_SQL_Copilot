from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from .database import quote_identifier


def inspect_database(
    db_path: str | Path,
    *,
    sample_rows: int = 3,
) -> dict[str, Any]:
    """Return a compact schema representation for prompting, validation and UI."""

    schema: dict[str, Any] = {"dialect": "sqlite", "tables": {}, "relationships": []}
    path = Path(db_path).resolve()

    with sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True) as connection:
        connection.execute("PRAGMA query_only=ON")
        table_rows = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()

        for (table_name,) in table_rows:
            quoted = quote_identifier(table_name)
            columns = connection.execute(f"PRAGMA table_info({quoted})").fetchall()
            row_count = connection.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0]
            sample_cursor = connection.execute(f"SELECT * FROM {quoted} LIMIT ?", (sample_rows,))
            sample_columns = [description[0] for description in sample_cursor.description]
            samples = [dict(zip(sample_columns, row)) for row in sample_cursor.fetchall()]
            foreign_keys = connection.execute(f"PRAGMA foreign_key_list({quoted})").fetchall()
            indexes = connection.execute(f"PRAGMA index_list({quoted})").fetchall()

            table_foreign_keys: list[dict[str, Any]] = []
            for foreign_key in foreign_keys:
                relationship = {
                    "from_table": table_name,
                    "from_column": foreign_key[3],
                    "to_table": foreign_key[2],
                    "to_column": foreign_key[4],
                }
                table_foreign_keys.append(relationship)
                schema["relationships"].append(relationship)

            schema["tables"][table_name] = {
                "row_count": row_count,
                "columns": [
                    {
                        "name": row[1],
                        "type": row[2] or "UNKNOWN",
                        "nullable": not bool(row[3]),
                        "default": row[4],
                        "primary_key": bool(row[5]),
                    }
                    for row in columns
                ],
                "foreign_keys": table_foreign_keys,
                "indexes": [index[1] for index in indexes],
                "sample_rows": samples,
            }

    return schema


def schema_to_prompt(schema: dict[str, Any]) -> str:
    return json.dumps(schema, ensure_ascii=False, indent=2, default=str)


def schema_table_names(schema: dict[str, Any]) -> set[str]:
    return set(schema.get("tables", {}).keys())


def schema_column_map(schema: dict[str, Any]) -> dict[str, set[str]]:
    return {
        table_name: {column["name"] for column in table.get("columns", [])}
        for table_name, table in schema.get("tables", {}).items()
    }
