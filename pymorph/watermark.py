"""Incremental load state.

An incremental source step keeps only rows that are newer than the last value
it saw. The newest value is saved in ``.pymorph_state.json`` inside the project
folder after a complete run succeeds.
"""

from __future__ import annotations

import json
import math
import os
import tempfile
from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import Any

from .table import StepError, Table, cell_text, is_number, json_safe

STATE_FILE_NAME = ".pymorph_state.json"


def state_file(base_dir: str | None) -> Path:
    return Path(base_dir or os.getcwd()) / STATE_FILE_NAME


def load_state(base_dir: str | None) -> dict[str, Any]:
    path = state_file(base_dir)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return {}
    return raw if isinstance(raw, dict) else {}


def save_state(base_dir: str | None, state: dict[str, Any]) -> None:
    path = state_file(base_dir)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".pymorph-state-", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                json.dump(state, handle, ensure_ascii=False, indent=2, sort_keys=True)
                handle.write("\n")
            os.replace(tmp_name, path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
    except OSError as exc:
        raise StepError(
            f"Could not save the incremental load state in '{path}': {exc.strerror or exc}. "
            "Check that the project folder can be written."
        ) from None


def incremental_key(project_key: str, step_id: str) -> str:
    return f"{project_key}::{step_id}"


def clean_incremental(config: dict[str, Any]) -> tuple[str, Any]:
    """Return (column, initial value) from a step config. Column '' means off."""
    column = str(config.get("incremental_column") or "").strip()
    raw_initial = config.get("incremental_initial")
    if raw_initial is None:
        return column, None
    text = str(raw_initial).strip()
    if text == "":
        return column, None
    for convert in (int, float):
        try:
            return column, convert(text)
        except ValueError:
            continue
    return column, text


def _text_value(value: Any) -> str:
    if isinstance(value, (datetime, date, time)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    return cell_text(value)


def is_newer(value: Any, last: Any) -> bool:
    """True when value comes after last. Empty values are never newer."""
    if value is None:
        return False
    if isinstance(value, str) and value.strip() == "":
        return False
    if last is None:
        return True
    if is_number(value) and is_number(last):
        try:
            return float(value) > float(last)
        except (TypeError, ValueError, OverflowError):
            return False
    if isinstance(value, bool) or isinstance(last, bool):
        return cell_text(value) > cell_text(last)
    return _text_value(value) > _text_value(last)


def apply_incremental(table: Table, column: str, last: Any) -> tuple[Table, int, Any, int]:
    """Keep rows newer than last. Returns (table, kept count, new max, total)."""
    if column not in table.columns:
        shown = ", ".join(f"'{name}'" for name in table.columns[:10])
        more = f" and {len(table.columns) - 10} more" if len(table.columns) > 10 else ""
        raise StepError(
            f"Incremental column '{column}' was not found in the current data. Available columns: {shown}{more}."
        )
    index = table.columns.index(column)
    kept: list[list[Any]] = []
    best = last
    for row in table.rows:
        value = row[index]
        if is_newer(value, best):
            best = value
        if is_newer(value, last):
            kept.append(list(row))
    return Table(table.columns, kept), len(kept), best, len(table.rows)


def state_value(value: Any) -> Any:
    """Make a watermark value safe for JSON and stable between runs."""
    if isinstance(value, (datetime, date, time)):
        return _text_value(value)
    return json_safe(value)


def format_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        return str(int(value))
    return _text_value(value)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
