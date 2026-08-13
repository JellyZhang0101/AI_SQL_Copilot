from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from itertools import permutations
from numbers import Number
from pathlib import Path
from typing import Any

import pandas as pd

from .database import execute_readonly_query
from .errors import classify_error
from .models import BenchmarkCase, BenchmarkRecord, BenchmarkSummary, SQLGeneration
from .pipeline import QueryPipeline
from .schema import schema_table_names
from .sql_guard import validate_and_limit_sql


def load_benchmark(path: str | Path) -> list[BenchmarkCase]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return [BenchmarkCase.model_validate(item) for item in payload]


def _normalize_value(value: Any) -> Any:
    if pd.isna(value):
        return None
    if isinstance(value, float):
        if math.isclose(value, round(value), rel_tol=0, abs_tol=1e-9):
            return int(round(value))
        return round(value, 6)
    return value


def _canonical_rows(dataframe: pd.DataFrame, ordered: bool) -> tuple[list[str], list[tuple[Any, ...]]]:
    columns = [str(column) for column in dataframe.columns]
    rows = [tuple(_normalize_value(value) for value in row) for row in dataframe.itertuples(index=False, name=None)]
    if not ordered:
        rows = sorted(rows, key=lambda row: tuple("" if value is None else str(value) for value in row))
    return columns, rows


def compare_dataframes(
    actual: pd.DataFrame,
    expected: pd.DataFrame,
    *,
    ordered: bool,
) -> tuple[bool, str | None]:
    """Strict output-contract comparison used by v0.3 and retained in v0.4."""

    actual_columns, actual_rows = _canonical_rows(actual, ordered)
    expected_columns, expected_rows = _canonical_rows(expected, ordered)
    if actual_columns != expected_columns:
        return False, f"column_mismatch: actual={actual_columns}, expected={expected_columns}"
    if len(actual_rows) != len(expected_rows):
        return False, f"row_count_mismatch: actual={len(actual_rows)}, expected={len(expected_rows)}"
    for index, (actual_row, expected_row) in enumerate(zip(actual_rows, expected_rows, strict=True)):
        if actual_row != expected_row:
            return False, f"value_mismatch_at_row_{index}: actual={actual_row}, expected={expected_row}"
    return True, None


def dataframes_match(actual: pd.DataFrame, expected: pd.DataFrame, *, ordered: bool) -> bool:
    matched, _ = compare_dataframes(actual, expected, ordered=ordered)
    return matched


def _is_number(value: Any) -> bool:
    return isinstance(value, Number) and not isinstance(value, bool)


def _values_equivalent(actual: Any, expected: Any, *, abs_tol: float, rel_tol: float) -> bool:
    if pd.isna(actual) and pd.isna(expected):
        return True
    if pd.isna(actual) or pd.isna(expected):
        return False
    if _is_number(actual) and _is_number(expected):
        return math.isclose(float(actual), float(expected), rel_tol=rel_tol, abs_tol=abs_tol)
    return str(actual) == str(expected)


def _rows_equivalent(
    actual_row: tuple[Any, ...],
    expected_row: tuple[Any, ...],
    *,
    abs_tol: float,
    rel_tol: float,
) -> bool:
    return all(
        _values_equivalent(a, e, abs_tol=abs_tol, rel_tol=rel_tol)
        for a, e in zip(actual_row, expected_row, strict=True)
    )


def _projected_rows_match(
    actual: pd.DataFrame,
    expected: pd.DataFrame,
    *,
    ordered: bool,
    abs_tol: float,
    rel_tol: float,
) -> tuple[bool, str | None]:
    if len(actual) != len(expected):
        return False, f"row_count_mismatch: actual={len(actual)}, expected={len(expected)}"

    actual_rows = list(actual.itertuples(index=False, name=None))
    expected_rows = list(expected.itertuples(index=False, name=None))
    if ordered:
        for index, (actual_row, expected_row) in enumerate(zip(actual_rows, expected_rows, strict=True)):
            if not _rows_equivalent(actual_row, expected_row, abs_tol=abs_tol, rel_tol=rel_tol):
                return False, f"semantic_value_mismatch_at_row_{index}: actual={actual_row}, expected={expected_row}"
        return True, None

    unmatched = list(range(len(actual_rows)))
    for expected_index, expected_row in enumerate(expected_rows):
        match_index = next(
            (
                actual_index
                for actual_index in unmatched
                if _rows_equivalent(
                    actual_rows[actual_index],
                    expected_row,
                    abs_tol=abs_tol,
                    rel_tol=rel_tol,
                )
            ),
            None,
        )
        if match_index is None:
            return False, f"semantic_row_missing: expected_row_{expected_index}={expected_row}"
        unmatched.remove(match_index)
    return True, None


def compare_dataframes_semantic(
    actual: pd.DataFrame,
    expected: pd.DataFrame,
    *,
    ordered: bool,
    expected_columns: list[str] | None = None,
    abs_tol: float = 0.01,
    rel_tol: float = 1e-6,
) -> tuple[bool, str | None, dict[str, str]]:
    """Compare result meaning while tolerating aliases and extra projected columns.

    The expected result remains the source of truth. Each required expected column must
    be represented by one actual output column whose row values match. Extra actual
    columns are allowed. Numeric values use a small tolerance so unrounded model SQL
    can match a rounded ground-truth result without hiding material errors.
    """

    required = expected_columns or [str(column) for column in expected.columns]
    missing_expected = [column for column in required if column not in expected.columns]
    if missing_expected:
        return False, f"invalid_benchmark_columns: {missing_expected}", {}

    expected_view = expected.loc[:, required]
    if len(actual) != len(expected_view):
        return False, f"row_count_mismatch: actual={len(actual)}, expected={len(expected_view)}", {}
    if len(actual.columns) < len(required):
        return False, f"projection_mismatch: actual_columns={list(actual.columns)}, required_count={len(required)}", {}

    actual_columns = [str(column) for column in actual.columns]
    best_reason: str | None = None
    for candidate_columns in permutations(actual_columns, len(required)):
        actual_view = actual.loc[:, list(candidate_columns)]
        matched, reason = _projected_rows_match(
            actual_view,
            expected_view,
            ordered=ordered,
            abs_tol=abs_tol,
            rel_tol=rel_tol,
        )
        if matched:
            mapping = dict(zip(required, candidate_columns, strict=True))
            return True, None, mapping
        best_reason = best_reason or reason

    return (
        False,
        best_reason
        or f"semantic_projection_mismatch: actual={actual_columns}, expected={required}",
        {},
    )


def _percentile(values: list[float], percentile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 2)
    position = (len(ordered) - 1) * percentile
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return round(ordered[lower], 2)
    fraction = position - lower
    return round(ordered[lower] + (ordered[upper] - ordered[lower]) * fraction, 2)


def error_stage(error_type: str) -> str:
    if error_type in {"model_output_error", "unexpected_error"}:
        return "generation"
    if error_type == "validation_error":
        return "validation"
    if error_type in {
        "timeout",
        "unknown_table",
        "unknown_column",
        "sql_syntax",
        "ambiguous_column",
        "database_operational_error",
    }:
        return "execution"
    return "unknown"


class _CapturingGenerator:
    def __init__(self, generator: Any):
        self.generator = generator
        self.last_generation: SQLGeneration | None = None
        self.supports_repair = bool(getattr(generator, "supports_repair", True))
        self.provider_name = getattr(generator, "provider_name", "unknown")
        self.model_name = getattr(generator, "model_name", "unknown")
        self.prompt_version = getattr(generator, "prompt_version", "unknown")

    def generate(self, *args: Any, **kwargs: Any) -> SQLGeneration:
        self.last_generation = self.generator.generate(*args, **kwargs)
        return self.last_generation


def _slice_metrics(records: list[BenchmarkRecord], field: str) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[BenchmarkRecord]] = defaultdict(list)
    for record in records:
        grouped[str(getattr(record, field))].append(record)
    metrics: dict[str, dict[str, Any]] = {}
    for key, group in sorted(grouped.items()):
        total = len(group)
        semantic_passed = sum(record.semantic_match for record in group)
        strict_passed = sum(record.strict_match for record in group)
        successes = sum(record.execution_success for record in group)
        latencies = [record.latency_ms for record in group if record.execution_success]
        metrics[key] = {
            "total": total,
            "passed": semantic_passed,
            "accuracy": round(semantic_passed / total, 4) if total else 0.0,
            "semantic_accuracy": round(semantic_passed / total, 4) if total else 0.0,
            "strict_contract_accuracy": round(strict_passed / total, 4) if total else 0.0,
            "execution_success_rate": round(successes / total, 4) if total else 0.0,
            "average_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
        }
    return metrics


def evaluate_result_pair(
    actual: pd.DataFrame,
    expected: pd.DataFrame,
    case: BenchmarkCase,
) -> tuple[bool, str | None, bool, str | None, dict[str, str]]:
    strict_match, strict_reason = compare_dataframes(actual, expected, ordered=case.ordered)
    semantic_ordered = case.ordered if case.semantic_ordered is None else case.semantic_ordered
    semantic_match, semantic_reason, mapping = compare_dataframes_semantic(
        actual,
        expected,
        ordered=semantic_ordered,
        expected_columns=case.semantic_expected_columns,
        abs_tol=case.numeric_abs_tol,
        rel_tol=case.numeric_rel_tol,
    )
    return semantic_match, semantic_reason, strict_match, strict_reason, mapping


def _comparison_status(semantic_match: bool, strict_match: bool) -> str:
    if semantic_match and strict_match:
        return "semantic_and_strict"
    if semantic_match:
        return "semantic_only"
    return "failed"


def run_benchmark(
    generator: Any,
    db_path: str | Path,
    schema: dict[str, Any],
    cases: list[BenchmarkCase],
    *,
    max_rows: int = 500,
    timeout_seconds: float = 5.0,
    repeat_index: int = 1,
) -> BenchmarkSummary:
    records: list[BenchmarkRecord] = []
    capturing_generator = _CapturingGenerator(generator)
    pipeline = QueryPipeline(
        capturing_generator,
        max_rows=max_rows,
        timeout_seconds=timeout_seconds,
    )
    allowed_tables = schema_table_names(schema)

    for case in cases:
        capturing_generator.last_generation = None
        try:
            expected_validation = validate_and_limit_sql(
                case.expected_sql,
                allowed_tables,
                max_rows=max_rows,
            )
            expected = execute_readonly_query(
                db_path,
                expected_validation.sql,
                timeout_seconds=timeout_seconds,
            )
            result, actual = pipeline.run(case.question, db_path, schema)
            semantic_match, semantic_reason, strict_match, strict_reason, mapping = evaluate_result_pair(
                actual, expected, case
            )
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
                    comparison_status=_comparison_status(semantic_match, strict_match),
                    repaired=result.repaired,
                    latency_ms=result.trace.total_ms,
                    provider=result.metadata.provider,
                    model=result.metadata.model,
                    prompt_version=result.metadata.prompt_version,
                    cache_hit=result.trace.cache_hits > 0,
                    input_tokens=result.trace.input_tokens,
                    output_tokens=result.trace.output_tokens,
                    total_tokens=result.trace.total_tokens,
                    repeat_index=repeat_index,
                    generated_sql=result.generated_sql,
                    executed_sql=result.executed_sql,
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
            generation = capturing_generator.last_generation
            error_type = classify_error(exc)
            metadata = generation.metadata if generation is not None else None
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
                    provider=metadata.provider if metadata else capturing_generator.provider_name,
                    model=metadata.model if metadata else capturing_generator.model_name,
                    prompt_version=(metadata.prompt_version if metadata else capturing_generator.prompt_version),
                    cache_hit=bool(metadata.cached) if metadata else False,
                    input_tokens=int(metadata.input_tokens or 0) if metadata else 0,
                    output_tokens=int(metadata.output_tokens or 0) if metadata else 0,
                    total_tokens=int(metadata.total_tokens or 0) if metadata else 0,
                    repeat_index=repeat_index,
                    generated_sql=generation.sql if generation else "",
                    expected_sql=case.expected_sql,
                    error_type=error_type,
                    error_stage=error_stage(error_type),
                    error=str(exc),
                )
            )

    return summarize_records(records)


def summarize_records(records: list[BenchmarkRecord]) -> BenchmarkSummary:
    total = len(records)
    semantic_passed = sum(record.semantic_match for record in records)
    strict_passed = sum(record.strict_match for record in records)
    execution_successes = sum(record.execution_success for record in records)
    repairs = sum(record.repaired for record in records)
    cache_hits = sum(record.cache_hit for record in records)
    latencies = [record.latency_ms for record in records if record.execution_success]
    error_breakdown = Counter(
        record.error_type for record in records if record.error_type is not None
    )
    semantic_accuracy = round(semantic_passed / total, 4) if total else 0.0
    strict_accuracy = round(strict_passed / total, 4) if total else 0.0
    return BenchmarkSummary(
        total=total,
        passed=semantic_passed,
        strict_passed=strict_passed,
        execution_success_rate=round(execution_successes / total, 4) if total else 0.0,
        result_accuracy=semantic_accuracy,
        semantic_accuracy=semantic_accuracy,
        strict_contract_accuracy=strict_accuracy,
        repair_rate=round(repairs / total, 4) if total else 0.0,
        cache_hit_rate=round(cache_hits / total, 4) if total else 0.0,
        average_latency_ms=round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
        p50_latency_ms=_percentile(latencies, 0.50),
        p95_latency_ms=_percentile(latencies, 0.95),
        total_input_tokens=sum(record.input_tokens for record in records),
        total_output_tokens=sum(record.output_tokens for record in records),
        total_tokens=sum(record.total_tokens for record in records),
        error_breakdown=dict(sorted(error_breakdown.items())),
        category_metrics=_slice_metrics(records, "category"),
        difficulty_metrics=_slice_metrics(records, "difficulty"),
        records=records,
    )


def benchmark_records_dataframe(summary: BenchmarkSummary) -> pd.DataFrame:
    return pd.DataFrame([record.model_dump() for record in summary.records])


def benchmark_comparison_dataframe(summaries: dict[str, BenchmarkSummary]) -> pd.DataFrame:
    rows = []
    for label, summary in summaries.items():
        first = summary.records[0] if summary.records else None
        rows.append(
            {
                "experiment": label,
                "provider": first.provider if first else "unknown",
                "model": first.model if first else "unknown",
                "prompt_version": first.prompt_version if first else "unknown",
                "semantic_passed": summary.passed,
                "strict_passed": summary.strict_passed,
                "total": summary.total,
                "semantic_accuracy": summary.semantic_accuracy,
                "strict_contract_accuracy": summary.strict_contract_accuracy,
                "execution_success_rate": summary.execution_success_rate,
                "repair_rate": summary.repair_rate,
                "cache_hit_rate": summary.cache_hit_rate,
                "average_latency_ms": summary.average_latency_ms,
                "p50_latency_ms": summary.p50_latency_ms,
                "p95_latency_ms": summary.p95_latency_ms,
                "total_tokens": summary.total_tokens,
            }
        )
    return pd.DataFrame(rows)
