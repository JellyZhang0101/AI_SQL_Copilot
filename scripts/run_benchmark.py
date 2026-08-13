from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ai_sql_copilot.config import LLMSettings
from src.ai_sql_copilot.evaluation import benchmark_records_dataframe, load_benchmark, run_benchmark
from src.ai_sql_copilot.llm import DemoSQLGenerator, SQLLLM
from src.ai_sql_copilot.prompts import list_prompt_versions
from src.ai_sql_copilot.reporting import benchmark_markdown
from src.ai_sql_copilot.schema import inspect_database


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the AI SQL Copilot benchmark.")
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "demo_ecommerce.db")
    parser.add_argument("--cases", type=Path, default=ROOT / "data" / "benchmark.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "reports")
    parser.add_argument("--use-llm", action="store_true", help="Use configured API instead of deterministic demo generator.")
    parser.add_argument(
        "--prompt-version",
        choices=list_prompt_versions(),
        default=None,
        help="Prompt template used for a real-model run.",
    )
    parser.add_argument("--disable-cache", action="store_true", help="Disable generation cache for this run.")
    parser.add_argument("--label", default="benchmark_latest", help="Output filename prefix.")
    args = parser.parse_args()

    settings = LLMSettings.from_env()
    if args.prompt_version:
        settings = replace(settings, prompt_version=args.prompt_version)
    if args.disable_cache:
        settings = replace(settings, cache_enabled=False)

    if args.use_llm:
        if not settings.enabled:
            raise SystemExit("--use-llm requires OPENAI_API_KEY.")
        generator = SQLLLM(settings)
    else:
        generator = DemoSQLGenerator()

    schema = inspect_database(args.db)
    cases = load_benchmark(args.cases)
    summary = run_benchmark(generator, args.db, schema, cases)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.output_dir / f"{args.label}.json"
    csv_path = args.output_dir / f"{args.label}.csv"
    md_path = args.output_dir / f"{args.label}.md"
    json_path.write_text(summary.model_dump_json(indent=2), encoding="utf-8")
    benchmark_records_dataframe(summary).to_csv(csv_path, index=False, encoding="utf-8-sig")
    md_path.write_text(benchmark_markdown(summary), encoding="utf-8")

    print(json.dumps({
        "total": summary.total,
        "semantic_passed": summary.passed,
        "strict_passed": summary.strict_passed,
        "execution_success_rate": summary.execution_success_rate,
        "semantic_accuracy": summary.semantic_accuracy,
        "strict_contract_accuracy": summary.strict_contract_accuracy,
        "p50_latency_ms": summary.p50_latency_ms,
        "p95_latency_ms": summary.p95_latency_ms,
        "total_tokens": summary.total_tokens,
        "json_report": str(json_path),
        "csv_report": str(csv_path),
        "markdown_report": str(md_path),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
