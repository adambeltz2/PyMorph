#!/usr/bin/env python3
"""Build a portable one-folder PyMorph Studio app on this computer.

Usage:
    python -m pip install pyinstaller
    python packaging/build_executable.py [--clean]

The output is dist/pymorph-studio/ with pymorph-studio (pymorph-studio.exe on
Windows) inside. The folder contains Python and every required package, so the
person who runs it does not install Python.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "packaging" / "pymorph.spec"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build a portable PyMorph Studio app with PyInstaller.")
    parser.add_argument("--clean", action="store_true", help="Remove old build/ and dist/ folders first.")
    args = parser.parse_args(argv)
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("PyInstaller is not installed. Run: python -m pip install pyinstaller", file=sys.stderr)
        return 2
    if not SPEC.is_file():
        print(f"Spec file not found: {SPEC}", file=sys.stderr)
        return 2
    if args.clean:
        shutil.rmtree(ROOT / "build" / "pyinstaller", ignore_errors=True)
        shutil.rmtree(ROOT / "dist" / "pymorph-studio", ignore_errors=True)
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--distpath",
        str(ROOT / "dist"),
        "--workpath",
        str(ROOT / "build" / "pyinstaller"),
        str(SPEC),
    ]
    print("Building PyMorph Studio for", sys.platform)
    print("Running:", " ".join(command))
    code = subprocess.call(command, cwd=str(ROOT))
    if code == 0:
        target = ROOT / "dist" / "pymorph-studio"
        exe_name = "pymorph-studio.exe" if sys.platform.startswith("win") else "pymorph-studio"
        print(f"Done. Start the app with: {target / exe_name}")
        print("The folder is not code-signed. Build on each operating system you want to support.")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
