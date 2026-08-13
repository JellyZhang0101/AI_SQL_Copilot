from __future__ import annotations

import sqlite3

from .database import QueryTimeoutError
from .sql_guard import UnsafeSQLError


def classify_error(error: Exception) -> str:
    if isinstance(error, UnsafeSQLError):
        return "validation_error"
    if isinstance(error, QueryTimeoutError):
        return "timeout"
    if isinstance(error, sqlite3.OperationalError):
        message = str(error).lower()
        if "no such table" in message:
            return "unknown_table"
        if "no such column" in message:
            return "unknown_column"
        if "syntax" in message:
            return "sql_syntax"
        if "ambiguous" in message:
            return "ambiguous_column"
        return "database_operational_error"
    if isinstance(error, ValueError):
        return "model_output_error"
    return "unexpected_error"
