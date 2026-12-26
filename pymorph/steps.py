"""Workflow step implementations.

Each step takes the previous step's table (except source steps) and returns a
new Table. Join and Append steps also read an earlier step's table.
"""

from __future__ import annotations

import calendar
import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time as clock_time, timedelta
from difflib import SequenceMatcher
from functools import cmp_to_key
from typing import Any

from .apis import api_provider, fetch_api_table, pagination_settings, plan_api_export, plan_api_request, send_api_table
from .databases import append_skip_settings, load_database_info, plan_database_export, upsert_settings, write_database_table
from .expressions import ExpressionError, compile_expression
from .plugins import run_plugin
from .sources import load_table_info, write_table
from .sqlstep import run_sql_step
from .table import StepError, Table, cell_text, is_number
from .watermark import (
    apply_incremental,
    clean_incremental,
    format_value as format_watermark_value,
    incremental_key,
    now_iso,
    state_value,
)

STEP_TYPES = [
    "source",
    "database",
    "api",
    "filter",
    "select",
    "rename",
    "derive",
    "sql",
    "sort",
    "aggregate",
    "pivot",
    "unpivot",
    "split",
    "merge",
    "date",
    "top_n",
    "check",
    "join",
    "union",
    "dedupe",
    "export",
    "db_export",
    "api_export",
    "date_math",
    "regex_extract",
    "fill_empty",
    "rank",
    "running_total",
    "clean_text",
    "plugin",
]

# In preview, Parquet sources and DuckDB sources stop at this many rows.
PREVIEW_SCAN_ROWS = 20_000


@dataclass
class StepContext:
    base_dir: str
    execute_exports: bool = False
    connections: list[dict[str, Any]] = field(default_factory=list)
    api_connections: list[dict[str, Any]] = field(default_factory=list)
    preview_scan_limit: int = PREVIEW_SCAN_ROWS
    project_key: str = ""
    incremental_state: dict[str, Any] = field(default_factory=dict)
    pending_incremental: dict[str, Any] = field(default_factory=dict)
    pending_api_resume: dict[str, Any] = field(default_factory=dict)

    @property
    def run_mode(self) -> bool:
        """True for Run. False for Preview, where side effects must stay blocked."""
        return self.execute_exports


@dataclass
class StepOutcome:
    table: Table
    warnings: list[str] = field(default_factory=list)
    exported_path: str | None = None
    exported_target: str | None = None
    exported_rows: int | None = None
    export_kind: str | None = None
    export_written: bool = False


class CheckError(StepError):
    """A data check failed. Carries the failing rows and the checked table for the UI."""

    def __init__(self, message: str, *, rows: list[int] | None = None, table: Table | None = None) -> None:
        super().__init__(message)
        self.rows = list(rows or [])
        self.table = table


def _cfg(step: dict[str, Any]) -> dict[str, Any]:
    config = step.get("config")
    return config if isinstance(config, dict) else {}


def _need_prev(prev: Table | None) -> Table:
    if prev is None:
        raise StepError("This step needs a previous step. Add a source step above it.")
    return prev


def _available(table: Table) -> str:
    if not table.columns:
        return "The table has no columns."
    shown = ", ".join(f"'{name}'" for name in table.columns[:10])
    more = f" and {len(table.columns) - 10} more" if len(table.columns) > 10 else ""
    return f"Available columns: {shown}{more}."


def _need_column(table: Table, name: Any, role: str = "a column") -> str:
    text = str(name or "").strip()
    if not text:
        raise StepError(f"Choose {role}.")
    if text not in table.columns:
        raise StepError(f"Column '{text}' was not found in the current data. {_available(table)}")
    return text


def _hashable(value: Any) -> Any:
    """Type-aware hash key. 1 and 1.0 match, true and 1 do not."""
    if value is None:
        return ("none",)
    if isinstance(value, bool):
        return ("bool", value)
    if isinstance(value, (int, float)):
        number = float(value)
        if not math.isfinite(number):
            return ("other", str(value))
        return ("num", number)
    if isinstance(value, str):
        return ("str", value)
    try:
        hash(value)
        return ("other", value)
    except TypeError:
        return ("other", repr(value))


# ---------------------------------------------------------------------------
# Source


def _apply_step_incremental(step: dict[str, Any], table: Table, ctx: StepContext) -> tuple[Table, list[str]]:
    """Keep only rows newer than the saved value for an incremental source step."""
    cfg = _cfg(step)
    column, initial = clean_incremental(cfg)
    if not column:
        return table, []
    key = incremental_key(ctx.project_key, str(step.get("id") or ""))
    entry = ctx.incremental_state.get(key) if isinstance(ctx.incremental_state, dict) else None
    if not (isinstance(entry, dict) and entry.get("column") == column and "value" in entry):
        entry = None
    last = entry.get("value") if entry is not None else initial
    filtered, kept, best, total = apply_incremental(table, column, last)
    if ctx.run_mode and best is not None:
        ctx.pending_incremental[key] = {"column": column, "value": state_value(best), "updated_at": now_iso()}
    warnings: list[str] = []
    if last is not None:
        warnings.append(
            f"Incremental load kept {kept:,} of {total:,} rows newer than "
            f"{format_watermark_value(last)} in column '{column}'."
        )
    return filtered, warnings


def _exec_source(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    cfg = _cfg(step)
    table, warnings = load_table_info(
        cfg.get("path", ""),
        cfg,
        ctx.base_dir,
        preview_rows=None if ctx.run_mode else ctx.preview_scan_limit,
    )
    table, incremental_warnings = _apply_step_incremental(step, table, ctx)
    return StepOutcome(table, warnings=warnings + incremental_warnings)


def _need_connection(cfg: dict[str, Any], ctx: StepContext) -> dict[str, Any]:
    connection_id = str(cfg.get("connection") or "").strip()
    if not connection_id:
        raise StepError("Choose a saved database connection in the step settings.")
    connection = next(
        (
            item
            for item in ctx.connections
            if isinstance(item, dict) and str(item.get("id") or "") == connection_id
        ),
        None,
    )
    if connection is None:
        raise StepError("The saved database connection was not found. Choose a connection in the step settings.")
    return connection


def _exec_database(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    cfg = _cfg(step)
    table, warnings = load_database_info(
        _need_connection(cfg, ctx),
        cfg,
        ctx.base_dir,
        max_rows=None if ctx.run_mode else ctx.preview_scan_limit,
    )
    table, incremental_warnings = _apply_step_incremental(step, table, ctx)
    return StepOutcome(table, warnings=warnings + incremental_warnings)


def _need_api_connection(cfg: dict[str, Any], ctx: StepContext) -> dict[str, Any]:
    connection_id = str(cfg.get("connection") or "").strip()
    if not connection_id:
        raise StepError("Choose a saved API connection in the step settings.")
    connection = next(
        (
            item
            for item in ctx.api_connections
            if isinstance(item, dict) and str(item.get("id") or "") == connection_id
        ),
        None,
    )
    if connection is None:
        raise StepError("The saved API connection was not found. Choose a connection in the step settings.")
    return connection


def _exec_api(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    cfg = _cfg(step)
    connection = _need_api_connection(cfg, ctx)
    method, safe_url = plan_api_request(connection, cfg, ctx.base_dir)
    if method != "GET" and not ctx.run_mode and api_provider(connection) != "bigquery":
        warning = f"Preview does not send {method} API requests. Press Run to send this request to {safe_url}."
        return StepOutcome(Table([], []), warnings=[warning])
    warnings: list[str] = []
    paging = pagination_settings(cfg)
    resume_on = paging["pagination"] != "none" and bool(paging["resume"])
    resume_key = ""
    resume_state: dict[str, Any] | None = None
    if resume_on:
        resume_key = f"api-resume::{ctx.project_key}::{step['id']}"
        saved = ctx.incremental_state.get(resume_key)
        resume_state = dict(saved) if isinstance(saved, dict) else {}
    if resume_state is not None:
        if ctx.execute_exports:
            # Keep a live reference: fetch_api_table updates this dict after
            # every full page, so a failed page still leaves the last cursor.
            ctx.pending_api_resume[resume_key] = resume_state
        table = fetch_api_table(connection, cfg, ctx.base_dir, warnings=warnings, resume_state=resume_state)
    else:
        table = fetch_api_table(connection, cfg, ctx.base_dir, warnings=warnings)
    return StepOutcome(table, warnings=warnings)


# ---------------------------------------------------------------------------
# Filter


def _rhs_for(value: Any, raw: Any) -> Any:
    """Convert a filter value typed by the user to match the column's type."""
    if isinstance(value, bool):
        if isinstance(raw, bool):
            return raw
        text = str(raw if raw is not None else "").strip().lower()
        if text in ("true", "1", "yes"):
            return True
        if text in ("false", "0", "no"):
            return False
        return raw
    if is_number(value):
        if is_number(raw):
            return raw
        text = str(raw if raw is not None else "").strip()
        if re.fullmatch(r"[+-]?\d+", text):
            try:
                return int(text)
            except ValueError:
                return raw
        if re.fullmatch(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?", text):
            try:
                return float(text)
            except ValueError:
                return raw
        return raw
    if isinstance(value, str):
        return "" if raw is None else str(raw)
    if value is None:
        if raw is None:
            return None
        if isinstance(raw, str) and raw.strip() == "":
            return None
        return raw
    return raw


def _eq_values(left: Any, right: Any, case_sensitive: bool) -> bool:
    if left is None and right is None:
        return True
    if left is None or right is None:
        return False
    if isinstance(left, str) and isinstance(right, str):
        return left == right if case_sensitive else left.casefold() == right.casefold()
    if is_number(left) and is_number(right):
        return float(left) == float(right)
    if isinstance(left, bool) and isinstance(right, bool):
        return left == right
    return left == right


def _ordered_compare(left: Any, right: Any, case_sensitive: bool, op: str) -> bool:
    if left is None or right is None:
        return False
    if isinstance(left, str) and isinstance(right, str):
        a = left if case_sensitive else left.casefold()
        b = right if case_sensitive else right.casefold()
    elif is_number(left) and is_number(right):
        a, b = left, right
    elif isinstance(left, bool) and isinstance(right, bool):
        a, b = int(left), int(right)
    else:
        return False
    if op == "gt":
        return a > b
    if op == "gte":
        return a >= b
    if op == "lt":
        return a < b
    return a <= b


FILTER_OPS = (
    "eq",
    "neq",
    "contains",
    "not_contains",
    "starts_with",
    "ends_with",
    "gt",
    "gte",
    "lt",
    "lte",
    "is_empty",
    "not_empty",
    "in",
    "not_in",
)


def _is_empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def _condition_matches(value: Any, cond: dict[str, Any], case_sensitive: bool) -> bool:
    op = str(cond.get("op") or "eq")
    raw = cond.get("value", "")
    if op == "is_empty":
        return _is_empty(value)
    if op == "not_empty":
        return not _is_empty(value)
    if op in ("eq", "neq"):
        matched = _eq_values(value, _rhs_for(value, raw), case_sensitive)
        return matched if op == "eq" else not matched
    if op in ("gt", "gte", "lt", "lte"):
        return _ordered_compare(value, _rhs_for(value, raw), case_sensitive, op)
    if op in ("contains", "not_contains", "starts_with", "ends_with"):
        if value is None:
            return op == "not_contains"
        haystack = cell_text(value)
        needle = cell_text(raw)
        if not case_sensitive:
            haystack = haystack.casefold()
            needle = needle.casefold()
        if op == "contains":
            return needle in haystack
        if op == "not_contains":
            return needle not in haystack
        if op == "starts_with":
            return haystack.startswith(needle)
        return haystack.endswith(needle)
    if op in ("in", "not_in"):
        if isinstance(raw, (list, tuple)):
            raw_items = list(raw)
        else:
            text = "" if raw is None else str(raw)
            raw_items = [item.strip() for item in text.split(",") if item.strip() != ""]
        matched = any(_eq_values(value, _rhs_for(value, item), case_sensitive) for item in raw_items)
        return matched if op == "in" else not matched
    raise StepError(f"Unknown filter condition '{op}'.")


def _exec_filter(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    match = str(cfg.get("match") or "all").lower()
    if match not in ("all", "any"):
        raise StepError("The filter match option must be 'all' or 'any'.")
    case_sensitive = bool(cfg.get("case_sensitive", False))
    conditions = cfg.get("conditions") or []
    if not isinstance(conditions, list):
        raise StepError("The filter conditions must be a list.")
    checked: list[tuple[int, str, dict[str, Any]]] = []
    for number, cond in enumerate(conditions, start=1):
        if not isinstance(cond, dict):
            raise StepError(f"Condition {number} is not valid.")
        column = _need_column(table, cond.get("column"), f"a column for condition {number}")
        op = str(cond.get("op") or "eq")
        if op not in FILTER_OPS:
            raise StepError(f"Condition {number} uses an unknown operator '{op}'.")
        checked.append((table.columns.index(column), column, cond))
    if not checked:
        return StepOutcome(Table(table.columns, [list(row) for row in table.rows]))
    rows: list[list[Any]] = []
    for row in table.rows:
        results = [_condition_matches(row[index], cond, case_sensitive) for index, _, cond in checked]
        if (all(results) if match == "all" else any(results)):
            rows.append(list(row))
    return StepOutcome(Table(table.columns, rows))


# ---------------------------------------------------------------------------
# Select columns / Rename columns


def _exec_select(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    raw_columns = cfg.get("columns")
    if raw_columns is None:
        raw_columns = list(table.columns)
    if not isinstance(raw_columns, list):
        raise StepError("The list of selected columns is not valid.")
    chosen: list[str] = []
    for raw in raw_columns:
        name = _need_column(table, raw, "at least one column to keep")
        if name in chosen:
            raise StepError(f"Column '{name}' is selected more than once.")
        chosen.append(name)
    if not chosen:
        raise StepError("Choose at least one column to keep.")
    indexes = [table.columns.index(name) for name in chosen]
    rows = [[row[index] for index in indexes] for row in table.rows]
    return StepOutcome(Table(chosen, rows))


def _exec_rename(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    raw = cfg.get("renames") or []
    mapping: list[tuple[str, str]] = []
    if isinstance(raw, dict):
        mapping = [(str(old), str(new)) for old, new in raw.items()]
    elif isinstance(raw, list):
        for entry in raw:
            if not isinstance(entry, dict):
                raise StepError("A rename entry is not valid.")
            old = str(entry.get("from") or "").strip()
            if not old:
                continue
            mapping.append((old, entry.get("to")))
    else:
        raise StepError("The rename list is not valid.")
    new_columns = list(table.columns)
    seen_old: set[str] = set()
    for old, raw_new in mapping:
        old_name = _need_column(table, old, "a column to rename")
        if old_name in seen_old:
            raise StepError(f"Column '{old_name}' is renamed more than once.")
        seen_old.add(old_name)
        new_name = str(raw_new if raw_new is not None else "").strip()
        if not new_name or new_name == old_name:
            continue
        new_columns[table.columns.index(old_name)] = new_name
    duplicates = sorted({name for name in new_columns if new_columns.count(name) > 1})
    if duplicates:
        raise StepError(f"Two columns would have the same name: {', '.join(duplicates)}. Choose unique names.")
    if new_columns == table.columns:
        return StepOutcome(Table(table.columns, [list(row) for row in table.rows]))
    return StepOutcome(Table(new_columns, [list(row) for row in table.rows]))


# ---------------------------------------------------------------------------
# Derive column


def _convert_derived(value: Any, kind: str, target: str) -> Any:
    if kind == "text":
        return None if value is None else cell_text(value)
    if kind == "integer":
        if value is None:
            return None
        if isinstance(value, bool):
            return int(value)
        if is_number(value):
            if isinstance(value, float) and not math.isfinite(value):
                raise ExpressionError(f"Cannot store a non-finite number in '{target}'.")
            return int(value)
        if isinstance(value, str):
            text = value.strip()
            if text == "":
                return None
            try:
                return int(text)
            except ValueError:
                try:
                    number = float(text)
                except ValueError:
                    raise ExpressionError(f"'{value}' cannot be stored as a whole number in '{target}'.") from None
                if not math.isfinite(number):
                    raise ExpressionError(f"'{value}' is not a finite number.")
                return int(number)
        raise ExpressionError(f"This value cannot be stored as a whole number in '{target}'.")
    if kind == "number":
        if value is None:
            return None
        if isinstance(value, bool):
            return int(value)
        if is_number(value):
            if isinstance(value, float) and not math.isfinite(value):
                raise ExpressionError(f"Cannot store a non-finite number in '{target}'.")
            return value
        if isinstance(value, str):
            text = value.strip()
            if text == "":
                return None
            try:
                number = float(text)
            except ValueError:
                raise ExpressionError(f"'{value}' cannot be stored as a number in '{target}'.") from None
            if not math.isfinite(number):
                raise ExpressionError(f"'{value}' is not a finite number.")
            return int(number) if number.is_integer() and "." not in text and "e" not in text.lower() else number
        raise ExpressionError(f"This value cannot be stored as a number in '{target}'.")
    # Auto
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ExpressionError(f"The result for '{target}' is not a finite number.")
        return value
    raise ExpressionError(f"The expression for '{target}' must return one value, not a list or a complex value.")


def _exec_derive(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    target = str(cfg.get("column") or "").strip()
    if not target:
        raise StepError("Enter a name for the new column.")
    kind = str(cfg.get("type") or "auto").lower()
    if kind not in ("auto", "text", "integer", "number"):
        raise StepError(f"Unknown column type '{kind}'.")
    expression_text = str(cfg.get("expression") or "").strip()
    try:
        compiled = compile_expression(expression_text, table.columns)
    except ExpressionError as exc:
        raise StepError(f"Expression error: {exc}") from None
    results: list[Any] = []
    for row_number, row in enumerate(table.rows, start=1):
        try:
            value = compiled(row)
            value = _convert_derived(value, kind, target)
        except ExpressionError as exc:
            raise StepError(f"Data row {row_number}: {exc}") from None
        results.append(value)
    if target in table.columns:
        index = table.columns.index(target)
        rows = []
        for row, value in zip(table.rows, results):
            new_row = list(row)
            new_row[index] = value
            rows.append(new_row)
        return StepOutcome(Table(table.columns, rows))
    rows = [list(row) + [value] for row, value in zip(table.rows, results)]
    return StepOutcome(Table(table.columns + [target], rows))


# ---------------------------------------------------------------------------
# SQL transform


def _exec_sql(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    return StepOutcome(run_sql_step(table, _cfg(step)))


# ---------------------------------------------------------------------------
# Sort


def _type_rank(value: Any) -> int:
    if is_number(value):
        return 0
    if isinstance(value, str):
        return 1
    if isinstance(value, bool):
        return 2
    return 3


def _compare_non_null(left: Any, right: Any) -> int:
    left_rank = _type_rank(left)
    right_rank = _type_rank(right)
    if left_rank != right_rank:
        return -1 if left_rank < right_rank else 1
    if left_rank == 1:
        a = left.casefold()
        b = right.casefold()
        if a != b:
            return -1 if a < b else 1
        if left != right:
            return -1 if left < right else 1
        return 0
    if left_rank == 0:
        a, b = float(left), float(right)
    elif left_rank == 2:
        a, b = int(left), int(right)
    else:
        a, b = str(left), str(right)
    if a == b:
        return 0
    return -1 if a < b else 1


def _exec_sort(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    raw_keys = cfg.get("keys") or []
    if not isinstance(raw_keys, list) or not raw_keys:
        raise StepError("Add at least one sort key.")
    keys: list[tuple[int, str]] = []
    for number, key in enumerate(raw_keys, start=1):
        if not isinstance(key, dict):
            raise StepError(f"Sort key {number} is not valid.")
        column = _need_column(table, key.get("column"), f"a column for sort key {number}")
        direction = str(key.get("direction") or "asc").lower()
        if direction not in ("asc", "desc"):
            raise StepError(f"Sort key {number} has an unknown direction '{direction}'.")
        keys.append((table.columns.index(column), direction))

    def compare(left_row: list[Any], right_row: list[Any]) -> int:
        for index, direction in keys:
            a = left_row[index]
            b = right_row[index]
            if a is None or b is None:
                if a is None and b is None:
                    continue
                return 1 if a is None else -1  # Empty values always go last.
            result = _compare_non_null(a, b)
            if result:
                return result if direction == "asc" else -result
        return 0

    rows = sorted((list(row) for row in table.rows), key=cmp_to_key(compare))
    return StepOutcome(Table(table.columns, rows))


# ---------------------------------------------------------------------------
# Aggregate


AGG_OPS = ("count", "count_distinct", "sum", "avg", "min", "max", "first", "last")
_AGG_ALIASES = {"average": "avg", "mean": "avg"}


def _agg_label(op: str) -> str:
    return {
        "count": "count",
        "count_distinct": "count distinct",
        "sum": "sum",
        "avg": "average",
        "min": "minimum",
        "max": "maximum",
        "first": "first value",
        "last": "last value",
    }.get(op, op)


def _agg_number(value: Any, column: str, op: str) -> int | float:
    if is_number(value):
        return value
    if isinstance(value, bool):
        raise StepError(f"Cannot {_agg_label(op)} column '{column}': found true/false, which is not a number.")
    if isinstance(value, str):
        text = value.strip()
        if re.fullmatch(r"[+-]?\d+", text):
            return int(text)
        try:
            number = float(text)
        except ValueError:
            raise StepError(f"Cannot {_agg_label(op)} column '{column}': found '{value}', which is not a number.") from None
        if not math.isfinite(number):
            raise StepError(f"Cannot {_agg_label(op)} column '{column}': found a non-finite number.")
        return number
    raise StepError(f"Cannot {_agg_label(op)} column '{column}': the column is not numeric.")


def _new_agg_state(op: str) -> dict[str, Any]:
    if op == "count":
        return {"n": 0}
    if op == "count_distinct":
        return {"seen": set()}
    if op in ("sum", "avg"):
        return {"total": 0, "n": 0}
    if op in ("min", "max"):
        return {"best": None, "has": False}
    return {"value": None}


def _update_agg_state(state: dict[str, Any], spec: dict[str, Any], value: Any) -> None:
    op = spec["op"]
    if op == "count":
        if spec["column"] == "*" or value is not None:
            state["n"] += 1
        return
    if op == "count_distinct":
        if value is not None:
            state["seen"].add(_hashable(value))
        return
    if value is None:
        return
    if op in ("sum", "avg"):
        state["total"] += _agg_number(value, spec["column"], op)
        state["n"] += 1
    elif op in ("min", "max"):
        if not state["has"] or (_compare_non_null(value, state["best"]) < 0 if op == "min" else _compare_non_null(value, state["best"]) > 0):
            state["best"] = value
            state["has"] = True
    elif op == "first":
        if state["value"] is None:
            state["value"] = value
    elif op == "last":
        state["value"] = value


def _finalize_agg_state(state: dict[str, Any], op: str) -> Any:
    if op == "count":
        return state["n"]
    if op == "count_distinct":
        return len(state["seen"])
    if op == "sum":
        return state["total"]
    if op == "avg":
        return state["total"] / state["n"] if state["n"] else None
    if op in ("min", "max"):
        return state["best"] if state["has"] else None
    return state["value"]


def _exec_aggregate(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    raw_group = cfg.get("group_by") or []
    if not isinstance(raw_group, list):
        raise StepError("The 'group by' value must be a list of columns.")
    group_by: list[str] = []
    for raw in raw_group:
        name = _need_column(table, raw, "a grouping column")
        if name in group_by:
            raise StepError(f"Column '{name}' is grouped more than once.")
        group_by.append(name)
    group_indexes = [table.columns.index(name) for name in group_by]

    raw_aggs = cfg.get("aggregations") or []
    if not isinstance(raw_aggs, list) or not raw_aggs:
        raise StepError("Add at least one summary to calculate.")
    specs: list[dict[str, Any]] = []
    output_columns = list(group_by)
    for number, raw in enumerate(raw_aggs, start=1):
        if not isinstance(raw, dict):
            raise StepError(f"Summary {number} is not valid.")
        op = str(raw.get("op") or "sum").lower()
        op = _AGG_ALIASES.get(op, op)
        if op not in AGG_OPS:
            raise StepError(f"Summary {number} uses an unknown operation '{op}'.")
        raw_column = str(raw.get("column") or "").strip()
        if op == "count" and raw_column in ("", "*"):
            column = "*"
            column_index = -1
        else:
            column = _need_column(table, raw_column, f"a column for summary {number}")
            column_index = table.columns.index(column)
        output_name = str(raw.get("as") or "").strip()
        if not output_name:
            output_name = "row_count" if column == "*" else f"{column}_{op}"
        if output_name in output_columns:
            raise StepError(f"Two outputs would have the same name '{output_name}'. Choose a unique output name.")
        output_columns.append(output_name)
        specs.append({"column": column, "column_index": column_index, "op": op, "as": output_name})

    groups: dict[tuple[Any, ...], dict[str, Any]] = {}
    for row in table.rows:
        key_values = [row[index] for index in group_indexes]
        key = tuple(_hashable(value) for value in key_values)
        state = groups.get(key)
        if state is None:
            state = {"key_values": key_values, "aggs": [_new_agg_state(spec["op"]) for spec in specs]}
            groups[key] = state
        for agg_state, spec in zip(state["aggs"], specs):
            value = None if spec["column"] == "*" else row[spec["column_index"]]
            _update_agg_state(agg_state, spec, value)

    if not group_by and not groups:
        groups[()] = {"key_values": [], "aggs": [_new_agg_state(spec["op"]) for spec in specs]}

    rows: list[list[Any]] = []
    for state in groups.values():
        rows.append(list(state["key_values"]) + [_finalize_agg_state(agg, spec["op"]) for agg, spec in zip(state["aggs"], specs)])
    return StepOutcome(Table(output_columns, rows))


# ---------------------------------------------------------------------------
# Join


JOIN_TYPES = ("left", "inner", "right", "full")


def _join_key(row: list[Any], indexes: list[int]) -> tuple[Any, ...] | None:
    values = [row[index] for index in indexes]
    if any(value is None for value in values):
        return None  # Empty keys never match.
    return tuple(_hashable(value) for value in values)


def _exec_join(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    left = _need_prev(prev)
    cfg = _cfg(step)
    right_id = str(cfg.get("right_step") or "").strip()
    if not right_id:
        raise StepError("Choose a step to join with.")
    if right_id not in outputs:
        raise StepError("The step to join with must come earlier in the workflow and run without errors.")
    right = outputs[right_id]
    how = str(cfg.get("how") or "left").lower()
    if how not in JOIN_TYPES:
        raise StepError(f"Unknown join type '{how}'.")

    raw_left = cfg.get("left_on") or []
    raw_right = cfg.get("right_on") or []
    if not isinstance(raw_left, list) or not isinstance(raw_right, list):
        raise StepError("Join keys must be lists of columns.")
    if not raw_left or not raw_right:
        raise StepError("Add at least one join key to match rows.")
    if len(raw_left) != len(raw_right):
        raise StepError("Each join key needs both a left column and a right column.")
    left_on: list[str] = []
    right_on: list[str] = []
    for number, (left_raw, right_raw) in enumerate(zip(raw_left, raw_right), start=1):
        left_name = _need_column(left, left_raw, f"a left column for join key {number}")
        right_name = _need_column(right, right_raw, f"a right column for join key {number}")
        if left_name in left_on:
            raise StepError(f"Left column '{left_name}' is used in more than one join key.")
        if right_name in right_on:
            raise StepError(f"Right column '{right_name}' is used in more than one join key.")
        left_on.append(left_name)
        right_on.append(right_name)
    left_indexes = [left.columns.index(name) for name in left_on]
    right_indexes = [right.columns.index(name) for name in right_on]

    right_output_indexes = []
    for index, name in enumerate(right.columns):
        is_paired_same_name = any(rk == name and lk == rk for lk, rk in zip(left_on, right_on))
        if not is_paired_same_name:
            right_output_indexes.append(index)

    suffix = cfg.get("suffix")
    suffix = "_right" if suffix is None else str(suffix)
    output_columns = list(left.columns)
    used = set(output_columns)
    for index in right_output_indexes:
        name = right.columns[index]
        candidate = name
        if candidate in used:
            candidate = f"{name}{suffix}" if suffix else name
            counter = 2
            while candidate in used:
                candidate = f"{name}{suffix}_{counter}" if suffix else f"{name}_{counter}"
                counter += 1
        used.add(candidate)
        output_columns.append(candidate)

    right_index: dict[tuple[Any, ...], list[int]] = {}
    for row_index, row in enumerate(right.rows):
        key = _join_key(row, right_indexes)
        if key is not None:
            right_index.setdefault(key, []).append(row_index)

    rows: list[list[Any]] = []
    matched_right: set[int] = set()
    empty_right = [None] * len(right_output_indexes)
    for left_row in left.rows:
        key = _join_key(left_row, left_indexes)
        matches = right_index.get(key) if key is not None else None
        if matches:
            for right_row_index in matches:
                matched_right.add(right_row_index)
                right_row = right.rows[right_row_index]
                rows.append(list(left_row) + [right_row[i] for i in right_output_indexes])
        elif how in ("left", "full"):
            rows.append(list(left_row) + list(empty_right))
    if how in ("right", "full"):
        for right_row_index, right_row in enumerate(right.rows):
            if right_row_index in matched_right:
                continue
            left_values: list[Any] = [None] * len(left.columns)
            for left_name, right_name in zip(left_on, right_on):
                left_values[left.columns.index(left_name)] = right_row[right.columns.index(right_name)]
            rows.append(left_values + [right_row[i] for i in right_output_indexes])
    return StepOutcome(Table(output_columns, rows))


# ---------------------------------------------------------------------------
# Union / Append


def _exec_union(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    left = _need_prev(prev)
    cfg = _cfg(step)
    other_id = str(cfg.get("other_step") or "").strip()
    if not other_id:
        raise StepError("Choose a step whose rows you want to append.")
    if other_id not in outputs:
        raise StepError("The step to append must come earlier in the workflow and run without errors.")
    other = outputs[other_id]
    strategy = str(cfg.get("strategy") or "by_name").lower()
    if strategy not in ("by_name", "by_position"):
        raise StepError(f"Unknown append method '{strategy}'.")
    rows = [list(row) for row in left.rows]
    if strategy == "by_name":
        lookup = {name: index for index, name in enumerate(other.columns)}
        indexes = [lookup.get(name) for name in left.columns]
        for row in other.rows:
            rows.append([None if index is None else row[index] for index in indexes])
    else:
        if len(other.columns) != len(left.columns):
            raise StepError(
                f"Appending by position needs the same number of columns. The current step has {len(left.columns)} "
                f"and the step to append has {len(other.columns)}. Use 'Match columns by name' or choose another step."
            )
        for row in other.rows:
            rows.append(list(row))
    return StepOutcome(Table(left.columns, rows))


# ---------------------------------------------------------------------------
# Remove duplicates


def _subsets_for_dedupe(cfg: dict[str, Any], table: Table) -> list[str]:
    raw_subset = cfg.get("subset")
    if raw_subset is None or raw_subset == []:
        raw_column = cfg.get("column")
        raw_subset = [raw_column] if raw_column not in (None, "") else []
    if not isinstance(raw_subset, list):
        raise StepError("The list of columns to compare must be a list.")
    subset: list[str] = []
    for raw in raw_subset:
        name = _need_column(table, raw, "a column to compare")
        if name not in subset:
            subset.append(name)
    return subset


def _text_columns(table: Table) -> list[str]:
    columns: list[str] = []
    for index, name in enumerate(table.columns):
        has_text = False
        text_only = True
        for row in table.rows:
            value = row[index]
            if value is None or (isinstance(value, str) and value.strip() == ""):
                continue
            if isinstance(value, str):
                has_text = True
            else:
                text_only = False
                break
        if has_text and text_only:
            columns.append(name)
    return columns


def _fuzzy_dedupe(
    table: Table, cfg: dict[str, Any], keep: str, subset: list[str]
) -> list[list[Any]]:
    raw_threshold = cfg.get("threshold")
    if raw_threshold is None or raw_threshold == "":
        threshold = 0.85
    elif isinstance(raw_threshold, bool):
        raise StepError("The similarity threshold must be a number between 0 and 1.")
    else:
        try:
            threshold = float(raw_threshold)
        except (TypeError, ValueError):
            raise StepError("The similarity threshold must be a number between 0 and 1.") from None
    if not math.isfinite(threshold) or threshold < 0 or threshold > 1:
        raise StepError("The similarity threshold must be a number between 0 and 1.")
    normalize = _cfg_flag(cfg.get("normalize"), True)
    if not table.rows:
        return []
    chosen = subset or _text_columns(table)
    if not chosen:
        raise StepError("Fuzzy matching needs at least one text column to compare. Choose a column.")
    indexes = [table.columns.index(name) for name in chosen]

    def normalized(row: list[Any]) -> str:
        parts: list[str] = []
        for index in indexes:
            value = row[index]
            text = "" if value is None else str(value)
            if normalize:
                text = re.sub(r"\s+", " ", text.strip()).casefold()
            parts.append(text)
        return "\x1f".join(parts)

    def exact_key(row: list[Any]) -> tuple[Any, ...]:
        return tuple(_hashable(row[index]) for index in indexes)

    groups: list[dict[str, Any]] = []
    exact_groups: dict[tuple[Any, ...], int] = {}
    for row_number, row in enumerate(table.rows):
        key = exact_key(row)
        text = normalized(row)
        group_index = exact_groups.get(key)
        if group_index is None:
            for candidate_index, group in enumerate(groups):
                target = group["text"] if keep == "last" else group["first_text"]
                matcher = SequenceMatcher(None, text, target)
                if (
                    matcher.real_quick_ratio() >= threshold
                    and matcher.quick_ratio() >= threshold
                    and matcher.ratio() >= threshold
                ):
                    group_index = candidate_index
                    break
        if group_index is None:
            group_index = len(groups)
            groups.append(
                {
                    "members": [row_number],
                    "first_text": text,
                    "text": text,
                }
            )
        else:
            group = groups[group_index]
            group["members"].append(row_number)
            group["text"] = text
        exact_groups[key] = group_index
    if keep == "first":
        picked = [group["members"][0] for group in groups]
    else:
        picked = sorted(group["members"][-1] for group in groups)
    return [list(table.rows[index]) for index in picked]


def _exec_dedupe(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    keep = str(cfg.get("keep") or "first").lower()
    if keep not in ("first", "last"):
        raise StepError(f"Unknown duplicate option '{keep}'.")
    match = str(cfg.get("match") or "exact").strip().lower() or "exact"
    if match not in ("exact", "fuzzy"):
        raise StepError(f"Unknown duplicate match mode '{match}'. Use 'exact' or 'fuzzy'.")
    subset = _subsets_for_dedupe(cfg, table)
    if match == "fuzzy":
        rows = _fuzzy_dedupe(table, cfg, keep, subset)
        return StepOutcome(Table(table.columns, rows))
    indexes = [table.columns.index(name) for name in (subset or table.columns)]

    def row_key(row: list[Any]) -> tuple[Any, ...]:
        return tuple(_hashable(row[index]) for index in indexes)

    if keep == "first":
        seen: set[tuple[Any, ...]] = set()
        rows: list[list[Any]] = []
        for row in table.rows:
            key = row_key(row)
            if key not in seen:
                seen.add(key)
                rows.append(list(row))
        return StepOutcome(Table(table.columns, rows))
    seen = set()
    kept: list[list[Any]] = []
    for row in reversed(table.rows):
        key = row_key(row)
        if key not in seen:
            seen.add(key)
            kept.append(list(row))
    kept.reverse()
    return StepOutcome(Table(table.columns, kept))


# ---------------------------------------------------------------------------
# Split column
# ---------------------------------------------------------------------------


def _exec_split(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    column = _need_column(table, cfg.get("column"), "a column to split")
    raw_delimiter = cfg.get("delimiter")
    delimiter = "," if raw_delimiter is None else str(raw_delimiter)
    if delimiter == "":
        raise StepError("Enter a delimiter to split by.")
    if delimiter == "\\t":
        delimiter = "\t"
    keep_original = bool(cfg.get("keep_original", False))
    trim = bool(cfg.get("trim", True))
    index = table.columns.index(column)
    split_rows: list[list[Any]] = []
    max_parts = 1
    for row in table.rows:
        raw = row[index]
        text = "" if raw is None else cell_text(raw)
        if text == "":
            parts: list[Any] = []
        else:
            parts = text.split(delimiter)
            if trim:
                parts = [part.strip() for part in parts]
        max_parts = max(max_parts, len(parts))
        split_rows.append(parts)
    used = set(table.columns) if keep_original else (set(table.columns) - {column})
    new_names: list[str] = []
    for number in range(1, max_parts + 1):
        base = f"{column}_{number}"
        name = base
        suffix = 2
        while name in used:
            name = f"{base}_{suffix}"
            suffix += 1
        used.add(name)
        new_names.append(name)
    output_columns: list[str] = []
    for position, name in enumerate(table.columns):
        if position == index:
            if keep_original:
                output_columns.append(name)
            output_columns.extend(new_names)
        else:
            output_columns.append(name)
    output_rows: list[list[Any]] = []
    for row, parts in zip(table.rows, split_rows):
        values = list(parts) + [None] * (max_parts - len(parts))
        new_row: list[Any] = []
        for position, value in enumerate(row):
            if position == index:
                if keep_original:
                    new_row.append(value)
                new_row.extend(values)
            else:
                new_row.append(value)
        output_rows.append(new_row)
    return StepOutcome(Table(output_columns, output_rows))


# ---------------------------------------------------------------------------
# Merge columns
# ---------------------------------------------------------------------------


def _exec_merge(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    target = str(cfg.get("target") or "").strip()
    if not target:
        raise StepError("Enter a name for the merged column.")
    raw_columns = cfg.get("columns") or []
    if not isinstance(raw_columns, list):
        raise StepError("The list of columns to merge must be a list of column names.")
    columns: list[str] = []
    for raw in raw_columns:
        name = _need_column(table, raw, "a column to merge")
        if name not in columns:
            columns.append(name)
    if not columns:
        raise StepError("Choose at least one column to merge.")
    raw_separator = cfg.get("separator")
    separator = " " if raw_separator is None else str(raw_separator)
    keep_original = bool(cfg.get("keep_original", False))
    indexes = [table.columns.index(name) for name in columns]
    merged_values: list[Any] = []
    for row in table.rows:
        parts: list[str] = []
        for position in indexes:
            value = row[position]
            if value is None:
                continue
            text = cell_text(value)
            if text.strip() == "":
                continue
            parts.append(text)
        merged_values.append(separator.join(parts) if parts else None)
    if target in table.columns:
        keep_mask = [
            keep_original or name not in columns or name == target for name in table.columns
        ]
        output_columns = [name for name, keep in zip(table.columns, keep_mask) if keep]
        target_position = output_columns.index(target)
        output_rows = []
        for row, merged in zip(table.rows, merged_values):
            new_row = [value for value, keep in zip(row, keep_mask) if keep]
            new_row[target_position] = merged
            output_rows.append(new_row)
        return StepOutcome(Table(output_columns, output_rows))
    if keep_original:
        output_rows = [list(row) + [merged] for row, merged in zip(table.rows, merged_values)]
        return StepOutcome(Table(table.columns + [target], output_rows))
    first_index = min(indexes)
    output_columns = []
    for position, name in enumerate(table.columns):
        if position == first_index:
            output_columns.append(target)
        if position in indexes:
            continue
        output_columns.append(name)
    output_rows = []
    for row, merged in zip(table.rows, merged_values):
        new_row: list[Any] = []
        for position, value in enumerate(row):
            if position == first_index:
                new_row.append(merged)
            if position in indexes:
                continue
            new_row.append(value)
        output_rows.append(new_row)
    return StepOutcome(Table(output_columns, output_rows))


# ---------------------------------------------------------------------------
# Format dates
# ---------------------------------------------------------------------------

_DATE_DIRECTIVES = {
    "yyyy": "%Y",
    "yy": "%y",
    "MM": "%m",
    "dd": "%d",
    "HH": "%H",
    "mm": "%M",
    "ss": "%S",
}
_DATE_TOKEN_RE = re.compile(r"yyyy|yy|MM|dd|HH|mm|ss")
_DATE_AUTO_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d.%m.%Y",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M",
    "%d/%m/%Y",
)


def _date_pattern_to_strftime(pattern: str, kind: str) -> str:
    text = str(pattern or "")
    if "%" in text:
        raise StepError(
            f"The {kind} format uses tokens such as yyyy, MM, dd, HH, mm, and ss, not % signs."
        )
    if not _DATE_TOKEN_RE.search(text):
        raise StepError(
            f"The {kind} format needs at least one date token such as yyyy, MM, dd, HH, mm, or ss."
        )
    return _DATE_TOKEN_RE.sub(lambda match: _DATE_DIRECTIVES[match.group(0)], text)


def _parse_date_cell(
    value: Any, strptime_format: str, pattern: str, column: str, row_number: int, auto: bool
) -> Any:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    if isinstance(value, clock_time):
        raise StepError(f"Data row {row_number}: time '{value}' in column '{column}' has no date.")
    text = cell_text(value).strip()
    if text == "":
        return None
    if auto:
        for candidate in _DATE_AUTO_FORMATS:
            try:
                return datetime.strptime(text, candidate)
            except ValueError:
                continue
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00").replace("z", "+00:00"))
        except ValueError:
            raise StepError(
                f"Data row {row_number}: '{text}' in column '{column}' is not a date. "
                "Enter an input format such as yyyy-MM-dd."
            ) from None
    try:
        return datetime.strptime(text, strptime_format)
    except ValueError:
        raise StepError(
            f"Data row {row_number}: '{text}' in column '{column}' does not match the input format '{pattern}'."
        ) from None


def _exec_date(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    column = _need_column(table, cfg.get("column"), "a date column")
    raw_input = cfg.get("input_format")
    input_pattern = "" if raw_input is None else str(raw_input).strip()
    raw_output = cfg.get("output_format")
    output_pattern = (
        "yyyy-MM-dd" if raw_output is None or str(raw_output).strip() == "" else str(raw_output).strip()
    )
    strptime_format = ""
    if input_pattern:
        strptime_format = _date_pattern_to_strftime(input_pattern, "input")
    output_format = _date_pattern_to_strftime(output_pattern, "output")
    target = str(cfg.get("target") or "").strip() or column
    index = table.columns.index(column)
    formatted_values: list[Any] = []
    for row_number, row in enumerate(table.rows, start=1):
        parsed = _parse_date_cell(
            row[index], strptime_format, input_pattern, column, row_number, not input_pattern
        )
        formatted_values.append(None if parsed is None else parsed.strftime(output_format))
    if target in table.columns:
        target_index = table.columns.index(target)
        rows = []
        for row, value in zip(table.rows, formatted_values):
            new_row = list(row)
            new_row[target_index] = value
            rows.append(new_row)
        return StepOutcome(Table(table.columns, rows))
    rows = [list(row) + [value] for row, value in zip(table.rows, formatted_values)]
    return StepOutcome(Table(table.columns + [target], rows))


# ---------------------------------------------------------------------------
# Top N rows
# ---------------------------------------------------------------------------


def _exec_top_n(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    raw_count = cfg.get("count")
    if raw_count is None or str(raw_count).strip() == "":
        raise StepError("Enter how many rows to keep.")
    try:
        count = int(str(raw_count).strip())
    except ValueError:
        raise StepError("Enter a whole number of 1 or more for Top N rows.") from None
    if count < 1:
        raise StepError("Enter a whole number of 1 or more for Top N rows.")
    column = _need_column(table, cfg.get("column"), "a column to rank rows by")
    direction = str(cfg.get("direction") or "desc").lower()
    if direction not in ("asc", "desc"):
        raise StepError(f"Unknown sort direction '{direction}'. Use 'asc' or 'desc'.")
    raw_group = cfg.get("group_by") or []
    if not isinstance(raw_group, list):
        raise StepError("The group columns must be a list of column names.")
    group_columns: list[str] = []
    for raw in raw_group:
        name = _need_column(table, raw, "a column to group by")
        if name not in group_columns:
            group_columns.append(name)
    value_index = table.columns.index(column)
    group_indexes = [table.columns.index(name) for name in group_columns]
    groups: dict[tuple[Any, ...], list[int]] = {}
    for row_number, row in enumerate(table.rows):
        key = tuple(_hashable(row[position]) for position in group_indexes)
        groups.setdefault(key, []).append(row_number)

    def compare(left: tuple[int, list[Any]], right: tuple[int, list[Any]]) -> int:
        left_index, left_row = left
        right_index, right_row = right
        left_value = left_row[value_index]
        right_value = right_row[value_index]
        if left_value is None or right_value is None:
            if left_value is None and right_value is None:
                return left_index - right_index
            return 1 if left_value is None else -1
        result = _compare_non_null(left_value, right_value)
        if result:
            return result if direction == "asc" else -result
        return left_index - right_index

    selected: set[int] = set()
    for indexes in groups.values():
        ordered = sorted(
            ((row_number, table.rows[row_number]) for row_number in indexes),
            key=cmp_to_key(compare),
        )
        for row_number, _row in ordered[:count]:
            selected.add(row_number)
    rows = [list(row) for row_number, row in enumerate(table.rows) if row_number in selected]
    return StepOutcome(Table(table.columns, rows))


# ---------------------------------------------------------------------------
# Check data
# ---------------------------------------------------------------------------

_CHECK_OPS = {
    "gte": "at least",
    "gt": "more than",
    "lte": "at most",
    "lt": "fewer than",
    "eq": "exactly",
}


def _check_is_empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def _exec_check(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    raw_rules = cfg.get("checks") or []
    if not isinstance(raw_rules, list):
        raise StepError("The list of checks must be a list of rules.")
    if not raw_rules:
        raise StepError("Add at least one check rule.")
    for number, rule in enumerate(raw_rules, start=1):
        if not isinstance(rule, dict):
            raise StepError(f"Check rule {number} is not valid.")
        kind = str(rule.get("type") or "").strip()
        if kind == "row_count":
            op = str(rule.get("op") or "gte").lower()
            if op not in _CHECK_OPS:
                raise StepError(f"Check rule {number} uses an unknown comparison '{op}'.")
            raw_value = rule.get("value")
            try:
                expected = int(str(raw_value).strip())
            except (TypeError, ValueError):
                raise StepError(f"Check rule {number}: enter a whole number for the row count.") from None
            if expected < 0:
                raise StepError(f"Check rule {number}: the row count cannot be negative.")
            actual = len(table.rows)
            passed = {
                "gte": actual >= expected,
                "gt": actual > expected,
                "lte": actual <= expected,
                "lt": actual < expected,
                "eq": actual == expected,
            }[op]
            if not passed:
                raise CheckError(
                    f"Check failed: row count is {actual:,}, expected {_CHECK_OPS[op]} {expected:,}.",
                    rows=[],
                    table=table,
                )
        elif kind == "no_empty":
            column = _need_column(table, rule.get("column"), f"a column for check rule {number}")
            index = table.columns.index(column)
            empty_rows: list[int] = []
            for row_number, row in enumerate(table.rows, start=1):
                if _check_is_empty(row[index]):
                    empty_rows.append(row_number)
            empty_count = len(empty_rows)
            first_row = empty_rows[0] if empty_rows else None
            if empty_count:
                raise CheckError(
                    f"Check failed: column '{column}' has {empty_count:,} empty "
                    f"{'value' if empty_count == 1 else 'values'} (first at row {first_row}).",
                    rows=empty_rows[:20],
                    table=table,
                )
        elif kind == "unique":
            raw_columns = rule.get("columns")
            if raw_columns is None:
                raw_columns = [rule.get("column")] if rule.get("column") else []
            if isinstance(raw_columns, str):
                raw_columns = [part.strip() for part in raw_columns.split(",") if part.strip()]
            if not isinstance(raw_columns, list):
                raise StepError(f"Check rule {number}: the columns must be a list of column names.")
            columns: list[str] = []
            for raw in raw_columns:
                name = _need_column(table, raw, f"a column for check rule {number}")
                if name not in columns:
                    columns.append(name)
            if not columns:
                raise StepError(f"Check rule {number}: choose at least one column to check for duplicates.")
            indexes = [table.columns.index(name) for name in columns]
            seen: set[tuple[Any, ...]] = set()
            duplicate_rows: list[int] = []
            for row_number, row in enumerate(table.rows, start=1):
                key = tuple(_hashable(row[position]) for position in indexes)
                if key in seen:
                    duplicate_rows.append(row_number)
                else:
                    seen.add(key)
            duplicates = len(duplicate_rows)
            first_row = duplicate_rows[0] if duplicate_rows else None
            if duplicates:
                joined = ", ".join(columns)
                raise CheckError(
                    f"Check failed: found {duplicates:,} duplicate {'row' if duplicates == 1 else 'rows'} "
                    f"by column{'s' if len(columns) > 1 else ''} {joined} (first at row {first_row}).",
                    rows=duplicate_rows[:20],
                    table=table,
                )
        elif kind == "allowed":
            column = _need_column(table, rule.get("column"), f"a column for check rule {number}")
            raw_values = rule.get("values")
            if isinstance(raw_values, str):
                allowed_raw = [part.strip() for part in raw_values.split(",") if part.strip()]
            elif isinstance(raw_values, list):
                allowed_raw = [
                    str(part).strip() for part in raw_values if part is not None and str(part).strip() != ""
                ]
            else:
                raise StepError(f"Check rule {number}: the allowed values must be a list.")
            if not allowed_raw:
                raise StepError(f"Check rule {number}: add at least one allowed value.")
            allowed_text = {value.casefold() for value in allowed_raw}
            index = table.columns.index(column)
            bad_rows: list[int] = []
            bad_values: list[str] = []
            for row_number, row in enumerate(table.rows, start=1):
                value = row[index]
                if _check_is_empty(value):
                    continue
                text = cell_text(value).strip()
                if text.casefold() not in allowed_text:
                    bad_rows.append(row_number)
                    if text not in bad_values:
                        bad_values.append(text)
            bad_count = len(bad_rows)
            if bad_count:
                shown = ", ".join(f"'{value}'" for value in bad_values[:5])
                if len(bad_values) > 5:
                    shown += ", ..."
                raise CheckError(
                    f"Check failed: column '{column}' has {bad_count:,} "
                    f"{'value' if bad_count == 1 else 'values'} not in the allowed list: {shown}.",
                    rows=bad_rows[:20],
                    table=table,
                )
        elif kind == "regex":
            column = _need_column(table, rule.get("column"), f"a column for check rule {number}")
            raw_pattern = rule.get("pattern")
            pattern = "" if raw_pattern is None else str(raw_pattern)
            if pattern == "":
                raise StepError(f"Check rule {number}: enter a regular expression pattern.")
            mode = str(rule.get("mode") or "match").strip().lower() or "match"
            if mode not in ("match", "find"):
                raise StepError(f"Check rule {number}: unknown regex mode '{mode}'. Use 'match' or 'find'.")
            try:
                compiled = re.compile(pattern)
            except re.error as exc:
                raise StepError(f"Check rule {number}: invalid regular expression: {exc}") from None
            allow_empty = _cfg_flag(rule.get("allow_empty"), False)
            index = table.columns.index(column)
            bad_rows: list[int] = []
            for row_number, row in enumerate(table.rows, start=1):
                value = row[index]
                if _check_is_empty(value):
                    if allow_empty:
                        continue
                    bad_rows.append(row_number)
                    continue
                text = cell_text(value)
                ok = compiled.fullmatch(text) is not None if mode == "match" else compiled.search(text) is not None
                if not ok:
                    bad_rows.append(row_number)
            bad_count = len(bad_rows)
            if bad_count:
                first_row = bad_rows[0]
                if mode == "match":
                    problem = "does not fully match the pattern" if bad_count == 1 else "do not fully match the pattern"
                else:
                    problem = (
                        "does not contain a match for the pattern"
                        if bad_count == 1
                        else "do not contain a match for the pattern"
                    )
                raise CheckError(
                    f"Check failed: column '{column}' has {bad_count:,} "
                    f"{'value' if bad_count == 1 else 'values'} that {problem} (first at row {first_row}).",
                    rows=bad_rows[:20],
                    table=table,
                )
        elif kind == "reference":
            column = _need_column(table, rule.get("column"), f"a column for check rule {number}")
            other_step = str(rule.get("other_step") or "").strip()
            if not other_step:
                raise StepError(f"Check rule {number}: choose an earlier step to check against.")
            if other_step not in outputs:
                raise StepError(
                    f"Check rule {number}: step '{other_step}' must come earlier in the workflow and run without errors."
                )
            raw_other_column = rule.get("other_column")
            if raw_other_column is None or str(raw_other_column).strip() == "":
                raise StepError(f"Check rule {number}: choose a column in step '{other_step}' to match.")
            other_table = outputs[other_step]
            other_column = _need_column(
                other_table, raw_other_column, f"a column for check rule {number} in step '{other_step}'"
            )
            allow_empty = _cfg_flag(rule.get("allow_empty"), True)
            other_index = other_table.columns.index(other_column)
            known = {_hashable(row[other_index]) for row in other_table.rows}
            index = table.columns.index(column)
            bad_rows = []
            for row_number, row in enumerate(table.rows, start=1):
                value = row[index]
                if _check_is_empty(value):
                    if allow_empty:
                        continue
                    bad_rows.append(row_number)
                    continue
                if _hashable(value) not in known:
                    bad_rows.append(row_number)
            bad_count = len(bad_rows)
            if bad_count:
                first_row = bad_rows[0]
                raise CheckError(
                    f"Check failed: column '{column}' has {bad_count:,} "
                    f"{'value' if bad_count == 1 else 'values'} not found in column '{other_column}' "
                    f"of step '{other_step}' (first at row {first_row}).",
                    rows=bad_rows[:20],
                    table=table,
                )
        else:
            raise StepError(
                f"Check rule {number} has an unknown type '{kind or 'empty'}'. "
                "Use row count, no empty values, unique values, allowed values, regex pattern, or reference values."
            )
    return StepOutcome(Table(table.columns, [list(row) for row in table.rows]))


# ---------------------------------------------------------------------------
# Pivot columns / Unpivot columns

PIVOT_LIMIT = 500


def _unique_output_name(base: str, used: set[str]) -> str:
    name = base or "value"
    if name not in used:
        used.add(name)
        return name
    counter = 2
    while f"{name}_{counter}" in used:
        counter += 1
    candidate = f"{name}_{counter}"
    used.add(candidate)
    return candidate


def _exec_pivot(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    raw_keys = cfg.get("row_keys") or []
    if not isinstance(raw_keys, list):
        raise StepError("The row key columns must be a list of column names.")
    row_keys: list[str] = []
    for raw in raw_keys:
        name = _need_column(table, raw, "a column to keep as a row")
        if name in row_keys:
            raise StepError(f"Column '{name}' is used more than once as a row key.")
        row_keys.append(name)
    pivot_column = _need_column(table, cfg.get("column"), "the column whose values become new columns")
    value_column = _need_column(table, cfg.get("value_column"), "the column with the values to fill")
    agg = str(cfg.get("agg") or "sum").lower()
    agg = _AGG_ALIASES.get(agg, agg)
    if agg not in AGG_OPS:
        raise StepError(f"Unknown summary operation '{agg}'.")
    key_indexes = [table.columns.index(name) for name in row_keys]
    pivot_index = table.columns.index(pivot_column)
    value_index = table.columns.index(value_column)
    pivot_labels: dict[tuple[Any, ...], str] = {}
    groups: dict[tuple[Any, ...], dict[str, Any]] = {}
    order: list[tuple[Any, ...]] = []
    for row in table.rows:
        raw_value = row[pivot_index]
        label_key = _hashable(raw_value)
        label = pivot_labels.get(label_key)
        if label is None:
            if len(pivot_labels) >= PIVOT_LIMIT:
                raise StepError(
                    f"Column '{pivot_column}' has more than {PIVOT_LIMIT} distinct values. "
                    "Choose a column with fewer values to pivot."
                )
            text = cell_text(raw_value).strip()
            label = text if text != "" else "(empty)"
            existing_labels = set(pivot_labels.values())
            if label in existing_labels:
                base_label = label
                counter = 2
                while f"{base_label}_{counter}" in existing_labels:
                    counter += 1
                label = f"{base_label}_{counter}"
            pivot_labels[label_key] = label
        row_key = tuple(_hashable(row[index]) for index in key_indexes)
        state = groups.get(row_key)
        if state is None:
            state = {"key_values": [row[index] for index in key_indexes], "cells": {}}
            groups[row_key] = state
            order.append(row_key)
        cell = state["cells"].get(label_key)
        if cell is None:
            cell = _new_agg_state(agg)
            state["cells"][label_key] = cell
        _update_agg_state(cell, {"op": agg, "column": value_column}, row[value_index])
    used = set(row_keys)
    output_columns = list(row_keys)
    for raw_label in pivot_labels.values():
        output_columns.append(_unique_output_name(raw_label, used))
    label_keys = list(pivot_labels.keys())
    rows: list[list[Any]] = []
    for row_key in order:
        state = groups[row_key]
        cells = state["cells"]
        values = list(state["key_values"])
        for label_key in label_keys:
            cell = cells.get(label_key)
            values.append(None if cell is None else _finalize_agg_state(cell, agg))
        rows.append(values)
    return StepOutcome(Table(output_columns, rows))


def _exec_unpivot(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    raw_keep = cfg.get("keep") or []
    raw_values = cfg.get("value_columns") or []
    if not isinstance(raw_keep, list) or not isinstance(raw_values, list):
        raise StepError("The column lists must be lists of column names.")
    keep: list[str] = []
    for raw in raw_keep:
        name = _need_column(table, raw, "a column to keep")
        if name not in keep:
            keep.append(name)
    value_columns: list[str] = []
    for raw in raw_values:
        name = _need_column(table, raw, "a column to unpivot")
        if name not in value_columns:
            value_columns.append(name)
    if not value_columns:
        raise StepError("Choose at least one column to unpivot.")
    overlap = [name for name in value_columns if name in keep]
    if overlap:
        raise StepError(f"Column '{overlap[0]}' cannot be both kept and unpivoted. Uncheck it in one of the lists.")
    raw_variable = cfg.get("variable_name")
    raw_value = cfg.get("value_name")
    variable_name = ("variable" if raw_variable is None else str(raw_variable)).strip()
    value_name = ("value" if raw_value is None else str(raw_value)).strip()
    if not variable_name:
        raise StepError("Enter a name for the column that holds the old column names.")
    if not value_name:
        raise StepError("Enter a name for the column that holds the values.")
    if variable_name == value_name:
        raise StepError("The two new column names must be different.")
    for new_name in (variable_name, value_name):
        if new_name in keep:
            raise StepError(f"Column name '{new_name}' is already used by a kept column. Choose another name.")
    keep_indexes = [table.columns.index(name) for name in keep]
    value_indexes = [table.columns.index(name) for name in value_columns]
    rows: list[list[Any]] = []
    for row in table.rows:
        kept = [row[index] for index in keep_indexes]
        for name, index in zip(value_columns, value_indexes):
            rows.append(kept + [name, row[index]])
    return StepOutcome(Table(keep + [variable_name, value_name], rows))


# ---------------------------------------------------------------------------
# Export


def _exec_export(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    auto_export = bool(cfg.get("auto_export", True))
    path = str(cfg.get("path") or "").strip()
    if not auto_export:
        return StepOutcome(table, warnings=["Automatic export is off. This step only previews the rows; no file is written."])
    if not path:
        raise StepError("Choose where to save the exported file.")
    if not ctx.execute_exports:
        message = "The file will be written when you press Run."
        if str(cfg.get("partition_by") or "").strip():
            message = "The folder will be written when you press Run."
        return StepOutcome(table, warnings=[message], export_kind="file")
    written_path, row_count, fmt = write_table(table, path, cfg, ctx.base_dir)
    return StepOutcome(table, exported_path=written_path, exported_rows=row_count, export_kind="file", export_written=True)


def _exec_db_export(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    connection = _need_connection(cfg, ctx)
    mode, target = plan_database_export(connection, cfg)
    skip, _key_columns = append_skip_settings(table, cfg)
    if not ctx.execute_exports:
        if mode == "replace":
            action = f"replace table {target}"
        elif mode == "upsert":
            keys, _updates = upsert_settings(table, cfg)
            action = f"update or insert rows in table {target} by key columns {', '.join(keys)}"
        elif skip:
            action = f"add rows to table {target} and skip rows whose keys already exist"
        else:
            action = f"add rows to table {target}"
        warning = f"Preview does not change the database. Press Run to {action}."
        return StepOutcome(table, warnings=[warning], exported_target=target, export_kind="database")
    written_target, row_count = write_database_table(table, connection, cfg, ctx.base_dir)
    return StepOutcome(
        table, exported_target=written_target, exported_rows=row_count, export_kind="database", export_written=True
    )


def _exec_api_export(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    connection = _need_api_connection(cfg, ctx)
    method, safe_url = plan_api_export(connection, cfg, ctx.base_dir)
    if not ctx.execute_exports:
        warning = f"Preview does not send the table. Press Run to send {len(table.rows):,} rows to {safe_url}."
        return StepOutcome(table, warnings=[warning], exported_target=safe_url, export_kind="api")
    _sent_method, sent_url, count = send_api_table(connection, cfg, table, ctx.base_dir)
    return StepOutcome(
        table, exported_target=sent_url, exported_rows=count, export_kind="api", export_written=True
    )


# ---------------------------------------------------------------------------
# Additional transforms: date math, regex extract, fill empty, rank, running
# total, and clean text
# ---------------------------------------------------------------------------


def _cfg_flag(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text == "":
        return default
    return text in ("1", "true", "yes", "on")


def _set_output_column(table: Table, target: str, values: list[Any]) -> Table:
    if target in table.columns:
        index = table.columns.index(target)
        rows: list[list[Any]] = []
        for row, value in zip(table.rows, values):
            new_row = list(row)
            new_row[index] = value
            rows.append(new_row)
        return Table(table.columns, rows)
    rows = [list(row) + [value] for row, value in zip(table.rows, values)]
    return Table(table.columns + [target], rows)


def _group_columns_for(table: Table, raw: Any) -> list[str]:
    raw_group = [] if raw is None else raw
    if not isinstance(raw_group, list):
        raise StepError("The group columns must be a list of column names.")
    columns: list[str] = []
    for item in raw_group:
        name = _need_column(table, item, "a column to group by")
        if name not in columns:
            columns.append(name)
    return columns


def _calendar_add(parsed: datetime, amount: int, unit: str) -> datetime:
    if unit in ("days", "weeks"):
        days = amount * (7 if unit == "weeks" else 1)
        return parsed + timedelta(days=days)
    months = amount * (12 if unit == "years" else 1)
    total = parsed.year * 12 + (parsed.month - 1) + months
    year, month_index = divmod(total, 12)
    month = month_index + 1
    last_day = calendar.monthrange(year, month)[1]
    return parsed.replace(year=year, month=month, day=min(parsed.day, last_day))


def _format_math_date(value: datetime) -> str:
    if value.time() == clock_time(0, 0):
        return value.strftime("%Y-%m-%d")
    return value.strftime("%Y-%m-%d %H:%M:%S")


def _exec_date_math(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    column = _need_column(table, cfg.get("column"), "a date column")
    mode = str(cfg.get("mode") or "shift").strip().lower()
    if mode not in ("shift", "diff"):
        raise StepError(f"Unknown date math mode '{mode}'. Use 'shift' or 'diff'.")
    index = table.columns.index(column)
    if mode == "shift":
        unit = str(cfg.get("unit") or "days").strip().lower()
        if unit not in ("days", "weeks", "months", "years"):
            raise StepError(f"Unknown date unit '{unit}'. Use days, weeks, months, or years.")
        raw_amount = cfg.get("amount", 0)
        if raw_amount is None or str(raw_amount).strip() == "":
            amount = 0
        elif isinstance(raw_amount, bool):
            raise StepError("Enter a whole number for the date amount.")
        else:
            try:
                amount = int(str(raw_amount).strip())
            except ValueError:
                raise StepError("Enter a whole number for the date amount.") from None
        values: list[Any] = []
        for row_number, row in enumerate(table.rows, start=1):
            parsed = _parse_date_cell(row[index], "", "", column, row_number, True)
            if parsed is None:
                values.append(None)
                continue
            shifted = _calendar_add(parsed, amount, unit)
            values.append(_format_math_date(shifted))
        target = str(cfg.get("target") or "").strip() or column
        return StepOutcome(_set_output_column(table, target, values))
    other_column = _need_column(table, cfg.get("other_column"), "a second date column")
    other_index = table.columns.index(other_column)
    values = []
    for row_number, row in enumerate(table.rows, start=1):
        parsed = _parse_date_cell(row[index], "", "", column, row_number, True)
        other = _parse_date_cell(row[other_index], "", "", other_column, row_number, True)
        if parsed is None or other is None:
            values.append(None)
            continue
        values.append((parsed.date() - other.date()).days)
    target = str(cfg.get("target") or "").strip() or f"{column}_diff_days"
    return StepOutcome(_set_output_column(table, target, values))


def _exec_regex_extract(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    column = _need_column(table, cfg.get("column"), "a column to extract from")
    pattern = str(cfg.get("pattern") or "")
    if pattern == "":
        raise StepError("Enter a regular expression pattern.")
    ignore_case = _cfg_flag(cfg.get("ignore_case"), False)
    try:
        compiled = re.compile(pattern, re.IGNORECASE if ignore_case else 0)
    except re.error as exc:
        raise StepError(f"Invalid regular expression: {exc}") from None
    raw_group = cfg.get("group", 1)
    if raw_group is None or str(raw_group).strip() == "":
        group = 1
    elif isinstance(raw_group, bool):
        raise StepError("Enter a whole number of 0 or more for the regex group.")
    else:
        try:
            group = int(str(raw_group).strip())
        except ValueError:
            raise StepError("Enter a whole number of 0 or more for the regex group.") from None
    if group < 0:
        raise StepError("Enter a whole number of 0 or more for the regex group.")
    if group > compiled.groups:
        raise StepError(
            f"Regex group {group} does not exist. The pattern has {compiled.groups} "
            f"{'group' if compiled.groups == 1 else 'groups'}."
        )
    index = table.columns.index(column)
    values: list[str] = []
    for row in table.rows:
        text = cell_text(row[index])
        match = compiled.search(text)
        if match is None:
            values.append("")
            continue
        found = match.group(group)
        values.append("" if found is None else str(found))
    target = str(cfg.get("target") or "").strip() or f"{column}_match"
    return StepOutcome(_set_output_column(table, target, values))


def _exec_fill_empty(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    raw_columns = cfg.get("columns")
    if raw_columns is None:
        raw_columns = []
    if not isinstance(raw_columns, list):
        raise StepError("The columns to fill must be a list of column names.")
    if raw_columns:
        columns: list[str] = []
        for raw in raw_columns:
            name = _need_column(table, raw, "a column to fill")
            if name not in columns:
                columns.append(name)
    else:
        columns = list(table.columns)
    if not columns:
        raise StepError("The table has no columns to fill.")
    method = str(cfg.get("method") or "value").strip().lower()
    if method not in ("value", "column", "forward", "backward"):
        raise StepError(f"Unknown fill method '{method}'. Use value, column, forward, or backward.")
    raw_value = cfg.get("value", "")
    fill_value = "" if raw_value is None else cell_text(raw_value)
    source_index: int | None = None
    if method == "column":
        source_column = _need_column(table, cfg.get("source_column"), "a source column")
        source_index = table.columns.index(source_column)
    rows = [list(row) for row in table.rows]
    indexes = [table.columns.index(name) for name in columns]
    if method == "value":
        for row in rows:
            for position in indexes:
                if _check_is_empty(row[position]):
                    row[position] = fill_value
    elif method == "column":
        assert source_index is not None
        for row in rows:
            for position in indexes:
                if _check_is_empty(row[position]) and not _check_is_empty(row[source_index]):
                    row[position] = row[source_index]
    elif method == "forward":
        for position in indexes:
            last: Any = None
            has_last = False
            for row in rows:
                if _check_is_empty(row[position]):
                    if has_last:
                        row[position] = last
                else:
                    last = row[position]
                    has_last = True
    else:
        for position in indexes:
            following: Any = None
            has_following = False
            for row in reversed(rows):
                if _check_is_empty(row[position]):
                    if has_following:
                        row[position] = following
                else:
                    following = row[position]
                    has_following = True
    return StepOutcome(Table(table.columns, rows))


def _rank_equal(left: Any, right: Any) -> bool:
    if left is None or right is None:
        return left is None and right is None
    return _compare_non_null(left, right) == 0


def _exec_rank(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    mode = str(cfg.get("mode") or "row_number").strip().lower()
    if mode not in ("row_number", "rank", "dense_rank"):
        raise StepError(f"Unknown rank mode '{mode}'. Use row_number, rank, or dense_rank.")
    direction = str(cfg.get("direction") or "desc").strip().lower()
    if direction not in ("asc", "desc"):
        raise StepError(f"Unknown sort direction '{direction}'. Use 'asc' or 'desc'.")
    raw_column = str(cfg.get("column") or "").strip()
    column: str | None = _need_column(table, raw_column, "a column to rank rows by") if raw_column else None
    if mode != "row_number" and column is None:
        raise StepError("Choose a column to rank rows by.")
    group_columns = _group_columns_for(table, cfg.get("group_by"))
    value_index = table.columns.index(column) if column is not None else None
    group_indexes = [table.columns.index(name) for name in group_columns]
    groups: dict[tuple[Any, ...], list[int]] = {}
    for row_index, row in enumerate(table.rows):
        key = tuple(_hashable(row[position]) for position in group_indexes)
        groups.setdefault(key, []).append(row_index)

    def compare(left: int, right: int) -> int:
        if value_index is None:
            return left - right
        left_value = table.rows[left][value_index]
        right_value = table.rows[right][value_index]
        if left_value is None or right_value is None:
            if left_value is None and right_value is None:
                return left - right
            return 1 if left_value is None else -1
        result = _compare_non_null(left_value, right_value)
        if result:
            return result if direction == "asc" else -result
        return left - right

    values: list[Any] = [None] * len(table.rows)
    for indexes in groups.values():
        ordered = sorted(indexes, key=cmp_to_key(compare))
        if mode == "row_number":
            for position, row_index in enumerate(ordered, start=1):
                values[row_index] = position
            continue
        assert value_index is not None
        previous: Any = None
        has_previous = False
        current_rank = 0
        dense_rank = 0
        for position, row_index in enumerate(ordered, start=1):
            value = table.rows[row_index][value_index]
            is_new = not has_previous or not _rank_equal(value, previous)
            if is_new:
                current_rank = position
                dense_rank += 1
            values[row_index] = current_rank if mode == "rank" else dense_rank
            previous = value
            has_previous = True
    target = str(cfg.get("target") or "").strip() or "rank"
    return StepOutcome(_set_output_column(table, target, values))


def _running_number(value: Any) -> int | float:
    if isinstance(value, bool) or value is None:
        return 0
    if is_number(value):
        number = float(value)
        return value if math.isfinite(number) else 0
    if isinstance(value, str):
        text = value.strip()
        if text == "":
            return 0
        if re.fullmatch(r"[+-]?\d+", text):
            return int(text)
        try:
            number = float(text)
        except ValueError:
            return 0
        if math.isfinite(number) and number.is_integer():
            return int(number)
        return number if math.isfinite(number) else 0
    return 0


def _exec_running_total(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    column = _need_column(table, cfg.get("column"), "a column to total")
    group_columns = _group_columns_for(table, cfg.get("group_by"))
    value_index = table.columns.index(column)
    group_indexes = [table.columns.index(name) for name in group_columns]
    totals: dict[tuple[Any, ...], int | float] = {}
    values: list[int | float] = []
    for row in table.rows:
        key = tuple(_hashable(row[position]) for position in group_indexes)
        total = totals.get(key, 0) + _running_number(row[value_index])
        if isinstance(total, float) and total.is_integer():
            total = int(total)
        totals[key] = total
        values.append(total)
    target = str(cfg.get("target") or "").strip() or f"{column}_running"
    return StepOutcome(_set_output_column(table, target, values))


def _exec_clean_text(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    cfg = _cfg(step)
    raw_columns = cfg.get("columns")
    if raw_columns is None:
        raw_columns = []
    if not isinstance(raw_columns, list):
        raise StepError("The columns to clean must be a list of column names.")
    if raw_columns:
        columns: list[str] = []
        for raw in raw_columns:
            name = _need_column(table, raw, "a column to clean")
            if name not in columns:
                columns.append(name)
    else:
        columns = list(table.columns)
    case = str(cfg.get("case") or "none").strip().lower()
    if case not in ("none", "lower", "upper", "title"):
        raise StepError(f"Unknown text case '{case}'. Use none, lower, upper, or title.")
    trim = _cfg_flag(cfg.get("trim"), True)
    collapse_spaces = _cfg_flag(cfg.get("collapse_spaces"), False)
    raw_find = cfg.get("find", "")
    raw_replace = cfg.get("replace", "")
    find = "" if raw_find is None else str(raw_find)
    replace = "" if raw_replace is None else str(raw_replace)
    indexes = [table.columns.index(name) for name in columns]
    rows: list[list[Any]] = []
    for row in table.rows:
        new_row = list(row)
        for position in indexes:
            value = new_row[position]
            if not isinstance(value, str):
                continue
            text = value
            if trim:
                text = text.strip()
            if collapse_spaces:
                text = re.sub(r"\s+", " ", text)
            if find:
                text = text.replace(find, replace)
            if case == "lower":
                text = text.lower()
            elif case == "upper":
                text = text.upper()
            elif case == "title":
                text = text.title()
            new_row[position] = text
        rows.append(new_row)
    return StepOutcome(Table(table.columns, rows))


def _exec_plugin(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    table = _need_prev(prev)
    return StepOutcome(run_plugin(table, _cfg(step), ctx.base_dir))


_EXECUTORS = {
    "source": _exec_source,
    "database": _exec_database,
    "api": _exec_api,
    "filter": _exec_filter,
    "select": _exec_select,
    "rename": _exec_rename,
    "derive": _exec_derive,
    "sql": _exec_sql,
    "sort": _exec_sort,
    "aggregate": _exec_aggregate,
    "pivot": _exec_pivot,
    "unpivot": _exec_unpivot,
    "join": _exec_join,
    "union": _exec_union,
    "dedupe": _exec_dedupe,
    "split": _exec_split,
    "merge": _exec_merge,
    "date": _exec_date,
    "top_n": _exec_top_n,
    "check": _exec_check,
    "export": _exec_export,
    "db_export": _exec_db_export,
    "api_export": _exec_api_export,
    "date_math": _exec_date_math,
    "regex_extract": _exec_regex_extract,
    "fill_empty": _exec_fill_empty,
    "rank": _exec_rank,
    "running_total": _exec_running_total,
    "clean_text": _exec_clean_text,
    "plugin": _exec_plugin,
}


def execute_step(step: dict[str, Any], prev: Table | None, outputs: dict[str, Table], ctx: StepContext) -> StepOutcome:
    step_type = step.get("type")
    executor = _EXECUTORS.get(step_type)
    if executor is None:
        raise StepError(f"Unknown step type '{step_type}'.")
    return executor(step, prev, outputs, ctx)
