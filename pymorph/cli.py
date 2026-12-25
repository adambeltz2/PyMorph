"""Command-line runner for PyMorph Studio projects.

Run a saved project without the browser:

    python app.py run myproject.pymorph
    pymorph run myproject.pymorph --param region=West
    python -m pymorph.cli myproject.pymorph --json

The run writes export files, database tables, and API requests, just like the
Run button. Each run is also added to the project's run history unless
--no-history is given. The exit code is 0 when every step is OK, 1 when a step
fails, and 2 when the project cannot be loaded or a parameter is not valid.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, TextIO

from .history import record_run
from .locks import LockBusy, acquire_project_lock
from .params import parse_param_overrides
from .projects import load_project_file
from .runner import run_project
from .table import MorphError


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
    if not result.get("ok"):
        count = int(result.get("error_count", 0))
        print(
            f"Run failed with {count} {'error' if count == 1 else 'errors'}. "
            f"Elapsed: {(time.perf_counter() - started):.2f} s.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
