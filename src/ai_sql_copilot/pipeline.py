from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pandas as pd

from .database import execute_readonly_query
from .errors import classify_error
from .models import ChartSpec, QueryResult, QueryTrace, SQLGeneration
from .schema import schema_table_names
from .sql_guard import ValidationResult, validate_and_limit_sql


class QueryPipeline:
    def __init__(
        self,
        generator: Any,
        *,
        max_rows: int = 500,
        timeout_seconds: float = 5.0,
    ):
        self.generator = generator
        self.max_rows = max_rows
        self.timeout_seconds = timeout_seconds

    def _validate(self, generated: SQLGeneration, schema: dict[str, Any]) -> ValidationResult:
        return validate_and_limit_sql(
            generated.sql,
            schema_table_names(schema),
            max_rows=self.max_rows,
        )

    def _execute(self, db_path: str | Path, sql: str) -> pd.DataFrame:
        return execute_readonly_query(
            db_path,
            sql,
            timeout_seconds=self.timeout_seconds,
        )

    @staticmethod
    def _token_count(generation: SQLGeneration, field: str) -> int:
        value = getattr(generation.metadata, field, None)
        return int(value or 0)

    def run(
        self,
        question: str,
        db_path: str | Path,
        schema: dict[str, Any],
    ) -> tuple[QueryResult, pd.DataFrame]:
        total_started = time.perf_counter()
        generation_ms = validation_ms = execution_ms = 0.0
        attempts = 1
        first_error_type: str | None = None
        input_tokens = output_tokens = total_tokens = cache_hits = 0

        generation_started = time.perf_counter()
        generated = self.generator.generate(question, schema)
        generation_ms += (time.perf_counter() - generation_started) * 1000
        input_tokens += self._token_count(generated, "input_tokens")
        output_tokens += self._token_count(generated, "output_tokens")
        total_tokens += self._token_count(generated, "total_tokens")
        cache_hits += int(generated.metadata.cached)
        first_generated_sql = generated.sql
        repaired = False

        try:
            validation_started = time.perf_counter()
            validation = self._validate(generated, schema)
            validation_ms += (time.perf_counter() - validation_started) * 1000

            execution_started = time.perf_counter()
            dataframe = self._execute(db_path, validation.sql)
            execution_ms += (time.perf_counter() - execution_started) * 1000
        except Exception as first_error:
            if not bool(getattr(self.generator, "supports_repair", True)):
                raise
            first_error_type = classify_error(first_error)
            attempts = 2
            generation_started = time.perf_counter()
            generated = self.generator.generate(
                question,
                schema,
                previous_sql=generated.sql,
                previous_error=f"[{first_error_type}] {first_error}",
            )
            generation_ms += (time.perf_counter() - generation_started) * 1000
            input_tokens += self._token_count(generated, "input_tokens")
            output_tokens += self._token_count(generated, "output_tokens")
            total_tokens += self._token_count(generated, "total_tokens")
            cache_hits += int(generated.metadata.cached)

            validation_started = time.perf_counter()
            validation = self._validate(generated, schema)
            validation_ms += (time.perf_counter() - validation_started) * 1000

            execution_started = time.perf_counter()
            dataframe = self._execute(db_path, validation.sql)
            execution_ms += (time.perf_counter() - execution_started) * 1000
            repaired = True

        total_ms = (time.perf_counter() - total_started) * 1000
        warnings = list(validation.warnings)
        if repaired:
            warnings.append(f"第一次 SQL 已失败并完成单次修复。初始 SQL：{first_generated_sql}")
        if generated.metadata.cached:
            warnings.append("本次 SQL 生成命中本地内容寻址缓存，未再次调用模型 API。")

        result = QueryResult(
            question=question,
            generated_sql=generated.sql,
            executed_sql=validation.sql,
            explanation=generated.explanation,
            assumptions=generated.assumptions,
            chart=generated.chart,
            metadata=generated.metadata,
            repaired=repaired,
            warnings=warnings,
            referenced_tables=sorted(validation.referenced_tables),
            row_count=len(dataframe),
            columns=[str(column) for column in dataframe.columns],
            trace=QueryTrace(
                generation_ms=round(generation_ms, 2),
                validation_ms=round(validation_ms, 2),
                execution_ms=round(execution_ms, 2),
                total_ms=round(total_ms, 2),
                attempts=attempts,
                first_error_type=first_error_type,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
                cache_hits=cache_hits,
            ),
        )
        return result, dataframe

    def run_manual_sql(
        self,
        question: str,
        sql: str,
        db_path: str | Path,
        schema: dict[str, Any],
        *,
        chart: ChartSpec | None = None,
    ) -> tuple[QueryResult, pd.DataFrame]:
        total_started = time.perf_counter()
        validation_started = time.perf_counter()
        validation = validate_and_limit_sql(
            sql,
            schema_table_names(schema),
            max_rows=self.max_rows,
        )
        validation_ms = (time.perf_counter() - validation_started) * 1000

        execution_started = time.perf_counter()
        dataframe = self._execute(db_path, validation.sql)
        execution_ms = (time.perf_counter() - execution_started) * 1000
        total_ms = (time.perf_counter() - total_started) * 1000

        result = QueryResult(
            question=question,
            generated_sql=sql,
            executed_sql=validation.sql,
            explanation="用户编辑 SQL 后重新执行。",
            chart=chart or ChartSpec(type="auto"),
            warnings=validation.warnings,
            referenced_tables=sorted(validation.referenced_tables),
            row_count=len(dataframe),
            columns=[str(column) for column in dataframe.columns],
            trace=QueryTrace(
                generation_ms=0.0,
                validation_ms=round(validation_ms, 2),
                execution_ms=round(execution_ms, 2),
                total_ms=round(total_ms, 2),
                attempts=1,
            ),
        )
        return result, dataframe
