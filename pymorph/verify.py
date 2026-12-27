"""Install, bundle, and Docker image check for PyMorph Studio.

``pymorph verify`` checks the app that is running it:

1. Python and the required packages are installed.
2. The install folder can be written to.
3. The interface files, demo project, tutorial, and changelog are present.
4. The local server starts on a free port and serves the health route, browser
   page, browser script, and demo project preview.
5. A small workflow reads a CSV file, filters a row, and writes an export.

The check uses temporary folders and a free loopback port. It does not open
the browser, touch saved projects, or change the app folder. Exit code 0 means
every check passed. Exit code 1 means one or more checks failed.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path
from typing import Any, TextIO

APP_FILES = (
    "static/index.html",
    "static/app.js",
    "static/app.css",
    "examples/regional_sales.pymorph",
    "examples/data/orders.csv",
    "CHANGELOG.md",
)


def check_app_files(root: Path) -> tuple[bool, str]:
    missing = [name for name in APP_FILES if not (root / name).is_file()]
    tutorial = root / "tutorial"
    if not tutorial.is_dir() or not any(tutorial.glob("*.md")):
        missing.append("tutorial/*.md")
    if missing:
        return False, "Missing app files: " + ", ".join(missing)
    return True, f"Interface, demo project, tutorial, and changelog are in {root}"


def _open_local(url: str, timeout: float) -> Any:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return opener.open(url, timeout=timeout)


def check_server() -> tuple[bool, str]:
    from .server import create_server

    previous = os.environ.get("PYMORPH_DATA_DIR")
    server = None
    thread = None
    try:
        with tempfile.TemporaryDirectory(prefix="pymorph-verify-") as temp:
            os.environ["PYMORPH_DATA_DIR"] = temp
            server = create_server("127.0.0.1", 0)
            port = int(server.server_port)
            thread = threading.Thread(
                target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True
            )
            thread.start()
            base = f"http://127.0.0.1:{port}"
            with _open_local(base + "/api/health", 10) as response:
                health = json.loads(response.read().decode("utf-8"))
            if not (health.get("ok") is True and health.get("app") == "PyMorph Studio"):
                return False, f"Unexpected health response: {health!r}"
            with _open_local(base + "/", 10) as response:
                index = response.read().decode("utf-8", "replace")
            if "<title>PyMorph Studio</title>" not in index or "/static/app.js" not in index:
                return False, "The browser page is not the PyMorph Studio page."
            with _open_local(base + "/static/app.js", 15) as response:
                script = response.read().decode("utf-8", "replace")
            if len(script) < 1000:
                return False, "The browser script is empty or too small."
            with _open_local(base + "/api/state", 30) as response:
                state = json.loads(response.read().decode("utf-8"))
            run = state.get("results") if isinstance(state, dict) else None
            if not isinstance(run, dict) or not run.get("ok"):
                return False, "The demo project preview failed."
            return True, f"Health, page, script, and demo preview work on {base}"
    except Exception as exc:
        return False, f"Server check failed: {exc}"
    finally:
        if server is not None:
            try:
                server.shutdown()
            except Exception:
                pass
            if thread is not None:
                thread.join(timeout=5)
            server.server_close()
        if previous is None:
            os.environ.pop("PYMORPH_DATA_DIR", None)
        else:
            os.environ["PYMORPH_DATA_DIR"] = previous


def check_workflow() -> tuple[bool, str]:
    from .projects import new_project
    from .runner import run_project

    with tempfile.TemporaryDirectory(prefix="pymorph-verify-") as temp:
        folder = Path(temp)
        (folder / "items.csv").write_text(
            "name,status,amount\nA,Paid,10\nB,Open,20\n", encoding="utf-8"
        )
        project = new_project("Verify install")
        project["steps"] = [
            {
                "id": "src",
                "type": "source",
                "name": "Load items",
                "config": {
                    "path": "items.csv",
                    "format": "auto",
                    "delimiter": ",",
                    "encoding": "",
                    "sheet": "",
                    "record_path": "",
                    "row_path": "",
                    "flatten": False,
                    "columns": "",
                    "limit": "",
                    "incremental_column": "",
                    "incremental_initial": "",
                },
            },
            {
                "id": "flt",
                "type": "filter",
                "name": "Keep paid rows",
                "config": {
                    "match": "all",
                    "case_sensitive": False,
                    "conditions": [{"column": "status", "op": "eq", "value": "Paid"}],
                },
            },
            {
                "id": "exp",
                "type": "export",
                "name": "Export items",
                "config": {
                    "path": "exports/verify.csv",
                    "format": "csv",
                    "delimiter": ",",
                    "auto_export": True,
                },
            },
        ]
        try:
            result = run_project(
                project,
                str(folder),
                execute_exports=True,
                preview_limit=10,
                project_path=str(folder / "verify.pymorph"),
            )
        except Exception as exc:
            return False, f"Workflow check failed: {exc}"
        if not result.get("ok"):
            errors = [
                str(item.get("error"))
                for item in result.get("results", [])
                if isinstance(item, dict) and item.get("error")
            ]
            return False, "Workflow failed: " + ("; ".join(errors) or "unknown error")
        target = folder / "exports" / "verify.csv"
        if not target.is_file():
            return False, "The workflow did not write exports/verify.csv."
        try:
            with target.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.reader(handle))
        except OSError as exc:
            return False, f"Could not read the export file: {exc}"
        if (
            len(rows) != 2
            or rows[0] != ["name", "status", "amount"]
            or rows[1][0] != "A"
            or rows[1][1] != "Paid"
        ):
            return False, f"Unexpected export rows: {rows!r}"
        return True, "Read 2 rows, kept 1 row, and wrote exports/verify.csv"


def run_verify(out: TextIO | None = None, *, root: Path | None = None) -> int:
    from . import __version__
    from .launcher import check_packages, check_python, check_write_access
    from .server import APP_ROOT

    stream = out or sys.stdout
    app_root = Path(root) if root is not None else APP_ROOT
    print("PyMorph Studio install check", file=stream)
    print(f"App folder: {app_root}", file=stream)
    print(f"Version:    {__version__}", file=stream)
    print("", file=stream)
    with tempfile.TemporaryDirectory(prefix="pymorph-verify-") as temp:
        checks = [
            ("Python", check_python()),
            ("Packages", check_packages()),
            ("Write access", check_write_access(temp)),
            ("App files", check_app_files(app_root)),
            ("Server", check_server()),
            ("Workflow", check_workflow()),
        ]
    failed = 0
    for label, (ok, message) in checks:
        if not ok:
            failed += 1
        print(f"[{'OK' if ok else 'FAIL'}] {label}: {message}", file=stream)
    if failed:
        print(
            f"{failed} check{'s' if failed != 1 else ''} failed. Fix the items above and run pymorph verify again.",
            file=stream,
        )
        return 1
    print("Install check passed. This app can serve the interface and run a workflow.", file=stream)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pymorph verify",
        description="Check this PyMorph Studio install, bundle, or Docker image.",
    )
    try:
        parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as exc:
        return int(exc.code or 0)
    return run_verify()


if __name__ == "__main__":
    raise SystemExit(main())
