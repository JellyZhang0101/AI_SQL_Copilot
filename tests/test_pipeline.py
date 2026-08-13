from pathlib import Path

from src.ai_sql_copilot.llm import DemoSQLGenerator
from src.ai_sql_copilot.pipeline import QueryPipeline
from src.ai_sql_copilot.schema import inspect_database


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "demo_ecommerce.db"


def test_demo_pipeline_multitable_query():
    schema = inspect_database(DB_PATH)
    pipeline = QueryPipeline(DemoSQLGenerator(), max_rows=500)
    result, dataframe = pipeline.run("各地区的总销售额是多少？", DB_PATH, schema)

    assert result.repaired is False
    assert result.row_count == 4
    assert set(result.referenced_tables) == {"customers", "orders", "order_items", "products"}
    assert list(dataframe.columns) == ["region", "total_revenue"]
    assert result.trace.total_ms >= 0
    assert result.metadata.provider == "offline-demo"
    assert result.trace.total_tokens == 0


def test_manual_sql_uses_same_guard():
    schema = inspect_database(DB_PATH)
    pipeline = QueryPipeline(DemoSQLGenerator(), max_rows=50)
    result, dataframe = pipeline.run_manual_sql(
        "统计订单",
        "SELECT status, COUNT(*) AS order_count FROM orders GROUP BY status",
        DB_PATH,
        schema,
    )
    assert len(dataframe) > 0
    assert result.trace.generation_ms == 0
    assert result.executed_sql.endswith("LIMIT 50")
