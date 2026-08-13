from __future__ import annotations

import re
from dataclasses import dataclass, field

try:
    from sqlglot import exp, parse
    from sqlglot.errors import ParseError

    SQLGLOT_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised in minimal/offline environments
    exp = None
    parse = None
    ParseError = Exception
    SQLGLOT_AVAILABLE = False


_DANGEROUS_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|ATTACH|DETACH|"
    r"VACUUM|PRAGMA|GRANT|REVOKE|COPY|LOAD|INSTALL|CALL|EXECUTE|REINDEX|ANALYZE)\b",
    flags=re.IGNORECASE,
)
_DANGEROUS_FUNCTIONS = re.compile(
    r"\b(load_extension|writefile|readfile|fts3_tokenizer|eval)\s*\(",
    flags=re.IGNORECASE,
)
_TABLE_REFERENCE = re.compile(
    r"\b(?:FROM|JOIN)\s+(?:ONLY\s+)?(?P<name>(?:[\w]+\.)?[\w]+|\"[^\"]+\"|`[^`]+`|\[[^\]]+\])",
    flags=re.IGNORECASE,
)
_CTE_REFERENCE = re.compile(
    r"(?:\bWITH\s+(?:RECURSIVE\s+)?|,)\s*(?P<name>[A-Za-z_][\w]*)\s+AS\s*\(",
    flags=re.IGNORECASE,
)


class UnsafeSQLError(ValueError):
    """Raised when SQL violates the project's read-only policy."""


@dataclass
class ValidationResult:
    generated_sql: str
    sql: str
    warnings: list[str] = field(default_factory=list)
    referenced_tables: set[str] = field(default_factory=set)
    parser: str = "fallback"


def _normalize_table_name(name: str) -> str:
    normalized = name.strip().split(".")[-1]
    return normalized.strip('"`[]').lower()


def _strip_comments_and_strings(sql: str) -> str:
    """Mask comments and string literals while preserving SQL structure."""

    output: list[str] = []
    index = 0
    length = len(sql)
    while index < length:
        char = sql[index]
        next_char = sql[index + 1] if index + 1 < length else ""

        if char == "-" and next_char == "-":
            output.extend("  ")
            index += 2
            while index < length and sql[index] not in "\r\n":
                output.append(" ")
                index += 1
            continue
        if char == "/" and next_char == "*":
            output.extend("  ")
            index += 2
            while index + 1 < length and not (sql[index] == "*" and sql[index + 1] == "/"):
                output.append("\n" if sql[index] == "\n" else " ")
                index += 1
            if index + 1 >= length:
                raise UnsafeSQLError("SQL 包含未闭合的块注释。")
            output.extend("  ")
            index += 2
            continue
        if char == "'":
            output.append(" ")
            index += 1
            while index < length:
                if sql[index] == "'":
                    if index + 1 < length and sql[index + 1] == "'":
                        output.extend("  ")
                        index += 2
                        continue
                    output.append(" ")
                    index += 1
                    break
                output.append("\n" if sql[index] == "\n" else " ")
                index += 1
            else:
                raise UnsafeSQLError("SQL 包含未闭合的字符串。")
            continue

        output.append(char)
        index += 1

    return "".join(output)


def _fallback_validate(candidate: str, allowed_tables: set[str]) -> set[str]:
    masked = _strip_comments_and_strings(candidate)
    if ";" in masked:
        raise UnsafeSQLError("每次只允许执行一条 SQL 语句。")
    if _DANGEROUS_KEYWORDS.search(masked):
        raise UnsafeSQLError("检测到写入、DDL 或数据库管理关键字。")
    if _DANGEROUS_FUNCTIONS.search(masked):
        raise UnsafeSQLError("检测到不允许调用的 SQLite 函数。")
    if not re.match(r"^\s*(SELECT|WITH)\b", masked, flags=re.IGNORECASE):
        raise UnsafeSQLError("仅允许 SELECT 或 WITH 开头的只读查询。")

    cte_names = {_normalize_table_name(match.group("name")) for match in _CTE_REFERENCE.finditer(masked)}
    referenced_tables = {
        _normalize_table_name(match.group("name"))
        for match in _TABLE_REFERENCE.finditer(masked)
        if _normalize_table_name(match.group("name")) not in cte_names
    }
    normalized_allowed = {_normalize_table_name(name) for name in allowed_tables}
    unknown_tables = referenced_tables - normalized_allowed
    if unknown_tables:
        names = ", ".join(sorted(unknown_tables))
        raise UnsafeSQLError(f"查询引用了未授权的数据表：{names}")
    return referenced_tables


def _sqlglot_validate(candidate: str, allowed_tables: set[str]) -> set[str]:
    assert parse is not None and exp is not None
    try:
        statements = [item for item in parse(candidate, read="sqlite") if item is not None]
    except ParseError as exc:
        raise UnsafeSQLError(f"SQL 解析失败：{exc}") from exc

    if len(statements) != 1:
        raise UnsafeSQLError("每次只允许执行一条 SQL 语句。")

    expression = statements[0]
    forbidden_nodes = (
        exp.Insert,
        exp.Update,
        exp.Delete,
        exp.Drop,
        exp.Create,
        exp.Alter,
        exp.Command,
        exp.Transaction,
    )
    if any(expression.find(node_type) is not None for node_type in forbidden_nodes):
        raise UnsafeSQLError("SQL AST 中包含非只读操作。")

    cte_names = {
        _normalize_table_name(cte.alias_or_name)
        for cte in expression.find_all(exp.CTE)
        if cte.alias_or_name
    }
    referenced_tables = {
        _normalize_table_name(table.name)
        for table in expression.find_all(exp.Table)
        if table.name and _normalize_table_name(table.name) not in cte_names
    }
    normalized_allowed = {_normalize_table_name(name) for name in allowed_tables}
    unknown_tables = referenced_tables - normalized_allowed
    if unknown_tables:
        names = ", ".join(sorted(unknown_tables))
        raise UnsafeSQLError(f"查询引用了未授权的数据表：{names}")
    return referenced_tables


def validate_and_limit_sql(
    sql: str,
    allowed_tables: set[str],
    *,
    max_rows: int = 500,
) -> ValidationResult:
    """Enforce one read-only statement, a table whitelist and a hard row cap."""

    candidate = sql.strip().rstrip(";").strip()
    if not candidate:
        raise UnsafeSQLError("模型没有生成 SQL。")
    if max_rows <= 0:
        raise ValueError("max_rows 必须大于 0。")

    masked = _strip_comments_and_strings(candidate)
    if _DANGEROUS_KEYWORDS.search(masked):
        raise UnsafeSQLError("检测到写入、DDL 或数据库管理关键字。")
    if _DANGEROUS_FUNCTIONS.search(masked):
        raise UnsafeSQLError("检测到不允许调用的 SQLite 函数。")
    if not re.match(r"^\s*(SELECT|WITH)\b", masked, flags=re.IGNORECASE):
        raise UnsafeSQLError("仅允许 SELECT 或 WITH 开头的只读查询。")

    if SQLGLOT_AVAILABLE:
        referenced_tables = _sqlglot_validate(candidate, allowed_tables)
        parser_name = "sqlglot"
    else:
        referenced_tables = _fallback_validate(candidate, allowed_tables)
        parser_name = "fallback"

    limited_sql = (
        "SELECT * FROM (\n"
        f"{candidate}\n"
        f") AS _copilot_result LIMIT {int(max_rows)}"
    )
    warnings = [f"系统在最外层强制限制最多返回 {max_rows} 行。"]
    if not SQLGLOT_AVAILABLE:
        warnings.append("当前环境未安装 SQLGlot，已使用保守型解析器；部署时建议安装完整依赖。")

    return ValidationResult(
        generated_sql=candidate,
        sql=limited_sql,
        warnings=warnings,
        referenced_tables=referenced_tables,
        parser=parser_name,
    )
