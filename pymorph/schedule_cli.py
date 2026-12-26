"""Run saved schedules without the browser or the web server.

Examples:

    pymorph schedule run                 Check for due schedules every 2 seconds
    pymorph schedule run --once          Run due schedules one time and exit
    pymorph schedule status              Show the scheduler state and next runs

The headless scheduler uses the same saved schedules, run lock, run guard,
history, and alert code as the in-app scheduler. It holds a scheduler lock
while it runs. The app shows "Runs without the app: on" and does not run
schedules while the headless scheduler holds the lock.
"""

from __future__ import annotations

import argparse
import os
import signal
import sys
import threading
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TextIO

from .projects import load_project_file
from .runtime import data_dir
from .scheduler import (
    SchedulerLockBusy,
    acquire_scheduler_lock,
    clear_scheduler_state,
    list_schedules,
    run_due,
    scheduler_status,
    write_scheduler_state,
)
from .table import MorphError

DEFAULT_POLL_SECONDS = 2.0


def _poll_seconds(raw: Any) -> float:
    try:
        value = float(str(raw).strip())
    except (TypeError, ValueError):
        return DEFAULT_POLL_SECONDS
    if value != value:  # NaN
        return DEFAULT_POLL_SECONDS
    return max(0.2, value)


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _print_reports(reports: list[dict[str, Any]], out: TextIO) -> None:
    for report in reports:
        path = str(report.get("project_path") or "")
        label = Path(path).stem if path else "project"
        if report.get("ok"):
            print(f"OK      {label} ({path})", file=out)
        else:
            print(f"FAILED  {label} ({path}): {report.get('error') or 'One or more steps failed.'}", file=out)
    out.flush()


def _run_once(*, folder: Any = None, out: TextIO | None = None) -> int:
    stream = out or sys.stdout
    lock = acquire_scheduler_lock(owner="oneshot", folder=folder, wait=0.0)
    try:
        reports = run_due(folder=folder)
    finally:
        lock.release()
    if not reports:
        print("No schedules are due.", file=stream)
        return 0
    _print_reports(reports, stream)
    return 1 if any(not report.get("ok") for report in reports) else 0


def _run_loop(*, interval: float, folder: Any = None, out: TextIO | None = None) -> int:
    stream = out or sys.stdout
    lock = acquire_scheduler_lock(owner="headless", folder=folder, wait=5.0)
    stop = threading.Event()
    previous_handlers: dict[int, Any] = {}
    if threading.current_thread() is threading.main_thread():
        for name in ("SIGINT", "SIGTERM"):
            signum = getattr(signal, name, None)
            if signum is None:
                continue
            try:
                previous_handlers[signum] = signal.getsignal(signum)
                signal.signal(signum, lambda *_args: stop.set())
            except (ValueError, OSError):
                pass
    started_at = _iso_now()
    print("PyMorph Studio scheduler is running without the app.", file=stream)
    print(f"Data folder: {data_dir()}", file=stream)
    print(f"Checking for due schedules every {interval:g} seconds. Press Ctrl+C to stop.", file=stream)
    stream.flush()
    try:
        while not stop.is_set():
            try:
                write_scheduler_state(
                    started_at=started_at,
                    last_check_at=_iso_now(),
                    interval_seconds=interval,
                    folder=folder,
                )
                reports = run_due(folder=folder)
                if reports:
                    _print_reports(reports, stream)
            except Exception:  # Keep the scheduler alive after an unexpected error.
                traceback.print_exc()
            if stop.wait(interval):
                break
    finally:
        clear_scheduler_state(pid=os.getpid(), folder=folder)
        lock.release()
        if threading.current_thread() is threading.main_thread():
            for signum, handler in previous_handlers.items():
                try:
                    signal.signal(signum, handler)
                except (ValueError, OSError):
                    pass
    print("Stopped the PyMorph Studio scheduler.", file=stream)
    return 0


def _status(*, folder: Any = None, out: TextIO | None = None) -> int:
    stream = out or sys.stdout
    status = scheduler_status(folder)
    print(status["message"], file=stream)
    if status["headless"]:
        print(
            f"Headless scheduler PID {status['pid']}, started {status['started_at']}, "
            f"last check {status['last_check_at']}",
            file=stream,
        )
    schedules = list_schedules(folder=folder)
    if not schedules:
        print("No saved schedules.", file=stream)
        return 0
    enabled = [item for item in schedules if item.get("enabled")]
    if not enabled:
        print("No enabled schedules.", file=stream)
        return 0
    for item in enabled:
        path = str(item.get("project_path") or "")
        label = Path(path).stem if path else "project"
        if path and Path(path).is_file():
            try:
                name = str(load_project_file(path).get("name") or "").strip()
                if name:
                    label = name
            except Exception:
                pass
        next_run = item.get("next_run_at") or "not planned"
        print(f"ON      {label} ({path})  next {next_run}", file=stream)
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pymorph schedule",
        description="Run PyMorph Studio schedules without the browser or web app.",
    )
    subparsers = parser.add_subparsers(dest="command")
    run = subparsers.add_parser("run", help="Start the scheduler loop, or run due schedules once with --once")
    run.add_argument("--once", action="store_true", help="Run due schedules one time and exit")
    run.add_argument(
        "--interval",
        default=os.environ.get("PYMORPH_SCHEDULER_INTERVAL", str(DEFAULT_POLL_SECONDS)),
        metavar="SECONDS",
        help="Seconds between checks (default 2, minimum 0.2)",
    )
    subparsers.add_parser("status", help="Show the scheduler state and enabled schedules")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    try:
        args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as exc:
        return int(exc.code or 0)
    if args.command == "status":
        return _status()
    if args.command == "run":
        try:
            if args.once:
                return _run_once()
            return _run_loop(interval=_poll_seconds(args.interval))
        except SchedulerLockBusy as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        except MorphError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
