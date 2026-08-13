from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

try:
    from openai import OpenAI
except ImportError:  # optional for offline demo and tests
    OpenAI = None  # type: ignore[assignment]
from pydantic import ValidationError

from .cache import GenerationCache
from .config import LLMSettings
from .models import ChartSpec, GenerationMetadata, SQLGeneration
from .prompts import get_prompt_template
from .schema import schema_to_prompt


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("模型响应中没有可解析的 JSON 对象。")
        return json.loads(cleaned[start : end + 1])


def _usage_value(usage: Any, *names: str) -> int | None:
    if usage is None:
        return None
    for name in names:
        value = getattr(usage, name, None)
        if value is None and isinstance(usage, dict):
            value = usage.get(name)
        if value is not None:
            try:
                return int(value)
            except (TypeError, ValueError):
                return None
    return None


class SQLLLM:
    supports_repair = True
    def __init__(self, settings: LLMSettings, *, cache: GenerationCache | None = None):
        if OpenAI is None:
            raise RuntimeError("未安装 openai 依赖；请执行 pip install -r requirements.txt。")
        self.settings = settings
        self.prompt = get_prompt_template(settings.prompt_version)
        self.provider_name = settings.provider
        self.model_name = settings.model
        self.prompt_version = settings.prompt_version
        self.client = OpenAI(
            api_key=settings.api_key,
            base_url=settings.base_url,
            timeout=settings.timeout_seconds,
        )
        if cache is not None:
            self.cache = cache
        elif settings.cache_enabled:
            self.cache = GenerationCache(Path(settings.cache_path))
        else:
            self.cache = None

    def _request(self, user_prompt: str):
        request = {
            "model": self.settings.model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": self.prompt.system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            return self.client.chat.completions.create(
                **request,
                response_format={"type": "json_object"},
            )
        except Exception as first_error:
            # Some OpenAI-compatible providers do not implement response_format.
            try:
                return self.client.chat.completions.create(**request)
            except Exception as fallback_error:
                raise fallback_error from first_error

    def _cache_key(self, user_prompt: str) -> str:
        material = json.dumps(
            {
                "provider": self.settings.provider,
                "base_url": self.settings.base_url.rstrip("/"),
                "model": self.settings.model,
                "prompt_version": self.prompt.version,
                "system_prompt": self.prompt.system_prompt,
                "user_prompt": user_prompt,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    def generate(
        self,
        question: str,
        schema: dict[str, Any],
        *,
        previous_sql: str | None = None,
        previous_error: str | None = None,
    ) -> SQLGeneration:
        repair_context = ""
        if previous_sql and previous_error:
            repair_context = (
                "\nThe previous attempt failed. Repair it without changing the user's intent."
                f"\nPrevious SQL:\n{previous_sql}"
                f"\nDatabase or validation error:\n{previous_error}\n"
            )

        user_prompt = (
            f"User question:\n{question}\n\n"
            f"Database schema:\n{schema_to_prompt(schema)}\n"
            f"{repair_context}"
        )
        prompt_hash = hashlib.sha256(
            (self.prompt.system_prompt + "\n" + user_prompt).encode("utf-8")
        ).hexdigest()[:16]
        cache_key = self._cache_key(user_prompt)

        if self.cache is not None:
            cached_payload = self.cache.get(cache_key)
            if cached_payload is not None:
                generation = SQLGeneration.model_validate(cached_payload)
                generation.metadata = GenerationMetadata(
                    provider=self.settings.provider,
                    model=self.settings.model,
                    prompt_version=self.prompt.version,
                    prompt_hash=prompt_hash,
                    cached=True,
                    input_tokens=0,
                    output_tokens=0,
                    total_tokens=0,
                )
                return generation

        response = self._request(user_prompt)
        content = response.choices[0].message.content or ""
        try:
            generation = SQLGeneration.model_validate(_extract_json(content))
        except (ValidationError, json.JSONDecodeError, ValueError) as exc:
            raise ValueError(f"模型输出不符合约定的结构：{exc}") from exc

        usage = getattr(response, "usage", None)
        input_tokens = _usage_value(usage, "prompt_tokens", "input_tokens")
        output_tokens = _usage_value(usage, "completion_tokens", "output_tokens")
        total_tokens = _usage_value(usage, "total_tokens")
        if total_tokens is None and input_tokens is not None and output_tokens is not None:
            total_tokens = input_tokens + output_tokens

        generation.metadata = GenerationMetadata(
            provider=self.settings.provider,
            model=self.settings.model,
            prompt_version=self.prompt.version,
            prompt_hash=prompt_hash,
            cached=False,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
        )
        if self.cache is not None:
            payload = generation.model_dump(exclude={"metadata"})
            self.cache.set(cache_key, payload)
        return generation


class DemoSQLGenerator:
    """Deterministic fallback and reproducible benchmark baseline."""

    supports_repair = False
    provider_name = "offline-demo"
    model_name = "deterministic-rules"

    def __init__(self, prompt_version: str = "demo_rules_v1"):
        self.prompt_version = prompt_version

    def _metadata(self) -> GenerationMetadata:
        return GenerationMetadata(
            provider=self.provider_name,
            model=self.model_name,
            prompt_version=self.prompt_version,
            prompt_hash="deterministic",
            cached=False,
            input_tokens=0,
            output_tokens=0,
            total_tokens=0,
        )

    def _with_metadata(self, generation: SQLGeneration) -> SQLGeneration:
        generation.metadata = self._metadata()
        return generation

    @staticmethod
    def _ecommerce_generation(question: str) -> SQLGeneration | None:
        lower = question.lower()
        revenue = "oi.quantity * p.unit_price * (1 - oi.discount)"
        base_join = (
            "FROM orders o "
            "JOIN customers c ON c.customer_id = o.customer_id "
            "JOIN order_items oi ON oi.order_id = o.order_id "
            "JOIN products p ON p.product_id = oi.product_id"
        )

        if any(token in lower for token in ["从未下过订单", "没有下过订单", "无订单客户"]):
            return SQLGeneration(
                sql=(
                    "SELECT c.customer_id, c.customer_name FROM customers c "
                    "LEFT JOIN orders o ON o.customer_id = c.customer_id "
                    "WHERE o.order_id IS NULL ORDER BY c.customer_id"
                ),
                explanation="通过 LEFT JOIN 查找没有任何订单记录的客户。",
                chart=ChartSpec(type="table"),
            )

        if any(token in lower for token in ["没有产生任何销量", "从未售出", "零销量"]):
            return SQLGeneration(
                sql=(
                    "SELECT p.product_id, p.product_name FROM products p "
                    "LEFT JOIN order_items oi ON oi.product_id = p.product_id "
                    "WHERE oi.order_item_id IS NULL ORDER BY p.product_id"
                ),
                explanation="通过 LEFT JOIN 查找没有出现在订单明细中的商品。",
                chart=ChartSpec(type="table"),
            )

        if any(token in lower for token in ["取消订单率", "取消率", "cancellation rate"]):
            return SQLGeneration(
                sql=(
                    "SELECT ROUND(100.0 * SUM(CASE WHEN status = 'cancelled' THEN 1 ELSE 0 END) "
                    "/ COUNT(*), 2) AS cancellation_rate_pct FROM orders"
                ),
                explanation="计算取消订单数占全部订单数的百分比。",
                chart=ChartSpec(type="table"),
            )

        if any(token in lower for token in ["下单超过5次", "下单超过 5 次", "超过5笔订单"]):
            return SQLGeneration(
                sql=(
                    "SELECT c.customer_name, COUNT(o.order_id) AS order_count "
                    "FROM customers c JOIN orders o ON o.customer_id = c.customer_id "
                    "GROUP BY c.customer_id, c.customer_name HAVING COUNT(o.order_id) > 5 "
                    "ORDER BY order_count DESC, c.customer_name"
                ),
                explanation="按客户聚合订单数量，并用 HAVING 筛选下单超过 5 次的客户。",
                chart=ChartSpec(type="bar", x="customer_name", y="order_count", title="高频下单客户"),
            )

        if any(token in lower for token in ["销售额最高的日期", "销售额最高的一天", "highest revenue day"]):
            return SQLGeneration(
                sql=(
                    "SELECT o.order_date, "
                    f"ROUND(SUM({revenue}), 2) AS total_revenue "
                    f"{base_join} WHERE o.status != 'cancelled' "
                    "GROUP BY o.order_date ORDER BY total_revenue DESC, o.order_date LIMIT 1"
                ),
                explanation="按日期汇总非取消订单销售额并返回最高的一天。",
                chart=ChartSpec(type="table"),
            )

        if any(token in lower for token in ["2025年上半年", "2025 上半年", "first half of 2025"]):
            return SQLGeneration(
                sql=(
                    "SELECT substr(o.order_date, 1, 7) AS month, "
                    f"ROUND(SUM({revenue}), 2) AS total_revenue "
                    f"{base_join} WHERE o.status != 'cancelled' "
                    "AND o.order_date >= '2025-01-01' AND o.order_date < '2025-07-01' "
                    "GROUP BY month ORDER BY month"
                ),
                explanation="筛选 2025 年上半年订单，并按月份汇总非取消订单销售额。",
                chart=ChartSpec(type="line", x="month", y="total_revenue", title="2025 年上半年月度销售额"),
            )

        if any(token in lower for token in ["各地区分别有多少客户", "地区客户数量", "客户数按地区"]):
            return SQLGeneration(
                sql=(
                    "SELECT region, COUNT(*) AS customer_count FROM customers "
                    "GROUP BY region ORDER BY customer_count DESC, region"
                ),
                explanation="按地区统计客户数量。",
                chart=ChartSpec(type="bar", x="region", y="customer_count", title="各地区客户数量"),
            )

        if any(token in lower for token in ["平均单价", "平均商品价格", "average unit price"]):
            return SQLGeneration(
                sql=(
                    "SELECT category, ROUND(AVG(unit_price), 2) AS average_unit_price "
                    "FROM products GROUP BY category ORDER BY average_unit_price DESC, category"
                ),
                explanation="按商品品类计算平均单价。",
                chart=ChartSpec(type="bar", x="category", y="average_unit_price", title="品类平均单价"),
            )

        if any(token in lower for token in ["已完成订单的销售额", "完成订单销售额", "completed order revenue"]):
            return SQLGeneration(
                sql=(
                    f"SELECT ROUND(SUM({revenue}), 2) AS completed_revenue "
                    f"{base_join} WHERE o.status = 'completed'"
                ),
                explanation="仅汇总状态为 completed 的订单销售额。",
                chart=ChartSpec(type="table"),
            )

        if any(token in lower for token in ["客户类型的订单数量", "客户类型订单数", "segment order"]):
            return SQLGeneration(
                sql=(
                    "SELECT c.segment, COUNT(o.order_id) AS order_count "
                    "FROM customers c JOIN orders o ON o.customer_id = c.customer_id "
                    "GROUP BY c.segment ORDER BY order_count DESC, c.segment"
                ),
                explanation="关联客户和订单表，按客户类型统计订单数量。",
                chart=ChartSpec(type="bar", x="segment", y="order_count", title="客户类型订单数量"),
            )

        if any(token in lower for token in ["地区", "region"]) and any(
            token in lower for token in ["销售额", "营收", "revenue", "总销售"]
        ):
            return SQLGeneration(
                sql=(
                    f"SELECT c.region, ROUND(SUM({revenue}), 2) AS total_revenue "
                    f"{base_join} WHERE o.status != 'cancelled' "
                    "GROUP BY c.region ORDER BY total_revenue DESC"
                ),
                explanation="关联客户、订单、订单明细和商品表，按地区汇总非取消订单的实际销售额。",
                chart=ChartSpec(type="bar", x="region", y="total_revenue", title="各地区销售额"),
            )

        if (
            any(token in lower for token in ["月度", "按月", "月份", "趋势", "month"])
            and not any(token in lower for token in ["注册", "signup", "新增客户"])
        ):
            return SQLGeneration(
                sql=(
                    "SELECT substr(o.order_date, 1, 7) AS month, "
                    f"ROUND(SUM({revenue}), 2) AS total_revenue "
                    f"{base_join} WHERE o.status != 'cancelled' "
                    "GROUP BY month ORDER BY month"
                ),
                explanation="按订单月份汇总非取消订单销售额，用于观察月度趋势。",
                chart=ChartSpec(type="line", x="month", y="total_revenue", title="月度销售趋势"),
            )

        if any(token in lower for token in ["品类", "类别", "category"]) and any(
            token in lower for token in ["销售额", "营收", "revenue", "排名"]
        ):
            return SQLGeneration(
                sql=(
                    "SELECT p.category, "
                    f"ROUND(SUM({revenue}), 2) AS total_revenue "
                    f"{base_join} WHERE o.status != 'cancelled' "
                    "GROUP BY p.category ORDER BY total_revenue DESC"
                ),
                explanation="按商品品类汇总销售额。",
                chart=ChartSpec(type="bar", x="category", y="total_revenue", title="品类销售额"),
            )

        if any(token in lower for token in ["客户", "customer"]) and any(
            token in lower for token in ["最高", "排名", "top", "消费"]
        ):
            return SQLGeneration(
                sql=(
                    "SELECT c.customer_name, c.region, "
                    f"ROUND(SUM({revenue}), 2) AS total_spend "
                    f"{base_join} WHERE o.status != 'cancelled' "
                    "GROUP BY c.customer_id, c.customer_name, c.region "
                    "ORDER BY total_spend DESC LIMIT 10"
                ),
                explanation="计算每位客户的累计消费额并返回前 10 名。",
                chart=ChartSpec(type="bar", x="customer_name", y="total_spend", title="客户消费额 Top 10"),
            )

        if any(token in lower for token in ["订单状态", "状态分布", "status"]):
            return SQLGeneration(
                sql=(
                    "SELECT status, COUNT(*) AS order_count "
                    "FROM orders GROUP BY status ORDER BY order_count DESC"
                ),
                explanation="统计各订单状态对应的订单数量。",
                chart=ChartSpec(type="bar", x="status", y="order_count", title="订单状态分布"),
            )

        if any(token in lower for token in ["平均订单", "客单价", "average order", "aov"]):
            return SQLGeneration(
                sql=(
                    "WITH order_totals AS ("
                    "SELECT o.order_id, "
                    f"SUM({revenue}) AS order_revenue "
                    f"{base_join} WHERE o.status != 'cancelled' GROUP BY o.order_id"
                    ") SELECT ROUND(AVG(order_revenue), 2) AS average_order_value FROM order_totals"
                ),
                explanation="先计算每笔非取消订单金额，再求平均订单金额。",
                chart=ChartSpec(type="table"),
            )

        if any(token in lower for token in ["注册", "signup", "新增客户"]):
            return SQLGeneration(
                sql=(
                    "SELECT substr(signup_date, 1, 7) AS month, COUNT(*) AS new_customers "
                    "FROM customers GROUP BY month ORDER BY month"
                ),
                explanation="按注册月份统计新增客户数量。",
                chart=ChartSpec(type="line", x="month", y="new_customers", title="新增客户趋势"),
            )

        if any(token in lower for token in ["产品", "商品", "product"]) and any(
            token in lower for token in ["销量", "数量", "最高", "top"]
        ):
            return SQLGeneration(
                sql=(
                    "SELECT p.product_name, SUM(oi.quantity) AS units_sold "
                    "FROM order_items oi JOIN products p ON p.product_id = oi.product_id "
                    "JOIN orders o ON o.order_id = oi.order_id "
                    "WHERE o.status != 'cancelled' "
                    "GROUP BY p.product_id, p.product_name ORDER BY units_sold DESC LIMIT 10"
                ),
                explanation="统计非取消订单中各商品的销售数量并返回前 10 名。",
                chart=ChartSpec(type="bar", x="product_name", y="units_sold", title="商品销量 Top 10"),
            )

        if any(token in lower for token in ["折扣", "discount"]):
            return SQLGeneration(
                sql=(
                    "SELECT p.category, ROUND(AVG(oi.discount) * 100, 2) AS average_discount_pct "
                    "FROM order_items oi JOIN products p ON p.product_id = oi.product_id "
                    "GROUP BY p.category ORDER BY average_discount_pct DESC"
                ),
                explanation="按品类计算订单明细的平均折扣比例。",
                chart=ChartSpec(type="bar", x="category", y="average_discount_pct", title="品类平均折扣"),
            )

        if any(token in lower for token in ["订单数", "多少订单", "order count"]):
            return SQLGeneration(
                sql="SELECT COUNT(*) AS order_count FROM orders",
                explanation="统计订单表中的订单数量。",
                chart=ChartSpec(type="table"),
            )
        return None

    def generate(self, question: str, schema: dict[str, Any], **_: Any) -> SQLGeneration:
        tables = list(schema.get("tables", {}))
        if not tables:
            raise ValueError("数据库中没有可用的数据表。")

        if {"customers", "products", "orders", "order_items"}.issubset(tables):
            generated = self._ecommerce_generation(question)
            if generated is not None:
                return self._with_metadata(generated)

        lower = question.lower()
        if "sales" in tables:
            if any(token in lower for token in ["地区", "region"]):
                return self._with_metadata(SQLGeneration(
                    sql=(
                        "SELECT region, ROUND(SUM(quantity * unit_price), 2) AS total_sales "
                        "FROM sales GROUP BY region ORDER BY total_sales DESC"
                    ),
                    explanation="按地区汇总销售额，并按销售额从高到低排序。",
                    chart=ChartSpec(type="bar", x="region", y="total_sales", title="各地区销售额"),
                ))
            if any(token in lower for token in ["月", "month", "趋势"]):
                return self._with_metadata(SQLGeneration(
                    sql=(
                        "SELECT substr(order_date, 1, 7) AS month, "
                        "ROUND(SUM(quantity * unit_price), 2) AS total_sales "
                        "FROM sales GROUP BY month ORDER BY month"
                    ),
                    explanation="按月份汇总销售额，用于观察时间趋势。",
                    chart=ChartSpec(type="line", x="month", y="total_sales", title="月度销售趋势"),
                ))

        first_table = tables[0]
        if any(token in lower for token in ["数量", "多少行", "多少条", "count", "记录数", "记录"]):
            return self._with_metadata(SQLGeneration(
                sql=f'SELECT COUNT(*) AS row_count FROM "{first_table}"',
                explanation=f"统计数据表 {first_table} 的记录数。",
                chart=ChartSpec(type="table"),
            ))
        return self._with_metadata(SQLGeneration(
            sql=f'SELECT * FROM "{first_table}" LIMIT 20',
            explanation=f"演示模式暂未完全理解问题，先展示 {first_table} 的前 20 行。",
            assumptions=["当前未配置模型 API Key，因此使用确定性演示生成器。"],
            chart=ChartSpec(type="table"),
        ))
