"""Self-check and regression runner for PyMorph Studio.

``pymorph test`` (or ``python app.py test``) runs three checks:

1. A syntax check of every Python file in the pymorph package.
2. A syntax check of ``static/app.js`` with Node.js, when node is installed.
3. The full unittest regression suite in ``tests/``.

Exit code 0 means every check passed.
"""

from __future__ import annotations

import argparse
import compileall
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path


def _app_root() -> Path:
    from .server import APP_ROOT

    return APP_ROOT


def _tests_dir(root: Path) -> Path | None:
    here = Path(__file__).resolve().parent
    candidates = [Path.cwd() / "tests", root / "tests", here.parent / "tests"]
    seen: set[Path] = set()
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if resolved in seen:
            continue
        seen.add(resolved)
        if resolved.is_dir() and any(resolved.glob("test_*.py")):
            return resolved
    return None


def _check_js(root: Path) -> tuple[bool, str]:
    script = root / "static" / "app.js"
    if not script.is_file():
        return True, "skipped (static/app.js was not found)"
    node = shutil.which("node")
    if not node:
        return True, "skipped (node is not installed)"
    try:
        proc = subprocess.run(
            [node, "--check", str(script)], capture_output=True, text=True, timeout=60
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"could not run node: {exc}"
    if proc.returncode != 0:
        return False, (proc.stderr or proc.stdout or "node --check failed").strip()
    return True, "ok"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pymorph test",
        description="Run syntax checks and the PyMorph Studio regression suite.",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Show each test name")
    try:
        args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as exc:
        return int(exc.code or 0)

    root = _app_root()
    package_dir = Path(__file__).resolve().parent
    print("PyMorph Studio self-test")
    print(f"App folder:  {root}")
    print(f"Python:      {sys.version.split()[0]} ({sys.executable})")
    print("")
    ok = True

    print("[1/3] Python syntax check ... ", end="", flush=True)
    if compileall.compile_dir(str(package_dir), quiet=1, force=True):
        print("OK")
    else:
        print("FAILED")
        ok = False

    print("[2/3] Browser script syntax check ... ", end="", flush=True)
    js_ok, js_message = _check_js(root)
    if js_ok:
        print("OK" if js_message == "ok" else js_message)
    else:
        print("FAILED")
        print(js_message)
        ok = False

    tests = _tests_dir(root)
    if tests is None:
        print("[3/3] Regression tests ... NOT FOUND")
        print("  The tests folder was not found. Run pymorph test from the source folder (it needs tests/test_*.py).")
        return 1
    print(f"[3/3] Regression tests in {tests}")
    sys.stdout.flush()
    for entry in (str(tests), str(tests.parent)):
        if entry not in sys.path:
            sys.path.insert(0, entry)
    try:
        os.chdir(str(tests.parent))
    except OSError:
        pass
    suite = unittest.TestLoader().discover(str(tests), pattern="test_*.py", top_level_dir=str(tests))
    verbosity = 2 if args.verbose else 1
    result = unittest.TextTestRunner(verbosity=verbosity).run(suite)
    print("")
    if not result.wasSuccessful():
        ok = False
    if ok:
        print(f"Self-test passed. {result.testsRun} tests ran.")
        return 0
    print("Self-test failed.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
