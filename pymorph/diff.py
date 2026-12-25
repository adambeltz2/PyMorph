"""Compare two tables and describe what changed.

Used by the step preview diff: compares two steps' columns and rows. When the
columns and row counts are equal, rows are compared in place and changed cells
are listed. Otherwise rows are compared as a multiset over the shared columns.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from .table import is_number, json_safe


def _table_parts(table: Any) -> tuple[list[str], list[list[Any]]]:
    if isinstance(table, dict):
        columns = list(table.get("columns") or [])
        raw_rows = table.get("rows") or []
    else:
        columns = list(getattr(table, "columns", None) or [])
        raw_rows = getattr(table, "rows", None) or []
    rows = [list(row) for row in raw_rows if isinstance(row, (list, tuple))]
    return [str(column) for column in columns], rows


def _cell_key(value: Any) -> tuple:
    if value is None:
        return ("none",)
    if isinstance(value, bool):
        return ("bool", value)
    if is_number(value):
        try:
            return ("num", float(value))
        except (TypeError, ValueError, OverflowError):
            return ("other", repr(value))
    if isinstance(value, str):
        return ("str", value)
    return ("other", repr(value))


def _row_key(row: list[Any], indexes: list[int]) -> tuple:
    return tuple(_cell_key(row[i] if i < len(row) else None) for i in indexes)


def _safe_row(row: list[Any]) -> list[Any]:
    return [json_safe(value) for value in row]


def diff_tables(before: Any, after: Any, limit: int = 50) -> dict[str, Any]:
    before_columns, before_rows = _table_parts(before)
    after_columns, after_rows = _table_parts(after)
    try:
        cap = max(0, int(limit))
    except (TypeError, ValueError):
        cap = 50

    before_set = set(before_columns)
    after_set = set(after_columns)
    columns_added = [column for column in after_columns if column not in before_set]
    columns_removed = [column for column in before_columns if column not in after_set]

    added_rows: list[list[Any]] = []
    removed_rows: list[list[Any]] = []
    changed_rows: list[dict[str, Any]] = []
    added_count = 0
    removed_count = 0
    changed_count = 0
    truncated = False

    if before_columns == after_columns and len(before_rows) == len(after_rows):
        for row_index, (before_row, after_row) in enumerate(zip(before_rows, after_rows)):
            cells: list[dict[str, Any]] = []
            for column_index, column in enumerate(before_columns):
                left = before_row[column_index] if column_index < len(before_row) else None
                right = after_row[column_index] if column_index < len(after_row) else None
                if _cell_key(left) != _cell_key(right):
                    cells.append({"column": column, "before": json_safe(left), "after": json_safe(right)})
            if cells:
                changed_count += 1
                if len(changed_rows) < cap:
                    changed_rows.append({"row": row_index + 1, "cells": cells})
                else:
                    truncated = True
    else:
        common = [column for column in before_columns if column in after_set]
        if common:
            before_indexes = [before_columns.index(column) for column in common]
            after_indexes = [after_columns.index(column) for column in common]
            before_keys = [_row_key(row, before_indexes) for row in before_rows]
            after_keys = [_row_key(row, after_indexes) for row in after_rows]
            before_counts = Counter(before_keys)
            after_counts = Counter(after_keys)

            removed_quota = {key: max(0, before_counts[key] - after_counts.get(key, 0)) for key in before_counts}
            seen_removed: Counter = Counter()
            removed_count = sum(removed_quota.values())
            for row, key in zip(before_rows, before_keys):
                if seen_removed[key] < removed_quota.get(key, 0):
                    seen_removed[key] += 1
                    if len(removed_rows) < cap:
                        removed_rows.append(_safe_row(row))
                    else:
                        truncated = True

            added_quota = {key: max(0, after_counts[key] - before_counts.get(key, 0)) for key in after_counts}
            seen_added: Counter = Counter()
            added_count = sum(added_quota.values())
            for row, key in zip(after_rows, after_keys):
                if seen_added[key] < added_quota.get(key, 0):
                    seen_added[key] += 1
                    if len(added_rows) < cap:
                        added_rows.append(_safe_row(row))
                    else:
                        truncated = True
        else:
            removed_count = len(before_rows)
            added_count = len(after_rows)
            removed_rows = [_safe_row(row) for row in before_rows[:cap]]
            added_rows = [_safe_row(row) for row in after_rows[:cap]]
            if removed_count > cap or added_count > cap:
                truncated = True

    same = not columns_added and not columns_removed and added_count == 0 and removed_count == 0 and changed_count == 0
    return {
        "same": same,
        "columns_before": before_columns,
        "columns_after": after_columns,
        "columns_added": columns_added,
        "columns_removed": columns_removed,
        "row_count_before": len(before_rows),
        "row_count_after": len(after_rows),
        "added_count": added_count,
        "removed_count": removed_count,
        "changed_count": changed_count,
        "added_rows": added_rows,
        "removed_rows": removed_rows,
        "changed_rows": changed_rows,
        "truncated": truncated,
    }
