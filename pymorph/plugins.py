"""Custom Python plugin steps.

A plugin is a ``.py`` file with a function (``transform`` by default) that
receives a copy of the previous table and a dictionary of text parameters:

    def transform(table, params):
        return Table([...], [[...]])

The function can return a :class:`~pymorph.table.Table`, a dict with
``columns`` and ``rows`` lists, or a ``(columns, rows)`` pair. Plugin code runs
in the local Python process, so only use plugin files you trust.
"""

from __future__ import annotations

import hashlib
import importlib.util
import sys
import types
from pathlib import Path
from typing import Any

from .table import StepError, Table

DEFAULT_FUNCTION = "transform"


def resolve_plugin_path(raw_path: Any, base_dir: str | None) -> Path:
    """Return the resolved plugin file path inside the project folder."""
    text = str(raw_path or "").strip()
    if not text:
        raise StepError("Choose a Python plugin file (.py).")
    base = Path(base_dir or ".").expanduser().resolve()
    candidate = Path(text).expanduser()
    if not candidate.is_absolute():
        candidate = base / candidate
    if candidate.suffix.lower() != ".py":
        raise StepError(f"Plugin file '{text}' must be a .py Python file.")
    if not candidate.exists():
        raise StepError(f"Plugin file was not found: {text}")
    if candidate.is_dir():
        raise StepError(f"Plugin path '{text}' is a folder. Choose a .py file.")
    resolved = candidate.resolve()
    try:
        resolved.relative_to(base)
    except ValueError:
        raise StepError(f"Plugin file '{text}' must be inside the project folder.") from None
    return resolved


def load_plugin_module(path: Path):
    """Load a plugin file. The module is keyed by the file path and its content.

    The source is compiled directly, not through ``__pycache__``. That way a
    quick edit with the same file size always loads the new code.
    """
    try:
        source = path.read_bytes()
    except OSError as exc:
        raise StepError(f"Could not read plugin file '{path.name}': {exc.strerror or exc}") from None
    digest = hashlib.sha1(str(path).encode("utf-8") + b"\x00" + source).hexdigest()[:16]
    module_name = f"_pymorph_plugin_{digest}"
    existing = sys.modules.get(module_name)
    if existing is not None:
        return existing
    module = types.ModuleType(module_name)
    module.__file__ = str(path)
    sys.modules[module_name] = module
    try:
        text = importlib.util.decode_source(source)
        code = compile(text, str(path), "exec")
        exec(code, module.__dict__)
    except Exception as exc:
        sys.modules.pop(module_name, None)
        raise StepError(f"Plugin step failed: {path.name}: {exc}") from None
    return module


def _clean_params(raw: Any) -> dict[str, str]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise StepError("Plugin params must be an object of NAME: VALUE pairs.")
    params: dict[str, str] = {}
    for raw_name, raw_value in raw.items():
        name = str(raw_name or "").strip()
        if not name:
            raise StepError("Plugin param names cannot be empty.")
        if raw_value is None:
            params[name] = ""
        elif isinstance(raw_value, (str, int, float, bool)):
            params[name] = str(raw_value)
        else:
            raise StepError(f"Plugin param '{name}' must be a text value.")
    return params


def _coerce_result(result: Any, file_name: str) -> Table:
    if isinstance(result, Table):
        columns, rows = result.columns, result.rows
    elif isinstance(result, dict):
        if "columns" not in result or "rows" not in result:
            raise StepError(
                f"Plugin step failed: {file_name}: a result dict needs 'columns' and 'rows'."
            )
        columns, rows = result["columns"], result["rows"]
    elif isinstance(result, (tuple, list)) and len(result) == 2:
        columns, rows = result[0], result[1]
    else:
        raise StepError(
            f"Plugin step failed: {file_name}: return a Table, a dict with columns and rows, "
            "or a (columns, rows) pair."
        )
    if not isinstance(columns, (list, tuple)) or isinstance(columns, str):
        raise StepError(f"Plugin step failed: {file_name}: columns must be a list of names.")
    names: list[str] = []
    for item in columns:
        if not isinstance(item, str) or not item.strip():
            raise StepError(
                f"Plugin step failed: {file_name}: column names must be non-empty text."
            )
        names.append(item)
    if not isinstance(rows, (list, tuple)) or isinstance(rows, str):
        raise StepError(f"Plugin step failed: {file_name}: rows must be a list of rows.")
    cleaned: list[list[Any]] = []
    for number, row in enumerate(rows, start=1):
        if not isinstance(row, (list, tuple)) or isinstance(row, str):
            raise StepError(f"Plugin step failed: {file_name}: row {number} is not a list of cells.")
        if len(row) != len(names):
            cells = "cell" if len(row) == 1 else "cells"
            columns = "column" if len(names) == 1 else "columns"
            verb = "is" if len(names) == 1 else "are"
            raise StepError(
                f"Plugin step failed: {file_name}: row {number} has {len(row)} {cells}, "
                f"but there {verb} {len(names)} {columns}."
            )
        cleaned.append(list(row))
    return Table(names, cleaned)


def run_plugin(table: Table, config: dict[str, Any], base_dir: str | None) -> Table:
    """Run one plugin step on a copy of ``table``."""
    path = resolve_plugin_path(config.get("path"), base_dir)
    raw_function = config.get("function")
    function_name = DEFAULT_FUNCTION if raw_function is None or not str(raw_function).strip() else str(raw_function).strip()
    params = _clean_params(config.get("params"))
    module = load_plugin_module(path)
    function = getattr(module, function_name, None)
    if not callable(function):
        raise StepError(f"Plugin file '{path.name}' has no function named '{function_name}'.")
    table_copy = Table(table.columns, [list(row) for row in table.rows])
    try:
        result = function(table_copy, params)
    except StepError as exc:
        raise StepError(f"Plugin step failed: {path.name}: {exc}") from None
    except Exception as exc:
        raise StepError(f"Plugin step failed: {path.name}: {type(exc).__name__}: {exc}") from None
    return _coerce_result(result, path.name)
