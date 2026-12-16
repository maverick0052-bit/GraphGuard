from __future__ import annotations

from dataclasses import dataclass

from sqlglot import exp, parse
from sqlglot.errors import ParseError


@dataclass(frozen=True)
class SqlReference:
    operation: str
    schema: str | None
    table: str


def extract_sql(sql: str) -> list[SqlReference]:
    """Return only literal, supported table references; no ORM or dynamic SQL inference."""
    if len(sql.encode("utf-8")) > 256_000:
        raise ValueError("SQL exceeds parser limit")
    try:
        statements = parse(sql, read="postgres", error_level="RAISE")
    except ParseError as exc:
        raise ValueError("SQL parse failed") from exc
    found: list[SqlReference] = []
    for statement in statements:
        if statement is None:
            continue
        if isinstance(statement, exp.Create) and statement.args.get("kind") == "TABLE":
            target = statement.find(exp.Table)
            if target:
                found.append(SqlReference("create_table", target.db or None, target.name))
        elif isinstance(statement, (exp.Insert, exp.Update, exp.Delete)):
            target = statement.this.find(exp.Table) if statement.this else None
            if target:
                found.append(SqlReference("writes_table", target.db or None, target.name))
            for selection in statement.find_all(exp.Select):
                for table in selection.find_all(exp.Table):
                    if target is None or table.name != target.name or table.db != target.db:
                        found.append(SqlReference("reads_table", table.db or None, table.name))
        elif isinstance(statement, exp.Select):
            for table in statement.find_all(exp.Table):
                found.append(SqlReference("reads_table", table.db or None, table.name))
    return found
