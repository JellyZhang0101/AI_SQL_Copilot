from pathlib import Path

import pytest

from src.ai_sql_copilot.database import (
    execute_readonly_query,
    sanitize_identifier,
)
from src.ai_sql_copilot.schema import inspect_database


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "demo_ecommerce.db"


def test_demo_database_schema_and_rows():
    schema = inspect_database(DB_PATH)
    assert set(schema["tables"]) == {"customers", "products", "orders", "order_items"}
    assert schema["tables"]["customers"]["row_count"] == 60
    assert schema["tables"]["products"]["row_count"] == 12
    assert schema["tables"]["orders"]["row_count"] == 300
    assert schema["tables"]["order_items"]["row_count"] == 761
    assert len(schema["relationships"]) == 3


def test_readonly_join_query():
    dataframe = execute_readonly_query(
        DB_PATH,
        """
        SELECT c.region, COUNT(DISTINCT o.order_id) AS orders
        FROM customers c JOIN orders o ON o.customer_id = c.customer_id
        GROUP BY c.region
        """,
    )
    assert set(dataframe.columns) == {"region", "orders"}
    assert int(dataframe["orders"].sum()) == 300


def test_readonly_connection_blocks_write():
    with pytest.raises(Exception):
        execute_readonly_query(DB_PATH, "DELETE FROM orders")


def test_sanitize_identifier():
    assert sanitize_identifier("Revenue 2026!") == "revenue_2026"
    assert sanitize_identifier("123") == "t_123"
