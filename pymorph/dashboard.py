"""Run dashboard across saved projects.

The dashboard joins the recent projects list, run history, saved schedules,
and an optional projects folder into one summary. Each row shows the project
name, the last run and its status, and the next scheduled run. Only project
files that still exist are included. Alert targets and other schedule secrets
are left out of the summary.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .history import history_projects, load_runs
from .projects import load_project_file
from .recent import list_recent
from .scheduler import list_schedules, scheduler_status


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _resolved(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        return str(Path(text).expanduser().resolve())
    except OSError:
        return ""


def _project_name(key: str, fallback: str) -> str:
    try:
        name = str(load_project_file(key).get("name") or "").strip()
    except Exception:
        name = ""
    return name or str(fallback or "").strip() or Path(key).stem


def _last_run_summary(entries: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not entries:
        return None
    last = entries[0]
    errors: list[dict[str, Any]] = []
    for item in last.get("errors") or []:
        if not isinstance(item, dict):
            continue
        errors.append(
            {
                "step_id": item.get("step_id"),
                "name": item.get("name"),
                "error": item.get("error"),
            }
        )
    error_text = last.get("error")
    if not error_text and errors:
        error_text = errors[0].get("error")
    return {
        "at": last.get("at"),
        "ok": bool(last.get("ok")),
        "trigger": str(last.get("trigger") or "run"),
        "error": error_text,
        "step_count": int(last.get("step_count", 0) or 0),
        "ok_count": int(last.get("ok_count", 0) or 0),
        "error_count": int(last.get("error_count", 0) or 0),
        "duration_ms": float(last.get("duration_ms", 0) or 0),
        "errors": errors,
    }


def _sort_projects(projects: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Failed projects first, then scheduled projects by next run, then by name."""
    failed = [item for item in projects if item["last_status"] == "failed"]
    failed.sort(key=lambda item: item["name"].lower())
    failed.sort(key=lambda item: item.get("last_run_at") or "", reverse=True)
    scheduled = [
        item
        for item in projects
        if item["last_status"] != "failed" and item.get("next_run_at")
    ]
    scheduled.sort(key=lambda item: (item.get("next_run_at") or "", item["name"].lower()))
    others = [
        item
        for item in projects
        if item["last_status"] != "failed" and not item.get("next_run_at")
    ]
    others.sort(key=lambda item: (item["name"].lower(), item["path"]))
    return failed + scheduled + others


def dashboard_summary(
    *,
    now: datetime | None = None,
    folder: Any = None,
    folders: Iterable[Any] | None = None,
) -> dict[str, Any]:
    """Return one summary row for every saved project that still exists."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    current = current.astimezone(timezone.utc)

    paths: dict[str, str] = {}

    def add(raw_path: Any, fallback_name: str = "") -> None:
        key = _resolved(raw_path)
        if key and key not in paths:
            paths[key] = str(fallback_name or "")

    for item in list_recent():
        add(item.get("path"), str(item.get("name") or ""))
    for key in history_projects(folder):
        add(key)
    schedule_by_path: dict[str, dict[str, Any]] = {}
    for entry in list_schedules(now=current, folder=folder):
        key = _resolved(entry.get("project_path"))
        if not key:
            continue
        schedule_by_path[key] = entry
        add(key)
    for base in folders or []:
        try:
            candidates = sorted(Path(base).expanduser().glob("*.pymorph"))
        except OSError:
            continue
        for candidate in candidates:
            try:
                if candidate.is_file():
                    add(candidate)
            except OSError:
                continue

    projects: list[dict[str, Any]] = []
    for key in sorted(paths):
        try:
            if not Path(key).is_file():
                continue
        except OSError:
            continue
        history = load_runs(key, limit=1, folder=folder)
        entries = history.get("entries") or []
        last_summary = _last_run_summary(entries)
        if last_summary is None:
            last_status = "never"
        else:
            last_status = "ok" if last_summary["ok"] else "failed"
        schedule = schedule_by_path.get(key) or {}
        enabled = bool(schedule.get("enabled"))
        upcoming = schedule.get("upcoming") or []
        next_run_at = None
        if enabled:
            next_run_at = upcoming[0] if upcoming else schedule.get("next_run_at")
        projects.append(
            {
                "path": key,
                "name": _project_name(key, paths.get(key, "")),
                "last_status": last_status,
                "last_run_at": last_summary.get("at") if last_summary else None,
                "last_run": last_summary,
                "total_runs": int(history.get("total", 0) or 0),
                "schedule_enabled": enabled,
                "schedule_mode": str(schedule.get("schedule_mode") or "interval") if enabled else "",
                "next_run_at": next_run_at,
                "last_scheduled_run_at": schedule.get("last_run_at") if schedule else None,
            }
        )
    ordered = _sort_projects(projects)
    counts = {
        "projects": len(ordered),
        "ok": sum(1 for item in ordered if item["last_status"] == "ok"),
        "failed": sum(1 for item in ordered if item["last_status"] == "failed"),
        "never": sum(1 for item in ordered if item["last_status"] == "never"),
        "scheduled": sum(1 for item in ordered if item["schedule_enabled"]),
    }
    return {
        "projects": ordered,
        "counts": counts,
        "scheduler": scheduler_status(folder=folder),
        "generated_at": _iso(current),
    }
