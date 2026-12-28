"""Run a workflow and return JSON-friendly step results."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from .params import apply_params
from .projects import DEFAULT_STEP_NAMES
from .runtime import memory_warning_mb
from .sources import display_path
from .steps import StepContext, STEP_TYPES, execute_step
from .table import MorphError, ProjectError, StepError, Table, is_number, json_safe
from .watermark import load_state, save_state

# Steps that load their own data and do not depend on the step above them.
SOURCE_LIKE_STEPS = ("source", "database", "api")


def _result_error(index: int, step: dict[str, Any], message: str, duration_ms: float) -> dict[str, Any]:
    return {
        "id": step["id"],
        "index": index,
        "name": step.get("name") or DEFAULT_STEP_NAMES.get(step.get("type", ""), "Step"),
        "type": step.get("type"),
        "status": "error",
        "error": message,
        "warnings": [],
        "columns": [],
        "rows": [],
        "row_count": 0,
        "col_count": 0,
        "column_stats": [],
        "duration_ms": duration_ms,
        "exported": False,
        "export_path": None,
        "export_target": None,
        "export_kind": None,
        "export_rows": 0,
        "will_export": False,
    }


def _stat_key(value: Any) -> tuple[Any, ...]:
    if isinstance(value, bool):
        return ("bool", value)
    if is_number(value):
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError):
            return ("other", str(value))
        if number == number and number not in (float("inf"), float("-inf")):
            return ("num", number)
        return ("other", str(value))
    if isinstance(value, str):
        return ("str", value)
    return ("other", str(value))


def _stat_type_label(values: list[Any]) -> str:
    labels: set[str] = set()
    for value in values:
        if isinstance(value, bool):
            labels.add("true/false")
        elif is_number(value):
            labels.add("number")
        elif isinstance(value, str):
            labels.add("text")
        else:
            labels.add("other")
    if not labels:
        return "empty"
    if len(labels) == 1:
        return next(iter(labels))
    return "mixed"


def column_stats(columns: list[str], rows: list[list[Any]]) -> list[dict[str, Any]]:
    """Summary per column: type, empty count, distinct count, minimum, maximum."""
    stats: list[dict[str, Any]] = []
    for index, name in enumerate(columns):
        non_empty: list[Any] = []
        empty = 0
        distinct: set[tuple[Any, ...]] = set()
        for row in rows:
            value = row[index]
            if value is None or (isinstance(value, str) and value.strip() == ""):
                empty += 1
                continue
            non_empty.append(value)
            distinct.add(_stat_key(value))
        type_label = _stat_type_label(non_empty)
        min_value: Any = None
        max_value: Any = None
        if non_empty and type_label in ("number", "text", "true/false"):
            try:
                if type_label == "number":
                    min_value = min(non_empty, key=lambda item: float(item))
                    max_value = max(non_empty, key=lambda item: float(item))
                elif type_label == "true/false":
                    min_value = min(non_empty, key=lambda item: int(bool(item)))
                    max_value = max(non_empty, key=lambda item: int(bool(item)))
                else:
                    min_value = min(non_empty, key=lambda item: str(item))
                    max_value = max(non_empty, key=lambda item: str(item))
            except (TypeError, ValueError, OverflowError):
                min_value = None
                max_value = None
        stats.append(
            {
                "name": name,
                "type": type_label,
                "empty": empty,
                "distinct": len(distinct),
                "min": json_safe(min_value),
                "max": json_safe(max_value),
            }
        )
    return stats


def run_project(
    project: dict[str, Any],
    base_dir: str,
    *,
    execute_exports: bool = False,
    preview_limit: int = 250,
    params: Any = None,
    project_path: str | None = None,
    progress: Any = None,
    collect_outputs: dict[str, Table] | None = None,
) -> dict[str, Any]:
    """Run all steps in order.

    Exports only write files or database tables when execute_exports is True.
    Preview runs still calculate every step so that the user sees live results.
    ``params`` fills project parameters for this run. ``project_path`` gives the
    run a stable identity for incremental load state. ``progress`` is an optional
    callable that receives start and done events for each step. When
    ``collect_outputs`` is a dict, it receives the full output table for each
    step that ran (by step id), for callers such as the SQL editor.
    """
    if not isinstance(project, dict):
        raise ProjectError("The project must be an object.")
    project, _param_values = apply_params(project, params)
    steps = project.get("steps", [])
    if not isinstance(steps, list):
        raise ProjectError("The project's steps must be a list.")
    preview_limit = max(1, min(int(preview_limit or 250), 2000))
    started = time.perf_counter()
    steps_by_id: dict[str, dict[str, Any]] = {}
    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            raise ProjectError(f"Step {index + 1} is not a valid step.")
        step_id = str(step.get("id") or "").strip()
        if not step_id:
            raise ProjectError(f"Step {index + 1} has no id.")
        if step_id in steps_by_id:
            raise ProjectError(f"Step id '{step_id}' is used more than once.")
        steps_by_id[step_id] = step

    outputs: dict[str, Table] = {}
    failed: dict[str, dict[str, str]] = {}
    results: list[dict[str, Any]] = []
    exported: list[dict[str, Any]] = []
    raw_connections = project.get("connections")
    connections = [item for item in raw_connections if isinstance(item, dict)] if isinstance(raw_connections, list) else []
    raw_api_connections = project.get("api_connections")
    api_connections = [item for item in raw_api_connections if isinstance(item, dict)] if isinstance(raw_api_connections, list) else []
    if project_path:
        project_key = str(Path(project_path).expanduser().resolve())
    else:
        project_key = f"{Path(base_dir).expanduser().resolve()}::{project.get('name', 'project')}"
    context = StepContext(
        base_dir=base_dir,
        execute_exports=execute_exports,
        connections=connections,
        api_connections=api_connections,
        project_key=project_key,
        incremental_state=load_state(base_dir),
    )

    def notify(event: dict[str, Any]) -> None:
        if progress is None:
            return
        try:
            progress(event)
        except Exception:
            pass

    for index, step in enumerate(steps):
        step_started = time.perf_counter()
        step_id = step["id"]
        step_type = step.get("type")
        step_name = step.get("name") or DEFAULT_STEP_NAMES.get(str(step_type), "Step")
        config = step.get("config") if isinstance(step.get("config"), dict) else {}
        elapsed = lambda: round((time.perf_counter() - step_started) * 1000, 2)  # noqa: E731
        base_event = {"index": index, "total": len(steps), "id": step_id, "name": step_name, "type": step_type}
        notify({**base_event, "phase": "start"})

        if step.get("disabled"):
            prev_table = outputs.get(steps[index - 1]["id"]) if index > 0 else None
            table = prev_table if isinstance(prev_table, Table) else Table([], [])
            outputs[step_id] = table
            if collect_outputs is not None:
                collect_outputs[step_id] = table
            result = {
                "id": step_id,
                "index": index,
                "name": step_name,
                "type": step_type,
                "status": "disabled",
                "error": None,
                "warnings": ["Step is turned off."],
                "columns": list(table.columns),
                "rows": [[json_safe(value) for value in row] for row in table.rows[:preview_limit]],
                "row_count": len(table.rows),
                "col_count": len(table.columns),
                "column_stats": column_stats(table.columns, table.rows),
                "duration_ms": elapsed(),
                "exported": False,
                "export_path": None,
                "export_target": None,
                "export_kind": None,
                "export_rows": 0,
                "will_export": False,
                "error_rows": [],
            }
            results.append(result)
            notify({**base_event, "phase": "done", "status": "disabled", "duration_ms": result["duration_ms"]})
            continue

        error: str | None = None
        error_rows: list[int] = []
        partial_table: Any = None
        if step_type not in STEP_TYPES:
            error = f"Unknown step type '{step_type}'."
        elif step_type not in SOURCE_LIKE_STEPS and index == 0:
            error = "This step needs a previous step. Add a source step above it."
        else:
            previous_id = steps[index - 1]["id"] if index > 0 else None
            if step_type not in SOURCE_LIKE_STEPS and previous_id in failed:
                error = f"Skipped because '{failed[previous_id]['name']}' has an error."
            elif step_type in ("join", "union"):
                field = "right_step" if step_type == "join" else "other_step"
                referenced_id = str(config.get(field) or "").strip()
                if referenced_id and referenced_id in failed:
                    error = f"Skipped because '{failed[referenced_id]['name']}' has an error."

        if error is None:
            previous_table = outputs.get(steps[index - 1]["id"]) if index > 0 else None
            try:
                outcome = execute_step(step, previous_table, outputs, context)
            except StepError as exc:
                error = str(exc)
                error_rows = [int(item) for item in (getattr(exc, "rows", None) or getattr(exc, "row_numbers", None) or []) if isinstance(item, int) or str(item).isdigit()]
                partial_table = getattr(exc, "table", None)
            except MorphError as exc:
                error = str(exc)
            except Exception as exc:  # Defensive: keep the studio usable after unexpected data shapes.
                error = f"Unexpected error ({type(exc).__name__}): {exc}"
        else:
            outcome = None

        if error is not None:
            failed[step_id] = {"name": step_name, "error": error}
            failed_result = _result_error(index, {"id": step_id, "name": step_name, "type": step_type}, error, elapsed())
            failed_result["error_rows"] = error_rows
            if isinstance(partial_table, Table) and partial_table.columns:
                failed_result["columns"] = list(partial_table.columns)
                failed_result["rows"] = [[json_safe(value) for value in row] for row in partial_table.rows[:preview_limit]]
                failed_result["row_count"] = len(partial_table.rows)
                failed_result["col_count"] = len(partial_table.columns)
                failed_result["column_stats"] = column_stats(partial_table.columns, partial_table.rows)
            results.append(failed_result)
            notify({**base_event, "phase": "done", "status": "error", "duration_ms": failed_result["duration_ms"]})
            continue

        assert outcome is not None
        table = outcome.table
        outputs[step_id] = table
        if collect_outputs is not None:
            collect_outputs[step_id] = table
        export_display = display_path(outcome.exported_path, base_dir) if outcome.exported_path else None
        warnings = list(outcome.warnings)
        result = {
            "id": step_id,
            "index": index,
            "name": step_name,
            "type": step_type,
            "status": "ok",
            "error": None,
            "error_rows": [],
            "warnings": warnings,
            "columns": list(table.columns),
            "rows": [[json_safe(value) for value in row] for row in table.rows[:preview_limit]],
            "row_count": len(table.rows),
            "col_count": len(table.columns),
            "column_stats": column_stats(table.columns, table.rows),
            "duration_ms": elapsed(),
            "exported": outcome.export_written,
            "export_path": export_display,
            "export_target": outcome.exported_target,
            "export_kind": outcome.export_kind,
            "export_rows": outcome.exported_rows or 0,
            "will_export": outcome.export_kind is not None,
        }
        results.append(result)
        notify({**base_event, "phase": "done", "status": "ok", "duration_ms": result["duration_ms"]})
        if outcome.export_written:
            kind = "api" if outcome.export_kind == "api" else "database"
            if outcome.exported_path:
                exported.append({"step_id": step_id, "path": export_display, "rows": outcome.exported_rows or 0})
            elif outcome.exported_target:
                exported.append({"step_id": step_id, "kind": kind, "target": outcome.exported_target, "rows": outcome.exported_rows or 0})

    if execute_exports:
        state_updates = dict(context.pending_api_resume)
        if not failed:
            state_updates.update(context.pending_incremental)
        if state_updates:
            merged_state = dict(context.incremental_state)
            merged_state.update(state_updates)
            save_state(base_dir, merged_state)
    total_ms = round((time.perf_counter() - started) * 1000, 2)
    error_count = len(failed)
    disabled_count = sum(1 for item in results if item.get("status") == "disabled")
    run_warnings: list[str] = []
    memory_warning = memory_warning_mb()
    if memory_warning:
        run_warnings.append(memory_warning)
        if results:
            results[-1].setdefault("warnings", []).append(memory_warning)
    return {
        "ok": error_count == 0,
        "results": results,
        "exported": exported,
        "duration_ms": total_ms,
        "step_count": len(steps),
        "ok_count": len(steps) - error_count - disabled_count,
        "error_count": error_count,
        "disabled_count": disabled_count,
        "warnings": run_warnings,
        "preview_limit": preview_limit,
        "executed_exports": execute_exports,
    }
