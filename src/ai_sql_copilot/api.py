from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import __version__
from .config import AppSettings, LLMSettings
from .database import database_fingerprint
from .errors import classify_error
from .history import QueryHistoryStore
from .llm import DemoSQLGenerator, SQLLLM
from .pipeline import QueryPipeline
from .schema import inspect_database


ROOT = Path(__file__).resolve().parents[2]


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


class QueryResponse(BaseModel):
    question: str
    generated_sql: str
    executed_sql: str
    explanation: str
    referenced_tables: list[str]
    row_count: int
    columns: list[str]
    rows: list[dict[str, Any]]
    repaired: bool
    warnings: list[str]
    model_metadata: dict[str, Any]
    timings: dict[str, Any]


def _resolve_database_path() -> Path:
    configured = os.getenv("API_DATABASE_PATH", "data/demo_ecommerce.db")
    path = Path(configured)
    if not path.is_absolute():
        path = ROOT / path
    return path.resolve()


def create_app() -> FastAPI:
    app = FastAPI(
        title="AI SQL Copilot API",
        version=__version__,
        description="Safe natural-language-to-SQL API for one configured SQLite database.",
    )

    db_path = _resolve_database_path()
    app_settings = AppSettings.from_env()
    history_path = app_settings.history_path
    if not history_path.is_absolute():
        history_path = ROOT / history_path
    history_store = QueryHistoryStore(history_path)

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok" if db_path.exists() else "degraded",
            "version": __version__,
            "database_exists": db_path.exists(),
        }

    @app.get("/v1/schema")
    def get_schema() -> dict[str, Any]:
        if not db_path.exists():
            raise HTTPException(status_code=503, detail="Configured database does not exist.")
        try:
            return inspect_database(db_path)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.post("/v1/query", response_model=QueryResponse)
    def query(request: QueryRequest) -> QueryResponse:
        if not db_path.exists():
            raise HTTPException(status_code=503, detail="Configured database does not exist.")

        llm_settings = LLMSettings.from_env()
        generator = SQLLLM(llm_settings) if llm_settings.enabled else DemoSQLGenerator()
        pipeline = QueryPipeline(
            generator,
            max_rows=app_settings.max_rows,
            timeout_seconds=app_settings.query_timeout_seconds,
        )
        database_id = database_fingerprint(db_path)

        try:
            schema = inspect_database(db_path)
            result, dataframe = pipeline.run(request.question.strip(), db_path, schema)
            history_store.add_success(database_id, result)
        except Exception as exc:
            error_type = classify_error(exc)
            history_store.add_failure(
                database_id,
                request.question.strip(),
                error_type=error_type,
                error_message=str(exc),
            )
            status_code = 400 if error_type in {
                "validation_error",
                "model_output_error",
                "unknown_table",
                "unknown_column",
                "sql_syntax",
                "ambiguous_column",
            } else 500
            raise HTTPException(
                status_code=status_code,
                detail={"type": error_type, "message": str(exc)},
            ) from exc

        rows = dataframe.where(dataframe.notna(), None).to_dict(orient="records")
        return QueryResponse(
            question=result.question,
            generated_sql=result.generated_sql,
            executed_sql=result.executed_sql,
            explanation=result.explanation,
            referenced_tables=result.referenced_tables,
            row_count=result.row_count,
            columns=result.columns,
            rows=rows,
            repaired=result.repaired,
            warnings=result.warnings,
            model_metadata=result.metadata.model_dump(),
            timings=result.trace.model_dump(),
        )

    return app


app = create_app()
