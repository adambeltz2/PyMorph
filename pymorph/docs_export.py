"""Export a project's workflow as readable Markdown documentation.

The document lists the project description, parameters, connections (without
secrets), steps with their settings, groups, notes, and references between
steps. Output is deterministic: the same project always gives the same text.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .projects import DEFAULT_STEP_NAMES
from .redact import MASK, is_secret_key, mask_secrets, redact_text
from .table import ProjectError

_STEP_REF_KEYS = ("right_step", "other_step")
_MAX_VALUE_LENGTH = 160


def _cell(value: Any) -> str:
    text = redact_text("" if value is None else str(value))
    text = text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    return text.replace("|", "\\|").strip()


def _inline_code(text: str) -> str:
    value = str(text)
    if "`" in value:
        return f"`` {value} ``"
    return f"`{value}`"


def _type_label(step: dict[str, Any]) -> str:
    step_type = str(step.get("type") or "").strip()
    return DEFAULT_STEP_NAMES.get(step_type, step_type.replace("_", " ").title() or "Step")


def _format_value(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        text = redact_text(value).replace("\r\n", "\n").replace("\r", "\n").strip()
        if not text:
            return None
        if len(text) > _MAX_VALUE_LENGTH:
            text = text[: _MAX_VALUE_LENGTH - 3] + "..."
        return text
    if isinstance(value, list):
        parts = [_format_value(item) for item in value]
        shown = [part for part in parts if part is not None]
        return ", ".join(shown) if shown else None
    if isinstance(value, dict):
        if not value:
            return None
        text = json.dumps(mask_secrets(value), ensure_ascii=False, sort_keys=True)
        if len(text) > _MAX_VALUE_LENGTH:
            text = text[: _MAX_VALUE_LENGTH - 3] + "..."
        return text
    return str(value)


def _format_setting(key: str, value: Any) -> str | None:
    if is_secret_key(key):
        if value is None or value == "":
            return None
        return _inline_code(MASK)
    formatted = _format_value(value)
    if formatted is None:
        return None
    return _inline_code(formatted)


def _connection_target(connection: dict[str, Any]) -> str:
    kind = str(connection.get("kind") or "").lower()
    if kind in ("sqlite", "duckdb"):
        return str(connection.get("path") or "").strip()
    if kind in ("postgres", "mysql", "sqlserver"):
        host = str(connection.get("host") or "").strip()
        port = str(connection.get("port") or "").strip()
        database = str(connection.get("database") or "").strip()
        server = f"{host}:{port}" if host and port else host
        if server and database:
            return f"{server} / {database}"
        return server or database
    return ""


def workflow_markdown(project, base_dir=None) -> str:
    """Return a Markdown document that describes the project workflow."""
    if not isinstance(project, dict):
        raise ProjectError("The project must be an object.")
    name = redact_text(str(project.get("name") or "Untitled project").strip() or "Untitled project")
    description = redact_text(str(project.get("description") or "").strip())
    lines: list[str] = [f"# {name}", ""]
    if description:
        lines.extend([description, ""])

    # Parameters
    lines.extend(["## Parameters", ""])
    params = [item for item in (project.get("params") or []) if isinstance(item, dict)]
    if params:
        lines.append("| Name | Default | Description |")
        lines.append("| --- | --- | --- |")
        for item in params:
            lines.append(
                f"| {_cell(item.get('name'))} | {_cell(item.get('default'))} | {_cell(item.get('description'))} |"
            )
    else:
        lines.append("No parameters are defined.")
    lines.append("")

    # Database connections
    lines.extend(["## Database connections", ""])
    connections = [item for item in (project.get("connections") or []) if isinstance(item, dict)]
    if connections:
        lines.append("| Name | Type | Target |")
        lines.append("| --- | --- | --- |")
        for item in connections:
            kind = str(item.get("kind") or "").lower()
            lines.append(
                f"| {_cell(item.get('name') or item.get('id'))} | {_cell(kind or 'database')} | {_cell(_connection_target(item))} |"
            )
    else:
        lines.append("No database connections.")
    lines.append("")

    # API connections
    lines.extend(["## API connections", ""])
    api_connections = [item for item in (project.get("api_connections") or []) if isinstance(item, dict)]
    if api_connections:
        show_provider = any(str(item.get("provider") or "rest") != "rest" for item in api_connections)
        lines.append("| Name | Base URL | Auth |" + (" Provider |" if show_provider else ""))
        lines.append("| --- | --- | --- |" + (" --- |" if show_provider else ""))
        for item in api_connections:
            row = (
                f"| {_cell(item.get('name') or item.get('id'))} | {_cell(item.get('base_url'))} "
                f"| {_cell(item.get('auth_type') or 'none')} |"
            )
            if show_provider:
                row += f" {_cell(item.get('provider') or 'rest')} |"
            lines.append(row)
    else:
        lines.append("No API connections.")
    lines.append("")

    # Groups and notes for quick lookup
    groups = [item for item in (project.get("groups") or []) if isinstance(item, dict)]
    steps = [item for item in (project.get("steps") or []) if isinstance(item, dict)]
    step_names = {
        str(step.get("id") or ""): str(step.get("name") or _type_label(step))
        for step in steps
        if step.get("id")
    }
    group_by_step: dict[str, str] = {}
    for group in groups:
        group_name = str(group.get("name") or "Group")
        for member in group.get("step_ids") or []:
            group_by_step.setdefault(str(member), group_name)

    # Steps
    lines.extend(["## Steps", ""])
    if not steps:
        lines.append("No steps are defined.")
        lines.append("")
    for number, step in enumerate(steps, start=1):
        step_id = str(step.get("id") or "")
        title = str(step.get("name") or _type_label(step)).strip() or _type_label(step)
        lines.extend([f"### {number}. {title}", ""])
        lines.append(f"- **Type:** {_type_label(step)}")
        lines.append(f"- **State:** {'Off' if step.get('disabled') is True else 'On'}")
        group_name = group_by_step.get(step_id)
        if group_name:
            lines.append(f"- **Group:** {group_name}")
        config = step.get("config") if isinstance(step.get("config"), dict) else {}
        references: list[str] = []
        for key in _STEP_REF_KEYS:
            referenced = str(config.get(key) or "").strip()
            if referenced:
                label = step_names.get(referenced, referenced)
                entry = f"{label} ({referenced})" if referenced in step_names else referenced
                if entry not in references:
                    references.append(entry)
        if references:
            lines.append(f"- **Uses data from:** {', '.join(references)}")
        settings: list[str] = []
        for key, value in config.items():
            if not isinstance(key, str) or not key:
                continue
            formatted = _format_setting(key, value)
            if formatted is None:
                continue
            settings.append(f"  - {_inline_code(key)}: {formatted}")
        if settings:
            lines.append("- **Settings:**")
            lines.extend(settings)
        lines.append("")

    # Groups
    if groups:
        lines.extend(["## Workflow groups", "", "| Group | Steps |", "| --- | --- |"])
        for group in groups:
            members = [step_names.get(str(member), str(member)) for member in (group.get("step_ids") or [])]
            lines.append(f"| {_cell(group.get('name'))} | {_cell(', '.join(members))} |")
        lines.append("")

    # Canvas notes
    notes = [redact_text(str(item.get("text") or "")).strip() for item in (project.get("notes") or []) if isinstance(item, dict)]
    notes = [text for text in notes if text]
    if notes:
        lines.extend(["## Canvas notes", ""])
        for text in notes:
            lines.append(f"- {text.replace(chr(10), ' ')}")
        lines.append("")

    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines) + "\n"


def _safe_file_stem(text: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", str(text or "").strip()).strip(".-_")
    return stem or "workflow"


def export_workflow_docs(project, base_dir, out_path=None, *, project_name=None) -> Path:
    """Write workflow Markdown and return the file path.

    The default file is ``<base_dir>/<stem>-workflow.md`` where the stem comes
    from ``project_name`` or the project name. A relative ``out_path`` is
    resolved against ``base_dir``.
    """
    if not isinstance(project, dict):
        raise ProjectError("The project must be an object.")
    raw_base = str(base_dir or "").strip()
    if not raw_base:
        raise ProjectError("Choose a folder for the workflow document.")
    base = Path(raw_base).expanduser()
    name = str(project_name or project.get("name") or "workflow").strip() or "workflow"
    default_name = f"{_safe_file_stem(name)}-workflow.md"
    if out_path is None or not str(out_path).strip():
        target = base / default_name
    else:
        target = Path(str(out_path)).expanduser()
        if target.exists() and target.is_dir():
            target = target / default_name
        elif not target.is_absolute():
            target = base / target
        if target.suffix == "":
            target = target.with_suffix(".md")
    text = workflow_markdown(project, base_dir)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
    except OSError as exc:
        raise ProjectError(f"Could not write the workflow document: {exc.strerror or exc}") from None
    return target
