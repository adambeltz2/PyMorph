"""Entry point for the ``pymorph`` command and ``app.py``.

    pymorph                      Start the local browser app
    pymorph --port 3001          Start the app on another port
    pymorph --check              Check Python, packages, write access, and port 3000
    pymorph verify               Check this install, bundle, or Docker image
    pymorph run project.pymorph  Run a project from the terminal
    pymorph connections test project.pymorph   Test the saved API connections
    pymorph connections test --shared          Test the shared API connections
    pymorph schedule run         Run schedules without the app window
    pymorph schedule status      Show the scheduler state and next runs
    pymorph test                 Run syntax checks and the regression suite
"""

from __future__ import annotations

import argparse
import importlib
import os
import socket
import sys
import tempfile
import threading
import webbrowser
from pathlib import Path
from typing import Any, TextIO

REQUIRED_PACKAGES = ("openpyxl", "psycopg", "pyarrow", "duckdb")

USAGE = """PyMorph Studio

Usage:
  pymorph [--host HOST] [--port PORT] [--no-browser]   Start the browser app
  pymorph --check [--host HOST] [--port PORT]          Check the install and port
  pymorph verify                                        Check this install, bundle, or Docker image
  pymorph run PROJECT [--base-dir DIR] [--param NAME=VALUE]... [--json]
  pymorph connections test PROJECT [--name NAME] [--base-dir DIR] [--json]
  pymorph connections test --shared [--name NAME] [--base-dir DIR] [--json]
  pymorph schedule run [--once] [--interval SECONDS]       Run schedules without the app
  pymorph schedule status                                  Show the scheduler state
  pymorph test                                          Run syntax checks and regression tests

Run "pymorph run --help" or "pymorph connections test --help" for options.
"""


def _can_open_browser(no_browser: bool) -> bool:
    if no_browser or os.environ.get("PYMORPH_NO_BROWSER"):
        return False
    if sys.platform in ("win32", "darwin"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def check_python() -> tuple[bool, str]:
    current = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if sys.version_info < (3, 10):
        return False, f"Python {current} is too old. Install Python 3.10 or newer."
    return True, f"Python {current} (3.10 or newer)"


def check_packages(module_names: tuple[str, ...] = REQUIRED_PACKAGES, importer: Any = None) -> tuple[bool, str]:
    load = importer or importlib.import_module
    missing: list[str] = []
    for name in module_names:
        try:
            load(name)
        except Exception:
            missing.append(name)
    if missing:
        return False, f"Missing packages: {', '.join(missing)}. Run: python -m pip install ."
    return True, f"All required packages are installed ({', '.join(module_names)})."


def check_write_access(folder: Path | str | None = None) -> tuple[bool, str]:
    if folder is None:
        from .runtime import data_dir

        folder = data_dir()
    path = Path(folder)
    try:
        path.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(prefix=".pymorph-check-", dir=str(path), delete=True) as handle:
            handle.write(b"ok")
            handle.flush()
        return True, f"Write access works in {path}"
    except OSError as exc:
        return False, f"Cannot write to {path}: {exc.strerror or exc}"


def check_port(host: str = "127.0.0.1", port: int = 3000) -> tuple[bool, str]:
    probe_host = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind((probe_host, int(port)))
        return True, f"Port {port} is free on {probe_host}"
    except OSError:
        return False, f"Port {port} on {probe_host} is in use. Stop the other program, or start with --port to pick another port."
    finally:
        sock.close()


def run_check(host: str = "127.0.0.1", port: int = 3000, out: TextIO | None = None, *, importer: Any = None, folder: Path | str | None = None) -> int:
    stream = out or sys.stdout
    checks = [
        ("Python", check_python()),
        ("Packages", check_packages(importer=importer)),
        ("Write access", check_write_access(folder)),
        ("Port", check_port(host, port)),
    ]
    print("PyMorph Studio environment check", file=stream)
    failed = 0
    for label, (ok, message) in checks:
        if not ok:
            failed += 1
        print(f"[{'OK' if ok else 'FAIL'}] {label}: {message}", file=stream)
    if failed:
        print(f"{failed} check{'s' if failed != 1 else ''} failed. Fix the items above and run pymorph --check again.", file=stream)
        return 1
    print("All checks passed.", file=stream)
    return 0


def _serve(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="pymorph",
        description="PyMorph Studio - visual data preparation in Python",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("PYMORPH_HOST", "127.0.0.1"),
        help="Interface to bind (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PORT", "3000")),
        help="Port to use (default: 3000)",
    )
    parser.add_argument("--no-browser", action="store_true", help="Do not open the browser automatically")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0)
    from .server import APP_ROOT, create_server

    try:
        server = create_server(args.host, args.port)
    except OSError as exc:
        print(f"Could not start PyMorph Studio on {args.host}:{args.port}: {exc}", file=sys.stderr)
        print("Tip: use --port to pick another port, or close the program already using this one.", file=sys.stderr)
        return 1
    shown_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    url = f"http://{shown_host}:{args.port}"
    print("PyMorph Studio is running.")
    print(f"Open {url} in your browser.")
    print(f"App folder: {APP_ROOT}")
    print("Press Ctrl+C to stop.")
    sys.stdout.flush()
    if _can_open_browser(args.no_browser):
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped PyMorph Studio.")
    finally:
        server.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in ("-h", "--help", "help") and len(args) == 1:
        print(USAGE)
        return 0
    if args and args[0] == "--version":
        from . import __version__

        print(f"PyMorph Studio {__version__}")
        return 0
    if args and args[0] == "--check":
        parser = argparse.ArgumentParser(prog="pymorph --check", description="Check the PyMorph Studio install.")
        parser.add_argument("--host", default=os.environ.get("PYMORPH_HOST", "127.0.0.1"), help="Interface the app will bind (default: 127.0.0.1)")
        parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "3000")), help="Port the app will use (default: 3000)")
        try:
            check_args = parser.parse_args(args[1:])
        except SystemExit as exc:
            return int(exc.code or 0)
        return run_check(check_args.host, check_args.port)
    if args and args[0] == "verify":
        from .verify import main as verify_main

        return verify_main(args[1:])
    if args and args[0] == "run":
        from .cli import main as run_main

        return run_main(args[1:])
    if args and args[0] == "connections":
        from .cli import connections_main

        return connections_main(args[1:])
    if args and args[0] == "schedule":
        from .schedule_cli import main as schedule_main

        return schedule_main(args[1:])
    if args and args[0] == "test":
        from .selftest import main as test_main

        return test_main(args[1:])
    if args and args[0] in ("serve", "start"):
        args = args[1:]
    return _serve(args)


if __name__ == "__main__":
    raise SystemExit(main())
