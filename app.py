from __future__ import annotations

import time
from pathlib import Path

import pandas as pd
import streamlit as st

from src.ai_sql_copilot.cache import GenerationCache
from src.ai_sql_copilot.config import AppSettings, LLMSettings
from src.ai_sql_copilot.database import (
    bytes_to_sqlite,
    csv_to_sqlite,
    database_fingerprint,
)
from src.ai_sql_copilot.errors import classify_error
from src.ai_sql_copilot.evaluation import (
    benchmark_comparison_dataframe,
    benchmark_records_dataframe,
    load_benchmark,
    run_benchmark,
)
from src.ai_sql_copilot.history import QueryHistoryStore
from src.ai_sql_copilot.llm import DemoSQLGenerator, SQLLLM
from src.ai_sql_copilot.models import QueryResult
from src.ai_sql_copilot.pipeline import QueryPipeline
from src.ai_sql_copilot.prompts import get_prompt_template, list_prompt_versions
from src.ai_sql_copilot.schema import inspect_database
from src.ai_sql_copilot.visualization import build_chart


ROOT = Path(__file__).resolve().parent
DEMO_DB = ROOT / "data" / "demo_ecommerce.db"
BENCHMARK_PATH = ROOT / "data" / "benchmark.json"

st.set_page_config(page_title="AI SQL Copilot", page_icon="🧭", layout="wide")
st.title("🧭 AI SQL Copilot")
st.caption("自然语言 → Schema 感知 SQL → 安全校验 → 只读执行 → 可视化与可复现评测")


@st.cache_data(show_spinner=False)
def cached_schema(path: str, modified_ns: int) -> dict:
    del modified_ns
    return inspect_database(path)


def initialize_state() -> None:
    defaults = {
        "uploaded_csv_db_path": None,
        "uploaded_sqlite_db_path": None,
        "last_result": None,
        "last_dataframe": None,
        "sql_editor": "",
        "benchmark_summaries": {},
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def make_generator(
    api_key: str,
    base_url: str,
    model: str,
    provider: str,
    prompt_version: str,
    cache_enabled: bool,
    cache_path: Path,
):
    settings = LLMSettings(
        api_key=api_key,
        base_url=base_url,
        model=model,
        provider=provider,
        prompt_version=prompt_version,
        cache_enabled=cache_enabled,
        cache_path=cache_path,
    )
    return SQLLLM(settings) if settings.enabled else DemoSQLGenerator()


def render_query_result(result: QueryResult, dataframe: pd.DataFrame) -> None:
    status = "查询完成"
    if result.repaired:
        status += "，并经过一次自动修复"
    st.success(status + "。")

    metrics = st.columns(6)
    metrics[0].metric("结果行数", result.row_count)
    metrics[1].metric("引用数据表", len(result.referenced_tables))
    metrics[2].metric("生成耗时", f"{result.trace.generation_ms:.0f} ms")
    metrics[3].metric("执行耗时", f"{result.trace.execution_ms:.0f} ms")
    metrics[4].metric("总 Token", result.trace.total_tokens)
    metrics[5].metric("总耗时", f"{result.trace.total_ms:.0f} ms")

    sql_tab, result_tab, trace_tab = st.tabs(["SQL", "查询结果", "执行轨迹"])
    with sql_tab:
        st.markdown("**模型生成 SQL**")
        st.code(result.generated_sql, language="sql")
        with st.expander("查看实际执行 SQL（包含外层行数限制）"):
            st.code(result.executed_sql, language="sql")
        st.download_button(
            "下载 SQL",
            data=result.generated_sql.encode("utf-8"),
            file_name="query.sql",
            mime="text/plain",
        )

    with result_tab:
        st.dataframe(dataframe, use_container_width=True, hide_index=True)
        chart = build_chart(dataframe, result.chart)
        if chart is not None:
            st.plotly_chart(chart, use_container_width=True)
        st.download_button(
            "下载查询结果 CSV",
            data=dataframe.to_csv(index=False).encode("utf-8-sig"),
            file_name="query_result.csv",
            mime="text/csv",
        )

    with trace_tab:
        st.json(
            {
                "question": result.question,
                "referenced_tables": result.referenced_tables,
                "columns": result.columns,
                "repaired": result.repaired,
                "warnings": result.warnings,
                "assumptions": result.assumptions,
                "model": result.metadata.model_dump(),
                "timings": result.trace.model_dump(),
            }
        )

    if result.warnings:
        with st.expander("安全与执行提示"):
            for warning in result.warnings:
                st.warning(warning)

    st.markdown("**查询说明**")
    st.write(result.explanation or "模型未提供额外说明。")


initialize_state()
app_settings = AppSettings.from_env()
history_path = app_settings.history_path
if not history_path.is_absolute():
    history_path = ROOT / history_path
history_store = QueryHistoryStore(history_path)

with st.sidebar:
    st.header("1. 数据源")
    source = st.radio(
        "选择数据源",
        ["内置多表电商 Demo", "上传 CSV", "上传 SQLite"],
        index=0,
    )

    db_path: Path | None = None
    if source == "内置多表电商 Demo":
        db_path = DEMO_DB
    elif source == "上传 CSV":
        uploaded = st.file_uploader("CSV 文件", type=["csv"], key="csv_uploader")
        table_name = st.text_input("导入后的表名", value="uploaded_data")
        if uploaded is not None and st.button("载入 CSV", use_container_width=True):
            st.session_state.uploaded_csv_db_path = str(csv_to_sqlite(uploaded, table_name))
            st.session_state.last_result = None
            st.success("CSV 已转换为临时 SQLite 数据库。")
        if st.session_state.uploaded_csv_db_path:
            db_path = Path(st.session_state.uploaded_csv_db_path)
    else:
        uploaded = st.file_uploader(
            "SQLite 文件", type=["db", "sqlite", "sqlite3"], key="sqlite_uploader"
        )
        if uploaded is not None and st.button("载入 SQLite", use_container_width=True):
            st.session_state.uploaded_sqlite_db_path = str(bytes_to_sqlite(uploaded.getvalue()))
            st.session_state.last_result = None
            st.success("SQLite 数据库已载入。")
        if st.session_state.uploaded_sqlite_db_path:
            db_path = Path(st.session_state.uploaded_sqlite_db_path)

    st.divider()
    st.header("2. 模型配置")
    env_settings = LLMSettings.from_env()
    api_key = st.text_input(
        "API Key",
        value=env_settings.api_key,
        type="password",
        help="留空时使用确定性 Demo 生成器，可运行多表查询和基准评测。",
    )
    base_url = st.text_input("Base URL", value=env_settings.base_url)
    model = st.text_input("Model", value=env_settings.model)
    provider = st.text_input("Provider label", value=env_settings.provider)
    prompt_version = st.selectbox(
        "Prompt version",
        list_prompt_versions(),
        index=list_prompt_versions().index(env_settings.prompt_version)
        if env_settings.prompt_version in list_prompt_versions() else 0,
        format_func=lambda value: f"{value} · {get_prompt_template(value).title}",
    )
    cache_enabled = st.checkbox("启用模型生成缓存", value=env_settings.cache_enabled)
    cache_path = env_settings.cache_path
    if not cache_path.is_absolute():
        cache_path = ROOT / cache_path
    cache_store = GenerationCache(cache_path)
    cache_stats = cache_store.stats()
    cache_columns = st.columns([2, 1])
    cache_columns[0].caption(
        f"缓存条目 {cache_stats['entries']} · 累计命中 {cache_stats['hits']}。缓存不保存原始问题或 Schema。"
    )
    if cache_columns[1].button("清空缓存", use_container_width=True):
        cache_store.clear()
        st.rerun()
    st.caption("支持 OpenAI-compatible API。API Key 不会写入查询历史。")

    st.divider()
    st.header("3. 执行策略")
    max_rows = st.slider("最大返回行数", min_value=50, max_value=2000, value=app_settings.max_rows, step=50)
    timeout_seconds = st.slider(
        "查询超时（秒）",
        min_value=1.0,
        max_value=20.0,
        value=float(app_settings.query_timeout_seconds),
        step=1.0,
    )
    st.markdown(
        "- 仅允许单条 `SELECT` / `WITH`\n"
        "- 表白名单与危险函数拦截\n"
        "- SQLite `mode=ro` + `query_only`\n"
        "- 强制最外层结果行数限制\n"
        "- 最多一次错误修复"
    )

if db_path is None or not db_path.exists():
    st.info("请先在左侧选择并载入数据源。")
    st.stop()

try:
    db_stat = db_path.stat()
    schema = cached_schema(str(db_path), db_stat.st_mtime_ns)
except Exception as exc:
    st.error(f"无法读取数据库：{exc}")
    st.stop()

pipeline = QueryPipeline(
    make_generator(
        api_key, base_url, model, provider, prompt_version, cache_enabled, cache_path
    ),
    max_rows=max_rows,
    timeout_seconds=timeout_seconds,
)
database_id = database_fingerprint(db_path)

query_tab, benchmark_tab, schema_tab, history_tab = st.tabs(
    ["自然语言查询", "Benchmark", "数据库结构", "查询历史"]
)

with query_tab:
    overview_a, overview_b, overview_c = st.columns(3)
    overview_a.metric("数据表", len(schema.get("tables", {})))
    overview_b.metric(
        "总记录数",
        sum(table["row_count"] for table in schema.get("tables", {}).values()),
    )
    overview_c.metric("外键关系", len(schema.get("relationships", [])))

    examples = [
        "各地区的总销售额是多少？",
        "按月份展示销售额趋势",
        "消费金额最高的前10名客户",
        "平均订单金额是多少？",
        "销量最高的前10个产品",
        "订单状态分布情况",
    ]
    selected_example = st.selectbox("示例问题", ["自定义问题"] + examples)
    default_question = "" if selected_example == "自定义问题" else selected_example
    question = st.text_area(
        "自然语言问题",
        value=default_question,
        height=100,
        placeholder="例如：按地区统计非取消订单的销售额，并从高到低排序。",
    )

    if st.button("生成并执行查询", type="primary", use_container_width=True):
        if not question.strip():
            st.warning("请输入一个问题。")
        else:
            started = time.perf_counter()
            with st.spinner("正在生成、校验并执行 SQL……"):
                try:
                    result, dataframe = pipeline.run(question.strip(), db_path, schema)
                    st.session_state.last_result = result
                    st.session_state.last_dataframe = dataframe
                    st.session_state.sql_editor = result.generated_sql
                    history_store.add_success(database_id, result)
                except Exception as exc:
                    elapsed_ms = (time.perf_counter() - started) * 1000
                    history_store.add_failure(
                        database_id,
                        question.strip(),
                        error_type=classify_error(exc),
                        error_message=str(exc),
                        total_ms=elapsed_ms,
                    )
                    st.error(f"查询失败 [{classify_error(exc)}]：{exc}")

    if st.session_state.last_result is not None and st.session_state.last_dataframe is not None:
        result = st.session_state.last_result
        dataframe = st.session_state.last_dataframe
        render_query_result(result, dataframe)

        st.divider()
        st.subheader("SQL Playground")
        st.caption("可修改模型生成的 SQL；编辑后的语句仍会经过同一套安全校验和只读执行。")
        edited_sql = st.text_area("编辑 SQL", key="sql_editor", height=180)
        if st.button("执行编辑后的 SQL", use_container_width=True):
            try:
                manual_result, manual_dataframe = pipeline.run_manual_sql(
                    result.question,
                    edited_sql,
                    db_path,
                    schema,
                    chart=result.chart,
                )
                st.session_state.last_result = manual_result
                st.session_state.last_dataframe = manual_dataframe
                history_store.add_success(database_id, manual_result)
                st.rerun()
            except Exception as exc:
                history_store.add_failure(
                    database_id,
                    result.question,
                    generated_sql=edited_sql,
                    error_type=classify_error(exc),
                    error_message=str(exc),
                )
                st.error(f"编辑后的 SQL 执行失败 [{classify_error(exc)}]：{exc}")

with benchmark_tab:
    st.subheader("可复现 Text-to-SQL Benchmark")
    st.write(
        "内置 20 个覆盖 JOIN、聚合、排序、日期过滤、HAVING、CTE 与反连接的标准问题。"
        "v0.4 同时给出语义结果准确率与严格输出契约准确率：前者允许合理别名、额外解释列和数值容差，后者保留完全一致检查。"
    )
    use_current_model = st.checkbox(
        "使用当前 API 模型评测",
        value=False,
        disabled=not bool(api_key.strip()),
        help="未勾选时使用确定性 Demo 生成器，适合验证评测链路。",
    )
    selected_prompts = st.multiselect(
        "需要比较的 Prompt 版本",
        list_prompt_versions(),
        default=[prompt_version],
        disabled=not use_current_model,
    )
    if not use_current_model:
        selected_prompts = ["demo_rules_v1"]

    if st.button("运行 Benchmark", type="primary", use_container_width=True):
        cases = load_benchmark(BENCHMARK_PATH)
        summaries = {}
        with st.spinner(f"正在运行 {len(cases)} 个测试问题 × {len(selected_prompts)} 组配置……"):
            for selected_prompt in selected_prompts:
                if use_current_model:
                    benchmark_generator = make_generator(
                        api_key,
                        base_url,
                        model,
                        provider,
                        selected_prompt,
                        cache_enabled,
                        cache_path,
                    )
                    label = f"{model} · {selected_prompt}"
                else:
                    benchmark_generator = DemoSQLGenerator()
                    label = "offline-demo · demo_rules_v1"
                summaries[label] = run_benchmark(
                    benchmark_generator,
                    DEMO_DB,
                    inspect_database(DEMO_DB),
                    cases,
                    max_rows=max_rows,
                    timeout_seconds=timeout_seconds,
                )
        st.session_state.benchmark_summaries = summaries

    if st.session_state.benchmark_summaries:
        summaries = st.session_state.benchmark_summaries
        comparison_df = benchmark_comparison_dataframe(summaries)
        st.markdown("**实验对比**")
        st.dataframe(comparison_df, use_container_width=True, hide_index=True)

        selected_label = st.selectbox("查看单次实验详情", list(summaries))
        summary = summaries[selected_label]
        metric_columns = st.columns(7)
        metric_columns[0].metric("语义通过", f"{summary.passed}/{summary.total}")
        metric_columns[1].metric("语义准确率", f"{summary.semantic_accuracy:.1%}")
        metric_columns[2].metric("严格契约准确率", f"{summary.strict_contract_accuracy:.1%}")
        metric_columns[3].metric("执行成功率", f"{summary.execution_success_rate:.1%}")
        metric_columns[4].metric("P50 延迟", f"{summary.p50_latency_ms:.0f} ms")
        metric_columns[5].metric("P95 延迟", f"{summary.p95_latency_ms:.0f} ms")
        metric_columns[6].metric("总 Token", summary.total_tokens)
        st.caption("语义准确率用于判断核心查询结果是否正确；严格契约准确率用于衡量列名、投影与顺序是否完全符合 Ground Truth。")

        slice_a, slice_b = st.columns(2)
        slice_a.markdown("**按难度**")
        slice_a.dataframe(
            pd.DataFrame.from_dict(summary.difficulty_metrics, orient="index").reset_index(names="difficulty"),
            use_container_width=True,
            hide_index=True,
        )
        slice_b.markdown("**按问题类别**")
        slice_b.dataframe(
            pd.DataFrame.from_dict(summary.category_metrics, orient="index").reset_index(names="category"),
            use_container_width=True,
            hide_index=True,
        )
        if summary.error_breakdown:
            st.markdown("**错误分类**")
            st.bar_chart(pd.Series(summary.error_breakdown, name="count"))

        records_df = benchmark_records_dataframe(summary)
        st.dataframe(records_df, use_container_width=True, hide_index=True)
        download_a, download_b, download_c = st.columns(3)
        download_a.download_button(
            "下载详情 CSV",
            data=records_df.to_csv(index=False).encode("utf-8-sig"),
            file_name="benchmark_results.csv",
            mime="text/csv",
            use_container_width=True,
        )
        download_b.download_button(
            "下载详情 JSON",
            data=summary.model_dump_json(indent=2).encode("utf-8"),
            file_name="benchmark_results.json",
            mime="application/json",
            use_container_width=True,
        )
        download_c.download_button(
            "下载对比 CSV",
            data=comparison_df.to_csv(index=False).encode("utf-8-sig"),
            file_name="benchmark_comparison.csv",
            mime="text/csv",
            use_container_width=True,
        )

with schema_tab:
    st.subheader("Schema、外键与样例数据")
    for table_name, table in schema.get("tables", {}).items():
        with st.expander(f"{table_name} · {table['row_count']} 行", expanded=False):
            st.markdown("**字段**")
            st.dataframe(pd.DataFrame(table["columns"]), use_container_width=True, hide_index=True)
            if table.get("foreign_keys"):
                st.markdown("**外键**")
                st.dataframe(pd.DataFrame(table["foreign_keys"]), use_container_width=True, hide_index=True)
            st.markdown("**样例数据**")
            st.dataframe(pd.DataFrame(table["sample_rows"]), use_container_width=True, hide_index=True)
    with st.expander("完整 Schema JSON"):
        st.json(schema)

with history_tab:
    st.subheader("持久化查询历史")
    st.caption("仅保存问题、SQL、耗时和错误分类；不保存结果数据或 API Key。")
    history_actions = st.columns([1, 3])
    if history_actions[0].button("清空历史", use_container_width=True):
        history_store.clear()
        st.rerun()

    history_rows = history_store.list_recent(100)
    if not history_rows:
        st.info("暂无查询历史。")
    else:
        history_df = pd.DataFrame(history_rows)
        st.dataframe(history_df, use_container_width=True, hide_index=True)
        st.download_button(
            "导出历史 CSV",
            data=history_df.to_csv(index=False).encode("utf-8-sig"),
            file_name="query_history.csv",
            mime="text/csv",
        )

st.divider()
st.caption(
    "v0.4 · Dual Evaluation · Prompt Lab · 20 题 Benchmark · token/延迟/错误分析。"
    "请勿将作品集版本直接连接生产数据库。"
)
