# AI SQL Copilot v0.4 Release Notes

v0.4 是项目的 **Dual Evaluation Release Candidate**，目标不是继续增加业务功能，而是修复 v0.3 Benchmark 将大量语义正确 SQL 误判为失败的问题。

## Major changes

- 新增 Semantic Accuracy，作为 Text-to-SQL 主任务指标。
- 保留 Strict Contract Accuracy，作为严格输出契约指标。
- Semantic Comparator 支持：
  - 列别名无关比较；
  - Generated SQL 额外列容忍；
  - 每题核心 Ground Truth 列配置；
  - `abs_tol=0.01` / `rel_tol=1e-6` 数值容差；
  - 问题感知的排序要求。
- Benchmark Record 新增 `semantic_match`、`strict_match`、`comparison_status`、双重 mismatch reason 和列映射。
- Summary 新增 `semantic_accuracy`、`strict_contract_accuracy`、`strict_passed`。
- Streamlit Benchmark 页面同时展示语义/严格准确率。
- Markdown/CSV/JSON 报告同步输出双轨指标。
- 新增 `scripts/re_evaluate_reports.py`，可离线重评估历史 CSV，无需再次调用 LLM。
- 使用真实 DeepSeek CSV 做回归：baseline `55% semantic / 20% strict`，schema_guard `95% semantic / 10% strict`。
- 测试扩展至 34 项。

## Release policy

v0.4 被定位为最终功能版。若本地回归与 3 次重复真实模型实验稳定，下一版本直接发布 **v1.0 Final**，主要完成 README、截图/GIF、最终实验表与简历表述，不再继续堆功能。
