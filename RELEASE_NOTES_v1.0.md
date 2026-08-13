# AI SQL Copilot v1.0 Release Notes

v1.0.0 is the portfolio final release of AI SQL Copilot. Core features are frozen after the v0.4 dual-evaluation release candidate; this release focuses on reproducible real-model experiments, final reporting, repository cleanup and portfolio presentation.

## Final experiment protocol

- Model: `deepseek-v4-flash`
- Benchmark: 20 Text-to-SQL cases
- Prompt variants: `baseline_v1`, `schema_guard_v2`
- Independent runs: 3 per prompt
- Generation cache: disabled
- Primary metric: Semantic Accuracy
- Secondary metric: Strict Contract Accuracy

## Final results

| Metric | baseline_v1 | schema_guard_v2 |
|---|---:|---:|
| Semantic Accuracy | **55.0% ± 0.0 pp** | **81.7% ± 7.6 pp** |
| Strict Contract Accuracy | 18.3% | 15.0% |
| Execution Success | 100% | 100% |
| Avg P50 Latency | 5.37 s | 6.66 s |
| Avg P95 Latency | 14.48 s | 22.83 s |
| Avg Tokens / 20 cases | 58,449 | 66,015 |

`schema_guard_v2` improved mean Semantic Accuracy by **26.7 percentage points**, while increasing average token usage by **12.9%**, mean P50 latency by **23.9%**, and mean P95 latency by **57.7%**.

## Portfolio artifacts

- `reports/final/comparison.md` and `.csv`: final aggregate metrics
- `reports/final/case_stability.csv`: per-case stability across three runs
- `reports/final/category_summary.csv`: category-level accuracy
- `reports/final/runs/`: six raw real-model benchmark CSVs
- `assets/`: accuracy, latency, token and case-stability figures for README

## Evaluation note

Semantic Accuracy evaluates whether the core business result is correct while tolerating reasonable aliases, extra explanatory columns and small numeric rounding differences. Strict Contract Accuracy retains exact projection/alias/order discipline. Both are computed from executed SQL results rather than SQL-string matching.

## Scope freeze

No new major features are planned for the portfolio release. Future work, if any, should focus on new database engines, larger-schema linking or production authorization rather than tuning the existing 20-case benchmark further.
