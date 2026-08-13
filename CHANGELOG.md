# Changelog

## 1.0.0

- 发布秋招作品集最终版，核心功能冻结。
- 完成 `baseline_v1` 与 `schema_guard_v2` 各 3 次独立真实模型实验，生成缓存关闭。
- 最终 Semantic Accuracy：55.0% ± 0.0 pp → 81.7% ± 7.6 pp，提升 26.7 个百分点。
- 最终 SQL Execution Success 均为 100%。
- 汇总 Accuracy–Cost–Latency Trade-off：Token +12.9%，平均 P50 +23.9%，平均 P95 +57.7%。
- 新增 `reports/final/`：运行汇总、Case Stability、类别分析和 6 份原始实验 CSV。
- 新增 README 实验图表与 `RELEASE_NOTES_v1.0.md`。
- 清理历史临时报告、运行缓存和本地实验噪声，准备 GitHub 归档。

## 0.4.0

- 新增 Semantic Accuracy + Strict Contract Accuracy 双轨评测。
- Semantic Comparator 支持列别名、额外列、每题核心列、数值容差和问题感知排序。
- Benchmark 记录增加语义/严格匹配、comparison status、双重 mismatch reason 与列映射。
- 新增历史 CSV 离线重评估脚本，无需重新调用模型。
- 使用真实 DeepSeek 结果回归：baseline 55% semantic / 20% strict，schema_guard 95% semantic / 10% strict。
- Streamlit、CLI、Markdown、CSV、JSON 和实验对比表同步升级双轨指标。
- 测试扩展至 34 项。
- v0.4 定位为最终功能版 Release Candidate。

## 0.3.1

- 限制 `starlette>=0.46,<1.4.0`，修复 Streamlit 启动后浏览器请求返回 500 的依赖兼容问题。
- 增加 Streamlit / Starlette 故障排查文档和环境诊断命令。
- 项目版本更新为 v0.3.1。

## 0.3.0

- 增加 `baseline_v1` 与 `schema_guard_v2` Prompt 版本管理。
- 增加内容寻址模型生成缓存，不保存原始问题、Schema 或 API Key。
- 查询轨迹增加 Provider、模型、Prompt 哈希、token、缓存命中和首次失败类型。
- Benchmark 从 10 题扩展至 20 题，增加日期过滤、HAVING、条件聚合和反连接。
- 增加结果不匹配原因：列、行数和首个值差异。
- 增加生成、校验、执行和结果比较四阶段错误定位。
- 增加按难度和问题类别的准确率统计。
- 增加 P50/P95 延迟、token、缓存命中率与错误分布。
- 增加多模型 × 多 Prompt × 重复次数实验矩阵。
- 增加 JSON、CSV 与 Markdown 实验报告。
- Streamlit 增加 Prompt Lab、缓存管理与实验对比。
- FastAPI 响应增加模型和 Prompt metadata。
- 查询历史增加模型、Prompt、token 和缓存字段，并支持旧库迁移。
- 测试扩展至 30 项。

## 0.2.0

- 将单表销售 Demo 升级为 4 表电商关系数据库。
- Schema 增加外键、索引和字段元数据。
- 增加多表 JOIN、CTE、排名和时间分析。
- SQL Guard 增加危险函数拦截和硬性外层行数限制。
- 增加保守型后备解析器，便于离线测试。
- 增加分阶段耗时、错误分类和执行轨迹。
- 增加 SQL Playground、结果下载和持久化历史。
- 增加 10 条结果级 Benchmark 和 CLI 报告。
- 增加 FastAPI 服务。
- 增加 Docker 非 root 运行、健康检查和 Docker Compose。
- 增加 GitHub Actions CI。

## 0.1.0

- CSV/SQLite 数据接入。
- 自然语言生成 SQLite SQL。
- 基础只读校验和执行。
- Streamlit 表格与图表展示。
