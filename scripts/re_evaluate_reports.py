from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ai_sql_copilot.database import execute_readonly_query
from src.ai_sql_copilot.evaluation import (
    benchmark_records_dataframe,
    evaluate_result_pair,
    load_benchmark,
    summarize_records,
)
from src.ai_sql_copilot.errors import classify_error
from src.ai_sql_copilot.models import BenchmarkRecord
from src.ai_sql_copilot.reporting import benchmark_markdown, experiment_comparison_markdown
from src.ai_sql_copilot.schema import inspect_database, schema_table_names
from src.ai_sql_copilot.sql_guard import validate_and_limit_sql


def _as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"true", "1", "yes"}


def _as_int(value) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def _as_float(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def reevaluate_csv(
    csv_path: Path,
    db_path: Path,
    cases_path: Path,
    *,
    max_rows: int = 500,
    timeout_seconds: float = 5.0,
):
    cases = {case.id: case for case in load_benchmark(cases_path)}
    schema = inspect_database(db_path)
    allowed_tables = schema_table_names(schema)
    frame = pd.read_csv(csv_path)
    records: list[BenchmarkRecord] = []

    for _, row in frame.iterrows():
        case_id = str(row.get("case_id", ""))
        case = cases.get(case_id)
        if case is None:
            raise ValueError(f"Unknown benchmark case in {csv_path.name}: {case_id}")
        generated_sql = str(row.get("generated_sql", "") or "")
        try:
            expected_validation = validate_and_limit_sql(case.expected_sql, allowed_tables, max_rows=max_rows)
            actual_validation = validate_and_limit_sql(generated_sql, allowed_tables, max_rows=max_rows)
            expected = execute_readonly_query(db_path, expected_validation.sql, timeout_seconds=timeout_seconds)
            actual = execute_readonly_query(db_path, actual_validation.sql, timeout_seconds=timeout_seconds)
            semantic_match, semantic_reason, strict_match, strict_reason, mapping = evaluate_result_pair(
                actual, expected, case
            )
            status = "semantic_and_strict" if semantic_match and strict_match else "semantic_only" if semantic_match else "failed"
            records.append(
                BenchmarkRecord(
                    case_id=case.id,
                    question=case.question,
                    category=case.category,
                    difficulty=case.difficulty,
                    passed=semantic_match,
                    execution_success=True,
                    result_match=semantic_match,
                    semantic_match=semantic_match,
                    strict_match=strict_match,
                    comparison_status=status,
                    repaired=_as_bool(row.get("repaired", False)),
                    latency_ms=_as_float(row.get("latency_ms", 0)),
                    provider=str(row.get("provider", "unknown")),
                    model=str(row.get("model", "unknown")),
                    prompt_version=str(row.get("prompt_version", "unknown")),
                    cache_hit=_as_bool(row.get("cache_hit", False)),
                    input_tokens=_as_int(row.get("input_tokens", 0)),
                    output_tokens=_as_int(row.get("output_tokens", 0)),
                    total_tokens=_as_int(row.get("total_tokens", 0)),
                    repeat_index=_as_int(row.get("repeat_index", 1)) or 1,
                    generated_sql=generated_sql,
                    executed_sql=actual_validation.sql,
                    expected_sql=case.expected_sql,
                    error_type=None if semantic_match else "semantic_result_mismatch",
                    error_stage=None if semantic_match else "comparison",
                    mismatch_reason=semantic_reason,
                    semantic_mismatch_reason=semantic_reason,
                    strict_mismatch_reason=strict_reason,
                    semantic_column_mapping=mapping,
                )
            )
        except Exception as exc:
            error_type = classify_error(exc)
            records.append(
                BenchmarkRecord(
                    case_id=case.id,
                    question=case.question,
                    category=case.category,
                    difficulty=case.difficulty,
                    passed=False,
                    execution_success=False,
                    result_match=False,
                    semantic_match=False,
                    strict_match=False,
                    comparison_status="failed",
                    repaired=_as_bool(row.get("repaired", False)),
                    latency_ms=_as_float(row.get("latency_ms", 0)),
                    provider=str(row.get("provider", "unknown")),
                    model=str(row.get("model", "unknown")),
                    prompt_version=str(row.get("prompt_version", "unknown")),
                    cache_hit=_as_bool(row.get("cache_hit", False)),
                    input_tokens=_as_int(row.get("input_tokens", 0)),
                    output_tokens=_as_int(row.get("output_tokens", 0)),
                    total_tokens=_as_int(row.get("total_tokens", 0)),
                    repeat_index=_as_int(row.get("repeat_index", 1)) or 1,
                    generated_sql=generated_sql,
                    expected_sql=case.expected_sql,
                    error_type=error_type,
                    error_stage="execution",
                    error=str(exc),
                )
            )
    return summarize_records(records)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Re-evaluate existing benchmark CSVs with the v0.4 semantic + strict comparator without calling an LLM."
    )
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "demo_ecommerce.db")
    parser.add_argument("--cases", type=Path, default=ROOT / "data" / "benchmark.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "reports" / "reevaluated_v04")
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    comparison = []
    summaries = {}
    for csv_path in args.inputs:
        summary = reevaluate_csv(csv_path, args.db, args.cases)
        label = f"{csv_path.stem}_v04"
        json_path = args.output_dir / f"{label}.json"
        out_csv = args.output_dir / f"{label}.csv"
        md_path = args.output_dir / f"{label}.md"
        json_path.write_text(summary.model_dump_json(indent=2), encoding="utf-8")
        benchmark_records_dataframe(summary).to_csv(out_csv, index=False, encoding="utf-8-sig")
        md_path.write_text(benchmark_markdown(summary, title=label), encoding="utf-8")
        summaries[csv_path.stem] = summary
        comparison.append(
            {
                "experiment": csv_path.stem,
                "semantic_accuracy": summary.semantic_accuracy,
                "strict_contract_accuracy": summary.strict_contract_accuracy,
                "execution_success_rate": summary.execution_success_rate,
                "p50_latency_ms": summary.p50_latency_ms,
                "p95_latency_ms": summary.p95_latency_ms,
                "total_tokens": summary.total_tokens,
            }
        )

    comparison_frame = pd.DataFrame(comparison)
    comparison_frame.to_csv(args.output_dir / "comparison.csv", index=False, encoding="utf-8-sig")
    (args.output_dir / "comparison.json").write_text(
        json.dumps(comparison, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (args.output_dir / "comparison.md").write_text(
        experiment_comparison_markdown(summaries), encoding="utf-8"
    )
    print(comparison_frame.to_string(index=False))


if __name__ == "__main__":
    main()
