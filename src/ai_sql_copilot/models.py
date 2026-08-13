from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ChartSpec(BaseModel):
    """Provider-neutral chart recommendation returned by the generator."""

    type: Literal["auto", "table", "bar", "line", "scatter", "none"] = "auto"
    x: str | None = None
    y: str | None = None
    title: str | None = None


class GenerationMetadata(BaseModel):
    """Model and prompt metadata attached to every generation."""

    provider: str = "unknown"
    model: str = "unknown"
    prompt_version: str = "unknown"
    prompt_hash: str = ""
    cached: bool = False
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


class SQLGeneration(BaseModel):
    """Validated output expected from a language model or demo generator."""

    sql: str = Field(min_length=1)
    explanation: str = ""
    assumptions: list[str] = Field(default_factory=list)
    chart: ChartSpec = Field(default_factory=ChartSpec)
    metadata: GenerationMetadata = Field(default_factory=GenerationMetadata)


class QueryTrace(BaseModel):
    """Auditable timing, token and retry metadata for one end-to-end query."""

    generation_ms: float = 0.0
    validation_ms: float = 0.0
    execution_ms: float = 0.0
    total_ms: float = 0.0
    attempts: int = 1
    first_error_type: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cache_hits: int = 0


class QueryResult(BaseModel):
    """Metadata returned by the end-to-end pipeline."""

    question: str
    generated_sql: str
    executed_sql: str
    explanation: str
    assumptions: list[str] = Field(default_factory=list)
    chart: ChartSpec = Field(default_factory=ChartSpec)
    metadata: GenerationMetadata = Field(default_factory=GenerationMetadata)
    repaired: bool = False
    warnings: list[str] = Field(default_factory=list)
    referenced_tables: list[str] = Field(default_factory=list)
    row_count: int = 0
    columns: list[str] = Field(default_factory=list)
    trace: QueryTrace = Field(default_factory=QueryTrace)

    @property
    def sql(self) -> str:
        """Backward-compatible alias used by older UI code."""

        return self.executed_sql


class BenchmarkCase(BaseModel):
    id: str
    question: str
    expected_sql: str
    category: str = "general"
    difficulty: Literal["easy", "medium", "hard"] = "easy"
    ordered: bool = False
    semantic_ordered: bool | None = None
    semantic_expected_columns: list[str] | None = None
    numeric_abs_tol: float = 0.01
    numeric_rel_tol: float = 1e-6


class BenchmarkRecord(BaseModel):
    case_id: str
    question: str
    category: str
    difficulty: str
    passed: bool
    execution_success: bool
    result_match: bool
    semantic_match: bool = False
    strict_match: bool = False
    comparison_status: Literal["semantic_and_strict", "semantic_only", "failed"] = "failed"
    repaired: bool = False
    latency_ms: float = 0.0
    provider: str = "unknown"
    model: str = "unknown"
    prompt_version: str = "unknown"
    cache_hit: bool = False
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    repeat_index: int = 1
    generated_sql: str = ""
    executed_sql: str = ""
    expected_sql: str = ""
    error_type: str | None = None
    error_stage: str | None = None
    mismatch_reason: str | None = None
    semantic_mismatch_reason: str | None = None
    strict_mismatch_reason: str | None = None
    semantic_column_mapping: dict[str, str] = Field(default_factory=dict)
    error: str | None = None


class BenchmarkSummary(BaseModel):
    total: int
    passed: int
    strict_passed: int = 0
    execution_success_rate: float
    result_accuracy: float
    semantic_accuracy: float = 0.0
    strict_contract_accuracy: float = 0.0
    repair_rate: float
    cache_hit_rate: float = 0.0
    average_latency_ms: float
    p50_latency_ms: float = 0.0
    p95_latency_ms: float = 0.0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_tokens: int = 0
    error_breakdown: dict[str, int] = Field(default_factory=dict)
    category_metrics: dict[str, dict[str, Any]] = Field(default_factory=dict)
    difficulty_metrics: dict[str, dict[str, Any]] = Field(default_factory=dict)
    records: list[BenchmarkRecord] = Field(default_factory=list)
