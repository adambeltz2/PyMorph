"""Project data catalog and SQL editor helpers.

The catalog lists the tables a project produces. Each step output gets a
stable SQL name from the step name, plus columns, a preview, and lineage.

The SQL editor runs one SELECT over those tables in DuckDB. Nothing is
written: exports stay off, and external access is turned off, so a query
cannot read files or reach the network.
"""

from __future__ import annotations

import re
import time
from typing import Any

from .databases import _ensure_duckdb_select, _require_duckdb, _rows_to_table, _statement_error_hint
from .projects import DEFAULT_STEP_NAMES
from .runner import SOURCE_LIKE_STEPS, run_project
from .sqlstep import register_duckdb_table
from .table import StepError, Table, json_safe

SQL_EDITOR_MAX_ROWS = 500
CATALOG_MAX_PREVIEW_ROWS = 50


def _sql_editor_message(message: str) -> str:
    """Use SQL editor wording for the shared DuckDB SELECT checks."""
    if message.startswith("This step only reads data."):
        return "The SQL editor only reads data." + message[len("This step only reads data."):]
    if message.startswith("Enter a SQL query"):
        return 'Enter a SQL query, such as SELECT * FROM "my_table" LIMIT 100.'
    return message


def _slug_table_name(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", str(name or "").lower()).strip("_")
    if not slug:
        return ""
    if slug[0].isdigit():
        slug = f"step_{slug}"
    return slug


def _steps(project: dict[str, Any]) -> list[dict[str, Any]]:
    steps = project.get("steps") if isinstance(project, dict) else None
    if not isinstance(steps, list):
        return []
    return [step for step in steps if isinstance(step, dict)]


def _step_label(step: dict[str, Any], index: int) -> str:
    name = str(step.get("name") or "").strip()
    if name:
        return name
    return DEFAULT_STEP_NAMES.get(str(step.get("type") or ""), f"Step {index + 1}")


def sql_table_names(project: dict[str, Any]) -> dict[str, str]:
    """Return one SQL-safe table name for each step, in step order.

    Names come from the step name: lower case letters, numbers, and single
    underscores. An unnamed step uses its type name (for example
    ``filter_rows``); repeated names get ``_2``, ``_3``, and so on.
    """
    names: dict[str, str] = {}
    used: set[str] = set()
    for index, step in enumerate(_steps(project)):
        step_id = str(step.get("id") or "").strip()
        if not step_id:
            continue
        base = _slug_table_name(_step_label(step, index)) or f"step_{index + 1}"
        name = base
        counter = 2
        while name in used:
            name = f"{base}_{counter}"
            counter += 1
        used.add(name)
        names[step_id] = name
    return names


def _lineage(steps: list[dict[str, Any]]) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    upstream: dict[str, list[str]] = {}
    downstream: dict[str, list[str]] = {}
    for step in steps:
        step_id = str(step.get("id") or "").strip()
        if step_id:
            upstream[step_id] = []
            downstream[step_id] = []
    for index, step in enumerate(steps):
        step_id = str(step.get("id") or "").strip()
        if not step_id:
            continue
        refs: list[str] = []
        if index > 0 and step.get("type") not in SOURCE_LIKE_STEPS:
            previous_id = str(steps[index - 1].get("id") or "").strip()
            if previous_id:
                refs.append(previous_id)
        config = step.get("config") if isinstance(step.get("config"), dict) else {}
        if step.get("type") == "join":
            right_id = str(config.get("right_step") or "").strip()
            if right_id:
                refs.append(right_id)
        elif step.get("type") == "union":
            other_id = str(config.get("other_step") or "").strip()
            if other_id:
                refs.append(other_id)
        for ref in refs:
            if ref == step_id or ref not in upstream or ref in upstream[step_id]:
                continue
            upstream[step_id].append(ref)
            downstream[ref].append(step_id)
    return upstream, downstream


def _params(params: Any) -> dict[str, Any] | None:
    return params if isinstance(params, dict) else None


def build_catalog(
    project: dict[str, Any],
    base_dir: str,
    *,
    params: Any = None,
    project_path: str | None = None,
    preview_rows: int = 10,
) -> dict[str, Any]:
    """Run the project in preview mode and describe every step output.

    Exports do not run. Steps with errors have no table and are listed in
    ``errors`` instead. Steps that are turned off pass rows through and keep
    their entry with ``disabled: true``.
    """
    if not isinstance(project, dict):
        raise StepError("The project must be an object.")
    limit = max(1, min(int(preview_rows or 10), CATALOG_MAX_PREVIEW_ROWS))
    run = run_project(
        project,
        base_dir,
        execute_exports=False,
        preview_limit=limit,
        params=_params(params),
        project_path=project_path or None,
    )
    steps = _steps(project)
    names = sql_table_names(project)
    upstream, downstream = _lineage(steps)
    result_by_id = {
        str(result.get("id")): result
        for result in run.get("results", [])
        if isinstance(result, dict) and result.get("id") is not None
    }
    entries: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for index, step in enumerate(steps):
        step_id = str(step.get("id") or "").strip()
        if not step_id:
            continue
        label = _step_label(step, index)
        result = result_by_id.get(step_id)
        if result is None:
            continue
        status = str(result.get("status") or "ok")
        if status == "error":
            errors.append({"step_id": step_id, "name": label, "error": result.get("error") or "This step failed."})
            continue
        columns = [str(name) for name in (result.get("columns") or [])]
        if status != "disabled" and not columns:
            continue
        stats = result.get("column_stats") if isinstance(result.get("column_stats"), list) else []
        entry: dict[str, Any] = {
            "sql_name": names.get(step_id, ""),
            "step_id": step_id,
            "name": label,
            "index": index,
            "type": step.get("type"),
            "type_label": DEFAULT_STEP_NAMES.get(str(step.get("type") or ""), str(step.get("type") or "Step")),
            "status": status,
            "disabled": status == "disabled",
            "row_count": int(result.get("row_count") or 0),
            "col_count": len(columns),
            "columns": columns,
            "column_stats": stats,
            "rows": result.get("rows") if isinstance(result.get("rows"), list) else [],
            "upstream": list(upstream.get(step_id, [])),
            "downstream": list(downstream.get(step_id, [])),
            "warnings": result.get("warnings") if isinstance(result.get("warnings"), list) else [],
            "export": None,
        }
        if result.get("will_export") or result.get("exported"):
            config = step.get("config") if isinstance(step.get("config"), dict) else {}
            step_type = str(step.get("type") or "")
            kind = str(result.get("export_kind") or ("api" if step_type == "api_export" else "database" if step_type == "db_export" else "file"))
            path = result.get("export_path")
            if kind == "file" and not path:
                # Preview mode does not write, so read the destination from the step settings.
                path = str(config.get("path") or "").strip() or None
            entry["export"] = {
                "kind": kind,
                "path": path,
                "target": result.get("export_target"),
                "written": bool(result.get("exported")),
            }
        entries.append(entry)
    return {
        "ok": bool(run.get("ok")),
        "project": str(project.get("name") or ""),
        "entries": entries,
        "errors": errors,
        "table_count": len(entries),
        "step_count": len(steps),
        "error_count": int(run.get("error_count") or 0),
        "preview_rows": limit,
        "duration_ms": run.get("duration_ms", 0),
        "exported": run.get("exported", []),
    }


def run_catalog_sql(
    project: dict[str, Any],
    base_dir: str,
    sql: str = "",
    *,
    params: Any = None,
    project_path: str | None = None,
    max_rows: int = SQL_EDITOR_MAX_ROWS,
) -> dict[str, Any]:
    """Run one SELECT over the project's step tables with DuckDB.

    An empty query returns the table list only. Tables come from a preview
    run of the current project: nothing is written, and steps with errors are
    skipped. The result has at most ``max_rows`` rows (default 500, capped at
    2000); ``truncated`` says whether more rows were ready.
    """
    if not isinstance(project, dict):
        raise StepError("The project must be an object.")
    limit = max(1, min(int(max_rows or SQL_EDITOR_MAX_ROWS), 2000))
    tables: dict[str, Table] = {}
    run_project(
        project,
        base_dir,
        execute_exports=False,
        preview_limit=1,
        params=_params(params),
        project_path=project_path or None,
        collect_outputs=tables,
    )
    names = sql_table_names(project)
    table_list: list[dict[str, Any]] = []
    ordered: list[tuple[str, Table]] = []
    for index, step in enumerate(_steps(project)):
        step_id = str(step.get("id") or "").strip()
        if not step_id:
            continue
        name = names.get(step_id)
        table = tables.get(step_id)
        if not name or not isinstance(table, Table) or not table.columns:
            # A turned-off step after an error has an empty table; it has nothing to query.
            continue
        table_list.append(
            {
                "name": name,
                "step_id": step_id,
                "label": _step_label(step, index),
                "type": step.get("type"),
                "row_count": len(table.rows),
                "columns": list(table.columns),
            }
        )
        ordered.append((name, table))
    query = str(sql or "").strip()
    payload: dict[str, Any] = {
        "sql": query,
        "tables": table_list,
        "columns": [],
        "rows": [],
        "returned": 0,
        "truncated": False,
        "max_rows": limit,
        "duration_ms": 0,
    }
    if not query:
        return payload
    if not ordered:
        raise StepError("No tables are ready to query. Add a step that loads data first.")
    duckdb = _require_duckdb()
    started = time.perf_counter()
    try:
        db = duckdb.connect(":memory:")
    except duckdb.Error as exc:
        raise StepError(f"Could not start the in-memory DuckDB engine: {exc}") from None
    try:
        try:
            db.execute("SET enable_external_access = false")
        except duckdb.Error:
            pass
        for name, table in ordered:
            try:
                register_duckdb_table(db, name, table)
            except duckdb.Error as exc:
                raise StepError(f"Could not prepare table '{name}' for SQL: {exc}") from None
        try:
            _ensure_duckdb_select(duckdb, query)
        except StepError as exc:
            raise StepError(_sql_editor_message(str(exc))) from None
        try:
            cursor = db.execute(query)
            if cursor.description is None:
                raise StepError("The query did not return rows. Use a SELECT query (or WITH ... SELECT).")
            raw_columns = [column[0] for column in cursor.description]
            fetched = cursor.fetchmany(limit + 1)
        except StepError:
            raise
        except duckdb.Error as exc:
            raise StepError(f"SQL error: {_statement_error_hint(str(exc))}") from None
        truncated = len(fetched) > limit
        if truncated:
            fetched = fetched[:limit]
        result = _rows_to_table(raw_columns, fetched)
        payload.update(
            {
                "columns": list(result.columns),
                "rows": [[json_safe(value) for value in row] for row in result.rows],
                "returned": len(result.rows),
                "truncated": truncated,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            }
        )
        return payload
    finally:
        try:
            db.close()
        except Exception:
            pass
