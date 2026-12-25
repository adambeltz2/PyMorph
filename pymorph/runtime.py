"""Shared runtime storage for PyMorph Studio.

Runtime files live in ``.pymorph_data`` inside the app folder. Set the
environment variable ``PYMORPH_DATA_DIR`` to keep them somewhere else.
"""

from __future__ import annotations

import os
from pathlib import Path

DATA_DIR_NAME = ".pymorph_data"
APP_FOLDER = Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    raw = os.environ.get("PYMORPH_DATA_DIR", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return APP_FOLDER / DATA_DIR_NAME


def ensure_data_dir() -> Path:
    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def memory_usage_mb() -> float:
    """Best-effort process memory use in megabytes (0 when unknown)."""
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            class _ProcessMemoryCounters(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            counters = _ProcessMemoryCounters()
            counters.cb = ctypes.sizeof(_ProcessMemoryCounters)
            process = ctypes.windll.kernel32.GetCurrentProcess()
            if ctypes.windll.psapi.GetProcessMemoryInfo(process, ctypes.byref(counters), counters.cb):
                return float(counters.WorkingSetSize) / (1024.0 * 1024.0)
            return 0.0
        import resource
        import sys

        usage = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        if sys.platform == "darwin":
            return usage / (1024.0 * 1024.0)
        return usage / 1024.0
    except Exception:
        return 0.0


def memory_limit_mb(default: float = 2048.0) -> float:
    raw = os.environ.get("PYMORPH_MEMORY_LIMIT_MB", "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
        return value if value > 0 else default
    except ValueError:
        return default


def memory_warning_mb() -> str | None:
    """Return a warning when process memory use is above the configured limit."""
    usage = memory_usage_mb()
    limit = memory_limit_mb()
    if usage > 0 and usage > limit:
        return (
            f"Memory use is {usage:.0f} MB, above the PYMORPH_MEMORY_LIMIT_MB limit of {limit:.0f} MB. "
            "Use fewer columns, a row limit, or a smaller file to free memory."
        )
    return None
