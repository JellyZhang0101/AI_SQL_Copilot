import pytest

from src.ai_sql_copilot.sql_guard import UnsafeSQLError, validate_and_limit_sql


ALLOWED = {"orders", "customers", "products", "order_items"}


def test_allows_select_and_enforces_outer_limit():
    result = validate_and_limit_sql(
        "SELECT status, COUNT(*) AS total FROM orders GROUP BY status",
        ALLOWED,
        max_rows=100,
    )
    assert result.sql.startswith("SELECT * FROM (")
    assert result.sql.endswith("LIMIT 100")
    assert result.generated_sql.startswith("SELECT status")
    assert result.referenced_tables == {"orders"}


def test_existing_large_limit_is_still_capped():
    result = validate_and_limit_sql("SELECT * FROM orders LIMIT 10000", ALLOWED, max_rows=100)
    assert "LIMIT 10000" in result.sql
    assert result.sql.endswith("LIMIT 100")


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM orders",
        "DROP TABLE orders",
        "SELECT * FROM orders; DELETE FROM orders",
        "PRAGMA table_info(orders)",
        "ATTACH DATABASE 'x.db' AS other",
        "SELECT load_extension('evil')",
        "SELECT writefile('/tmp/x', 'abc')",
    ],
)
def test_blocks_unsafe_sql(sql):
    with pytest.raises(UnsafeSQLError):
        validate_and_limit_sql(sql, ALLOWED)


def test_blocks_unknown_table():
    with pytest.raises(UnsafeSQLError, match="未授权"):
        validate_and_limit_sql("SELECT * FROM secret_table", ALLOWED)


def test_allows_cte_alias_and_multiple_real_tables():
    result = validate_and_limit_sql(
        "WITH regional AS ("
        "SELECT c.region, COUNT(*) AS total FROM customers c "
        "JOIN orders o ON o.customer_id = c.customer_id GROUP BY c.region"
        ") SELECT * FROM regional",
        ALLOWED,
    )
    assert result.referenced_tables == {"customers", "orders"}


def test_semicolon_inside_string_is_not_a_second_statement():
    result = validate_and_limit_sql("SELECT ';' AS marker FROM orders LIMIT 1", ALLOWED)
    assert result.referenced_tables == {"orders"}


def test_trailing_semicolon_is_allowed():
    result = validate_and_limit_sql("SELECT COUNT(*) FROM orders;", ALLOWED)
    assert result.referenced_tables == {"orders"}
