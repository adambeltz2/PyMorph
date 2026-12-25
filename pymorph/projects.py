"""Project file format. Projects are stored as readable JSON in .pymorph files."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .apis import clean_api_connection
from .backups import make_backup
from .databases import clean_connection
from .params import clean_params
from .table import ProjectError

PROJECT_VERSION = 1
PROJECT_SUFFIX = ".pymorph"

DEFAULT_STEP_NAMES = {
    "source": "Load file",
    "database": "Load from database",
    "api": "Load from API",
    "filter": "Filter rows",
    "select": "Choose columns",
    "rename": "Rename columns",
    "derive": "Add column",
    "sql": "SQL query",
    "sort": "Sort rows",
    "aggregate": "Summarize",
    "pivot": "Pivot columns",
    "unpivot": "Unpivot columns",
    "split": "Split column",
    "merge": "Merge columns",
    "date": "Format dates",
    "top_n": "Top N rows",
    "check": "Check data",
    "join": "Join tables",
    "union": "Append rows",
    "dedupe": "Remove duplicates",
    "export": "Export file",
    "db_export": "Export to database",
    "api_export": "Send to API",
    "date_math": "Date math",
    "regex_extract": "Regex extract",
    "fill_empty": "Fill empty values",
    "rank": "Rank and row number",
    "running_total": "Running total",
    "clean_text": "Clean text",
    "plugin": "Plugin step",
}


def new_project(name: str = "Untitled project") -> dict[str, Any]:
    return {
        "version": PROJECT_VERSION,
        "name": str(name or "Untitled project").strip() or "Untitled project",
        "description": "",
        "params": [],
        "connections": [],
        "api_connections": [],
        "steps": [],
        "groups": [],
        "notes": [],
    }


def _unique_id(base: str, used: set[str]) -> str:
    candidate = base
    counter = 2
    while candidate in used:
        candidate = f"{base}_{counter}"
        counter += 1
    used.add(candidate)
    return candidate


def normalize_project(raw: Any) -> dict[str, Any]:
    """Validate a project object and fill in safe defaults."""
    if not isinstance(raw, dict):
        raise ProjectError("This is not a PyMorph project file.")
    name = str(raw.get("name") or "Untitled project").strip() or "Untitled project"
    description = str(raw.get("description") or "")
    params = clean_params(raw.get("params"))
    raw_steps = raw.get("steps", [])
    if raw_steps is None:
        raw_steps = []
    if not isinstance(raw_steps, list):
        raise ProjectError("The project's 'steps' value must be a list.")
    raw_connections = raw.get("connections", [])
    if raw_connections is None:
        raw_connections = []
    if not isinstance(raw_connections, list):
        raise ProjectError("The project's 'connections' value must be a list.")
    used_connections: set[str] = set()
    connections: list[dict[str, Any]] = []
    for index, raw_connection in enumerate(raw_connections):
        if not isinstance(raw_connection, dict):
            raise ProjectError(f"Connection {index + 1} is not a valid connection object.")
        connection = clean_connection(raw_connection)
        requested_id = str(raw_connection.get("id") or "").strip()
        if requested_id and requested_id not in used_connections:
            connection["id"] = requested_id
            used_connections.add(requested_id)
        else:
            connection["id"] = _unique_id(f"conn_{index + 1}", used_connections)
        connections.append(connection)
    raw_api_connections = raw.get("api_connections", [])
    if raw_api_connections is None:
        raw_api_connections = []
    if not isinstance(raw_api_connections, list):
        raise ProjectError("The project's 'api_connections' value must be a list.")
    used_api_connections: set[str] = set()
    api_connections: list[dict[str, Any]] = []
    for index, raw_api_connection in enumerate(raw_api_connections):
        if not isinstance(raw_api_connection, dict):
            raise ProjectError(f"API connection {index + 1} is not a valid API connection object.")
        api_connection = clean_api_connection(raw_api_connection)
        requested_id = str(raw_api_connection.get("id") or "").strip()
        if requested_id and requested_id not in used_api_connections:
            api_connection["id"] = requested_id
            used_api_connections.add(requested_id)
        else:
            api_connection["id"] = _unique_id(f"api_conn_{index + 1}", used_api_connections)
        api_connections.append(api_connection)
    used: set[str] = set()
    steps: list[dict[str, Any]] = []
    for index, raw_step in enumerate(raw_steps):
        if not isinstance(raw_step, dict):
            raise ProjectError(f"Step {index + 1} is not a valid step object.")
        step_type = str(raw_step.get("type") or "").strip()
        if not step_type:
            raise ProjectError(f"Step {index + 1} has no type.")
        requested_id = str(raw_step.get("id") or "").strip()
        if requested_id and requested_id not in used:
            step_id = requested_id
            used.add(step_id)
        else:
            step_id = _unique_id(f"step_{index + 1}", used)
        default_name = DEFAULT_STEP_NAMES.get(step_type, step_type.replace("_", " ").title())
        step_name = str(raw_step.get("name") or "").strip() or default_name
        config = raw_step.get("config")
        if not isinstance(config, dict):
            config = {}
        clean_step: dict[str, Any] = {"id": step_id, "type": step_type, "name": step_name, "config": config}
        if raw_step.get("disabled") is True:
            clean_step["disabled"] = True
        steps.append(clean_step)

    step_ids = [step["id"] for step in steps]
    raw_groups = raw.get("groups", [])
    if raw_groups is None:
        raw_groups = []
    if not isinstance(raw_groups, list):
        raise ProjectError("The project's 'groups' value must be a list.")
    used_groups: set[str] = set()
    groups: list[dict[str, Any]] = []
    for index, raw_group in enumerate(raw_groups):
        if not isinstance(raw_group, dict):
            continue
        group_id = str(raw_group.get("id") or "").strip()
        if not group_id or group_id in used_groups:
            group_id = _unique_id(f"group_{index + 1}", used_groups)
        else:
            used_groups.add(group_id)
        raw_members = raw_group.get("step_ids")
        members: list[str] = []
        if isinstance(raw_members, list):
            for item in raw_members:
                member = str(item or "").strip()
                if member in step_ids and member not in members:
                    members.append(member)
        groups.append(
            {
                "id": group_id,
                "name": str(raw_group.get("name") or "Group").strip() or "Group",
                "color": str(raw_group.get("color") or "#3b82f6").strip() or "#3b82f6",
                "step_ids": members,
                "collapsed": bool(raw_group.get("collapsed", False)),
            }
        )
    raw_notes = raw.get("notes", [])
    if raw_notes is None:
        raw_notes = []
    if not isinstance(raw_notes, list):
        raise ProjectError("The project's 'notes' value must be a list.")
    used_notes: set[str] = set()
    notes: list[dict[str, Any]] = []
    for index, raw_note in enumerate(raw_notes):
        if not isinstance(raw_note, dict):
            continue
        note_id = str(raw_note.get("id") or "").strip()
        if not note_id or note_id in used_notes:
            note_id = _unique_id(f"note_{index + 1}", used_notes)
        else:
            used_notes.add(note_id)
        notes.append({"id": note_id, "text": str(raw_note.get("text") or "")})
    return {
        "version": PROJECT_VERSION,
        "name": name,
        "description": description,
        "params": params,
        "connections": connections,
        "api_connections": api_connections,
        "steps": steps,
        "groups": groups,
        "notes": notes,
    }


def load_project_file(path: str) -> dict[str, Any]:
    target = Path(os.path.expanduser(path))
    if not target.exists():
        raise ProjectError(f"Project file not found: {target}")
    if target.is_dir():
        raise ProjectError(f"'{target}' is a folder, not a project file.")
    try:
        text = target.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ProjectError(f"Could not read the project file: {exc.strerror or exc}") from None
    except UnicodeDecodeError:
        raise ProjectError("The project file is not valid UTF-8 text.") from None
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProjectError(f"This is not a valid project file (line {exc.lineno}, column {exc.colno}: {exc.msg}).") from None
    return normalize_project(raw)


def save_project_file(project: dict[str, Any], path: str) -> tuple[dict[str, Any], str]:
    """Write a project atomically. Returns (normalized project, saved path)."""
    raw_path = str(path or "").strip()
    if not raw_path:
        raise ProjectError("Choose a file name for the project.")
    target = Path(os.path.expanduser(raw_path))
    if target.suffix == "":
        target = target.with_suffix(PROJECT_SUFFIX)
    if target.exists() and target.is_dir():
        raise ProjectError("The project path is a folder. Enter a file name.")
    clean = normalize_project(project)
    new_text = json.dumps(clean, ensure_ascii=False, indent=2) + "\n"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            make_backup(target, previous_text=new_text)
        fd, tmp_name = tempfile.mkstemp(prefix=".pymorph-", suffix=".tmp", dir=str(target.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(new_text)
            try:
                os.chmod(tmp_name, 0o644)
            except OSError:
                pass
            os.replace(tmp_name, target)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
    except OSError as exc:
        raise ProjectError(f"Could not save the project: {exc.strerror or exc}") from None
    return clean, str(target)
