"""Local HTTP server for PyMorph Studio.

It serves the browser interface and a small JSON API. All data work happens in
Python; the browser is only the view layer.
"""

from __future__ import annotations

import json
import mimetypes
import os
import sys
import threading
import time
import traceback
import zipfile
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from . import __version__
from .apis import (
    api_provider,
    clean_api_connection,
    fetch_api_table,
    list_bigquery_datasets,
    list_bigquery_tables,
    list_google_sheet_tabs,
    sample_request_config,
    test_api_connection,
)
from .backups import compare_backup, list_backups, restore_backup
from .bundles import export_project_bundle, import_project_bundle
from .catalog import (
    build_catalog,
    catalog_across_projects,
    delete_saved_catalog,
    delete_saved_view,
    run_catalog_sql,
    save_catalog_table,
    save_view,
)
from .dashboard import dashboard_summary
from .databases import list_connection_tables, test_connection
from .diff import diff_tables
from .docs_export import export_workflow_docs
from .expressions import ExpressionError, compile_expression
from .history import load_runs, record_run
from .locks import LockBusy, acquire_project_lock
from .project_env import read_project_env, write_project_env
from .projects import DEFAULT_STEP_NAMES, load_project_file, new_project, save_project_file
from .recent import list_recent, record_recent
from .runner import run_project
from .scheduler import SchedulerThread, get_schedule, scheduler_status, send_test_alert, set_schedule
from .secrets import backend_name, delete_secret, describe_secrets, set_secret
from .shared import delete_shared_connection, list_shared_connections, save_shared_connection
from .sources import DATA_EXTENSIONS
from .table import MorphError


def _find_app_root() -> Path:
    """Find the folder that holds static/ and examples/.

    Source checkouts use the repo folder. Installed packages use
    <prefix>/share/pymorph. PYMORPH_HOME overrides both.
    """
    candidates: list[Path] = []
    env_home = os.environ.get("PYMORPH_HOME", "").strip()
    if env_home:
        candidates.append(Path(env_home).expanduser())
    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        candidates.append(Path(meipass))
    candidates.append(Path(__file__).resolve().parent.parent)
    candidates.append(Path(sys.prefix) / "share" / "pymorph")
    candidates.append(Path.cwd())
    for candidate in candidates:
        try:
            if (candidate / "static" / "index.html").is_file():
                return candidate.resolve()
        except OSError:
            continue
    return Path(__file__).resolve().parent.parent


APP_ROOT = _find_app_root()
STATIC_DIR = APP_ROOT / "static"
DEMO_RELATIVE_PATH = "examples/regional_sales.pymorph"
MAX_JSON_BODY = 20 * 1024 * 1024
MAX_UPLOAD_BYTES = 100 * 1024 * 1024
UPLOAD_EXTENSIONS = set(DATA_EXTENSIONS)

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".json": "application/json; charset=utf-8",
}


class HttpError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def _resolve_app_path(value: str) -> str:
    raw = os.path.expandvars(os.path.expanduser(str(value).strip()))
    if not os.path.isabs(raw):
        raw = os.path.join(str(APP_ROOT), raw)
    return os.path.normpath(os.path.abspath(raw))


def _display_app_path(path: str) -> str:
    absolute = Path(path).resolve()
    try:
        rel = absolute.relative_to(APP_ROOT.resolve())
        return rel.as_posix()
    except ValueError:
        return absolute.as_posix()


def _relative_to_base(path: Path, base_dir: str | None) -> str | None:
    if not base_dir:
        return None
    try:
        base = Path(base_dir).resolve()
        return path.resolve().relative_to(base).as_posix()
    except (ValueError, OSError):
        return None


def _empty_run() -> dict[str, Any]:
    return {
        "ok": True,
        "results": [],
        "exported": [],
        "duration_ms": 0,
        "step_count": 0,
        "ok_count": 0,
        "error_count": 0,
        "preview_limit": 250,
        "executed_exports": False,
    }


def _state_payload(project: dict[str, Any], path: str, project_dir: str, run: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "project": project,
        "path": path,
        "project_dir": project_dir,
        "results": run if run is not None else _empty_run(),
        "paths": {
            "root": str(APP_ROOT),
            "examples": str(APP_ROOT / "examples"),
            "home": str(Path.home()),
            "projects": str(APP_ROOT / "projects"),
            "project_dir": project_dir,
        },
        "step_types": STEP_TYPE_SUMMARY,
    }


STEP_TYPE_SUMMARY = [
    {"type": step_type, "name": name} for step_type, name in DEFAULT_STEP_NAMES.items()
]

_RUN_PROGRESS: dict[str, dict[str, Any]] = {}
_RUN_PROGRESS_LOCK = threading.Lock()
_RUN_PROGRESS_LIMIT = 64


def _progress_reset(run_id: str) -> None:
    if not run_id:
        return
    with _RUN_PROGRESS_LOCK:
        _RUN_PROGRESS[run_id] = {
            "id": run_id,
            "running": True,
            "total": 0,
            "done": 0,
            "current": 0,
            "name": "",
            "percent": 0,
            "error": None,
            "started_at": time.time(),
        }
        if len(_RUN_PROGRESS) > _RUN_PROGRESS_LIMIT:
            oldest = sorted(_RUN_PROGRESS, key=lambda key: _RUN_PROGRESS[key].get("started_at", 0))
            for key in oldest[: len(_RUN_PROGRESS) - _RUN_PROGRESS_LIMIT]:
                _RUN_PROGRESS.pop(key, None)


def _progress_update(run_id: str, event: dict[str, Any]) -> None:
    if not run_id:
        return
    total = int(event.get("total") or 0)
    index = int(event.get("index") or 0)
    phase = event.get("phase")
    done = index + 1 if phase == "done" else index
    with _RUN_PROGRESS_LOCK:
        entry = _RUN_PROGRESS.get(run_id)
        if entry is None:
            return
        entry["total"] = total
        entry["done"] = min(done, total) if total else done
        entry["current"] = index + 1
        entry["name"] = str(event.get("name") or "")
        entry["percent"] = round((entry["done"] / total) * 100) if total else 0


def _progress_finish(run_id: str, error: str | None = None) -> None:
    if not run_id:
        return
    with _RUN_PROGRESS_LOCK:
        entry = _RUN_PROGRESS.get(run_id)
        if entry is not None:
            entry["running"] = False
            entry["error"] = error
            if error is None:
                entry["done"] = entry["total"]
                entry["percent"] = 100 if entry["total"] else 0


def _progress_snapshot(run_id: str) -> dict[str, Any]:
    with _RUN_PROGRESS_LOCK:
        entry = _RUN_PROGRESS.get(run_id)
        if entry is None:
            return {"id": run_id, "running": False, "total": 0, "done": 0, "current": 0, "name": "", "percent": 0, "error": None}
        return {
            "id": entry["id"],
            "running": entry["running"],
            "total": entry["total"],
            "done": entry["done"],
            "current": entry["current"],
            "name": entry["name"],
            "percent": entry["percent"],
            "error": entry.get("error"),
        }


class StudioHandler(BaseHTTPRequestHandler):
    server_version = f"PyMorphStudio/{__version__}"

    # -- helpers ---------------------------------------------------------

    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        return  # Keep the terminal quiet; unexpected errors are printed explicitly.

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_error_json(self, status: int, message: str) -> None:
        self._send_json(status, {"error": message})

    def _read_json(self) -> dict[str, Any]:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            raise HttpError(411, "The request needs a Content-Length header.")
        try:
            length = int(raw_length)
        except ValueError:
            raise HttpError(400, "Invalid Content-Length header.") from None
        if length < 0 or length > MAX_JSON_BODY:
            raise HttpError(413, "The request is too large.")
        content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if length and content_type != "application/json":
            raise HttpError(415, "The request body must use Content-Type application/json.")
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise HttpError(400, "The request body is not valid JSON.") from None
        if not isinstance(payload, dict):
            raise HttpError(400, "The request body must be a JSON object.")
        return payload

    def _check_post_origin(self) -> None:
        """Reject browser POSTs that come from another page."""
        origin = (self.headers.get("Origin") or "").strip()
        if not origin:
            return
        parsed = urlsplit(origin)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
            raise HttpError(403, "This request comes from another page. Open the app from this address and try again.")
        netloc = parsed.netloc.lower()
        host = (self.headers.get("Host") or "").strip().lower()
        forwarded = (self.headers.get("X-Forwarded-Host") or "").split(",", 1)[0].strip().lower()
        if netloc == host or (forwarded and netloc == forwarded):
            return
        # A reverse proxy can rewrite Host. Browsers set Sec-Fetch-Site and
        # pages cannot change it, so trust it for same-origin requests.
        if (self.headers.get("Sec-Fetch-Site") or "").strip().lower() == "same-origin":
            return
        raise HttpError(403, "This request comes from another page. Open the app from this address and try again.")

    def _serve_file(self, path: Path) -> None:
        try:
            data = path.read_bytes()
        except OSError:
            self._send_error_json(404, "File not found.")
            return
        ctype = MIME_TYPES.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _serve_static(self, relative: str) -> None:
        clean = unquote(relative).lstrip("/")
        candidate = (STATIC_DIR / clean).resolve()
        try:
            candidate.relative_to(STATIC_DIR.resolve())
        except ValueError:
            self._send_error_json(404, "File not found.")
            return
        if not candidate.is_file():
            self._send_error_json(404, "File not found.")
            return
        self._serve_file(candidate)

    # -- GET -------------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlsplit(self.path)
        route = parsed.path
        query = parse_qs(parsed.query)
        try:
            if route in ("/", "/index.html"):
                index = STATIC_DIR / "index.html"
                if not index.is_file():
                    self._send_error_json(500, "The interface files are missing.")
                    return
                self._serve_file(index)
            elif route == "/favicon.ico":
                favicon = STATIC_DIR / "favicon.svg"
                if favicon.is_file():
                    self._serve_file(favicon)
                else:
                    self.send_response(204)
                    self.end_headers()
            elif route.startswith("/static/"):
                self._serve_static(route[len("/static/"):])
            elif route == "/api/health":
                self._send_json(200, {"ok": True, "app": "PyMorph Studio"})
            elif route == "/api/state":
                self._handle_state()
            elif route == "/api/files":
                self._handle_list_files(query)
            elif route == "/api/history":
                self._handle_history(query)
            elif route == "/api/schedule":
                self._handle_schedule_get(query)
            elif route == "/api/recent":
                self._handle_recent()
            elif route == "/api/dashboard":
                self._handle_dashboard()
            elif route == "/api/apis/shared":
                self._send_json(200, {"connections": list_shared_connections()})
            elif route == "/api/backups":
                self._handle_backups_get(query)
            elif route == "/api/help":
                self._handle_help()
            elif route == "/api/secrets":
                self._handle_secrets_get()
            elif route == "/api/env":
                self._handle_env_get(query)
            elif route == "/api/run-progress":
                self._handle_run_progress(query)
            else:
                if route.startswith("/api/"):
                    self._send_error_json(404, "Unknown API route.")
                else:
                    self._send_error_json(404, "Not found.")
        except HttpError as exc:
            self._send_error_json(exc.status, exc.message)
        except MorphError as exc:
            self._send_error_json(400, str(exc))
        except Exception as exc:  # pragma: no cover - last-resort safety net
            traceback.print_exc()
            self._send_error_json(500, f"Unexpected server error ({type(exc).__name__}): {exc}")

    def _handle_state(self) -> None:
        demo_abs = APP_ROOT / DEMO_RELATIVE_PATH
        notice: str | None = None
        if demo_abs.is_file():
            try:
                project = load_project_file(str(demo_abs))
                run = run_project(
                    project, str(demo_abs.parent), execute_exports=False, preview_limit=250, project_path=str(demo_abs)
                )
                payload = _state_payload(project, DEMO_RELATIVE_PATH, str(demo_abs.parent), run)
                if notice:
                    payload["notice"] = notice
                self._send_json(200, payload)
                return
            except MorphError as exc:
                notice = f"The demo project could not be loaded: {exc}"
        else:
            notice = "The demo project was not found. Starting with an empty project."
        project = new_project("Untitled project")
        payload = _state_payload(project, "", str(APP_ROOT), _empty_run())
        if notice:
            payload["notice"] = notice
        self._send_json(200, payload)

    def _handle_history(self, query: dict[str, list[str]]) -> None:
        raw_path = (query.get("project_path") or query.get("path") or [""])[0].strip()
        if not raw_path:
            raise HttpError(400, "Choose a project to see its run history.")
        limit = 20
        raw_limit = (query.get("limit") or [""])[0].strip()
        if raw_limit:
            try:
                limit = int(raw_limit)
            except ValueError:
                limit = 20
        absolute = _resolve_app_path(raw_path)
        payload = load_runs(absolute, limit=limit)
        payload["project_path"] = _display_app_path(absolute)
        self._send_json(200, payload)

    def _handle_schedule_get(self, query: dict[str, list[str]]) -> None:
        raw_path = (query.get("project_path") or query.get("path") or [""])[0].strip()
        if not raw_path:
            raise HttpError(400, "Choose a project to see its schedule.")
        entry = get_schedule(_resolve_app_path(raw_path))
        entry["project_path"] = _display_app_path(entry["project_path"])
        entry["scheduler"] = scheduler_status()
        self._send_json(200, entry)

    def _handle_schedule_set(self) -> None:
        body = self._read_json()
        raw_path = str(body.get("project_path") or body.get("path") or "").strip()
        if not raw_path:
            raise HttpError(400, "Choose a saved project before you set a schedule.")
        absolute = _resolve_app_path(raw_path)
        entry = set_schedule(
            absolute,
            bool(body.get("enabled")),
            body.get("every_minutes", 60),
            params=body.get("params"),
            alert_webhook=body.get("alert_webhook", ""),
            missed_policy=body.get("missed_policy") or "run_once",
            schedule_mode=body.get("schedule_mode") or "interval",
            time_of_day=body.get("time_of_day") or "",
            weekdays=body.get("weekdays"),
            timezone=body.get("timezone") or "UTC",
            alert_format=body.get("alert_format") or "json",
            alert_email=body.get("alert_email", ""),
            alert_on_success=bool(body.get("alert_on_success")),
            alert_retries=body.get("alert_retries", 2),
        )
        entry["project_path"] = _display_app_path(entry["project_path"])
        entry["scheduler"] = scheduler_status()
        self._send_json(200, entry)

    def _handle_schedule_test(self) -> None:
        body = self._read_json()
        raw_path = str(body.get("project_path") or body.get("path") or "").strip()
        absolute = _resolve_app_path(raw_path) if raw_path else ""
        result = send_test_alert(
            absolute,
            alert_webhook=body.get("alert_webhook", ""),
            alert_format=body.get("alert_format") or "json",
            alert_email=body.get("alert_email", ""),
            alert_retries=body.get("alert_retries", 2),
        )
        self._send_json(200, result)

    def _handle_recent(self) -> None:
        projects: list[dict[str, Any]] = []
        for item in list_recent():
            path = str(item.get("path") or "")
            if not path:
                continue
            projects.append(
                {
                    "path": _display_app_path(path),
                    "name": item.get("name") or Path(path).stem,
                    "opened_at": item.get("opened_at"),
                }
            )
        self._send_json(200, {"projects": projects})

    def _handle_dashboard(self) -> None:
        payload = dashboard_summary(folders=[APP_ROOT / "projects"])
        for item in payload["projects"]:
            item["path"] = _display_app_path(item["path"])
        self._send_json(200, payload)

    def _handle_backups_get(self, query: dict[str, list[str]]) -> None:
        raw_path = (query.get("path") or query.get("project_path") or [""])[0].strip()
        if not raw_path:
            raise HttpError(400, "Choose a saved project to see its backups.")
        absolute = _resolve_app_path(raw_path)
        self._send_json(
            200,
            {"backups": list_backups(absolute), "project_path": _display_app_path(absolute)},
        )

    def _handle_secrets_get(self) -> None:
        self._send_json(200, {"backend": backend_name(), "secrets": describe_secrets()})

    def _handle_env_get(self, query: dict[str, list[str]]) -> None:
        raw_path = (query.get("path") or query.get("project_path") or [""])[0].strip()
        if not raw_path:
            raise HttpError(400, "Save the project before you edit its .env file.")
        absolute = _resolve_app_path(raw_path)
        payload = read_project_env(absolute)
        payload["path"] = _display_app_path(payload["path"])
        payload["project_path"] = _display_app_path(absolute)
        self._send_json(200, payload)

    def _handle_env_set(self) -> None:
        body = self._read_json()
        raw_path = str(body.get("path") or body.get("project_path") or "").strip()
        if not raw_path:
            raise HttpError(400, "Save the project before you edit its .env file.")
        absolute = _resolve_app_path(raw_path)
        payload = write_project_env(absolute, body.get("text", ""))
        payload["path"] = _display_app_path(payload["path"])
        payload["project_path"] = _display_app_path(absolute)
        self._send_json(200, payload)

    def _handle_secret_set(self) -> None:
        body = self._read_json()
        entry = set_secret(body.get("name"), body.get("value"))
        secret = {"name": entry.get("name"), "set": True, "backend": entry.get("backend"), "updated_at": entry.get("updated_at")}
        self._send_json(
            200, {"backend": backend_name(), "secret": secret, "secrets": describe_secrets()}
        )

    def _handle_secret_delete(self) -> None:
        body = self._read_json()
        deleted = delete_secret(body.get("name"))
        self._send_json(
            200, {"backend": backend_name(), "deleted": bool(deleted), "secrets": describe_secrets()}
        )

    def _handle_help(self) -> None:
        payload: dict[str, Any] = {"version": __version__}
        for key, relative in (
            ("tutorial", "tutorial/PyMorph-Studio-Tutorial.md"),
            ("tutorial_projects", "tutorial/Tutorial-Projects.md"),
            ("changelog", "CHANGELOG.md"),
        ):
            try:
                payload[key] = (APP_ROOT / relative).read_text(encoding="utf-8")
            except OSError:
                payload[key] = ""
        self._send_json(200, payload)

    def _handle_run_progress(self, query: dict[str, list[str]]) -> None:
        run_id = (query.get("id") or [""])[0].strip()
        self._send_json(200, _progress_snapshot(run_id))

    def _handle_list_files(self, query: dict[str, list[str]]) -> None:
        raw_dir = (query.get("dir") or [""])[0].strip()
        raw_base = (query.get("base_dir") or [""])[0].strip()
        raw_exts = (query.get("exts") or [""])[0].strip()
        base_dir: str | None = None
        if raw_base:
            base_dir = _resolve_app_path(raw_base)
            if not Path(base_dir).is_dir():
                base_dir = None
        if not raw_dir:
            default_dir = base_dir or (str(APP_ROOT / "examples") if (APP_ROOT / "examples").is_dir() else str(APP_ROOT))
            current = Path(default_dir)
        else:
            current = Path(_resolve_app_path(raw_dir))
        if not current.exists():
            raise HttpError(404, f"Folder not found: {current}")
        if not current.is_dir():
            raise HttpError(400, f"Not a folder: {current}")
        exts = {item.strip().lower() for item in raw_exts.split(",") if item.strip()} if raw_exts else None
        if exts:
            exts = {item if item.startswith(".") else f".{item}" for item in exts}
        try:
            children = sorted(current.iterdir(), key=lambda p: (not p.is_dir(), p.name.casefold()))
        except OSError as exc:
            raise HttpError(403, f"Cannot open this folder: {exc.strerror or exc}") from None
        entries: list[dict[str, Any]] = []
        truncated = False
        for child in children:
            name = child.name
            if name.startswith("."):
                continue
            try:
                is_dir = child.is_dir()
            except OSError:
                continue
            if not is_dir:
                if exts is not None and child.suffix.lower() not in exts:
                    continue
            if len(entries) >= 800:
                truncated = True
                break
            entry: dict[str, Any] = {
                "name": name,
                "path": str(child.resolve()) if not is_dir else str(child),
                "is_dir": is_dir,
            }
            if not is_dir:
                try:
                    info = child.stat()
                    entry["size"] = info.st_size
                    entry["modified"] = datetime.fromtimestamp(info.st_mtime).isoformat(timespec="seconds")
                except OSError:
                    entry["size"] = 0
                    entry["modified"] = None
            rel = _relative_to_base(child, base_dir)
            if rel is not None:
                entry["rel"] = rel
            entries.append(entry)
        parent = str(current.parent) if current.parent != current else None
        shortcuts: list[dict[str, str]] = []
        seen_shortcut_paths: set[str] = set()

        def add_shortcut(label: str, target: str | Path | None) -> None:
            if target is None:
                return
            candidate = _resolve_app_path(str(target))
            if candidate in seen_shortcut_paths or not Path(candidate).is_dir():
                return
            seen_shortcut_paths.add(candidate)
            shortcuts.append({"label": label, "path": candidate})

        if base_dir:
            add_shortcut("Project folder", base_dir)
        add_shortcut("Examples", APP_ROOT / "examples")
        add_shortcut("Projects", APP_ROOT / "projects")
        add_shortcut("App folder", APP_ROOT)
        add_shortcut("Home", Path.home())
        self._send_json(
            200,
            {
                "dir": str(current),
                "parent": parent,
                "entries": entries,
                "truncated": truncated,
                "shortcuts": shortcuts,
                "exts": sorted(exts) if exts else [],
            },
        )

    # -- POST ------------------------------------------------------------

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlsplit(self.path)
        route = parsed.path
        query = parse_qs(parsed.query)
        try:
            self._check_post_origin()
            if route in ("/api/preview", "/api/run"):
                self._handle_run(execute_exports=(route == "/api/run"))
            elif route == "/api/project/new":
                self._handle_new_project()
            elif route == "/api/project/open":
                self._handle_open_project()
            elif route == "/api/project/save":
                self._handle_save_project()
            elif route == "/api/upload":
                self._handle_upload(query)
            elif route == "/api/db/test":
                self._handle_db_test()
            elif route == "/api/apis/test":
                self._handle_api_test()
            elif route == "/api/apis/sample":
                self._handle_api_sample()
            elif route == "/api/apis/picker":
                self._handle_api_picker()
            elif route == "/api/apis/shared/save":
                self._handle_api_shared_save()
            elif route == "/api/apis/shared/delete":
                self._handle_api_shared_delete()
            elif route == "/api/db/tables":
                self._handle_db_tables()
            elif route == "/api/schedule":
                self._handle_schedule_set()
            elif route == "/api/schedule/test":
                self._handle_schedule_test()
            elif route == "/api/validate-expression":
                self._handle_validate_expression()
            elif route == "/api/diff":
                self._handle_diff()
            elif route == "/api/backups/restore":
                self._handle_backup_restore()
            elif route == "/api/backups/compare":
                self._handle_backup_compare()
            elif route == "/api/env":
                self._handle_env_set()
            elif route == "/api/secrets/set":
                self._handle_secret_set()
            elif route == "/api/secrets/delete":
                self._handle_secret_delete()
            elif route == "/api/bundle/export":
                self._handle_bundle_export()
            elif route == "/api/bundle/import":
                self._handle_bundle_import()
            elif route == "/api/workflow-docs":
                self._handle_workflow_docs()
            elif route == "/api/catalog":
                self._handle_catalog()
            elif route == "/api/catalog/save":
                self._handle_catalog_save()
            elif route == "/api/catalog/delete":
                self._handle_catalog_delete()
            elif route == "/api/sql":
                self._handle_sql_editor()
            elif route == "/api/views/save":
                self._handle_view_save()
            elif route == "/api/views/delete":
                self._handle_view_delete()
            else:
                self._send_error_json(404, "Unknown API route.")
        except HttpError as exc:
            self._send_error_json(exc.status, exc.message)
        except MorphError as exc:
            self._send_error_json(400, str(exc))
        except Exception as exc:  # pragma: no cover
            traceback.print_exc()
            self._send_error_json(500, f"Unexpected server error ({type(exc).__name__}): {exc}")

    def _handle_run(self, execute_exports: bool) -> None:
        body = self._read_json()
        project, base_dir, project_path, params = self._project_context(body)
        try:
            preview_limit = int(body.get("preview_limit") or 250)
        except (TypeError, ValueError):
            preview_limit = 250
        preview_limit = max(1, min(preview_limit, 2000))
        history_params: dict[str, str] = {}
        if params:
            history_params = {
                str(key): "" if value is None else str(value) for key, value in params.items()
            }
        run_id = str(body.get("run_id") or "").strip()[:120]
        lock = None
        if execute_exports and project_path:
            try:
                lock = acquire_project_lock(project_path, owner="run")
            except LockBusy as exc:
                raise HttpError(409, str(exc)) from None
            except MorphError as exc:
                raise HttpError(409, str(exc)) from None

        def on_progress(event: dict[str, Any]) -> None:
            _progress_update(run_id, event)

        if run_id:
            _progress_reset(run_id)
        try:
            try:
                result = run_project(
                    project,
                    base_dir,
                    execute_exports=execute_exports,
                    preview_limit=preview_limit,
                    params=params,
                    project_path=project_path or None,
                    progress=on_progress if run_id else None,
                )
            except MorphError as exc:
                if execute_exports and project_path:
                    record_run(project_path, None, trigger="run", params=history_params, error=str(exc))
                if run_id:
                    _progress_finish(run_id, str(exc))
                raise
            if execute_exports and project_path:
                record_run(project_path, result, trigger="run", params=history_params)
        finally:
            if run_id:
                _progress_finish(run_id)
            if lock is not None:
                lock.release()
        self._send_json(200, result)

    def _handle_new_project(self) -> None:
        body = self._read_json()
        name = str(body.get("name") or "Untitled project").strip() or "Untitled project"
        project = new_project(name)
        self._send_json(200, _state_payload(project, "", str(APP_ROOT), _empty_run()))

    def _handle_open_project(self) -> None:
        body = self._read_json()
        raw_path = str(body.get("path") or "").strip()
        if not raw_path:
            raise HttpError(400, "Choose a project file to open.")
        absolute = _resolve_app_path(raw_path)
        project = load_project_file(absolute)
        project_dir = str(Path(absolute).parent)
        run = run_project(project, project_dir, execute_exports=False, preview_limit=250, project_path=absolute)
        record_recent(absolute, project.get("name") or Path(absolute).stem)
        self._send_json(200, _state_payload(project, _display_app_path(absolute), project_dir, run))

    def _handle_save_project(self) -> None:
        body = self._read_json()
        raw_path = str(body.get("path") or "").strip()
        project = body.get("project")
        if not isinstance(project, dict):
            raise HttpError(400, "The request must include a project object.")
        target = _resolve_app_path(raw_path) if raw_path else ""
        if not target:
            raise HttpError(400, "Choose a file name for the project.")
        saved, saved_path = save_project_file(project, target)
        absolute = Path(saved_path).resolve()
        record_recent(str(absolute), saved.get("name") or absolute.stem)
        self._send_json(
            200,
            {
                "project": saved,
                "path": _display_app_path(str(absolute)),
                "project_dir": str(absolute.parent),
                "saved_at": datetime.now().isoformat(timespec="seconds"),
            },
        )

    def _handle_validate_expression(self) -> None:
        body = self._read_json()
        expression = str(body.get("expression") or "").strip()
        raw_columns = body.get("columns")
        if raw_columns is None:
            raw_columns = []
        if not isinstance(raw_columns, list) or not all(isinstance(item, str) for item in raw_columns):
            raise HttpError(400, "The columns value must be a list of column names.")
        if not expression:
            self._send_json(200, {"ok": False, "error": "Enter an expression."})
            return
        try:
            compile_expression(expression, raw_columns)
        except ExpressionError as exc:
            self._send_json(200, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._send_json(200, {"ok": False, "error": f"Expression error: {exc}"})
        else:
            self._send_json(200, {"ok": True, "error": None})

    def _handle_diff(self) -> None:
        body = self._read_json()
        project = body.get("project")
        if not isinstance(project, dict):
            raise HttpError(400, "The request must include a project object.")
        raw_dir = body.get("project_dir")
        if isinstance(raw_dir, str) and raw_dir.strip():
            base_dir = _resolve_app_path(raw_dir)
        else:
            base_dir = str(APP_ROOT)
        if not Path(base_dir).is_dir():
            base_dir = str(APP_ROOT)
        raw_project_path = body.get("project_path")
        project_path = ""
        if isinstance(raw_project_path, str) and raw_project_path.strip():
            project_path = _resolve_app_path(raw_project_path)
        from_id = str(body.get("from_step_id") or "").strip()
        to_id = str(body.get("to_step_id") or "").strip()
        if not from_id or not to_id:
            raise HttpError(400, "Choose two steps to compare.")
        if from_id == to_id:
            raise HttpError(400, "Choose two different steps.")
        raw_steps = project.get("steps") if isinstance(project.get("steps"), list) else []
        step_names = {
            str(step.get("id")): str(step.get("name") or step.get("type") or "Step")
            for step in raw_steps
            if isinstance(step, dict) and step.get("id")
        }
        for step_id in (from_id, to_id):
            if step_id not in step_names:
                raise HttpError(400, "Choose two steps from this project.")
        diff_limit = 1000
        result = run_project(
            project,
            base_dir,
            execute_exports=False,
            preview_limit=diff_limit,
            project_path=project_path or None,
        )
        by_id = {str(item.get("id")): item for item in (result.get("results") or []) if isinstance(item, dict)}
        tables: dict[str, dict[str, Any]] = {}
        for step_id in (from_id, to_id):
            item = by_id.get(step_id)
            if item is None:
                raise HttpError(400, f"Step '{step_names[step_id]}' did not run.")
            if item.get("status") == "error":
                raise HttpError(400, f"Cannot compare: step '{item.get('name')}' has an error: {item.get('error')}")
            tables[step_id] = {"columns": item.get("columns") or [], "rows": item.get("rows") or []}
        diff = diff_tables(tables[from_id], tables[to_id])
        truncated_rows = False
        for step_id in (from_id, to_id):
            item = by_id[step_id]
            if len(item.get("rows") or []) < int(item.get("row_count") or 0):
                truncated_rows = True
        diff["truncated"] = bool(diff.get("truncated") or truncated_rows)
        diff["truncated_rows"] = truncated_rows
        diff["preview_limit"] = diff_limit
        diff["from"] = {"id": from_id, "name": by_id[from_id].get("name") or step_names[from_id]}
        diff["to"] = {"id": to_id, "name": by_id[to_id].get("name") or step_names[to_id]}
        self._send_json(200, diff)

    def _handle_backup_restore(self) -> None:
        body = self._read_json()
        raw_path = str(body.get("path") or body.get("project_path") or "").strip()
        name = str(body.get("name") or "").strip()
        if not raw_path:
            raise HttpError(400, "Choose a saved project to restore.")
        if not name:
            raise HttpError(400, "Choose a backup to restore.")
        absolute = _resolve_app_path(raw_path)
        restore_backup(absolute, name)
        project = load_project_file(absolute)
        target = Path(absolute)
        record_recent(str(target), project.get("name") or target.stem)
        self._send_json(
            200,
            {
                "project": project,
                "path": _display_app_path(str(target)),
                "project_dir": str(target.parent),
                "saved_at": datetime.now().isoformat(timespec="seconds"),
            },
        )

    def _handle_backup_compare(self) -> None:
        body = self._read_json()
        raw_path = str(body.get("path") or body.get("project_path") or "").strip()
        name = str(body.get("name") or "").strip()
        if not raw_path:
            raise HttpError(400, "Choose a saved project to compare.")
        if not name:
            raise HttpError(400, "Choose a backup to compare.")
        absolute = _resolve_app_path(raw_path)
        result = compare_backup(absolute, name)
        current = result.get("current")
        if isinstance(current, dict) and current.get("path"):
            current["path"] = _display_app_path(str(current["path"]))
        self._send_json(200, result)

    def _handle_bundle_export(self) -> None:
        body = self._read_json()
        raw_path = str(body.get("path") or body.get("project_path") or "").strip()
        if not raw_path:
            raise HttpError(400, "Save the project before you export a bundle.")
        raw_dest = str(body.get("dest") or "").strip()
        dest = _resolve_app_path(raw_dest) if raw_dest else None
        zip_path = export_project_bundle(_resolve_app_path(raw_path), dest)
        manifest: dict[str, Any] = {}
        try:
            with zipfile.ZipFile(zip_path) as archive:
                raw_manifest = archive.read("manifest.json")
            parsed = json.loads(raw_manifest.decode("utf-8"))
            if isinstance(parsed, dict):
                manifest = parsed
        except (OSError, ValueError, KeyError, zipfile.BadZipFile):
            manifest = {}
        try:
            size = Path(zip_path).stat().st_size
        except OSError:
            size = 0
        self._send_json(
            200,
            {"path": _display_app_path(str(zip_path)), "size": size, "manifest": manifest},
        )

    def _handle_bundle_import(self) -> None:
        body = self._read_json()
        raw_bundle = str(body.get("bundle_path") or "").strip()
        raw_dest = str(body.get("dest_folder") or "").strip()
        if not raw_bundle:
            raise HttpError(400, "Choose a bundle zip file to import.")
        if not raw_dest:
            raise HttpError(400, "Choose a folder for the imported project.")
        result = import_project_bundle(_resolve_app_path(raw_bundle), _resolve_app_path(raw_dest))
        path = str(result.get("project_path") or "")
        project_dir = str(result.get("project_dir") or "")
        if path:
            record_recent(path, str(result.get("name") or Path(path).stem))
        self._send_json(
            200,
            {
                "project_path": _display_app_path(path) if path else "",
                "project_dir": _display_app_path(project_dir) if project_dir else "",
                "name": result.get("name") or "",
                "files": result.get("files") or [],
                "manifest": result.get("manifest") or {},
            },
        )

    def _handle_workflow_docs(self) -> None:
        body = self._read_json()
        project = body.get("project")
        if not isinstance(project, dict):
            raise HttpError(400, "The request must include a project object.")
        raw_dir = body.get("project_dir")
        if isinstance(raw_dir, str) and raw_dir.strip():
            base_dir = _resolve_app_path(raw_dir)
        else:
            base_dir = str(APP_ROOT)
        if not Path(base_dir).is_dir():
            base_dir = str(APP_ROOT)
        raw_out = body.get("path")
        out_path = _resolve_app_path(raw_out) if isinstance(raw_out, str) and raw_out.strip() else None
        target = export_workflow_docs(
            project, base_dir, out_path, project_name=str(project.get("name") or "")
        )
        self._send_json(200, {"path": _display_app_path(str(target))})

    def _project_context(self, body: dict[str, Any]) -> tuple[dict[str, Any], str, str, dict[str, Any] | None]:
        """Read the project, base folder, saved path, and parameters from a body."""
        project = body.get("project")
        if not isinstance(project, dict):
            raise HttpError(400, "The request must include a project object.")
        raw_dir = body.get("project_dir")
        if isinstance(raw_dir, str) and raw_dir.strip():
            base_dir = _resolve_app_path(raw_dir)
        else:
            base_dir = str(APP_ROOT)
        if not Path(base_dir).is_dir():
            base_dir = str(APP_ROOT)
        raw_project_path = body.get("project_path")
        project_path = ""
        if isinstance(raw_project_path, str) and raw_project_path.strip():
            project_path = _resolve_app_path(raw_project_path)
        raw_params = body.get("params")
        params = raw_params if isinstance(raw_params, dict) else None
        return project, base_dir, project_path, params

    def _handle_catalog(self) -> None:
        body = self._read_json()
        scope = str(body.get("scope") or "project").strip().lower()
        raw_search = body.get("search")
        search = raw_search.strip() if isinstance(raw_search, str) else ""
        try:
            preview_rows = int(body.get("preview_rows") or 10)
        except (TypeError, ValueError):
            preview_rows = 10
        if scope == "projects":
            payload = catalog_across_projects(
                [APP_ROOT / "projects"],
                search=search,
                preview_rows=preview_rows,
            )
            for item in payload["projects"]:
                item["path"] = _display_app_path(item["path"])
                for entry in item["entries"]:
                    entry["project_path"] = _display_app_path(entry["project_path"])
            self._send_json(200, payload)
            return
        project, base_dir, project_path, params = self._project_context(body)
        payload = build_catalog(
            project,
            base_dir,
            params=params,
            project_path=project_path or None,
            preview_rows=preview_rows,
            search=search,
        )
        self._send_json(200, payload)

    def _handle_catalog_save(self) -> None:
        body = self._read_json()
        project, base_dir, project_path, params = self._project_context(body)
        source = body.get("source")
        if not isinstance(source, dict):
            raise HttpError(400, "The request must include a source object.")
        try:
            preview_rows = int(body.get("preview_rows") or 10)
        except (TypeError, ValueError):
            preview_rows = 10
        raw_name = body.get("name")
        payload = save_catalog_table(
            project,
            base_dir,
            source=source,
            project_path=project_path or None,
            params=params,
            name=raw_name if isinstance(raw_name, str) else "",
            preview_rows=preview_rows,
        )
        self._send_json(200, payload)

    def _handle_catalog_delete(self) -> None:
        body = self._read_json()
        project, base_dir, project_path, params = self._project_context(body)
        raw_version = body.get("version")
        version: int | None = None
        if isinstance(raw_version, bool):
            raise HttpError(400, "The version must be a whole number.")
        if raw_version is not None and raw_version != "":
            try:
                version = int(raw_version)
            except (TypeError, ValueError):
                raise HttpError(400, "The version must be a whole number.") from None
            if version < 1:
                raise HttpError(400, "The version must be a whole number.")
        try:
            preview_rows = int(body.get("preview_rows") or 10)
        except (TypeError, ValueError):
            preview_rows = 10
        raw_name = body.get("sql_name")
        payload = delete_saved_catalog(
            project_path or None,
            raw_name if isinstance(raw_name, str) else "",
            version=version,
            preview_rows=preview_rows,
        )
        self._send_json(200, payload)

    def _handle_sql_editor(self) -> None:
        body = self._read_json()
        project, base_dir, project_path, params = self._project_context(body)
        try:
            max_rows = int(body.get("max_rows") or 500)
        except (TypeError, ValueError):
            max_rows = 500
        payload = run_catalog_sql(
            project,
            base_dir,
            body.get("sql", ""),
            params=params,
            project_path=project_path or None,
            max_rows=max_rows,
        )
        self._send_json(200, payload)

    def _view_project_path(self, body: dict[str, Any]) -> str | None:
        raw_path = body.get("project_path")
        if not isinstance(raw_path, str) or not raw_path.strip():
            return None
        return _resolve_app_path(raw_path)

    def _handle_view_save(self) -> None:
        body = self._read_json()
        raw_name = body.get("name")
        raw_sql = body.get("sql")
        raw_kind = body.get("kind")
        chart = body.get("chart")
        payload = save_view(
            self._view_project_path(body),
            name=raw_name if isinstance(raw_name, str) else "",
            sql=raw_sql if isinstance(raw_sql, str) else "",
            kind=raw_kind if isinstance(raw_kind, str) else "table",
            chart=chart if isinstance(chart, dict) else None,
        )
        self._send_json(200, payload)

    def _handle_view_delete(self) -> None:
        body = self._read_json()
        raw_name = body.get("sql_name")
        payload = delete_saved_view(
            self._view_project_path(body),
            raw_name if isinstance(raw_name, str) else "",
        )
        self._send_json(200, payload)

    def _db_request(self) -> tuple[dict[str, Any], str]:
        body = self._read_json()
        connection = body.get("connection")
        if not isinstance(connection, dict):
            raise HttpError(400, "The request must include a connection object.")
        raw_dir = body.get("project_dir")
        base_dir = _resolve_app_path(raw_dir) if isinstance(raw_dir, str) and raw_dir.strip() else str(APP_ROOT)
        if not Path(base_dir).is_dir():
            base_dir = str(APP_ROOT)
        return connection, base_dir

    def _handle_db_test(self) -> None:
        connection, base_dir = self._db_request()
        self._send_json(200, test_connection(connection, base_dir))

    def _handle_db_tables(self) -> None:
        connection, base_dir = self._db_request()
        tables = list_connection_tables(connection, base_dir)
        self._send_json(200, {"tables": tables, "count": len(tables)})

    def _api_body(self) -> tuple[dict[str, Any], dict[str, Any], str]:
        body = self._read_json()
        raw = body.get("connection")
        if not isinstance(raw, dict):
            raise HttpError(400, "The request needs a connection object.")
        raw_dir = body.get("project_dir")
        base_dir = _resolve_app_path(raw_dir) if isinstance(raw_dir, str) and raw_dir.strip() else str(APP_ROOT)
        if not Path(base_dir).is_dir():
            base_dir = str(APP_ROOT)
        return body, clean_api_connection(raw), base_dir

    def _handle_api_test(self) -> None:
        _body, connection, base_dir = self._api_body()
        self._send_json(200, test_api_connection(connection, base_dir))

    def _handle_api_sample(self) -> None:
        body, connection, base_dir = self._api_body()
        config = body.get("config")
        if not isinstance(config, dict):
            config = {}
        if api_provider(connection) == "rest":
            method = str(config.get("method") or "GET").strip().upper()
            if method != "GET":
                raise HttpError(400, "Sample read works with GET requests only. Press Run to send this request.")
            config = sample_request_config(config)
        warnings: list[str] = []
        table = fetch_api_table(connection, config, base_dir, warnings)
        self._send_json(
            200,
            {
                "ok": True,
                "message": f"Sample read OK: {len(table.rows):,} rows x {len(table.columns)} columns.",
                "columns": table.columns,
                "rows": table.rows[:5],
                "row_count": len(table.rows),
                "col_count": len(table.columns),
                "warnings": warnings,
            },
        )

    def _handle_api_picker(self) -> None:
        body, connection, base_dir = self._api_body()
        provider = api_provider(connection)
        what = str(body.get("what") or "").strip().lower()
        if what == "sheets":
            if provider != "google_sheets":
                raise HttpError(400, "Sheet names need a Google Sheets connection.")
            items = list_google_sheet_tabs(connection, body.get("spreadsheet_id"), base_dir)
        elif what == "bigquery_datasets":
            if provider != "bigquery":
                raise HttpError(400, "Dataset names need a Google BigQuery connection.")
            items = list_bigquery_datasets(connection, body.get("project") or "", base_dir)
        elif what == "bigquery_tables":
            if provider != "bigquery":
                raise HttpError(400, "Table names need a Google BigQuery connection.")
            items = list_bigquery_tables(connection, body.get("project") or "", body.get("dataset") or "", base_dir)
        else:
            raise HttpError(400, "Choose sheets, bigquery_datasets, or bigquery_tables.")
        self._send_json(200, {"items": items, "count": len(items)})

    def _handle_api_shared_save(self) -> None:
        body = self._read_json()
        raw = body.get("connection")
        if not isinstance(raw, dict):
            raise HttpError(400, "The request needs a connection object.")
        self._send_json(200, {"connection": save_shared_connection(raw)})

    def _handle_api_shared_delete(self) -> None:
        body = self._read_json()
        deleted = delete_shared_connection(body.get("id"))
        if not deleted:
            raise HttpError(404, "Shared API connection not found.")
        self._send_json(200, {"deleted": True})

    def _handle_upload(self, query: dict[str, list[str]]) -> None:
        raw_name = (query.get("filename") or [""])[0]
        raw_base = (query.get("base_dir") or [""])[0].strip()
        name = os.path.basename(raw_name.replace("\\", "/")).strip()
        if not name or name in (".", ".."):
            raise HttpError(400, "The uploaded file needs a name.")
        suffix = Path(name).suffix.lower()
        if suffix not in UPLOAD_EXTENSIONS:
            allowed = ", ".join(sorted(UPLOAD_EXTENSIONS))
            raise HttpError(400, f"This file type is not supported for upload ({suffix or 'no extension'}). Allowed: {allowed}.")
        base_dir: str | None = None
        if raw_base:
            candidate = _resolve_app_path(raw_base)
            if Path(candidate).is_dir():
                base_dir = candidate
        upload_root = Path(base_dir) / "uploads" if base_dir else APP_ROOT / "uploads"
        try:
            upload_root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise HttpError(500, f"Could not create the uploads folder: {exc.strerror or exc}") from None
        target = upload_root / name
        counter = 2
        while target.exists():
            target = upload_root / f"{Path(name).stem}-{counter}{suffix}"
            counter += 1
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            raise HttpError(411, "The upload needs a Content-Length header.")
        try:
            length = int(raw_length)
        except ValueError:
            raise HttpError(400, "Invalid Content-Length header.") from None
        if length <= 0:
            raise HttpError(400, "The uploaded file is empty.")
        if length > MAX_UPLOAD_BYTES:
            raise HttpError(413, "The uploaded file is larger than 100 MB.")
        try:
            remaining = length
            with open(target, "wb") as handle:
                while remaining > 0:
                    chunk = self.rfile.read(min(remaining, 1024 * 1024))
                    if not chunk:
                        break
                    handle.write(chunk)
                    remaining -= len(chunk)
            if remaining != 0:
                try:
                    target.unlink()
                except OSError:
                    pass
                raise HttpError(400, "The upload was interrupted. Try again.")
        except OSError as exc:
            raise HttpError(500, f"Could not save the uploaded file: {exc.strerror or exc}") from None
        payload: dict[str, Any] = {"uploaded": True, "name": target.name, "path": str(target)}
        rel = _relative_to_base(target, base_dir)
        if rel is not None:
            payload["rel"] = rel
        self._send_json(200, payload)


class StudioServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    scheduler: SchedulerThread | None = None

    def server_close(self) -> None:
        scheduler = getattr(self, "scheduler", None)
        if scheduler is not None:
            scheduler.stop()
            scheduler.join(timeout=2)
            self.scheduler = None
        super().server_close()


def create_server(host: str = "127.0.0.1", port: int = 3000) -> StudioServer:
    try:
        (APP_ROOT / "projects").mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    server = StudioServer((host, port), StudioHandler)
    try:
        interval = float(os.environ.get("PYMORPH_SCHEDULER_INTERVAL", "2") or 2)
    except ValueError:
        interval = 2.0
    scheduler = SchedulerThread(interval)
    scheduler.start()
    server.scheduler = scheduler
    return server
