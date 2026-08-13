# Evaluation Design — v1.0 Dual Evaluation

## Why dual evaluation

Text-to-SQL 的目标不是复现某一条唯一 SQL，也不应该因为 `total_sales` 与 `total_revenue` 这种别名差异就判定业务失败。v1.0 延续 v0.4 引入的双轨评测，同时以 3×2 次真实模型实验作为最终作品集结果。

## 1. Semantic Accuracy（主指标）

回答：**模型 SQL 执行后，核心业务结果是否正确？**

语义比较器：

- 不比较 SQL 字符串；
- 执行 Generated SQL 与 Expected SQL；
- 允许输出列别名不同；
- 允许 Generated SQL 返回额外解释性列；
- 每道题可指定 Ground Truth 中真正属于问题要求的核心列；
- 浮点数使用 `abs_tol=0.01`、`rel_tol=1e-6`，允许 ROUND 与未 ROUND 的微小差异；
- 仅在问题语义要求排序/趋势时检查行顺序；
- 行数和核心值仍必须一致，不能用“宽松比较”掩盖业务计算错误。

例如：

```sql
SELECT COUNT(*) AS total_orders FROM orders;
```

与：

```sql
SELECT COUNT(*) AS order_count FROM orders;
```

语义上通过，但严格契约不通过。

## 2. Strict Contract Accuracy

回答：**模型输出是否完全遵守 Ground Truth 规定的投影和格式？**

严格比较继续检查：

1. 列名完全相同；
2. 行数完全相同；
3. 标准化后的值完全一致；
4. `ordered=true` 时顺序一致。

它适合衡量 API 下游消费者依赖固定列名/投影时的“契约纪律”，但不能单独代表 Text-to-SQL 语义质量。

## Benchmark case metadata

`data/benchmark.json` 除原有 `ordered` 外，双轨评测增加：

- `semantic_ordered`：语义层是否要求顺序；
- `semantic_expected_columns`：真正属于用户问题要求的 Ground Truth 核心列；
- `numeric_abs_tol` / `numeric_rel_tol`：数值比较容差。

例如 B004“消费金额最高的前10名客户”并未要求返回 region，因此语义比较只要求 `customer_name` 和 `total_spend`；Strict Comparator 仍按原 Ground Truth 检查完整投影。

## Comparison status

每条记录有三种状态：

| Status | Meaning |
|---|---|
| `semantic_and_strict` | 业务结果正确且契约完全匹配 |
| `semantic_only` | 业务结果正确，但别名/额外列/格式与严格契约不同 |
| `failed` | 核心业务结果错误或查询无法执行 |

## Metrics

- Semantic Accuracy（主指标）
- Strict Contract Accuracy
- Execution Success Rate
- Repair Rate
- Cache Hit Rate
- Average / P50 / P95 Latency
- Input / Output / Total Tokens
- Semantic / Strict Accuracy by Difficulty
- Semantic / Strict Accuracy by Category
- Error Type Distribution

`result_accuracy` 字段为了兼容旧代码仍存在，在 v1.0 中等同于 `semantic_accuracy`。

## Error stages

| Stage | Examples |
|---|---|
| generation | invalid JSON, model output contract failure |
| validation | unsafe SQL, multiple statements, unknown table blocked by guard |
| execution | syntax, missing column, timeout, SQLite operational error |
| comparison | executable SQL returns semantically wrong core result |

## Offline re-evaluation

v0.3 CSV 已保存模型 Generated SQL，因此升级 Comparator 后无需重新调用模型：

```bash
python scripts/re_evaluate_reports.py \
  reports/deepseek_baseline_v1.csv \
  reports/deepseek_schema_guard_v2.csv
```

脚本重新执行已有 SQL，并同时生成 Semantic / Strict 指标，输出到 `reports/reevaluated_v04/`。

## Real-model regression result used during v0.4 development

同一批 20 条 DeepSeek V4 Flash 单次真实结果经 v0.4 离线重评估：

| Prompt | Semantic | Strict | Execution |
|---|---:|---:|---:|
| baseline_v1 | 55% | 20% | 100% |
| schema_guard_v2 | 95% | 10% | 100% |

`schema_guard_v2` 唯一语义失败为 B009 平均折扣：模型返回 0~1 比例并额外过滤 cancelled 订单，与 Ground Truth 百分比定义不一致，因此仍被正确判为失败。

该结果用于回归验证 Comparator；正式简历结果仍建议每个 Prompt 重复 3 次后报告。


## Final v1.0 repeated experiment

同一模型、同一 20 题 Benchmark、关闭生成缓存，每个 Prompt 独立运行 3 次：

| Metric | baseline_v1 | schema_guard_v2 |
|---|---:|---:|
| Semantic Accuracy | 55.0% ± 0.0 pp | 81.7% ± 7.6 pp |
| Strict Contract Accuracy | 18.3% | 15.0% |
| Execution Success | 100% | 100% |
| Avg P50 Latency | 5.37 s | 6.66 s |
| Avg P95 Latency | 14.48 s | 22.83 s |
| Avg Tokens / 20 cases | 58,449 | 66,015 |

最终主结论使用重复实验均值，而不是 v0.4 开发阶段的单次 95% 结果。完整数据位于 `reports/final/`。
