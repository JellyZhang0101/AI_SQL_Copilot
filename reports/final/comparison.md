# Final Real-model Experiment Summary

- Model: `deepseek-v4-flash`
- Provider: `deepseek`
- Benchmark: 20 Text-to-SQL cases
- Independent runs: 3 per prompt
- Generation cache: disabled
- Primary metric: Semantic Accuracy
- Secondary metric: Strict Contract Accuracy

| Metric | baseline_v1 | schema_guard_v2 |
|---|---:|---:|
| Semantic Accuracy | **55.0% ± 0.0 pp** | **81.7% ± 7.6 pp** |
| Strict Contract Accuracy | 18.3% | 15.0% |
| Execution Success | 100.0% | 100.0% |
| Avg P50 Latency | 5.37 s | 6.66 s |
| Avg P95 Latency | 14.48 s | 22.83 s |
| Avg Tokens / 20 cases | 58,449 | 66,015 |
| Avg Tokens / case | 2,922 | 3,301 |

## Key finding

`schema_guard_v2` improved mean Semantic Accuracy by **26.7 percentage points** over `baseline_v1`. The improvement came with a **12.9%** increase in average token usage, **23.9%** higher mean P50 latency, and **57.7%** higher mean P95 latency.

The result demonstrates an accuracy-cost-latency trade-off rather than a free quality gain. `baseline_v1` was highly stable across the three runs, while `schema_guard_v2` achieved higher accuracy but showed more run-to-run variance.

## Evaluation note

Semantic Accuracy measures whether the core business result is correct while tolerating reasonable aliases, extra explanatory columns, and small numeric rounding differences. Strict Contract Accuracy retains exact output-schema discipline. Both are computed from executed SQL results, not SQL-string matching.
