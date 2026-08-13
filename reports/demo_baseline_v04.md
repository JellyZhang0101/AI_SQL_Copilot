# Text-to-SQL Benchmark

Generated at: 2026-08-12T13:33:49.509472+00:00

> v0.4 uses dual evaluation: Semantic Accuracy is the primary task metric; Strict Contract Accuracy keeps the v0.3 exact output check for format discipline.

## Overall metrics

| Metric | Value |
|---|---:|
| Semantic passed | 20/20 |
| Semantic accuracy | 100.0% |
| Strict passed | 20/20 |
| Strict contract accuracy | 100.0% |
| Execution success | 100.0% |
| Repair rate | 0.0% |
| Cache hit rate | 0.0% |
| Average latency | 0.74 ms |
| P50 latency | 0.73 ms |
| P95 latency | 1.11 ms |
| Total tokens | 0 |

## Accuracy by difficulty

| Difficulty | Semantic | Strict | Execution |
|---|---:|---:|---:|
| easy | 100.0% | 100.0% | 100.0% |
| hard | 100.0% | 100.0% | 100.0% |
| medium | 100.0% | 100.0% | 100.0% |

## Accuracy by category

| Category | Semantic | Strict | Execution |
|---|---:|---:|---:|
| aggregation | 100.0% | 100.0% | 100.0% |
| anti_join | 100.0% | 100.0% | 100.0% |
| conditional_aggregation | 100.0% | 100.0% | 100.0% |
| count | 100.0% | 100.0% | 100.0% |
| cte | 100.0% | 100.0% | 100.0% |
| date_filter | 100.0% | 100.0% | 100.0% |
| filter_aggregation | 100.0% | 100.0% | 100.0% |
| having | 100.0% | 100.0% | 100.0% |
| join_aggregation | 100.0% | 100.0% | 100.0% |
| ranking | 100.0% | 100.0% | 100.0% |
| time_series | 100.0% | 100.0% | 100.0% |

## Semantic-only passes

No semantic-only passes.

## Semantic failures

No semantic failures.