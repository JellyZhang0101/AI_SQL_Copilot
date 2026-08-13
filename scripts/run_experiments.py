from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ai_sql_copilot.config import LLMSettings
from src.ai_sql_copilot.evaluation import (
    benchmark_comparison_dataframe,
    benchmark_records_dataframe,
    load_benchmark,
    run_benchmark,
    summarize_records,
)
from src.ai_sql_copilot.llm import DemoSQLGenerator, SQLLLM
from src.ai_sql_copilot.reporting import benchmark_markdown, experiment_comparison_markdown
from src.ai_sql_copilot.schema import inspect_database


def _slug(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "-", value).strip("-").lower() or "experiment"


def _load_config(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    experiments = payload.get("experiments")
    if not isinstance(experiments, list) or not experiments:
        raise ValueError("Config must contain a non-empty 'experiments' list.")
    return experiments


def _make_generator(spec: dict[str, Any], prompt_version: str):
    experiment_type = spec.get("type", "openai_compatible")
    if experiment_type == "demo":
        return DemoSQLGenerator(prompt_version=prompt_version)
    api_key_env = str(spec.get("api_key_env", "OPENAI_API_KEY"))
    api_key = os.getenv(api_key_env, "")
    if not api_key:
        raise RuntimeError(f"Missing API key environment variable: {api_key_env}")
    settings = LLMSettings(
        api_key=api_key,
        base_url=str(spec.get("base_url", "https://api.openai.com/v1")),
        model=str(spec["model"]),
        provider=str(spec.get("provider", "openai-compatible")),
        prompt_version=prompt_version,
        timeout_seconds=float(spec.get("timeout_seconds", 45)),
        cache_enabled=bool(spec.get("cache_enabled", False)),
        cache_path=ROOT / "runtime" / "experiment_cache.db",
    )
    return SQLLLM(settings)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a multi-model, multi-prompt Text-to-SQL experiment matrix.")
    parser.add_argument("--config", type=Path, default=ROOT / "configs" / "models.example.json")
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "demo_ecommerce.db")
    parser.add_argument("--cases", type=Path, default=ROOT / "data" / "benchmark.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "reports" / "experiments")
    parser.add_argument("--repeats", type=int, default=1)
    args = parser.parse_args()
    if args.repeats < 1:
        raise SystemExit("--repeats must be at least 1.")

    schema = inspect_database(args.db)
    cases = load_benchmark(args.cases)
    specs = _load_config(args.config)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    summaries = {}
    skipped = []
    for spec in specs:
        name = str(spec.get("name", spec.get("model", "experiment")))
        prompt_versions = spec.get("prompt_versions") or ["schema_guard_v2"]
        for prompt_version in prompt_versions:
            label = f"{name}__{prompt_version}"
            all_records = []
            try:
                for repeat_index in range(1, args.repeats + 1):
                    generator = _make_generator(spec, str(prompt_version))
                    run_summary = run_benchmark(
                        generator,
                        args.db,
                        schema,
                        cases,
                        repeat_index=repeat_index,
                    )
                    all_records.extend(run_summary.records)
            except RuntimeError as exc:
                skipped.append({"experiment": label, "reason": str(exc)})
                continue

            summary = summarize_records(all_records)
            summaries[label] = summary
            prefix = args.output_dir / _slug(label)
            Path(f"{prefix}.json").write_text(summary.model_dump_json(indent=2), encoding="utf-8")
            benchmark_records_dataframe(summary).to_csv(
                f"{prefix}.csv", index=False, encoding="utf-8-sig"
            )
            Path(f"{prefix}.md").write_text(
                benchmark_markdown(summary, title=label), encoding="utf-8"
            )

    comparison = benchmark_comparison_dataframe(summaries)
    comparison.to_csv(args.output_dir / "comparison.csv", index=False, encoding="utf-8-sig")
    (args.output_dir / "comparison.json").write_text(
        json.dumps(
            {
                "experiments": {
                    label: summary.model_dump(exclude={"records"})
                    for label, summary in summaries.items()
                },
                "skipped": skipped,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (args.output_dir / "comparison.md").write_text(
        experiment_comparison_markdown(summaries), encoding="utf-8"
    )

    print(comparison.to_string(index=False) if not comparison.empty else "No experiments completed.")
    if skipped:
        print("\nSkipped:")
        for item in skipped:
            print(f"- {item['experiment']}: {item['reason']}")


if __name__ == "__main__":
    main()
