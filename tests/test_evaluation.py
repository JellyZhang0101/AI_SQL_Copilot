from pathlib import Path

import pandas as pd

from src.ai_sql_copilot.evaluation import (
    compare_dataframes,
    compare_dataframes_semantic,
    dataframes_match,
    load_benchmark,
    run_benchmark,
)
from src.ai_sql_copilot.llm import DemoSQLGenerator
from src.ai_sql_copilot.schema import inspect_database


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "demo_ecommerce.db"
BENCHMARK_PATH = ROOT / "data" / "benchmark.json"


def test_dataframe_match_order_insensitive():
    left = pd.DataFrame({"name": ["b", "a"], "value": [2.0, 1.0]})
    right = pd.DataFrame({"name": ["a", "b"], "value": [1, 2]})
    assert dataframes_match(left, right, ordered=False)
    assert not dataframes_match(left, right, ordered=True)


def test_dataframe_comparison_explains_column_and_value_mismatch():
    matched, reason = compare_dataframes(
        pd.DataFrame({"actual": [1]}),
        pd.DataFrame({"expected": [1]}),
        ordered=True,
    )
    assert not matched
    assert reason and reason.startswith("column_mismatch")

    matched, reason = compare_dataframes(
        pd.DataFrame({"value": [2]}),
        pd.DataFrame({"value": [1]}),
        ordered=True,
    )
    assert not matched
    assert reason and reason.startswith("value_mismatch")


def test_semantic_comparison_accepts_aliases_and_numeric_rounding():
    actual = pd.DataFrame({"region": ["华北"], "total_sales": [318652.249999]})
    expected = pd.DataFrame({"region": ["华北"], "total_revenue": [318652.25]})
    matched, reason, mapping = compare_dataframes_semantic(actual, expected, ordered=True)
    assert matched
    assert reason is None
    assert mapping == {"region": "region", "total_revenue": "total_sales"}


def test_semantic_comparison_accepts_extra_columns():
    actual = pd.DataFrame(
        {"product_id": [1, 2], "product_name": ["A", "B"], "units": [10, 8]}
    )
    expected = pd.DataFrame({"product_name": ["A", "B"], "units_sold": [10, 8]})
    matched, _, mapping = compare_dataframes_semantic(actual, expected, ordered=True)
    assert matched
    assert mapping["product_name"] == "product_name"
    assert mapping["units_sold"] == "units"


def test_semantic_comparison_can_ignore_unrequested_expected_column_and_order():
    actual = pd.DataFrame(
        {"customer_id": [2, 1], "customer_name": ["B", "A"], "total": [20.0, 10.0]}
    )
    expected = pd.DataFrame(
        {"customer_name": ["A", "B"], "region": ["华北", "华东"], "total_spend": [10, 20]}
    )
    matched, _, _ = compare_dataframes_semantic(
        actual,
        expected,
        ordered=False,
        expected_columns=["customer_name", "total_spend"],
    )
    assert matched


def test_semantic_comparison_rejects_material_value_error():
    actual = pd.DataFrame({"category": ["A"], "avg_discount": [0.1]})
    expected = pd.DataFrame({"category": ["A"], "average_discount_pct": [10.0]})
    matched, reason, _ = compare_dataframes_semantic(actual, expected, ordered=False)
    assert not matched
    assert reason is not None


def test_demo_benchmark_is_reproducible():
    schema = inspect_database(DB_PATH)
    cases = load_benchmark(BENCHMARK_PATH)
    summary = run_benchmark(DemoSQLGenerator(), DB_PATH, schema, cases)
    assert summary.total == 20
    assert summary.passed == 20
    assert summary.strict_passed == 20
    assert summary.execution_success_rate == 1.0
    assert summary.result_accuracy == 1.0
    assert summary.semantic_accuracy == 1.0
    assert summary.strict_contract_accuracy == 1.0
    assert summary.p50_latency_ms >= 0
    assert summary.p95_latency_ms >= summary.p50_latency_ms
    assert summary.total_tokens == 0
    assert summary.difficulty_metrics["hard"]["total"] >= 1
    assert summary.category_metrics["anti_join"]["semantic_accuracy"] == 1.0
