# Real-model Experiment Guide

## Goal

离线 20/20 只能验证规则生成器和评测框架。简历中真正有价值的结果来自：同一数据集、同一安全链路下，对真实模型与 Prompt 版本进行可复现实验。

v0.4 使用两个互补指标：

- **Semantic Accuracy**：主指标，核心查询结果是否正确；
- **Strict Contract Accuracy**：输出列名、投影和顺序是否完全符合 Ground Truth。

## Single-model prompt comparison

```bash
python scripts/run_benchmark.py \
  --use-llm \
  --prompt-version baseline_v1 \
  --disable-cache \
  --label model_baseline

python scripts/run_benchmark.py \
  --use-llm \
  --prompt-version schema_guard_v2 \
  --disable-cache \
  --label model_schema_guard
```

重点比较：

- Semantic Accuracy
- Strict Contract Accuracy
- Execution Success Rate
- P50 / P95 Latency
- Total Tokens
- Error Stage Distribution
- Hard-case Semantic Accuracy

## Re-evaluate old v0.3 CSV without API calls

如果已有历史 Benchmark CSV，不要重新花 API 费用：

```bash
python scripts/re_evaluate_reports.py \
  reports/deepseek_baseline_v1.csv \
  reports/deepseek_schema_guard_v2.csv
```

v0.4 会重新执行 CSV 里的 Generated SQL，并输出双轨评测报告。

## Multi-model matrix

1. 复制 `configs/models.example.json` 为本地配置。
2. 为每个模型配置独立 `api_key_env`。
3. 在终端设置环境变量，不把 Key 写进 JSON。
4. 运行：

```bash
python scripts/run_experiments.py \
  --config configs/models.local.json \
  --repeats 3
```

## Recommended analysis

- `baseline_v1` 到 `schema_guard_v2` 是否提高 Semantic Accuracy？
- Hard / anti_join / having / date_filter 类是否改善？
- Prompt 增强带来多少 Token 和 P95 延迟开销？
- 哪些失败是真正业务计算错误，哪些只是 Strict Contract mismatch？
- 自动修复是否真正挽救失败，还是只增加成本？
- 重复 3 次后同一 case 是否稳定？

## v1.0 reporting rule

正式简历数字建议满足：

- 同一模型、同一 20 题 Benchmark；
- 缓存关闭；
- 每个 Prompt 重复 3 次；
- 记录测试日期；
- 主报 Semantic Accuracy，同时给出 Execution、P95 和 Tokens；
- Strict Contract Accuracy 作为输出规范性补充指标；
- 不把离线规则生成器的 100% 描述成大模型准确率。


## Final v1.0 result

The portfolio final release uses three independent runs per prompt with generation cache disabled:

| Metric | baseline_v1 | schema_guard_v2 |
|---|---:|---:|
| Semantic Accuracy | 55.0% ± 0.0 pp | 81.7% ± 7.6 pp |
| Strict Contract Accuracy | 18.3% | 15.0% |
| Execution Success | 100% | 100% |
| Avg P50 Latency | 5.37 s | 6.66 s |
| Avg P95 Latency | 14.48 s | 22.83 s |
| Avg Tokens / 20 cases | 58,449 | 66,015 |

The schema-aware prompt improved Semantic Accuracy by 26.7 percentage points, with 12.9% higher token usage and higher tail latency. Raw runs and aggregate reports are stored under `reports/final/`.
