"""Run history for PyMorph Studio.

Each finished Run is saved with its time, trigger, step counts, duration, and
exported items. History is kept in ``.pymorph_data/runs.json`` and is keyed by
the absolute project file path. The newest entry is first.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .runtime import data_dir

HISTORY_LIMIT = 50
DEFAULT_QUERY_LIMIT = 20


def _project_key(project_path: str) -> str:
    text = str(project_path or "").strip()
    if not text:
        return ""
    return str(Path(text).expanduser().resolve())


def _history_file(folder: Any = None) -> Path:
    return Path(folder or data_dir()) / "runs.json"


def _read_all(folder: Any = None) -> dict[str, list[dict[str, Any]]]:
    path = _history_file(folder)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {
        str(key): [item for item in value if isinstance(item, dict)]
        for key, value in raw.items()
        if isinstance(value, list)
    }


def _write_all(data: dict[str, list[dict[str, Any]]], folder: Any = None) -> None:
    path = _history_file(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".runs-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def make_entry(
    result: dict[str, Any] | None,
    *,
    trigger: str = "run",
    params: dict[str, str] | None = None,
    error: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build one history entry from a run result or a load error."""
    entry: dict[str, Any] = {
        "at": _now_iso(),
        "trigger": trigger if trigger in ("run", "cli", "schedule") else "run",
        "ok": False,
        "step_count": 0,
        "ok_count": 0,
        "error_count": 0,
        "duration_ms": 0,
        "exported": [],
        "errors": [],
        "params": {str(key): str(value) for key, value in (params or {}).items()},
        "error": None,
    }
    if error:
        entry["error"] = str(error)
    if isinstance(result, dict):
        entry["ok"] = bool(result.get("ok"))
        entry["step_count"] = int(result.get("step_count", 0) or 0)
        entry["ok_count"] = int(result.get("ok_count", 0) or 0)
        entry["error_count"] = int(result.get("error_count", 0) or 0)
        entry["duration_ms"] = round(float(result.get("duration_ms", 0) or 0), 2)
        entry["exported"] = [
            {
                "step_id": item.get("step_id"),
                "kind": item.get("kind"),
                "path": item.get("path"),
                "target": item.get("target"),
                "rows": int(item.get("rows", 0) or 0),
            }
            for item in (result.get("exported") or [])
            if isinstance(item, dict)
        ]
        entry["errors"] = [
            {
                "step_id": item.get("id"),
                "name": item.get("name"),
                "error": item.get("error"),
            }
            for item in (result.get("results") or [])
            if isinstance(item, dict) and item.get("status") == "error"
        ]
    if isinstance(extra, dict):
        for key, value in extra.items():
            entry[str(key)] = value
    return entry


def record_run(
    project_path: str,
    result: dict[str, Any] | None = None,
    *,
    trigger: str = "run",
    params: dict[str, str] | None = None,
    error: str | None = None,
    folder: Any = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Add a run to the history. Returns the entry, or None when not saved."""
    key = _project_key(project_path)
    if not key:
        return None
    entry = make_entry(result, trigger=trigger, params=params, error=error, extra=extra)
    try:
        data = _read_all(folder)
        entries = [entry] + data.get(key, [])
        data[key] = entries[:HISTORY_LIMIT]
        _write_all(data, folder)
    except OSError:
        return None
    return entry


def history_projects(folder: Any = None) -> list[str]:
    """Return the project keys that have at least one saved run."""
    return sorted(str(key) for key, entries in _read_all(folder).items() if entries)


def load_runs(
    project_path: str, *, limit: int = DEFAULT_QUERY_LIMIT, folder: Any = None
) -> dict[str, Any]:
    """Return the newest runs for one project plus the stored total."""
    key = _project_key(project_path)
    if not key:
        return {"entries": [], "total": 0}
    entries = _read_all(folder).get(key, [])
    limit = max(1, min(int(limit or DEFAULT_QUERY_LIMIT), HISTORY_LIMIT))
    return {"entries": entries[:limit], "total": len(entries)}
