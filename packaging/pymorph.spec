# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for a one-folder PyMorph Studio app.

Build on each target operating system with:
    python packaging/build_executable.py

Output: dist/pymorph-studio/ (pymorph-studio or pymorph-studio.exe inside).
"""

import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve().parent
BUILD_EXTRAS = {
    part.strip().lower()
    for part in os.environ.get("PYMORPH_BUILD_EXTRAS", "").split(",")
    if part.strip()
}
EXTRA_PACKAGES = {
    "cloud": ("boto3", "paramiko"),
    "mysql": ("pymysql",),
    "sqlserver": ("pyodbc",),
    "secrets": ("keyring",),
}

datas = [
    (str(ROOT / "static"), "static"),
    (str(ROOT / "examples"), "examples"),
    (str(ROOT / "tutorial"), "tutorial"),
    (str(ROOT / "CHANGELOG.md"), "."),
    (str(ROOT / "LICENSE"), "."),
]
binaries = []
hiddenimports = [
    "pymorph.server",
    "pymorph.launcher",
    "pymorph.cli",
    "pymorph.schedule_cli",
    "pymorph.selftest",
    "pymorph.scheduler",
    "pymorph.verify",
]

packages = ["pyarrow", "duckdb", "psycopg", "openpyxl"]
for extra in sorted(BUILD_EXTRAS):
    for package in EXTRA_PACKAGES.get(extra, ()):
        if package not in packages:
            packages.append(package)

for package in packages:
    try:
        package_datas, package_binaries, package_hidden = collect_all(package)
    except Exception:
        continue
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hidden

a = Analysis(
    [str(ROOT / "app.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "IPython", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="pymorph-studio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="pymorph-studio",
)
