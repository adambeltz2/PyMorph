"""Project file backups.

Before a saved project file is replaced, the previous copy is kept in a
``.pymorph_backups`` folder next to the project file. Only the newest few
backups for each project are kept.
"""

from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .redact import MASK, is_secret_key, mask_secrets
from .table import ProjectError

BACKUP_DIR_NAME = ".pymorph_backups"
DEFAULT_KEEP = 5
_STAMP_RE = re.compile(r"^(\d{8}-\d{6}-\d{6})(?:-(\d+))?$")


def _target(project_path) -> Path:
    return Path(project_path).expanduser().resolve()


def _backup_dir(project_path) -> Path:
    return _target(project_path).parent / BACKUP_DIR_NAME


def _backup_parts(target: Path) -> tuple[str, str]:
    return f"{target.stem}.", f"{target.suffix}.bak"


def _backup_files(project_path) -> list[Path]:
    target = _target(project_path)
    folder = _backup_dir(target)
    if not folder.is_dir():
        return []
    prefix, suffix = _backup_parts(target)
    found: list[tuple[tuple[str, int], Path]] = []
    try:
        for item in folder.iterdir():
            name = item.name
            if not item.is_file() or not name.startswith(prefix) or not name.endswith(suffix):
                continue
            middle = name[len(prefix) : len(name) - len(suffix)]
            match = _STAMP_RE.match(middle)
            if match:
                # A "-2" backup made in the same stamp tick is newer than the plain name.
                found.append(((match.group(1), int(match.group(2) or 1)), item))
    except OSError:
        return []
    found.sort(key=lambda entry: entry[0], reverse=True)
    return [item for _, item in found]


def make_backup(project_path, *, keep: int = DEFAULT_KEEP, previous_text: str | None = None) -> Path | None:
    """Copy the existing project file into its backup folder.

    Returns the new backup path, or None when the file is missing, unchanged,
    or the backup could not be written. A failed backup never blocks a save.
    """
    target = _target(project_path)
    try:
        if not target.is_file():
            return None
        if isinstance(previous_text, str) and target.read_text(encoding="utf-8") == previous_text:
            return None
        folder = _backup_dir(target)
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        candidate = folder / f"{target.stem}.{stamp}{target.suffix}.bak"
        counter = 2
        while candidate.exists():
            candidate = folder / f"{target.stem}.{stamp}-{counter}{target.suffix}.bak"
            counter += 1
        shutil.copyfile(target, candidate)
    except OSError:
        return None
    try:
        keep_count = max(1, int(keep))
    except (TypeError, ValueError):
        keep_count = DEFAULT_KEEP
    for old in _backup_files(target)[keep_count:]:
        try:
            old.unlink()
        except OSError:
            pass
    return candidate


def list_backups(project_path) -> list[dict]:
    """Return backups for this project, newest first."""
    entries: list[dict] = []
    for item in _backup_files(project_path):
        try:
            stat = item.stat()
        except OSError:
            continue
        created = (
            datetime.fromtimestamp(stat.st_mtime, timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z")
        )
        entries.append({"name": item.name, "created_at": created, "size": stat.st_size})
    return entries


def _checked_backup(project_path, backup_name) -> Path:
    """Return a backup path after name and existence checks."""
    name = str(backup_name or "").strip()
    if not name or "/" in name or "\\" in name or name in (".", "..") or Path(name).name != name:
        raise ProjectError("Choose a backup file from the project's backup folder.")
    target = _target(project_path)
    folder = _backup_dir(target)
    candidate = folder / name
    try:
        if not candidate.is_file() or candidate.resolve().parent != folder.resolve():
            raise ProjectError("That backup file was not found.")
    except OSError:
        raise ProjectError("That backup file was not found.") from None
    return candidate


def restore_backup(project_path, backup_name) -> Path:
    """Copy one backup over the project file and return the project path."""
    candidate = _checked_backup(project_path, backup_name)
    target = _target(project_path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(candidate, target)
    except OSError as exc:
        raise ProjectError(f"Could not restore the backup: {exc.strerror or exc}") from None
    return target


def read_backup(project_path, backup_name) -> dict:
    """Read one backup file and return the normalized project object."""
    candidate = _checked_backup(project_path, backup_name)
    try:
        raw = json.loads(candidate.read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise ProjectError(f"Could not read the backup: {exc.strerror or exc}") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ProjectError("The backup file is not a valid project file.") from None
    from .projects import normalize_project

    return normalize_project(raw)


# ---------------------------------------------------------------------------
# Compare a saved backup with the current project


def _masked_field(key: Any, value: Any) -> Any:
    if is_secret_key(key):
        return MASK
    return mask_secrets(value)


def _field_changes(before: dict[str, Any], after: dict[str, Any]) -> list[dict[str, Any]]:
    """Field-level changes between two dicts, with secret values masked."""
    keys = list(dict.fromkeys([*before.keys(), *after.keys()]))
    changes: list[dict[str, Any]] = []
    for key in keys:
        in_before = key in before
        in_after = key in after
        if in_before and in_after and before[key] == after[key]:
            continue
        entry: dict[str, Any] = {"field": str(key)}
        if in_before:
            entry["before"] = _masked_field(key, before[key])
        if in_after:
            entry["after"] = _masked_field(key, after[key])
        changes.append(entry)
    return changes


def _items_by_key(items: Any, key: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    if not isinstance(items, list):
        return result
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            continue
        value = str(item.get(key) or "").strip()
        if not value:
            value = f"#{index}"
        result.setdefault(value, item)
    return result


def _keyed_diff(
    before_items: Any,
    after_items: Any,
    key: str,
    *,
    brief_fields: tuple[str, ...] = (),
) -> dict[str, Any]:
    before = _items_by_key(before_items, key)
    after = _items_by_key(after_items, key)
    added: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []
    changed: list[dict[str, Any]] = []

    def brief(item: dict[str, Any], item_key: str) -> dict[str, Any]:
        entry = {key: mask_secrets(item_key)}
        for field in brief_fields:
            if field in item:
                entry[field] = mask_secrets(item[field])
        return entry

    for item_key, item in after.items():
        if item_key not in before:
            added.append(brief(item, item_key))
    for item_key, item in before.items():
        if item_key not in after:
            removed.append(brief(item, item_key))
    for item_key, item in after.items():
        if item_key not in before:
            continue
        changes = _field_changes(before[item_key], item)
        if changes:
            entry = brief(item, item_key)
            entry["changes"] = changes
            changed.append(entry)
    return {"added": added, "removed": removed, "changed": changed}


def _step_changes(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Field and config changes for one step, with secrets masked."""
    fields: list[dict[str, Any]] = []
    for field, default in (("name", ""), ("disabled", False)):
        left = before.get(field, default)
        right = after.get(field, default)
        if left != right:
            fields.append({"field": field, "before": mask_secrets(left), "after": mask_secrets(right)})
    before_config = before.get("config") if isinstance(before.get("config"), dict) else {}
    after_config = after.get("config") if isinstance(after.get("config"), dict) else {}
    config_changes: list[dict[str, Any]] = []
    keys = list(dict.fromkeys([*before_config.keys(), *after_config.keys()]))
    for key in keys:
        in_before = key in before_config
        in_after = key in after_config
        if in_before and in_after and before_config[key] == after_config[key]:
            continue
        entry: dict[str, Any] = {"key": str(key)}
        if in_before:
            entry["before"] = _masked_field(key, before_config[key])
        if in_after:
            entry["after"] = _masked_field(key, after_config[key])
        config_changes.append(entry)
    return {"fields": fields, "config": config_changes}


def diff_projects(before: Any, after: Any) -> dict[str, Any]:
    """Describe changes from one project object to another. Secrets are masked."""
    before = before if isinstance(before, dict) else {}
    after = after if isinstance(after, dict) else {}
    scalar_changes: dict[str, Any] = {}
    for field in ("name", "description"):
        left = before.get(field, "")
        right = after.get(field, "")
        if left != right:
            scalar_changes[field] = {"before": mask_secrets(left), "after": mask_secrets(right)}

    before_steps = [item for item in (before.get("steps") or []) if isinstance(item, dict)]
    after_steps = [item for item in (after.get("steps") or []) if isinstance(item, dict)]
    before_map = {str(item.get("id") or f"#{i}"): item for i, item in enumerate(before_steps, start=1)}
    after_map = {str(item.get("id") or f"#{i}"): item for i, item in enumerate(after_steps, start=1)}
    steps_added: list[dict[str, Any]] = []
    steps_removed: list[dict[str, Any]] = []
    steps_changed: list[dict[str, Any]] = []

    def step_brief(step_id: str, step: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": mask_secrets(step_id),
            "name": mask_secrets(str(step.get("name") or "")),
            "type": str(step.get("type") or ""),
        }

    for step_id, step in after_map.items():
        if step_id not in before_map:
            steps_added.append(step_brief(step_id, step))
    for step_id, step in before_map.items():
        if step_id not in after_map:
            steps_removed.append(step_brief(step_id, step))
    for step_id, step in after_map.items():
        if step_id not in before_map:
            continue
        changes = _step_changes(before_map[step_id], step)
        if changes["fields"] or changes["config"]:
            steps_changed.append({**step_brief(step_id, step), **changes})
    common_before = [step_id for step_id in before_map if step_id in after_map]
    common_after = [step_id for step_id in after_map if step_id in before_map]
    steps_order_changed = common_before != common_after
    steps_diff = {
        "added": steps_added,
        "removed": steps_removed,
        "changed": steps_changed,
        "order_changed": steps_order_changed,
    }

    params_diff = _keyed_diff(before.get("params"), after.get("params"), "name")
    connections_diff = _keyed_diff(
        before.get("connections"), after.get("connections"), "id", brief_fields=("name", "kind")
    )
    api_diff = _keyed_diff(
        before.get("api_connections"), after.get("api_connections"), "id", brief_fields=("name",)
    )
    groups_diff = _keyed_diff(before.get("groups"), after.get("groups"), "id", brief_fields=("name",))
    notes_diff = _keyed_diff(before.get("notes"), after.get("notes"), "id")

    identical = not (
        scalar_changes
        or steps_added
        or steps_removed
        or steps_changed
        or steps_order_changed
        or any(params_diff[key] for key in ("added", "removed", "changed"))
        or any(connections_diff[key] for key in ("added", "removed", "changed"))
        or any(api_diff[key] for key in ("added", "removed", "changed"))
        or any(groups_diff[key] for key in ("added", "removed", "changed"))
        or any(notes_diff[key] for key in ("added", "removed", "changed"))
    )
    return {
        "identical": identical,
        "name": scalar_changes.get("name"),
        "description": scalar_changes.get("description"),
        "params": params_diff,
        "connections": connections_diff,
        "api_connections": api_diff,
        "steps": steps_diff,
        "groups": groups_diff,
        "notes": notes_diff,
        "summary": {
            "steps_added": len(steps_added),
            "steps_removed": len(steps_removed),
            "steps_changed": len(steps_changed),
            "connections_changed": len(connections_diff["added"])
            + len(connections_diff["removed"])
            + len(connections_diff["changed"]),
            "api_connections_changed": len(api_diff["added"])
            + len(api_diff["removed"])
            + len(api_diff["changed"]),
        },
    }


def compare_backup(project_path, backup_name, current=None) -> dict:
    """Compare one saved backup with the current project. Secrets stay masked."""
    candidate = _checked_backup(project_path, backup_name)
    backup_project = read_backup(project_path, backup_name)
    from .projects import load_project_file, normalize_project

    if current is None:
        current_project = load_project_file(str(_target(project_path)))
    elif isinstance(current, dict):
        current_project = normalize_project(current)
    else:
        raise ProjectError("The current project must be a project object.")
    diff = diff_projects(backup_project, current_project)
    try:
        size = candidate.stat().st_size
    except OSError:
        size = 0
    entries = [entry for entry in list_backups(project_path) if entry["name"] == candidate.name]
    backup_info = entries[0] if entries else {"name": candidate.name, "created_at": None, "size": size}
    target = _target(project_path)
    return {
        "backup": backup_info,
        "current": {"path": str(target), "name": current_project.get("name") or target.stem},
        "diff": diff,
        "identical": bool(diff.get("identical")),
    }