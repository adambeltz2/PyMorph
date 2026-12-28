"""SQL transform step.

One SELECT query runs over the previous step with DuckDB in memory. The previous
table is loaded as a table named `input`. External access is turned off, so the
query cannot read files or reach the network. Only a single SELECT is allowed.
"""

from __future__ import annotations

import math
from typing import Any

from .databases import _ensure_duckdb_select, _duckdb_quote as _quote, _require_duckdb, _rows_to_table, _statement_error_hint
from .table import StepError, Table, cell_text


def _sql_type(values: list[Any]) -> str:
    non_null = [value for value in values if value is not None]
    if not non_null:
        return "VARCHAR"
    if all(isinstance(value, bool) for value in non_null):
        return "BOOLEAN"
    if all(isinstance(value, int) and not isinstance(value, bool) for value in non_null):
        return "BIGINT"
    if all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in non_null):
        return "DOUBLE"
    return "VARCHAR"


def _sql_value(value: Any, sql_type: str) -> Any:
    if value is None:
        return None
    if sql_type == "BOOLEAN":
        return bool(value)
    if sql_type == "BIGINT":
        return int(value)
    if sql_type == "DOUBLE":
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, str):
        return value
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return cell_text(value)


def register_duckdb_table(db: Any, name: str, table: Table) -> None:
    """Load one table into an open DuckDB connection under the given name.

    The SQL query step and the SQL editor share this loader. Callers catch
    ``duckdb.Error`` and add a message for their own screen.
    """
    if not table.columns:
        raise StepError("The table has no columns to query.")
    specs: list[tuple[str, str, list[Any]]] = []
    for index, raw_name in enumerate(table.columns):
        column = str(raw_name)
        if column == "":
            raise StepError(f"Column {index + 1} has no name. Rename it before you run SQL.")
        raw_values = [row[index] for row in table.rows]
        sql_type = _sql_type(raw_values)
        specs.append((column, sql_type, [_sql_value(value, sql_type) for value in raw_values]))
    definitions = ", ".join(f"{_quote(column)} {sql_type}" for column, sql_type, _values in specs)
    db.execute(f"CREATE TABLE {_quote(name)} ({definitions})")
    if table.rows:
        placeholders = ", ".join("?" for _ in specs)
        rows = [
            tuple(spec[2][row_index] for spec in specs)
            for row_index in range(len(table.rows))
        ]
        db.executemany(f"INSERT INTO {_quote(name)} VALUES ({placeholders})", rows)


def run_sql_step(table: Table, config: dict[str, Any]) -> Table:
    """Run one SELECT over the previous table and return the result."""
    query = str(config.get("query") or "").strip()
    if not query:
        raise StepError("Enter a SQL query. The previous step is available as the table named input.")
    if not table.columns:
        raise StepError("The previous step has no columns to query.")
    duckdb = _require_duckdb()
    try:
        db = duckdb.connect(":memory:")
    except duckdb.Error as exc:
        raise StepError(f"Could not start the in-memory DuckDB engine: {exc}") from None
    try:
        try:
            db.execute("SET enable_external_access = false")
        except duckdb.Error:
            pass
        try:
            register_duckdb_table(db, "input", table)
        except duckdb.Error as exc:
            raise StepError(f"Could not prepare the previous step for SQL: {exc}") from None
        _ensure_duckdb_select(duckdb, query)
        try:
            cursor = db.execute(query)
            if cursor.description is None:
                raise StepError("The query did not return rows. Use a SELECT query (or WITH ... SELECT).")
            raw_columns = [column[0] for column in cursor.description]
            rows = cursor.fetchall()
        except StepError:
            raise
        except duckdb.Error as exc:
            raise StepError(f"SQL error: {_statement_error_hint(str(exc))}") from None
        return _rows_to_table(raw_columns, rows)
    finally:
        try:
            db.close()
        except Exception:
            pass
