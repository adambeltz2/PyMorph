"""Recent project files.

Recent projects are kept in ``.pymorph_data/recent.json``. Missing files are
dropped from the list.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .runtime import data_dir

RECENT_LIMIT = 10


def _recent_file() -> Path:
    return data_dir() / "recent.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _valid_entries(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    entries: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        text = str(item.get("path") or "").strip()
        if not text:
            continue
        try:
            resolved = str(Path(text).expanduser().resolve())
            exists = Path(resolved).is_file()
        except OSError:
            continue
        if not exists or resolved in seen:
            continue
        seen.add(resolved)
        entries.append(
            {
                "path": resolved,
                "name": str(item.get("name") or Path(resolved).stem),
                "opened_at": str(item.get("opened_at") or ""),
            }
        )
    return entries[:RECENT_LIMIT]


def _read_entries() -> list[dict[str, str]]:
    try:
        raw = json.loads(_recent_file().read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return []
    return _valid_entries(raw)


def _write_entries(entries: list[dict[str, str]]) -> None:
    path = _recent_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".recent-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(entries, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def list_recent() -> list[dict[str, str]]:
    """Return recent project files, newest first. Missing files are skipped."""
    return _read_entries()


def record_recent(project_path, name: str = "") -> list[dict[str, str]]:
    """Add or move a project to the top of the recent list and save it."""
    text = str(project_path or "").strip()
    if not text:
        return list_recent()
    try:
        resolved = str(Path(text).expanduser().resolve())
        if not Path(resolved).is_file():
            return list_recent()
        existing = [
            item
            for item in _read_entries()
            if item["path"] != resolved and Path(item["path"]).is_file()
        ]
        entry = {
            "path": resolved,
            "name": str(name or "").strip() or Path(resolved).stem,
            "opened_at": _now_iso(),
        }
        entries = ([entry] + existing)[:RECENT_LIMIT]
        _write_entries(entries)
        return entries
    except OSError:
        return list_recent()
