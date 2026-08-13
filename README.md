# AI SQL Copilot

一个面向作品集和秋招展示的安全、可评测 Text-to-SQL 数据分析助手：将中文自然语言问题转换为 SQLite 查询，在执行前完成结构化输出校验、AST 安全检查、只读限制和结果行数控制，并提供可视化、审计历史、Prompt A/B 实验与双轨结果评测。

当前版本：**v1.0.0 — Portfolio Final Release**

> v1.0 是秋招作品集最终发布版：核心功能冻结，完成真实模型 3×2 重复实验、双轨评测、最终报告与 README 归档。

## 核心能力

- CSV / SQLite 数据接入与 Schema 自动解析
- 多表 JOIN、聚合、排名、日期过滤、HAVING、CTE 与反连接
- OpenAI-compatible 模型 API 与无 Key 离线 Demo
- `baseline_v1` / `schema_guard_v2` Prompt 版本管理
- Pydantic 结构化输出校验
- SQLGlot AST 安全检查与保守型后备解析
- SQLite `mode=ro`、`query_only`、超时和硬性外层 `LIMIT`
- 最多一次有界 SQL 修复
- 内容寻址模型生成缓存，不保存原始问题、Schema 或 API Key
- 查询级模型、Prompt、token、缓存和分阶段延迟追踪
- 20 条结果级 Text-to-SQL Benchmark
- **Semantic Accuracy：主任务指标，允许合理列别名、额外解释列与轻微数值舍入差异**
- **Strict Contract Accuracy：保留 v0.3 的严格列名/投影/顺序检查**
- 每道 Benchmark 可单独配置语义排序要求、核心输出列和数值容差
- 生成 / 校验 / 执行 / 语义比较四阶段错误定位
- P50 / P95 延迟、token、缓存命中率和修复率统计
- **离线重评估已有 CSV，不重新调用 LLM、不重复花费 API 费用**
- 多模型 × 多 Prompt × 多次重复实验 CLI
- Streamlit 前端、FastAPI、Docker、CI

## 为什么使用双轨评测

v0.3 的 Comparator 要求模型结果与 Ground Truth 的列名、列数、值和顺序全部一致。这会把下面这种答案判成失败：

```sql
-- 模型
SELECT COUNT(*) AS total_orders FROM orders;

-- Ground Truth
SELECT COUNT(*) AS order_count FROM orders;
```

两个查询的业务答案完全相同，只是别名不同。v0.4 因此拆成：

1. **Semantic Accuracy**：核心查询结果是否正确；允许合理别名、额外列、浮点舍入差异，并只在问题语义要求排序时检查顺序。
2. **Strict Contract Accuracy**：结果列名、投影和顺序是否完全符合 Ground Truth，用于衡量输出契约纪律。

这两个指标回答不同问题，不能互相替代。

## 系统架构

```mermaid
flowchart LR
    A[CSV / SQLite] --> B[Schema Inspector]
    Q[Natural Language] --> P[Versioned Prompt]
    B --> P
    P --> C[LLM / Offline Generator]
    C <--> K[Content-addressed Cache]
    C --> D[Pydantic Validation]
    D --> E[SQL Safety Guard]
    E --> F[Read-only SQLite Executor]
    F -->|one bounded repair| C
    F --> G[Pandas Result]
    G --> H[Streamlit / Plotly]
    G --> I[FastAPI]
    E --> J[Audit History]
    F --> J
    X[20 Benchmark Cases] --> C
    X --> Y[Expected SQL Execution]
    G --> S[Semantic Comparator]
    G --> T[Strict Contract Comparator]
    Y --> S
    Y --> T
    S --> R[Accuracy / Latency / Token Reports]
    T --> R
```

## 内置数据集

内置电商 SQLite 数据库包含：

- 60 名客户
- 12 个商品
- 300 笔订单
- 761 条订单明细
- `customers → orders → order_items ← products` 三条外键关系

销售额定义为：

```text
quantity * unit_price * (1 - discount)
```

默认销售分析排除 `cancelled` 订单，除非用户明确询问取消订单。

## 快速启动

```bash
python -m venv .venv
```

Windows PowerShell：

```powershell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

macOS / Linux：

```bash
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

打开 `http://localhost:8501`。

### Streamlit 页面返回 500 的修复

若终端出现：

```text
TypeError: GZipResponder.__init__() missing 1 required keyword-only argument: 'thread_minimum_size'
```

这是 Streamlit 与 Starlette 1.4.0 的依赖兼容问题。项目已在 `requirements.txt` 中限制 `starlette<1.4.0`。已有环境可执行：

```powershell
python -m pip install --upgrade --force-reinstall "starlette<1.4.0"
python -m pip check
streamlit run app.py
```

更多说明见 `docs/troubleshooting.md`。

不配置 API Key 时，系统使用确定性离线生成器，可运行全部 20 条基准题验证完整链路。

## 模型与 Prompt 配置

复制 `.env.example` 为 `.env`：

```dotenv
OPENAI_API_KEY=your_key
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=your-model-name
LLM_PROVIDER=openai-compatible
PROMPT_VERSION=schema_guard_v2
OPENAI_TIMEOUT_SECONDS=45

LLM_CACHE_ENABLED=true
LLM_CACHE_PATH=runtime/generation_cache.db
```

Prompt 版本：

| 版本 | 作用 |
|---|---|
| `baseline_v1` | 简洁 Schema-aware 基线 Prompt |
| `schema_guard_v2` | 强化 JOIN、日期、状态过滤、HAVING、LEFT JOIN、排序和歧义检查 |

真实模型鲁棒性实验建议关闭缓存。

## Streamlit 页面

### 自然语言查询

展示：模型生成 SQL、实际执行 SQL、结果与图表、Provider/模型/Prompt、token、分阶段耗时、缓存命中、自动修复轨迹，以及 SQL/CSV 下载。

### Benchmark

同时展示：

- Semantic Accuracy
- Strict Contract Accuracy
- Execution Success Rate
- P50 / P95 Latency
- Token Usage
- 按难度和问题类别的双轨准确率
- 语义失败原因与严格契约失败原因
- Semantic-only pass 的列映射关系

## Benchmark

基准集位于 `data/benchmark.json`，共 20 题，覆盖：Count、Aggregation、多表 JOIN、Ranking / Top-N、Time Series / Date Filter、CTE、HAVING、Conditional Aggregation、LEFT JOIN Anti-Join。

### 离线基线

```bash
python scripts/run_benchmark.py --label demo_baseline_v04
```

当前确定性离线基线：

| 指标 | 结果 |
|---|---:|
| 测试题 | 20 |
| Semantic Accuracy | 100% |
| Strict Contract Accuracy | 100% |
| Execution Success | 100% |
| Total Tokens | 0 |

该结果只验证数据、规则生成器和评测链路可复现，不能描述成外部大模型准确率。

### 真实模型

```bash
python scripts/run_benchmark.py \
  --use-llm \
  --prompt-version schema_guard_v2 \
  --disable-cache \
  --label model_schema_guard
```

生成：

- `reports/<label>.json`
- `reports/<label>.csv`
- `reports/<label>.md`

## 最终真实模型实验

最终实验使用同一套 20 题 Benchmark，对 `baseline_v1` 与 `schema_guard_v2` 各进行 **3 次独立运行**，并关闭模型生成缓存。主指标为 Semantic Accuracy，Strict Contract Accuracy 用于衡量输出契约纪律。

- Model: `deepseek-v4-flash`
- Provider: `deepseek`
- Benchmark: 20 Text-to-SQL cases
- Runs: 3 independent runs per prompt
- Generation cache: disabled

| Metric | `baseline_v1` | `schema_guard_v2` |
|---|---:|---:|
| Semantic Accuracy | **55.0% ± 0.0 pp** | **81.7% ± 7.6 pp** |
| Strict Contract Accuracy | 18.3% | 15.0% |
| Execution Success | 100% | 100% |
| Avg P50 Latency | 5.37 s | 6.66 s |
| Avg P95 Latency | 14.48 s | 22.83 s |
| Avg Tokens / 20 cases | 58,449 | 66,015 |
| Avg Tokens / case | 2,922 | 3,301 |

`schema_guard_v2` 将平均 Semantic Accuracy **提升 26.7 个百分点**。代价是平均 Token 使用量增加 **12.9%**，平均 P50 延迟增加 **23.9%**，平均 P95 延迟增加 **57.7%**，体现了典型的 Accuracy–Cost–Latency Trade-off。

![Prompt accuracy comparison](assets/prompt_accuracy_comparison.png)

![Latency comparison](assets/latency_comparison.png)

![Token comparison](assets/token_comparison.png)

### Case Stability

3 次运行的逐题稳定性表明：`baseline_v1` 的 11 个正确 Case 基本稳定通过，而 `schema_guard_v2` 能稳定修复多类销售额、状态过滤、多表 JOIN 与时间分析问题，但对平均折扣、部分订单计数/反连接问题仍存在规则过度泛化。

![Case stability](assets/case_stability.png)

完整实验文件：

- [`reports/final/comparison.md`](reports/final/comparison.md)
- [`reports/final/comparison.csv`](reports/final/comparison.csv)
- [`reports/final/case_stability.csv`](reports/final/case_stability.csv)
- [`reports/final/category_summary.csv`](reports/final/category_summary.csv)
- [`reports/final/runs/`](reports/final/runs/)：6 次原始真实模型实验 CSV

### 离线重评估已有 CSV

如果已有旧版本 Benchmark CSV，其中已经保存 `generated_sql` 与 `expected_sql`，可以使用 v0.4+ Comparator 直接重新执行并判分，不会再次调用 LLM：

```bash
python scripts/re_evaluate_reports.py \
  reports/your_baseline.csv \
  reports/your_schema_guard.csv
```

## 多模型实验矩阵

复制并修改 `configs/models.example.json`，使用环境变量引用 Key：

```bash
python scripts/run_experiments.py \
  --config configs/models.example.json \
  --repeats 3
```

输出目录：`reports/experiments/`。

## FastAPI

```bash
uvicorn src.ai_sql_copilot.api:app --reload --port 8000
```

接口：

```text
GET  /health
GET  /v1/schema
POST /v1/query
```

API 只访问服务端 `API_DATABASE_PATH` 指定的数据库，不接受用户传入任意路径。

## 安全边界

LLM 输出始终被视为不可信输入：

1. 只允许单条 `SELECT` / `WITH`；
2. 拦截写入、DDL 和数据库管理语句；
3. 拦截 `load_extension`、`readfile`、`writefile`、`eval` 等危险函数；
4. SQLGlot AST 校验数据表白名单和 CTE；
5. SQLite 只读 URI、`query_only` 和 `trusted_schema=OFF`；
6. 进度处理器中断超时查询；
7. 在最外层强制结果行数上限；
8. 最多修复一次，避免无限 Agent 循环；
9. 历史不保存结果数据和 API Key；
10. API 不允许任意数据库路径。

作品集版本仍不等同于生产数据库网关。生产环境还需要认证、租户隔离、行列权限、查询成本控制和集中审计。

## 测试

```bash
pytest
python scripts/smoke_test.py
```

当前共有 **34 项测试**，覆盖数据库、SQL Guard、CTE/JOIN、Pipeline 元数据、缓存、Prompt、历史迁移、FastAPI，以及双轨评测中的别名容忍、额外列、语义排序、数值容差和 Material Value Error 判定。

## Docker

```bash
docker compose up --build
```

或：

```bash
docker build -t ai-sql-copilot .
docker run --rm -p 8501:8501 --env-file .env ai-sql-copilot
```

## 项目结构

```text
AI-SQL-Copilot/
├── app.py
├── assets/                         # README 实验图表
├── configs/
├── data/
│   ├── benchmark.json
│   └── demo_ecommerce.db
├── src/ai_sql_copilot/
│   ├── evaluation.py
│   ├── reporting.py
│   └── ...
├── scripts/
│   ├── run_benchmark.py
│   ├── re_evaluate_reports.py
│   ├── summarize_final_runs.py
│   ├── run_experiments.py
│   └── smoke_test.py
├── reports/
│   └── final/                      # 3×2 真实模型最终实验
│       ├── comparison.md
│       ├── case_stability.csv
│       └── runs/
├── tests/
├── RELEASE_NOTES_v1.0.md
├── Dockerfile
└── docker-compose.yml
```

## 简历描述参考

> 设计并实现安全可评测的 Text-to-SQL 数据分析助手，支持 CSV/SQLite Schema 感知、多表 JOIN、结构化输出、SQLGlot AST 校验及只读执行；构建 20 题双轨 Benchmark，以 Semantic Accuracy 衡量核心业务结果、Strict Contract Accuracy 衡量输出契约，并支持 Prompt A/B、P50/P95 延迟、Token 与分阶段错误分析。在 DeepSeek V4 Flash 上进行 3×2 次独立真实模型实验，强化 Schema/业务规则 Prompt 将平均语义准确率由 **55.0% 提升至 81.7%**（+26.7pp），同时量化 Token 与尾延迟开销。

## 进一步文档

- [`docs/architecture.md`](docs/architecture.md)
- [`docs/security.md`](docs/security.md)
- [`docs/evaluation.md`](docs/evaluation.md)
- [`docs/api.md`](docs/api.md)
- [`docs/real_model_experiment.md`](docs/real_model_experiment.md)
- [`docs/troubleshooting.md`](docs/troubleshooting.md)
- [`RELEASE_NOTES_v1.0.md`](RELEASE_NOTES_v1.0.md)
- [`RELEASE_NOTES_v0.4.md`](RELEASE_NOTES_v0.4.md)

## 已知限制

- 当前数据库引擎仅支持 SQLite。
- Schema 很大时尚未实现检索式 Schema Linking。
- Semantic Comparator 是确定性结果比较，不等价于通用自然语言/LLM-as-a-Judge 语义评价。
- 外部模型结果需要用户自己的 API Key 才能生成。
- 不包含生产级身份认证和细粒度数据库权限。
