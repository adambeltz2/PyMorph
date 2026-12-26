#!/usr/bin/env python3
"""Build a portable one-folder PyMorph Studio app on this computer.

Usage:
    python -m pip install pyinstaller
    python packaging/build_executable.py [--clean]
    python packaging/build_executable.py [--clean] --extras cloud,mysql

The output is dist/pymorph-studio/ with pymorph-studio (pymorph-studio.exe on
Windows) inside. The folder contains Python and every required package, so the
person who runs it does not install Python.

Use --extras to include optional packages in the bundle. Install the matching
extra in the build environment first (for example python -m pip install ".[cloud]").
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "packaging" / "pymorph.spec"

EXTRA_CHOICES: dict[str, tuple[str, ...]] = {
    "cloud": ("boto3", "paramiko"),
    "mysql": ("pymysql",),
    "sqlserver": ("pyodbc",),
    "secrets": ("keyring",),
}


def parse_extras(raw: str | None) -> list[str]:
    """Parse a comma-separated extra list. Raises ValueError for unknown values."""
    result: list[str] = []
    for part in str(raw or "").replace(";", ",").split(","):
        name = part.strip().lower()
        if not name:
            continue
        if name == "all":
            for key in EXTRA_CHOICES:
                if key not in result:
                    result.append(key)
            continue
        if name not in EXTRA_CHOICES:
            choices = ", ".join(EXTRA_CHOICES)
            raise ValueError(f"Unknown extra '{name}'. Choose: {choices}, or all.")
        if name not in result:
            result.append(name)
    return result


def missing_extra_packages(extras: list[str]) -> list[tuple[str, str]]:
    """Return (extra, module) pairs whose packages are not installed."""
    missing: list[tuple[str, str]] = []
    for extra in extras:
        for module in EXTRA_CHOICES.get(extra, ()):
            if importlib.util.find_spec(module) is None:
                missing.append((extra, module))
    return missing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build a portable PyMorph Studio app with PyInstaller.",
        epilog=(
            "Extras: cloud (S3 and SFTP), mysql, sqlserver, secrets, or all. "
            "Install each extra in the build environment before you build, for example: "
            'python -m pip install ".[cloud]"'
        ),
    )
    parser.add_argument("--clean", action="store_true", help="Remove old build/ and dist/ folders first.")
    parser.add_argument(
        "--extras",
        default="",
        metavar="LIST",
        help="Include optional packages: comma-separated cloud, mysql, sqlserver, secrets, or all.",
    )
    args = parser.parse_args(argv)
    try:
        extras = parse_extras(args.extras)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("PyInstaller is not installed. Run: python -m pip install pyinstaller", file=sys.stderr)
        return 2
    if not SPEC.is_file():
        print(f"Spec file not found: {SPEC}", file=sys.stderr)
        return 2
    missing = missing_extra_packages(extras)
    if missing:
        modules = ", ".join(sorted({module for _extra, module in missing}))
        extra_names = ",".join(dict.fromkeys(extra for extra, _module in missing))
        print(f"Missing packages for --extras {extra_names}: {modules}", file=sys.stderr)
        print(f'Install them first: python -m pip install ".[{extra_names}]"', file=sys.stderr)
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
    env = dict(os.environ)
    if extras:
        env["PYMORPH_BUILD_EXTRAS"] = ",".join(extras)
    else:
        env.pop("PYMORPH_BUILD_EXTRAS", None)
    print("Building PyMorph Studio for", sys.platform)
    if extras:
        print("Including optional packages:", ", ".join(extras))
    print("Running:", " ".join(command))
    code = subprocess.call(command, cwd=str(ROOT), env=env)
    if code == 0:
        target = ROOT / "dist" / "pymorph-studio"
        exe_name = "pymorph-studio.exe" if sys.platform.startswith("win") else "pymorph-studio"
        print(f"Done. Start the app with: {target / exe_name}")
        print("The folder is not code-signed. Build on each operating system you want to support.")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
