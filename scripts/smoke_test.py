from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ai_sql_copilot.llm import DemoSQLGenerator
from src.ai_sql_copilot.pipeline import QueryPipeline
from src.ai_sql_copilot.schema import inspect_database


def main() -> None:
    db_path = ROOT / "data" / "demo_ecommerce.db"
    schema = inspect_database(db_path)
    result, dataframe = QueryPipeline(DemoSQLGenerator()).run(
        "各地区的总销售额是多少？",
        db_path,
        schema,
    )
    assert result.row_count == 4
    assert list(dataframe.columns) == ["region", "total_revenue"]
    print("Smoke test passed")
    print(result.generated_sql)
    print(dataframe.to_string(index=False))


if __name__ == "__main__":
    main()
