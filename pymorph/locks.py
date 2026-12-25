"""Per-project run locks.

A lock file stops two runs of the same project (from the Run button, the CLI,
or the scheduler) from writing the same export at the same time. Locks live in
``.pymorph_data/locks``. Set ``PYMORPH_LOCK_STALE_SECONDS`` to change the
default stale timeout (6 hours).
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from .runtime import data_dir
from .table import ProjectError

DEFAULT_STALE_SECONDS = 6 * 3600


class LockBusy(ProjectError):
    """Another run already holds the lock for this project."""

    def __init__(self, message: str, *, project_path: str, owner: str = "", started_at: Any = None, pid: Any = None, lock_file: str = "") -> None:
        super().__init__(message)
        self.project_path = project_path
        self.owner = owner
        self.started_at = started_at
        self.pid = pid
        self.lock_file = lock_file


class ProjectLock:
    """A held project lock. Call release() when the run ends."""

    def __init__(self, project_path: str, lock_file: Path, token: str, info: dict[str, Any]) -> None:
        self.project_path = project_path
        self.lock_file = lock_file
        self.token = token
        self.info = info
        self._released = False

    @property
    def released(self) -> bool:
        return self._released

    def release(self) -> None:
        if self._released:
            return
        self._released = True
        try:
            current = json.loads(self.lock_file.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeDecodeError):
            return
        if isinstance(current, dict) and current.get("token") == self.token:
            try:
                self.lock_file.unlink()
            except OSError:
                pass

    def __enter__(self) -> "ProjectLock":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()


def _resolved(project_path) -> str:
    return str(Path(project_path).expanduser().resolve())


def lock_path(project_path, folder=None) -> Path:
    """Return the lock file path for a project. ``folder`` overrides the lock folder."""
    base = Path(folder) if folder else data_dir() / "locks"
    digest = hashlib.sha1(_resolved(project_path).encode("utf-8")).hexdigest()
    return base / f"{digest}.lock"


def _env_stale_seconds() -> float:
    raw = os.environ.get("PYMORPH_LOCK_STALE_SECONDS", "").strip()
    if not raw:
        return float(DEFAULT_STALE_SECONDS)
    try:
        value = float(raw)
    except ValueError:
        return float(DEFAULT_STALE_SECONDS)
    if value != value:
        return float(DEFAULT_STALE_SECONDS)
    return max(0.0, value)


def _windows_pid_alive(pid: int) -> bool:
    """Check a PID on Windows. os.kill(pid, 0) is CTRL_C_EVENT there and must not be used."""
    import ctypes
    from ctypes import wintypes

    # PROCESS_QUERY_LIMITED_INFORMATION also works for processes of other users.
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    handle = kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        # Access denied (5) means the process exists but belongs to another user.
        return ctypes.get_last_error() == 5
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return True
        return code.value == 259  # STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)


def _pid_alive(pid: Any) -> bool:
    try:
        number = int(pid)
    except (TypeError, ValueError):
        return False
    if number <= 0:
        return False
    if os.name == "nt":
        return _windows_pid_alive(number)
    try:
        os.kill(number, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        # On platforms where os.kill(pid, 0) is not a reliable probe, trust the age timeout.
        return True
    return True


def _read_info(lock_file: Path) -> dict[str, Any] | None:
    try:
        raw = json.loads(lock_file.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    return raw if isinstance(raw, dict) else None


def _is_stale(info: dict[str, Any] | None, lock_file: Path, now: float, limit: float) -> bool:
    if info is None:
        try:
            age = now - lock_file.stat().st_mtime
        except OSError:
            return True
        return age >= limit
    pid = info.get("pid")
    if not _pid_alive(pid):
        return True
    started = info.get("started_at")
    try:
        started_value = float(started)
    except (TypeError, ValueError):
        try:
            age = now - lock_file.stat().st_mtime
        except OSError:
            return True
        return age >= limit
    return (now - started_value) >= limit


def _busy_message(info: dict[str, Any] | None, lock_file: Path) -> str:
    owner = "run"
    started_text = "unknown time"
    if info:
        owner = str(info.get("owner") or owner)
        started = info.get("started_at")
        try:
            started_text = datetime.fromtimestamp(float(started)).strftime("%H:%M:%S")
        except (TypeError, ValueError, OSError, OverflowError):
            pass
    return (
        f"Another run is already active for this project (started {started_text}, owner {owner}). "
        f"Wait for it to finish, or remove the lock file if it is stale: {lock_file}"
    )


def acquire_project_lock(
    project_path,
    *,
    owner: str = "run",
    stale_seconds: float | None = None,
    folder=None,
) -> ProjectLock:
    """Acquire the run lock for a project or raise LockBusy."""
    project = _resolved(project_path)
    path = lock_path(project, folder)
    limit = _env_stale_seconds() if stale_seconds is None else max(0.0, float(stale_seconds))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ProjectError(f"Could not create the lock folder: {exc.strerror or exc}") from None
    for _attempt in range(2):
        token = uuid.uuid4().hex
        info = {
            "pid": os.getpid(),
            "owner": str(owner or "run"),
            "started_at": time.time(),
            "project": project,
            "token": token,
        }
        payload = json.dumps(info, ensure_ascii=False, indent=2).encode("utf-8")
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            existing = _read_info(path)
            now = time.time()
            if _is_stale(existing, path, now, limit):
                try:
                    path.unlink()
                except FileNotFoundError:
                    pass
                except OSError:
                    pass
                continue
            raise LockBusy(
                _busy_message(existing, path),
                project_path=project,
                owner=str((existing or {}).get("owner") or ""),
                started_at=(existing or {}).get("started_at"),
                pid=(existing or {}).get("pid"),
                lock_file=str(path),
            ) from None
        except OSError as exc:
            raise ProjectError(f"Could not create the lock file: {exc.strerror or exc}") from None
        try:
            os.write(fd, payload)
        finally:
            os.close(fd)
        return ProjectLock(project, path, token, info)
    existing = _read_info(path)
    raise LockBusy(
        _busy_message(existing, path),
        project_path=project,
        owner=str((existing or {}).get("owner") or ""),
        started_at=(existing or {}).get("started_at"),
        pid=(existing or {}).get("pid"),
        lock_file=str(path),
    )


def lock_status(project_path, *, folder=None) -> dict[str, Any] | None:
    """Return the current lock data with a 'stale' flag, or None when unlocked."""
    path = lock_path(project_path, folder)
    if not path.exists():
        return None
    info = _read_info(path)
    limit = _env_stale_seconds()
    if info is None:
        return {"stale": True, "error": "The lock file is unreadable.", "lock_file": str(path)}
    result = dict(info)
    result["stale"] = _is_stale(info, path, time.time(), limit)
    result["lock_file"] = str(path)
    return result
