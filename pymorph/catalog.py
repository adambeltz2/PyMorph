"""Project data catalog and SQL editor helpers.

The catalog lists the tables a project produces. Each step output gets a
stable SQL name from the step name, plus columns, a preview, and lineage.
The catalog can also save a step table or a SQL result as a Parquet copy
under ``.pymorph_data/catalog``. Each save adds a version, so a table
stays after a reload and older copies remain. A wider catalog scope lists
the tables from the saved projects in ``projects/``, and a search finds
tables by table, project, or column name.

The SQL editor runs one SELECT over those tables in DuckDB. Nothing is
written: exports stay off, and external access is turned off, so a query
cannot read files or reach the network. A query can be saved as a named
view, as a table or as a bar chart. A view runs its query again when it
is opened, and views live in ``.pymorph_data/views`` under the saved
project file path.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .databases import _ensure_duckdb_select, _require_duckdb, _rows_to_table, _statement_error_hint
from .projects import DEFAULT_STEP_NAMES, load_project_file
from .runner import SOURCE_LIKE_STEPS, column_stats, run_project
from .runtime import data_dir
from .sources import _require_pyarrow, _write_parquet_file
from .sqlstep import register_duckdb_table
from .table import StepError, Table, json_safe

SQL_EDITOR_MAX_ROWS = 500
CATALOG_MAX_PREVIEW_ROWS = 50
SAVED_NAME_MAX = 60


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


def _catalog_entry_matches(entry: dict[str, Any], needle: str, *, project_name: str = "") -> bool:
    """Return True when a table or project name, or a column name, contains ``needle``."""
    if not needle:
        return True
    texts: list[str] = [
        str(entry.get("name") or ""),
        str(entry.get("sql_name") or ""),
        str(project_name or ""),
    ]
    texts.extend(str(column) for column in (entry.get("columns") or []))
    for stat in entry.get("column_stats") or []:
        if isinstance(stat, dict):
            texts.append(str(stat.get("name") or ""))
    return any(needle in text.casefold() for text in texts if text)


def _saved_table_matches(item: dict[str, Any], needle: str) -> bool:
    """Return True when a saved table name, SQL name, or column matches ``needle``."""
    if not needle:
        return True
    texts: list[str] = [str(item.get("name") or ""), str(item.get("sql_name") or "")]
    for version in item.get("versions") or []:
        if isinstance(version, dict):
            texts.extend(str(column) for column in (version.get("columns") or []))
    return any(needle in text.casefold() for text in texts if text)


def build_catalog(
    project: dict[str, Any],
    base_dir: str,
    *,
    params: Any = None,
    project_path: str | None = None,
    preview_rows: int = 10,
    search: str = "",
) -> dict[str, Any]:
    """Run the project in preview mode and describe every step output.

    Exports do not run. Steps with errors have no table and are listed in
    ``errors`` instead. Steps that are turned off pass rows through and keep
    their entry with ``disabled: true``. A non-empty ``search`` keeps only
    live and saved tables whose table name, SQL name, project name, or column
    name contains the text (case-insensitive).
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
    saved = list_saved_tables(project_path, preview_rows=limit)
    needle = str(search or "").strip().casefold()
    total_entries = len(entries)
    total_saved = len(saved)
    if needle:
        project_name = str(project.get("name") or "")
        entries = [entry for entry in entries if _catalog_entry_matches(entry, needle, project_name=project_name)]
        saved = [item for item in saved if _saved_table_matches(item, needle)]
    return {
        "ok": bool(run.get("ok")),
        "project": str(project.get("name") or ""),
        "entries": entries,
        "errors": errors,
        "saved": saved,
        "saved_count": len(saved),
        "total_saved_count": total_saved,
        "table_count": len(entries),
        "total_table_count": total_entries,
        "matched_count": len(entries),
        "step_count": len(steps),
        "error_count": int(run.get("error_count") or 0),
        "preview_rows": limit,
        "duration_ms": run.get("duration_ms", 0),
        "exported": run.get("exported", []),
        "search": str(search or "").strip(),
    }


def catalog_across_projects(
    folders: list[Any],
    *,
    search: str = "",
    preview_rows: int = 10,
) -> dict[str, Any]:
    """Run the saved projects in the given folders in preview mode for the catalog.

    Each folder is scanned for ``*.pymorph`` files, the same way the run
    dashboard finds projects. Every project gets its own preview run; a
    project that fails to load is listed with ``ok: false`` and a clear
    error, and the other projects still show their tables. A non-empty ``search`` keeps only
    tables whose table name, SQL name, project name, or column name contains
    the text (case-insensitive).
    """
    limit = max(1, min(int(preview_rows or 10), CATALOG_MAX_PREVIEW_ROWS))
    needle = str(search or "").strip().casefold()
    found: dict[str, Path] = {}
    for base in folders or []:
        try:
            candidates = sorted(Path(base).expanduser().glob("*.pymorph"))
        except OSError:
            continue
        for candidate in candidates:
            try:
                if candidate.is_file():
                    found.setdefault(str(candidate.resolve()), candidate.resolve())
            except OSError:
                continue
    projects: list[dict[str, Any]] = []
    for path in sorted(found.values(), key=lambda item: (item.name.casefold(), str(item))):
        item: dict[str, Any] = {
            "path": str(path),
            "name": path.stem,
            "ok": False,
            "error": "",
            "entries": [],
            "errors": [],
            "table_count": 0,
            "total_table_count": 0,
            "step_count": 0,
            "duration_ms": 0,
        }
        try:
            project = load_project_file(str(path))
        except Exception as exc:
            detail = str(exc).strip() or exc.__class__.__name__
            item["error"] = f"Could not load the project: {detail}"
            projects.append(item)
            continue
        item["name"] = str(project.get("name") or "").strip() or path.stem
        try:
            catalog = build_catalog(
                project,
                str(path.parent),
                project_path=str(path),
                preview_rows=limit,
            )
        except Exception as exc:
            detail = str(exc).strip() or exc.__class__.__name__
            item["error"] = f"Could not run the project preview: {detail}"
            projects.append(item)
            continue
        all_entries = catalog["entries"]
        matched = [
            entry
            for entry in all_entries
            if _catalog_entry_matches(entry, needle, project_name=item["name"])
        ]
        for entry in matched:
            entry["project_name"] = item["name"]
            entry["project_path"] = str(path)
        item.update(
            {
                "ok": True,
                "entries": matched,
                "errors": catalog["errors"],
                "table_count": len(matched),
                "total_table_count": len(all_entries),
                "step_count": catalog["step_count"],
                "duration_ms": catalog["duration_ms"],
            }
        )
        projects.append(item)
    matched_total = sum(int(item["table_count"]) for item in projects)
    total_tables = sum(int(item["total_table_count"]) for item in projects)
    return {
        "ok": True,
        "scope": "projects",
        "search": str(search or "").strip(),
        "projects": projects,
        "project_count": len(projects),
        "loaded_count": sum(1 for item in projects if item["ok"]),
        "failed_count": sum(1 for item in projects if not item["ok"]),
        "table_count": matched_total,
        "total_table_count": total_tables,
    }


# ---------------------------------------------------------------------------
# Saved catalog tables and versions


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _valid_table_key(key: str) -> bool:
    return bool(key) and re.fullmatch(r"[a-z0-9_]+", key) is not None


def _saved_folder(folder: Any = None) -> Path:
    return Path(folder or data_dir()) / "catalog"


def _resolved_project_path(project_path: str | None) -> str:
    text = str(project_path or "").strip()
    if not text:
        return ""
    return str(Path(text).expanduser().resolve())


def _saved_project_dir(project_path: str, folder: Any = None) -> Path:
    key = hashlib.sha1(project_path.encode("utf-8")).hexdigest()[:16]
    return _saved_folder(folder) / key


def _saved_meta_file(project_path: str, folder: Any = None) -> Path:
    return _saved_project_dir(project_path, folder) / "catalog.json"


def _version_file(project_path: str, sql_name: str, version: int, folder: Any = None) -> Path:
    return _saved_project_dir(project_path, folder) / sql_name / f"v{version}.parquet"


def _read_saved_meta(project_path: str, folder: Any = None) -> dict[str, Any]:
    """Read the saved catalog metadata for one project. A bad file counts as empty."""
    path = _saved_meta_file(project_path, folder)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return {"project": project_path, "tables": []}
    tables = raw.get("tables") if isinstance(raw, dict) else None
    clean: list[dict[str, Any]] = []
    for item in tables if isinstance(tables, list) else []:
        if not isinstance(item, dict):
            continue
        sql_name = str(item.get("sql_name") or "").strip()
        if not _valid_table_key(sql_name):
            continue
        versions: list[dict[str, Any]] = []
        for version in item.get("versions") if isinstance(item.get("versions"), list) else []:
            if not isinstance(version, dict):
                continue
            try:
                number = int(version.get("version") or 0)
            except (TypeError, ValueError):
                continue
            if number < 1:
                continue
            columns = [str(name) for name in (version.get("columns") or []) if isinstance(name, str)]
            stats = [entry for entry in (version.get("column_stats") or []) if isinstance(entry, dict)]
            source = version.get("source") if isinstance(version.get("source"), dict) else {}
            try:
                row_count = int(version.get("row_count") or 0)
            except (TypeError, ValueError):
                row_count = 0
            try:
                size_bytes = int(version.get("size_bytes") or 0)
            except (TypeError, ValueError):
                size_bytes = 0
            versions.append(
                {
                    "version": number,
                    "saved_at": str(version.get("saved_at") or ""),
                    "row_count": row_count,
                    "columns": columns,
                    "column_stats": stats,
                    "source": dict(source),
                    "size_bytes": size_bytes,
                    "file": f"{sql_name}/v{number}.parquet",
                }
            )
        if not versions:
            continue
        versions.sort(key=lambda entry: entry["version"], reverse=True)
        clean.append(
            {
                "sql_name": sql_name,
                "name": str(item.get("name") or sql_name),
                "created_at": str(item.get("created_at") or ""),
                "updated_at": str(item.get("updated_at") or ""),
                "versions": versions,
            }
        )
    return {"project": project_path, "tables": clean}


def _write_saved_meta(project_path: str, meta: dict[str, Any], folder: Any = None) -> None:
    path = _saved_meta_file(project_path, folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".catalog-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(meta, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _parquet_preview(path: Path, limit: int) -> list[list[Any]]:
    """Return up to ``limit`` rows from a saved Parquet copy."""
    _pa, pq = _require_pyarrow()
    if not path.is_file():
        raise StepError("The saved copy of this version is missing.")
    try:
        handle = pq.ParquetFile(str(path))
        names = list(handle.schema_arrow.names)
        batch = next(handle.iter_batches(batch_size=limit), None)
        raw_rows = batch.to_pylist() if batch is not None else []
    except Exception as exc:
        raise StepError(f"Could not read the saved copy: {exc}") from None
    return [[json_safe(row.get(name)) for name in names] for row in raw_rows[:limit]]


def list_saved_tables(
    project_path: str | None, *, preview_rows: int = 10, folder: Any = None
) -> list[dict[str, Any]]:
    """Return saved catalog tables for a project with versions and previews.

    The newest version is first and comes with its preview rows. A version
    whose Parquet file is missing stays in the list with ``missing: true``
    and an error message, so the user can see that the copy is gone.
    """
    resolved = _resolved_project_path(project_path)
    if not resolved:
        return []
    limit = max(1, min(int(preview_rows or 10), CATALOG_MAX_PREVIEW_ROWS))
    meta = _read_saved_meta(resolved, folder)
    entries: list[dict[str, Any]] = []
    for table in meta["tables"]:
        out_versions: list[dict[str, Any]] = []
        for version in table["versions"]:
            path = _version_file(resolved, table["sql_name"], version["version"], folder)
            row = dict(version)
            row["col_count"] = len(version["columns"])
            if path.is_file():
                try:
                    row["rows"] = _parquet_preview(path, limit)
                    row["missing"] = False
                except StepError as exc:
                    row["rows"] = []
                    row["missing"] = True
                    row["error"] = str(exc)
            else:
                row["rows"] = []
                row["missing"] = True
                row["error"] = "The saved copy of this version is missing."
            out_versions.append(row)
        latest = out_versions[0]
        entries.append(
            {
                "sql_name": table["sql_name"],
                "name": table["name"],
                "source": latest["source"],
                "created_at": table["created_at"],
                "updated_at": table["updated_at"],
                "latest_version": latest["version"],
                "version_count": len(out_versions),
                "row_count": latest["row_count"],
                "col_count": len(latest["columns"]),
                "columns": latest["columns"],
                "column_stats": latest["column_stats"],
                "rows": latest["rows"],
                "missing": latest["missing"],
                "error": latest.get("error"),
                "versions": out_versions,
            }
        )
    entries.sort(key=lambda item: (str(item["name"]).casefold(), item["sql_name"]))
    return entries


def save_catalog_table(
    project: dict[str, Any],
    base_dir: str,
    *,
    source: dict[str, Any],
    project_path: str | None = None,
    params: Any = None,
    name: str = "",
    preview_rows: int = 10,
    folder: Any = None,
) -> dict[str, Any]:
    """Save a step table or SQL result as a versioned Parquet snapshot.

    The copy and its metadata live in ``.pymorph_data/catalog`` under the
    saved project path, so the table stays after the app reloads or the
    project runs again. Saving the same SQL table name again adds a version
    and keeps the earlier copies.

    Returns ``entry`` (the saved table, newest version first), ``version``
    (the new version number), ``created`` (true for a new table), and
    ``saved`` (all saved tables for the project).
    """
    if not isinstance(project, dict):
        raise StepError("The project must be an object.")
    resolved = _resolved_project_path(project_path)
    if not resolved:
        raise StepError("Save the project file before you save a catalog table.")
    if not isinstance(source, dict):
        raise StepError("Choose a step table or a SQL result to save.")
    kind = str(source.get("kind") or "").strip().lower()
    steps = _steps(project)
    if kind == "step":
        step_id = str(source.get("step_id") or "").strip()
        if not step_id:
            raise StepError("Choose a step table to save.")
        match: tuple[int, dict[str, Any]] | None = None
        for index, step in enumerate(steps):
            if str(step.get("id") or "").strip() == step_id:
                match = (index, step)
                break
        if match is None:
            raise StepError("The step was not found in the project.")
        index, step = match
        tables: dict[str, Table] = {}
        run = run_project(
            project,
            base_dir,
            execute_exports=False,
            preview_limit=1,
            params=_params(params),
            project_path=resolved,
            collect_outputs=tables,
        )
        result = next(
            (
                item
                for item in (run.get("results") or [])
                if isinstance(item, dict) and str(item.get("id")) == step_id
            ),
            None,
        )
        if result is not None and result.get("status") == "error":
            detail = str(result.get("error") or "").strip()
            message = "This step has an error, so there is no table to save."
            raise StepError(f"{message} {detail}".strip())
        table = tables.get(step_id)
        if not isinstance(table, Table) or not table.columns:
            raise StepError("This step has no table to save. Fix any errors in the steps above it first.")
        label = _step_label(step, index)
        sql_name = sql_table_names(project).get(step_id) or f"step_{index + 1}"
        source_info: dict[str, Any] = {"kind": "step", "step_id": step_id, "label": label}
    elif kind == "sql":
        query = str(source.get("sql") or "").strip()
        if not query:
            raise StepError('Enter a SQL query, such as SELECT * FROM "my_table" LIMIT 100.')
        table, _truncated, _duration = _select_project_sql(
            project, base_dir, query, params=params, project_path=resolved, limit=None
        )
        label = str(name or "").strip()[:SAVED_NAME_MAX] or "SQL result"
        sql_name = _slug_table_name(label) or "sql_result"
        source_info = {"kind": "sql", "query": query, "label": label}
    else:
        raise StepError("Choose a step table or a SQL result to save.")

    columns = [str(column) for column in table.columns]
    stats = column_stats(columns, table.rows)
    meta = _read_saved_meta(resolved, folder)
    existing = next((item for item in meta["tables"] if item["sql_name"] == sql_name), None)
    created = existing is None
    if existing is None:
        existing = {
            "sql_name": sql_name,
            "name": label,
            "created_at": "",
            "updated_at": "",
            "versions": [],
        }
        meta["tables"].append(existing)
    version_number = max((int(item["version"]) for item in existing["versions"]), default=0) + 1
    target = _version_file(resolved, sql_name, version_number, folder)
    tmp_path: Path | None = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{sql_name}-v{version_number}-", suffix=".parquet", dir=str(target.parent)
        )
        os.close(fd)
        tmp_path = Path(tmp_name)
        _write_parquet_file(columns, table.rows, tmp_path)
        os.replace(tmp_path, target)
        tmp_path = None
    except StepError:
        raise
    except Exception as exc:
        raise StepError(f"Could not save the catalog copy: {exc}") from None
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink()
            except OSError:
                pass

    now = _now_iso()
    existing["versions"].append(
        {
            "version": version_number,
            "saved_at": now,
            "row_count": len(table.rows),
            "columns": columns,
            "column_stats": stats,
            "source": source_info,
            "file": f"{sql_name}/v{version_number}.parquet",
            "size_bytes": target.stat().st_size if target.exists() else 0,
        }
    )
    existing["updated_at"] = now
    if not existing["created_at"]:
        existing["created_at"] = now
    try:
        _write_saved_meta(resolved, meta, folder)
    except OSError as exc:
        try:
            target.unlink()
        except OSError:
            pass
        raise StepError(f"Could not update the catalog metadata: {exc}") from None
    saved = list_saved_tables(resolved, preview_rows=preview_rows, folder=folder)
    entry = next(item for item in saved if item["sql_name"] == sql_name)
    return {"entry": entry, "version": version_number, "created": created, "saved": saved}


def _remove_saved_path(path: Path) -> None:
    """Remove one saved file or table folder, ignoring a path that is already gone."""
    try:
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()
    except OSError as exc:
        raise StepError(f"Could not remove the saved copy in '{path.name}': {exc}") from None


def delete_saved_catalog(
    project_path: str | None,
    sql_name: str,
    *,
    version: int | None = None,
    preview_rows: int = 10,
    folder: Any = None,
) -> dict[str, Any]:
    """Remove one saved catalog version, or a whole saved table with its copies.

    ``version=None`` removes the table and every version. With a version
    number, only that Parquet copy is removed; the remaining versions keep
    their numbers, and removing the last version removes the table too.

    Returns the table name, ``removed_table``, ``removed_version`` (None for
    a whole table), ``removed_versions`` (every version number removed),
    ``entry`` (the remaining saved table, or None), and ``saved`` (all
    remaining saved tables for the project).
    """
    resolved = _resolved_project_path(project_path)
    if not resolved:
        raise StepError("The project has no saved file path, so it has no saved catalog tables.")
    key = str(sql_name or "").strip()
    if not _valid_table_key(key):
        raise StepError("Choose a saved catalog table to remove.")
    meta = _read_saved_meta(resolved, folder)
    table = next((item for item in meta["tables"] if item["sql_name"] == key), None)
    if table is None:
        raise StepError(f"The saved catalog table '{key}' was not found.")
    name = str(table.get("name") or key)
    table_dir = _saved_project_dir(resolved, folder) / key
    removed_version: int | None = None
    removed_table = False
    if version is None:
        removed_versions = [int(item["version"]) for item in table["versions"]]
        _remove_saved_path(table_dir)
        meta["tables"] = [item for item in meta["tables"] if item["sql_name"] != key]
        removed_table = True
    else:
        if isinstance(version, bool):
            raise StepError("Choose a saved version to remove.")
        try:
            number = int(version)
        except (TypeError, ValueError):
            raise StepError("Choose a saved version to remove.") from None
        if number < 1:
            raise StepError("Choose a saved version to remove.")
        match = next((item for item in table["versions"] if int(item["version"]) == number), None)
        if match is None:
            raise StepError(f"Version {number} was not found for the saved table '{key}'.")
        _remove_saved_path(_version_file(resolved, key, number, folder))
        table["versions"] = [item for item in table["versions"] if int(item["version"]) != number]
        removed_version = number
        removed_versions = [number]
        if not table["versions"]:
            _remove_saved_path(table_dir)
            meta["tables"] = [item for item in meta["tables"] if item["sql_name"] != key]
            removed_table = True
    try:
        _write_saved_meta(resolved, meta, folder)
    except OSError as exc:
        raise StepError(f"Could not update the catalog metadata: {exc}") from None
    saved = list_saved_tables(resolved, preview_rows=preview_rows, folder=folder)
    entry = None if removed_table else next((item for item in saved if item["sql_name"] == key), None)
    return {
        "sql_name": key,
        "name": name,
        "removed_table": removed_table,
        "removed_version": removed_version,
        "removed_versions": removed_versions,
        "entry": entry,
        "saved": saved,
    }


def _views_folder(folder: Any = None) -> Path:
    return Path(folder or data_dir()) / "views"


def _views_meta_file(project_path: str, folder: Any = None) -> Path:
    key = hashlib.sha1(project_path.encode("utf-8")).hexdigest()[:16]
    return _views_folder(folder) / key / "views.json"


def _read_views(project_path: str, folder: Any = None) -> list[dict[str, Any]]:
    """Read the saved SQL views for one project. A bad file counts as empty."""
    path = _views_meta_file(project_path, folder)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return []
    items = raw.get("views") if isinstance(raw, dict) else None
    clean: list[dict[str, Any]] = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        sql_name = str(item.get("sql_name") or "").strip()
        if not _valid_table_key(sql_name):
            continue
        sql = item.get("sql")
        if not isinstance(sql, str) or not sql.strip():
            continue
        kind = "chart" if str(item.get("kind") or "").strip().lower() == "chart" else "table"
        chart = item.get("chart") if isinstance(item.get("chart"), dict) else {}
        clean.append(
            {
                "sql_name": sql_name,
                "name": str(item.get("name") or sql_name),
                "kind": kind,
                "sql": sql,
                "chart": {
                    "x": str(chart.get("x") or "").strip(),
                    "y": str(chart.get("y") or "").strip(),
                },
                "created_at": str(item.get("created_at") or ""),
                "updated_at": str(item.get("updated_at") or ""),
            }
        )
    return clean


def _write_views(project_path: str, views: list[dict[str, Any]], folder: Any = None) -> None:
    path = _views_meta_file(project_path, folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".views-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump({"project": project_path, "views": views}, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def list_saved_views(project_path: str | None, *, folder: Any = None) -> list[dict[str, Any]]:
    """Return the saved SQL views for a project, sorted by name."""
    resolved = _resolved_project_path(project_path)
    if not resolved:
        return []
    views = _read_views(resolved, folder)
    views.sort(key=lambda item: (str(item["name"]).casefold(), item["sql_name"]))
    return views


def save_view(
    project_path: str | None,
    *,
    name: str = "",
    sql: str = "",
    kind: str = "table",
    chart: Any = None,
    folder: Any = None,
) -> dict[str, Any]:
    """Save a SQL query as a named table view or bar chart view.

    A view points at its query: opening it runs the query again. Saving
    the same name again updates the view in place. Views belong to one
    saved project file and live in ``.pymorph_data/views``.

    A chart view stores its ``x`` label column and its ``y`` value column;
    an empty ``y`` means row count. Returns ``view`` (the saved view),
    ``created`` (true for a new view), and ``views`` (all saved views).
    """
    resolved = _resolved_project_path(project_path)
    if not resolved:
        raise StepError("Save the project file before you save a view.")
    label = str(name or "").strip()[:SAVED_NAME_MAX]
    if not label:
        raise StepError("Enter a name for the view.")
    sql_name = _slug_table_name(label)
    if not sql_name:
        raise StepError("Enter a name with letters or numbers for the view.")
    query = str(sql or "").strip()
    if not query:
        raise StepError('Enter a SQL query, such as SELECT * FROM "my_table" LIMIT 100.')
    view_kind = "chart" if str(kind or "").strip().lower() == "chart" else "table"
    chart_data = {"x": "", "y": ""}
    if view_kind == "chart":
        raw_chart = chart if isinstance(chart, dict) else {}
        x_name = str(raw_chart.get("x") or "").strip()
        y_name = str(raw_chart.get("y") or "").strip()
        if not x_name:
            raise StepError("Choose a column for the chart X axis.")
        chart_data = {"x": x_name, "y": y_name}
    views = _read_views(resolved, folder)
    existing = next((item for item in views if item["sql_name"] == sql_name), None)
    now = _now_iso()
    if existing is None:
        existing = {
            "sql_name": sql_name,
            "name": label,
            "kind": view_kind,
            "sql": query,
            "chart": chart_data,
            "created_at": now,
            "updated_at": now,
        }
        views.append(existing)
        created = True
    else:
        existing["name"] = label
        existing["kind"] = view_kind
        existing["sql"] = query
        existing["chart"] = chart_data
        existing["updated_at"] = now
        if not existing.get("created_at"):
            existing["created_at"] = now
        created = False
    try:
        _write_views(resolved, views, folder)
    except OSError as exc:
        raise StepError(f"Could not save the view: {exc}") from None
    ordered = list_saved_views(resolved, folder=folder)
    view = next(item for item in ordered if item["sql_name"] == sql_name)
    return {"view": view, "created": created, "views": ordered}


def delete_saved_view(project_path: str | None, view_name: str, *, folder: Any = None) -> dict[str, Any]:
    """Remove one saved SQL view. The query in the SQL editor stays.

    Returns ``removed`` (the view that was removed) and ``views`` (all
    remaining saved views for the project).
    """
    resolved = _resolved_project_path(project_path)
    if not resolved:
        raise StepError("The project has no saved file path, so it has no saved views.")
    key = str(view_name or "").strip()
    if not _valid_table_key(key):
        raise StepError("Choose a saved view to remove.")
    views = _read_views(resolved, folder)
    removed = next((item for item in views if item["sql_name"] == key), None)
    if removed is None:
        raise StepError(f"The saved view '{key}' was not found.")
    remaining = [item for item in views if item["sql_name"] != key]
    try:
        _write_views(resolved, remaining, folder)
    except OSError as exc:
        raise StepError(f"Could not remove the view: {exc}") from None
    return {"removed": removed, "views": list_saved_views(resolved, folder=folder)}


def _project_query_tables(
    project: dict[str, Any],
    base_dir: str,
    *,
    params: Any = None,
    project_path: str | None = None,
) -> tuple[list[dict[str, Any]], list[tuple[str, Table]]]:
    """Run the project in preview mode and return the SQL table list and tables."""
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
    return table_list, ordered


def _run_select(
    ordered: list[tuple[str, Table]], query: str, limit: int | None
) -> tuple[Table, bool, float]:
    """Run one SELECT over the given tables with DuckDB.

    ``limit`` caps the rows returned; ``None`` returns every row, as when a
    SQL result is saved to the catalog.
    """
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
            fetched = cursor.fetchall() if limit is None else cursor.fetchmany(limit + 1)
        except StepError:
            raise
        except duckdb.Error as exc:
            raise StepError(f"SQL error: {_statement_error_hint(str(exc))}") from None
        truncated = limit is not None and len(fetched) > limit
        if truncated:
            fetched = fetched[:limit]
        result = _rows_to_table(raw_columns, fetched)
        return result, truncated, round((time.perf_counter() - started) * 1000, 2)
    finally:
        try:
            db.close()
        except Exception:
            pass


def _select_project_sql(
    project: dict[str, Any],
    base_dir: str,
    query: str,
    *,
    params: Any = None,
    project_path: str | None = None,
    limit: int | None,
) -> tuple[Table, bool, float]:
    _table_list, ordered = _project_query_tables(project, base_dir, params=params, project_path=project_path)
    if not ordered:
        raise StepError("No tables are ready to query. Add a step that loads data first.")
    return _run_select(ordered, query, limit)


def _sql_ident_tokens(query: str) -> list[tuple[int, int, str]]:
    """Return (start, end, name) for each SQL identifier outside strings and comments."""
    tokens: list[tuple[int, int, str]] = []
    text = str(query or "")
    i = 0
    size = len(text)
    while i < size:
        char = text[i]
        if char == "-" and text.startswith("--", i):
            newline = text.find("\n", i + 2)
            i = size if newline == -1 else newline + 1
            continue
        if char == "/" and text.startswith("/*", i):
            close = text.find("*/", i + 2)
            i = size if close == -1 else close + 2
            continue
        if char == "'":
            i += 1
            while i < size:
                if text[i] == "'":
                    if i + 1 < size and text[i + 1] == "'":
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            continue
        if char == '"':
            start = i
            i += 1
            chars: list[str] = []
            while i < size:
                if text[i] == '"':
                    if i + 1 < size and text[i + 1] == '"':
                        chars.append('"')
                        i += 2
                        continue
                    i += 1
                    break
                chars.append(text[i])
                i += 1
            tokens.append((start, i, "".join(chars)))
            continue
        if char.isalpha() or char == "_":
            start = i
            i += 1
            while i < size and (text[i].isalnum() or text[i] in "_$"):
                i += 1
            tokens.append((start, i, text[start:i]))
            continue
        i += 1
    return tokens


def sql_tables_used(query: str, table_names: list[str]) -> list[str]:
    """Return the SQL table names from ``table_names`` that the query reads.

    Names come in order of first use. Text in string literals and comments is
    ignored, so a table name that only appears in a string does not count.
    """
    known = {str(name).casefold(): str(name) for name in table_names if str(name)}
    used: list[str] = []
    for _start, _end, ident in _sql_ident_tokens(query):
        canonical = known.get(ident.casefold())
        if canonical is not None and canonical not in used:
            used.append(canonical)
    return used


def sql_query_for_step(query: str, table_name: str) -> str:
    """Rewrite a SQL editor query for a SQL query step.

    The SQL query step reads the previous step as the table ``input``. Every
    reference to ``table_name`` outside strings and comments becomes ``input``.
    """
    target = str(table_name or "").casefold()
    text = str(query or "")
    if not target:
        return text
    parts: list[str] = []
    last = 0
    for start, end, ident in _sql_ident_tokens(text):
        if ident.casefold() == target:
            parts.append(text[last:start])
            parts.append("input")
            last = end
    parts.append(text[last:])
    return "".join(parts)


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

    An empty query returns the table list and the saved views of the project.
    Tables come from a preview run of the current project: nothing is written,
    and steps with errors are skipped. The result has at most ``max_rows`` rows
    (default 500, capped at 2000); ``truncated`` says whether more rows were
    ready. ``used_tables``
    lists the project tables the query reads, and ``step_query`` is the query
    with its table name changed to ``input`` when it reads one table only (for
    the SQL query step); otherwise ``step_query`` is empty.
    """
    if not isinstance(project, dict):
        raise StepError("The project must be an object.")
    limit = max(1, min(int(max_rows or SQL_EDITOR_MAX_ROWS), 2000))
    table_list, ordered = _project_query_tables(project, base_dir, params=params, project_path=project_path)
    query = str(sql or "").strip()
    payload: dict[str, Any] = {
        "sql": query,
        "tables": table_list,
        "views": list_saved_views(project_path),
        "columns": [],
        "rows": [],
        "returned": 0,
        "truncated": False,
        "max_rows": limit,
        "duration_ms": 0,
        "used_tables": [],
        "step_query": "",
    }
    if not query:
        return payload
    if not ordered:
        raise StepError("No tables are ready to query. Add a step that loads data first.")
    result, truncated, duration = _run_select(ordered, query, limit)
    used = sql_tables_used(query, [name for name, _table in ordered])
    step_query = sql_query_for_step(query, used[0]) if len(used) == 1 else ""
    payload.update(
        {
            "columns": list(result.columns),
            "rows": [[json_safe(value) for value in row] for row in result.rows],
            "returned": len(result.rows),
            "truncated": truncated,
            "duration_ms": duration,
            "used_tables": used,
            "step_query": step_query,
        }
    )
    return payload
