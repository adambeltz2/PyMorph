"""Command-line runner for PyMorph Studio projects.

Run a saved project without the browser:

    python app.py run myproject.pymorph
    pymorph run myproject.pymorph --param region=West
    python -m pymorph.cli myproject.pymorph --json

The run writes export files, database tables, and API requests, just like the
Run button. Each run is also added to the project's run history unless
--no-history is given. The exit code is 0 when every step is OK, 1 when a step
fails, and 2 when the project cannot be loaded or a parameter is not valid.

Add --alert-webhook URL or --alert-email ADDRESS (with --alert-format json,
slack, teams, or email) to send an alert after the run. Alerts go on failure by
default; --alert-on-success sends them for good runs too. An alert error never
changes the run result or the exit code.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TextIO

from .apis import clean_api_connection, test_api_connection
from .alerts import (
    alert_summary,
    send_alert,
    send_email_alert,
    validate_email,
    validate_webhook_url,
)
from .history import make_entry, record_run
from .locks import LockBusy, acquire_project_lock
from .params import parse_param_overrides
from .projects import load_project_file
from .runner import run_project
from .shared import list_shared_connections
from .scheduler import (
    DEFAULT_ALERT_RETRIES,
    MAX_ALERT_RETRIES,
    _clean_alert_format,
    _clean_alert_retries,
)
from .table import MorphError, ProjectError


def _print_run(result: dict[str, Any], project_label: str, out: TextIO) -> None:
    lines = ["PyMorph Studio - run workflow", f"Project: {project_label}", ""]
    results = result.get("results") or []
    total = result.get("step_count", len(results))
    for item in results:
        number = int(item.get("index", 0)) + 1
        prefix = f"[{number}/{total}]"
        name = item.get("name") or item.get("type") or "Step"
        if item.get("status") == "error":
            lines.append(f"{prefix} ERROR {name} - {item.get('error') or 'Step failed.'}")
            continue
        line = (
            f"{prefix} OK    {name} - {item.get('row_count', 0)} rows x "
            f"{item.get('col_count', 0)} columns"
        )
        if item.get("exported"):
            if item.get("export_kind") == "api":
                line += f", sent {item.get('export_rows', 0)} rows to {item.get('export_target') or ''}"
            elif item.get("export_kind") == "database":
                line += f", wrote {item.get('export_rows', 0)} rows to table {item.get('export_target') or ''}"
            else:
                line += f", wrote {item.get('export_rows', 0)} rows to {item.get('export_path') or ''}"
        elif item.get("will_export"):
            target = item.get("export_path") or item.get("export_target") or ""
            line += f", export skipped or pending ({target})" if target else ", export pending"
        lines.append(line)
        for warning in item.get("warnings") or []:
            lines.append(f"       Note: {warning}")
    lines.append("")
    ok_count = int(result.get("ok_count", 0))
    error_count = int(result.get("error_count", 0))
    ok_word = "step" if ok_count == 1 else "steps"
    error_word = "error" if error_count == 1 else "errors"
    export_count = len(result.get("exported") or [])
    export_word = "export" if export_count == 1 else "exports"
    duration_ms = float(result.get("duration_ms", 0) or 0)
    status = "Done" if result.get("ok") else "Failed"
    lines.append(
        f"{status}: {ok_count} {ok_word} OK, {error_count} {error_word}, "
        f"{export_count} {export_word}. {duration_ms / 1000:.2f} s"
    )
    print("\n".join(lines), file=out)


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _clean_alert_options(args: argparse.Namespace) -> dict[str, Any] | None:
    """Check the alert options. Return None when no alert target is asked for."""
    retries = _clean_alert_retries(args.alert_retries)
    webhook = validate_webhook_url(args.alert_webhook)
    email = validate_email(args.alert_email)
    raw_format = args.alert_format
    wanted = bool(
        webhook
        or email
        or raw_format is not None
        or args.alert_on_success
        or retries != DEFAULT_ALERT_RETRIES
    )
    if not wanted:
        return None
    if raw_format is None:
        fmt = "email" if (email and not webhook) else "json"
    else:
        fmt = _clean_alert_format(raw_format)
    if fmt == "email":
        if not email:
            raise ProjectError("Email alerts need --alert-email.")
        return {
            "format": "email",
            "email": email,
            "webhook": "",
            "retries": retries,
            "on_success": bool(args.alert_on_success),
        }
    if not webhook:
        if email:
            raise ProjectError("Email alerts need --alert-format email.")
        raise ProjectError("Webhook alerts need --alert-webhook.")
    return {
        "format": fmt,
        "email": "",
        "webhook": webhook,
        "retries": retries,
        "on_success": bool(args.alert_on_success),
    }


def _alert_payload(
    result: dict[str, Any],
    project: dict[str, Any],
    project_key: str,
    override_values: dict[str, str],
) -> dict[str, Any]:
    """Build the alert body for a finished run, in the same shape as schedule alerts."""
    ok = bool(result.get("ok"))
    project_name = str(project.get("name") or "").strip() or Path(project_key).stem
    payload: dict[str, Any] = {
        "event": "run-succeeded" if ok else "run-failed",
        "project": project_key,
        "project_name": project_name,
        "trigger": "cli",
    }
    if not ok:
        entry = make_entry(result, trigger="cli", params=override_values)
        errors = entry.get("errors") or []
        top_error = (errors[0].get("error") if errors else None) or "One or more steps failed."
        payload["error"] = top_error
        payload["errors"] = errors
    payload["params"] = dict(override_values)
    payload["finished_at"] = _iso_now()
    return payload


def _send_cli_alert(options: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    if options["format"] == "email":
        project_name = str(payload.get("project_name") or "project")
        subject = f"PyMorph Studio alert: {payload.get('event') or 'run-failed'} - {project_name}"
        return send_email_alert(
            options["email"],
            subject,
            alert_summary(payload),
            timeout=8.0,
        )
    return send_alert(
        options["webhook"],
        payload,
        format=options["format"],
        retries=options["retries"],
        timeout=8.0,
    )


def _scrub_alert_error(error: Any, options: dict[str, Any]) -> str:
    """Keep targets and SMTP passwords out of the stderr alert line."""
    text = str(error or "Alert could not be sent.").strip() or "Alert could not be sent."
    secrets = [
        options.get("webhook"),
        options.get("email"),
        os.environ.get("PYMORPH_SMTP_PASSWORD"),
    ]
    for secret in sorted({str(item) for item in secrets if item}, key=len, reverse=True):
        text = text.replace(secret, "[hidden]")
    return text.splitlines()[0][:300]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pymorph run",
        description="Run a PyMorph Studio project without the browser.",
    )
    parser.add_argument("project", help="Path to a .pymorph project file")
    parser.add_argument(
        "--base-dir",
        default=None,
        help="Folder for relative paths (default: the folder that holds the project file)",
    )
    parser.add_argument(
        "--param",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help="Set a project parameter for this run. Repeat to set more than one.",
    )
    parser.add_argument(
        "--no-history",
        action="store_true",
        help="Do not add this run to the project run history.",
    )
    parser.add_argument("--json", action="store_true", help="Print the run result as JSON")
    parser.add_argument(
        "--progress",
        action="store_true",
        help="Print step progress while the run is working",
    )
    alerts = parser.add_argument_group("alerts")
    alerts.add_argument(
        "--alert-webhook",
        default="",
        metavar="URL",
        help="Send a run alert to this http:// or https:// webhook URL",
    )
    alerts.add_argument(
        "--alert-email",
        default="",
        metavar="ADDRESS",
        help="Send a run alert to this email address (needs the PYMORPH_SMTP_* settings)",
    )
    alerts.add_argument(
        "--alert-format",
        default=None,
        metavar="FORMAT",
        help="Alert delivery format: json (default), slack, teams, or email",
    )
    alerts.add_argument(
        "--alert-retries",
        default=str(DEFAULT_ALERT_RETRIES),
        metavar="N",
        help=f"Extra alert tries after a failed send, 0 to {MAX_ALERT_RETRIES} (default {DEFAULT_ALERT_RETRIES})",
    )
    alerts.add_argument(
        "--alert-on-success",
        action="store_true",
        help="Also send an alert when the run succeeds (default: failure only)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    raw_args = list(sys.argv[1:] if argv is None else argv)
    if raw_args and raw_args[0] == "run":
        raw_args = raw_args[1:]
    parser = _build_parser()
    try:
        args = parser.parse_args(raw_args)
    except SystemExit as exc:
        return int(exc.code or 0)

    try:
        alert_options = _clean_alert_options(args)
    except MorphError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    project_path = Path(args.project).expanduser()
    if not project_path.exists():
        print(f"Error: project file not found: {project_path}", file=sys.stderr)
        return 2
    if project_path.is_dir():
        print(f"Error: '{project_path}' is a folder, not a project file.", file=sys.stderr)
        return 2
    try:
        override_values = parse_param_overrides(args.param) if args.param else {}
    except MorphError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    try:
        project = load_project_file(str(project_path))
    except MorphError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.base_dir:
        base_dir = str(Path(args.base_dir).expanduser().resolve())
        if not Path(base_dir).is_dir():
            print(f"Error: base folder not found: {base_dir}", file=sys.stderr)
            return 2
    else:
        base_dir = str(project_path.resolve().parent)

    project_key = str(project_path.resolve())
    started = time.perf_counter()
    lock = None
    try:
        lock = acquire_project_lock(project_key, owner="cli")
    except LockBusy as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    def on_progress(event: dict[str, Any]) -> None:
        if not args.progress or event.get("phase") != "start":
            return
        current = int(event.get("index", 0)) + 1
        total = int(event.get("total", 0))
        print(f"Step {current}/{total}: {event.get('name') or event.get('type') or 'Step'}...", file=sys.stderr, flush=True)

    try:
        result = run_project(
            project,
            base_dir,
            execute_exports=True,
            preview_limit=10,
            params=override_values or None,
            project_path=project_key,
            progress=on_progress,
        )
    except MorphError as exc:
        if not args.no_history:
            record_run(project_key, None, trigger="cli", params=override_values, error=str(exc))
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    finally:
        if lock is not None:
            lock.release()
    if not args.no_history:
        record_run(project_key, result, trigger="cli", params=override_values)
    if args.json:
        payload = {
            "project": str(project_path),
            "base_dir": base_dir,
            "name": project.get("name", ""),
            **result,
        }
        print(json.dumps(payload, ensure_ascii=False, default=str))
    else:
        _print_run(result, str(project_path), sys.stdout)
    if alert_options is not None and (not result.get("ok") or alert_options["on_success"]):
        payload = _alert_payload(result, project, project_key, override_values)
        sent = _send_cli_alert(alert_options, payload)
        if not sent.get("ok"):
            print(f"Alert failed: {_scrub_alert_error(sent.get('error'), alert_options)}", file=sys.stderr)
    if not result.get("ok"):
        count = int(result.get("error_count", 0))
        print(
            f"Run failed with {count} {'error' if count == 1 else 'errors'}. "
            f"Elapsed: {(time.perf_counter() - started):.2f} s.",
            file=sys.stderr,
        )
        return 1
    return 0


def connections_main(argv: list[str] | None = None) -> int:
    """Check saved API connections from the terminal.

    pymorph connections test PROJECT [--name NAME] [--base-dir DIR] [--json]
    pymorph connections test --shared [--name NAME] [--base-dir DIR] [--json]
    """
    parser = argparse.ArgumentParser(
        prog="pymorph connections",
        description="Test the API connections saved in a PyMorph Studio project or the shared list.",
    )
    subparsers = parser.add_subparsers(dest="command")
    test = subparsers.add_parser("test", help="Test one or every API connection in a project or the shared list")
    test.add_argument("project", nargs="?", default="", help="Path to the .pymorph project file")
    test.add_argument("--shared", action="store_true", help="Test the shared connections in the app data folder instead of the project connections")
    test.add_argument("--name", default="", metavar="NAME", help="Only test the connection with this name")
    test.add_argument("--base-dir", default="", metavar="DIR", help="Folder for .env files and key paths (default: the project folder, or the current folder with --shared)")
    test.add_argument("--json", action="store_true", help="Print the results as JSON")
    try:
        args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as exc:
        return int(exc.code or 0)
    if args.command != "test":
        parser.print_help()
        return 2
    raw_project = str(args.project or "").strip()
    project_path: Path | None = Path(raw_project).expanduser() if raw_project else None
    if project_path is None and not args.shared:
        print("Error: enter a project file path, or use --shared.", file=sys.stderr)
        return 2
    if project_path is not None and (not project_path.exists() or not project_path.is_file()):
        print(f"Error: project file not found: {project_path}", file=sys.stderr)
        return 2
    try:
        if args.shared:
            connections = list_shared_connections()
            if not connections:
                print("Error: there are no shared API connections.", file=sys.stderr)
                return 2
        else:
            project = load_project_file(str(project_path))
            connections = [item for item in (project.get("api_connections") or []) if isinstance(item, dict)]
            if not connections:
                print("Error: this project has no API connections.", file=sys.stderr)
                return 2
    except MorphError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    wanted = str(args.name or "").strip().lower()
    if wanted:
        connections = [item for item in connections if str(item.get("name") or "").strip().lower() == wanted]
        if not connections:
            print(f"Error: no API connection named '{args.name}'.", file=sys.stderr)
            return 2
    if args.base_dir:
        base_dir = str(Path(args.base_dir).expanduser().resolve())
        if not Path(base_dir).is_dir():
            print(f"Error: base folder not found: {base_dir}", file=sys.stderr)
            return 2
    elif project_path is not None:
        base_dir = str(project_path.resolve().parent)
    else:
        base_dir = str(Path.cwd())
    results: list[dict[str, Any]] = []
    failed = 0
    for item in connections:
        name = str(item.get("name") or item.get("id") or "API connection")
        entry: dict[str, Any] = {"id": str(item.get("id") or ""), "name": name, "provider": str(item.get("provider") or "rest")}
        try:
            tested = test_api_connection(clean_api_connection(item), base_dir)
            entry.update({"ok": True, "message": str(tested.get("message") or "Connection works.")})
        except MorphError as exc:
            failed += 1
            entry.update({"ok": False, "message": str(exc)})
        results.append(entry)
    if args.json:
        payload = {"ok": failed == 0, "shared": bool(args.shared), "results": results}
        if project_path is not None:
            payload["project"] = str(project_path)
        print(json.dumps(payload, ensure_ascii=False))
    else:
        if args.shared:
            print("PyMorph Studio - shared API connections")
        else:
            print(f"PyMorph Studio - API connections: {project_path}")
        for entry in results:
            print(f"[{'OK' if entry['ok'] else 'FAIL'}] {entry['name']}: {entry['message']}")
        print(f"{len(results) - failed} OK, {failed} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
