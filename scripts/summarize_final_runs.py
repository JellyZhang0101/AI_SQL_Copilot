from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RUN_DIR = ROOT / "reports" / "final" / "runs"
OUT_DIR = ROOT / "reports" / "final"
ASSET_DIR = ROOT / "assets"

RUN_FILES = [
    RUN_DIR / "final_baseline_run1.csv",
    RUN_DIR / "final_schema_guard_run1.csv",
    RUN_DIR / "final_baseline_run2.csv",
    RUN_DIR / "final_schema_guard_run2.csv",
    RUN_DIR / "final_baseline_run3.csv",
    RUN_DIR / "final_schema_guard_run3.csv",
]


def summarize_run(path: Path) -> dict:
    df = pd.read_csv(path)
    prompt = str(df["prompt_version"].iloc[0])
    model = str(df["model"].iloc[0])
    provider = str(df["provider"].iloc[0])
    return {
        "run": path.stem,
        "prompt": prompt,
        "provider": provider,
        "model": model,
        "cases": int(len(df)),
        "semantic_accuracy": float(df["semantic_match"].mean()),
        "strict_contract_accuracy": float(df["strict_match"].mean()),
        "execution_success_rate": float(df["execution_success"].mean()),
        "p50_latency_ms": float(df["latency_ms"].quantile(0.50)),
        "p95_latency_ms": float(df["latency_ms"].quantile(0.95)),
        "total_tokens": int(df["total_tokens"].sum()),
        "avg_tokens_per_case": float(df["total_tokens"].mean()),
    }


def fmt_pct(x: float) -> str:
    return f"{x * 100:.1f}%"


summaries = pd.DataFrame([summarize_run(p) for p in RUN_FILES])
summaries.to_csv(OUT_DIR / "run_summary.csv", index=False)

rows = []
for prompt, grp in summaries.groupby("prompt", sort=False):
    row = {
        "prompt": prompt,
        "runs": int(len(grp)),
        "semantic_accuracy_mean": float(grp["semantic_accuracy"].mean()),
        "semantic_accuracy_sd": float(grp["semantic_accuracy"].std(ddof=1)),
        "strict_contract_accuracy_mean": float(grp["strict_contract_accuracy"].mean()),
        "strict_contract_accuracy_sd": float(grp["strict_contract_accuracy"].std(ddof=1)),
        "execution_success_rate_mean": float(grp["execution_success_rate"].mean()),
        "p50_latency_ms_mean": float(grp["p50_latency_ms"].mean()),
        "p95_latency_ms_mean": float(grp["p95_latency_ms"].mean()),
        "total_tokens_mean": float(grp["total_tokens"].mean()),
        "avg_tokens_per_case_mean": float(grp["avg_tokens_per_case"].mean()),
    }
    rows.append(row)
comparison = pd.DataFrame(rows)
comparison.to_csv(OUT_DIR / "comparison.csv", index=False)
(OUT_DIR / "comparison.json").write_text(
    json.dumps(comparison.to_dict(orient="records"), ensure_ascii=False, indent=2),
    encoding="utf-8",
)

# Per-case stability.
case_frames = []
for p in RUN_FILES:
    df = pd.read_csv(p)
    prompt = str(df["prompt_version"].iloc[0])
    run = p.stem
    case_frames.append(
        df[["case_id", "question", "category", "difficulty", "semantic_match", "strict_match"]]
        .assign(prompt=prompt, run=run)
    )
all_cases = pd.concat(case_frames, ignore_index=True)
stability = (
    all_cases.groupby(["prompt", "case_id", "question", "category", "difficulty"], as_index=False)
    .agg(
        semantic_passes=("semantic_match", "sum"),
        semantic_stability=("semantic_match", "mean"),
        strict_passes=("strict_match", "sum"),
        strict_stability=("strict_match", "mean"),
    )
)
stability.to_csv(OUT_DIR / "case_stability.csv", index=False)

# Category summary.
category = (
    all_cases.groupby(["prompt", "category"], as_index=False)
    .agg(
        semantic_accuracy=("semantic_match", "mean"),
        strict_accuracy=("strict_match", "mean"),
        observations=("semantic_match", "size"),
    )
)
category.to_csv(OUT_DIR / "category_summary.csv", index=False)

# Human-readable markdown.
b = comparison.loc[comparison["prompt"] == "baseline_v1"].iloc[0]
s = comparison.loc[comparison["prompt"] == "schema_guard_v2"].iloc[0]
semantic_pp = (s.semantic_accuracy_mean - b.semantic_accuracy_mean) * 100
token_delta_pct = (s.total_tokens_mean / b.total_tokens_mean - 1) * 100
p50_delta_pct = (s.p50_latency_ms_mean / b.p50_latency_ms_mean - 1) * 100
p95_delta_pct = (s.p95_latency_ms_mean / b.p95_latency_ms_mean - 1) * 100

md = f"""# Final Real-model Experiment Summary

- Model: `{summaries['model'].iloc[0]}`
- Provider: `{summaries['provider'].iloc[0]}`
- Benchmark: 20 Text-to-SQL cases
- Independent runs: 3 per prompt
- Generation cache: disabled
- Primary metric: Semantic Accuracy
- Secondary metric: Strict Contract Accuracy

| Metric | baseline_v1 | schema_guard_v2 |
|---|---:|---:|
| Semantic Accuracy | **{fmt_pct(b.semantic_accuracy_mean)} ± {b.semantic_accuracy_sd*100:.1f} pp** | **{fmt_pct(s.semantic_accuracy_mean)} ± {s.semantic_accuracy_sd*100:.1f} pp** |
| Strict Contract Accuracy | {fmt_pct(b.strict_contract_accuracy_mean)} | {fmt_pct(s.strict_contract_accuracy_mean)} |
| Execution Success | {fmt_pct(b.execution_success_rate_mean)} | {fmt_pct(s.execution_success_rate_mean)} |
| Avg P50 Latency | {b.p50_latency_ms_mean/1000:.2f} s | {s.p50_latency_ms_mean/1000:.2f} s |
| Avg P95 Latency | {b.p95_latency_ms_mean/1000:.2f} s | {s.p95_latency_ms_mean/1000:.2f} s |
| Avg Tokens / 20 cases | {b.total_tokens_mean:,.0f} | {s.total_tokens_mean:,.0f} |
| Avg Tokens / case | {b.avg_tokens_per_case_mean:,.0f} | {s.avg_tokens_per_case_mean:,.0f} |

## Key finding

`schema_guard_v2` improved mean Semantic Accuracy by **{semantic_pp:.1f} percentage points** over `baseline_v1`. The improvement came with a **{token_delta_pct:.1f}%** increase in average token usage, **{p50_delta_pct:.1f}%** higher mean P50 latency, and **{p95_delta_pct:.1f}%** higher mean P95 latency.

The result demonstrates an accuracy-cost-latency trade-off rather than a free quality gain. `baseline_v1` was highly stable across the three runs, while `schema_guard_v2` achieved higher accuracy but showed more run-to-run variance.

## Evaluation note

Semantic Accuracy measures whether the core business result is correct while tolerating reasonable aliases, extra explanatory columns, and small numeric rounding differences. Strict Contract Accuracy retains exact output-schema discipline. Both are computed from executed SQL results, not SQL-string matching.
"""
(OUT_DIR / "comparison.md").write_text(md, encoding="utf-8")

# Charts - default matplotlib colors/styles only.
labels = ["baseline_v1", "schema_guard_v2"]
semantic_means = [b.semantic_accuracy_mean * 100, s.semantic_accuracy_mean * 100]
semantic_sd = [b.semantic_accuracy_sd * 100, s.semantic_accuracy_sd * 100]
fig, ax = plt.subplots(figsize=(7.2, 4.5))
ax.bar(labels, semantic_means, yerr=semantic_sd, capsize=6)
ax.set_ylabel("Semantic Accuracy (%)")
ax.set_ylim(0, 100)
ax.set_title("Prompt A/B: Semantic Accuracy (3 runs)")
for i, v in enumerate(semantic_means):
    ax.text(i, v + semantic_sd[i] + 2, f"{v:.1f}%", ha="center")
fig.tight_layout()
fig.savefig(ASSET_DIR / "prompt_accuracy_comparison.png", dpi=180)
plt.close(fig)

p50 = [b.p50_latency_ms_mean / 1000, s.p50_latency_ms_mean / 1000]
p95 = [b.p95_latency_ms_mean / 1000, s.p95_latency_ms_mean / 1000]
x = range(len(labels))
fig, ax = plt.subplots(figsize=(7.2, 4.5))
width = 0.35
ax.bar([i - width/2 for i in x], p50, width, label="P50")
ax.bar([i + width/2 for i in x], p95, width, label="P95")
ax.set_xticks(list(x), labels)
ax.set_ylabel("Latency (seconds)")
ax.set_title("Prompt A/B: Latency")
ax.legend()
fig.tight_layout()
fig.savefig(ASSET_DIR / "latency_comparison.png", dpi=180)
plt.close(fig)

# Token chart.
tokens = [b.total_tokens_mean, s.total_tokens_mean]
fig, ax = plt.subplots(figsize=(7.2, 4.5))
ax.bar(labels, tokens)
ax.set_ylabel("Average tokens / 20 cases")
ax.set_title("Prompt A/B: Token Usage")
for i, v in enumerate(tokens):
    ax.text(i, v + max(tokens)*0.02, f"{v:,.0f}", ha="center")
fig.tight_layout()
fig.savefig(ASSET_DIR / "token_comparison.png", dpi=180)
plt.close(fig)

# Case stability heatmap-like table using imshow, default colormap.
pivot = stability.pivot(index="case_id", columns="prompt", values="semantic_stability")
pivot = pivot.reindex(columns=[c for c in labels if c in pivot.columns])
fig, ax = plt.subplots(figsize=(7.2, 8.0))
im = ax.imshow(pivot.values * 100, aspect="auto", vmin=0, vmax=100)
ax.set_xticks(range(len(pivot.columns)), pivot.columns)
ax.set_yticks(range(len(pivot.index)), pivot.index)
ax.set_title("Per-case Semantic Stability Across 3 Runs")
for i in range(len(pivot.index)):
    for j in range(len(pivot.columns)):
        ax.text(j, i, f"{pivot.iloc[i, j]*100:.0f}%", ha="center", va="center")
fig.colorbar(im, ax=ax, label="Pass rate (%)")
fig.tight_layout()
fig.savefig(ASSET_DIR / "case_stability.png", dpi=180)
plt.close(fig)

print(md)
