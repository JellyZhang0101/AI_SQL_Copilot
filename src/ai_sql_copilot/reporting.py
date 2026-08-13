from __future__ import annotations

from datetime import datetime, timezone

from .models import BenchmarkSummary


def benchmark_markdown(summary: BenchmarkSummary, *, title: str = "Text-to-SQL Benchmark") -> str:
    lines = [
        f"# {title}",
        "",
        f"Generated at: {datetime.now(timezone.utc).isoformat()}",
        "",
        "> v0.4 uses dual evaluation: Semantic Accuracy is the primary task metric; Strict Contract Accuracy keeps the v0.3 exact output check for format discipline.",
        "",
        "## Overall metrics",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Semantic passed | {summary.passed}/{summary.total} |",
        f"| Semantic accuracy | {summary.semantic_accuracy:.1%} |",
        f"| Strict passed | {summary.strict_passed}/{summary.total} |",
        f"| Strict contract accuracy | {summary.strict_contract_accuracy:.1%} |",
        f"| Execution success | {summary.execution_success_rate:.1%} |",
        f"| Repair rate | {summary.repair_rate:.1%} |",
        f"| Cache hit rate | {summary.cache_hit_rate:.1%} |",
        f"| Average latency | {summary.average_latency_ms:.2f} ms |",
        f"| P50 latency | {summary.p50_latency_ms:.2f} ms |",
        f"| P95 latency | {summary.p95_latency_ms:.2f} ms |",
        f"| Total tokens | {summary.total_tokens} |",
        "",
        "## Accuracy by difficulty",
        "",
        "| Difficulty | Semantic | Strict | Execution |",
        "|---|---:|---:|---:|",
    ]
    for name, metric in summary.difficulty_metrics.items():
        lines.append(
            f"| {name} | {metric['semantic_accuracy']:.1%} | "
            f"{metric['strict_contract_accuracy']:.1%} | {metric['execution_success_rate']:.1%} |"
        )
    lines.extend([
        "",
        "## Accuracy by category",
        "",
        "| Category | Semantic | Strict | Execution |",
        "|---|---:|---:|---:|",
    ])
    for name, metric in summary.category_metrics.items():
        lines.append(
            f"| {name} | {metric['semantic_accuracy']:.1%} | "
            f"{metric['strict_contract_accuracy']:.1%} | {metric['execution_success_rate']:.1%} |"
        )

    semantic_only = [record for record in summary.records if record.semantic_match and not record.strict_match]
    lines.extend(["", "## Semantic-only passes", ""])
    if not semantic_only:
        lines.append("No semantic-only passes.")
    else:
        for record in semantic_only:
            lines.extend(
                [
                    f"- **{record.case_id}** {record.question}",
                    f"  - Strict mismatch: `{record.strict_mismatch_reason or 'unknown'}`",
                    f"  - Semantic column mapping: `{record.semantic_column_mapping}`",
                ]
            )

    lines.extend(["", "## Semantic failures", ""])
    failures = [record for record in summary.records if not record.semantic_match]
    if not failures:
        lines.append("No semantic failures.")
    else:
        for record in failures:
            reason = record.semantic_mismatch_reason or record.error or record.error_type or "unknown"
            lines.extend(
                [
                    f"### {record.case_id}: {record.question}",
                    "",
                    f"- Stage: `{record.error_stage or 'comparison'}`",
                    f"- Type: `{record.error_type or 'semantic_result_mismatch'}`",
                    f"- Semantic reason: {reason}",
                    f"- Strict reason: {record.strict_mismatch_reason or 'n/a'}",
                    "",
                    "```sql",
                    record.generated_sql or "-- generation failed",
                    "```",
                    "",
                ]
            )
    return "\n".join(lines)


def experiment_comparison_markdown(summaries: dict[str, BenchmarkSummary]) -> str:
    lines = [
        "# Text-to-SQL Experiment Comparison",
        "",
        f"Generated at: {datetime.now(timezone.utc).isoformat()}",
        "",
        "| Experiment | Model | Prompt | Semantic | Strict | Execution | P50 ms | P95 ms | Tokens |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for label, summary in summaries.items():
        first = summary.records[0] if summary.records else None
        lines.append(
            "| {label} | {model} | {prompt} | {semantic:.1%} | {strict:.1%} | {execution:.1%} | "
            "{p50:.2f} | {p95:.2f} | {tokens} |".format(
                label=label,
                model=first.model if first else "unknown",
                prompt=first.prompt_version if first else "unknown",
                semantic=summary.semantic_accuracy,
                strict=summary.strict_contract_accuracy,
                execution=summary.execution_success_rate,
                p50=summary.p50_latency_ms,
                p95=summary.p95_latency_ms,
                tokens=summary.total_tokens,
            )
        )
    return "\n".join(lines) + "\n"
