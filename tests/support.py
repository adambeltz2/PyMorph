"""Shared helpers for the PyMorph Studio test suite.

Keep this module free of test cases. It holds small, reusable tools that many
test files need: project paths, module checks, temporary environment changes,
step helpers, a local SFTP test server, and the temporary app server used by
browser tests.
"""

from __future__ import annotations

import importlib.util
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from pymorph.steps import StepContext, execute_step
from pymorph.table import Table

ROOT = Path(__file__).resolve().parent.parent


def has_module(module: str) -> bool:
    """Return True when an optional package can be imported."""
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def free_port() -> int:
    """Return a free TCP port on 127.0.0.1."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


def plain_temp_dir(prefix: str) -> Path:
    """Make a temp folder with the normal permissions of the system temp location.

    Python 3.12+ gives tempfile.mkdtemp folders an owner-only ACL on Windows,
    and the PostgreSQL initdb bundled with pgserver cannot use such folders.
    """
    base = Path(tempfile.gettempdir())
    for _ in range(20):
        candidate = base / f"{prefix}{secrets.token_hex(6)}"
        try:
            candidate.mkdir()
        except FileExistsError:
            continue
        return candidate
    raise RuntimeError(f"could not create a temporary folder with prefix {prefix!r}")


def wait_for_http(url: str, timeout: float = 20.0, process: Any = None) -> bool:
    """Wait until a URL returns HTTP 200. Stop early when the process exits."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if process is not None and process.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(0.1)
    return False


@contextmanager
def env_overrides(**values: Any) -> Iterator[None]:
    """Temporarily set environment variables and restore them afterwards.

    A value of None removes the variable for the block.
    """
    previous = {key: os.environ.get(key) for key in values}
    try:
        for key, value in values.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = str(value)
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def run_step(
    step_type: str,
    prev: Table | None,
    config: dict[str, Any],
    *,
    step_id: str = "s",
    outputs: dict[str, Table] | None = None,
    base_dir: str = ".",
    execute_exports: bool = False,
    connections: list[dict[str, Any]] | None = None,
    api_connections: list[dict[str, Any]] | None = None,
) -> Table:
    """Run one step against a previous table and return its output table."""
    step = {"id": step_id, "type": step_type, "name": "Step", "config": config}
    sent: dict[str, Table] = {step_id: prev} if prev is not None else {}
    if outputs:
        sent.update(outputs)
    context = StepContext(
        base_dir=base_dir,
        execute_exports=execute_exports,
        connections=list(connections or []),
        api_connections=list(api_connections or []),
    )
    return execute_step(step, prev, sent, context).table


def run_check_rules(
    table: Table,
    checks: Any,
    *,
    outputs: dict[str, Table] | None = None,
    step_id: str = "chk",
) -> Table:
    """Run Check data rules against a table. Extra outputs support reference rules."""
    return run_step("check", table, {"checks": checks}, step_id=step_id, outputs=outputs)


class SftpHarness:
    """A small password-only SFTP server that serves one local folder."""

    username = "alice"
    password = "sftp-live-pw"

    def __init__(self, root: str | Path) -> None:
        import paramiko

        self.root = str(root)
        self.host_key = paramiko.RSAKey.generate(2048)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.sock.settimeout(0.5)
        self.port = int(self.sock.getsockname()[1])
        self._stop = threading.Event()
        self._transports: list[Any] = []
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def _serve(self) -> None:
        import paramiko

        root = self.root
        expected_user = self.username
        expected_password = self.password

        class Auth(paramiko.ServerInterface):
            def check_channel_request(self, kind, chanid):
                if kind == "session":
                    return paramiko.OPEN_SUCCEEDED
                return paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

            def check_auth_password(self, username, password):
                if username == expected_user and password == expected_password:
                    return paramiko.AUTH_SUCCESSFUL
                return paramiko.AUTH_FAILED

            def get_allowed_auths(self, username):
                return "password"

        class StubSFTP(paramiko.SFTPServerInterface):
            def _local(self, path):
                return os.path.join(root, path.lstrip("/"))

            def open(self, path, flags, attr):
                local = self._local(path)
                if not os.path.isfile(local):
                    return paramiko.SFTP_NO_SUCH_FILE
                try:
                    flags |= getattr(os, "O_BINARY", 0)
                    mode = getattr(attr, "st_mode", None)
                    fd = os.open(local, flags, mode) if mode is not None else os.open(local, flags, 0o666)
                    if flags & os.O_WRONLY:
                        text_mode = "wb"
                    elif flags & os.O_RDWR:
                        text_mode = "r+b"
                    else:
                        text_mode = "rb"
                    handle = paramiko.SFTPHandle(flags)
                    handle.filename = local
                    handle.readfile = os.fdopen(fd, text_mode)
                    handle.writefile = handle.readfile
                    return handle
                except OSError:
                    return paramiko.SFTP_FAILURE

            def stat(self, path):
                try:
                    return paramiko.SFTPAttributes.from_stat(os.stat(self._local(path)))
                except OSError:
                    return paramiko.SFTP_NO_SUCH_FILE

            def lstat(self, path):
                return self.stat(path)

        while not self._stop.is_set():
            try:
                client, _ = self.sock.accept()
            except (socket.timeout, OSError):
                continue
            transport = paramiko.Transport(client)
            transport.add_server_key(self.host_key)
            transport.set_subsystem_handler("sftp", paramiko.SFTPServer, StubSFTP)
            try:
                transport.start_server(server=Auth())
            except Exception:
                transport.close()
                continue
            self._transports.append(transport)

    def start(self) -> "SftpHarness":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        try:
            self.sock.close()
        except OSError:
            pass
        for transport in self._transports:
            try:
                transport.close()
            except Exception:
                pass
        self._thread.join(timeout=5)


class AppServer:
    """Start a temporary copy of the app for browser tests.

    Copies static/, examples/, tutorial/, and CHANGELOG.md into a temp home,
    makes an empty projects/ folder there, starts app.py on a free port with a
    temp data folder, and waits for health.
    """

    def __init__(self, env: dict[str, Any] | None = None) -> None:
        self.extra_env = dict(env or {})
        self.home: Path | None = None
        self.data_dir: Path | None = None
        self.base = ""
        self.port = 0
        self.log_path: Path | None = None
        self.process: subprocess.Popen[bytes] | None = None
        self._log_file: Any = None
        self._home_tmp: tempfile.TemporaryDirectory[str] | None = None
        self._data_tmp: tempfile.TemporaryDirectory[str] | None = None

    def start(self) -> "AppServer":
        self._home_tmp = tempfile.TemporaryDirectory()
        home = Path(self._home_tmp.name) / "home"
        home.mkdir()
        for name in ("static", "examples", "tutorial"):
            shutil.copytree(
                ROOT / name,
                home / name,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pymorph_state.json", "exports"),
            )
        (home / "projects").mkdir()
        shutil.copy2(ROOT / "CHANGELOG.md", home / "CHANGELOG.md")
        self.home = home
        self._data_tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._data_tmp.name)
        self.port = free_port()
        self.base = f"http://127.0.0.1:{self.port}"
        env = dict(os.environ)
        env.update(
            {
                "PYMORPH_HOME": str(home),
                "PYMORPH_DATA_DIR": str(self.data_dir),
                "PYMORPH_SCHEDULER_INTERVAL": "3600",
                "PYMORPH_NO_BROWSER": "1",
                "PYMORPH_MEMORY_LIMIT_MB": "4096",
            }
        )
        env.update({key: str(value) for key, value in self.extra_env.items()})
        self.log_path = Path(self._data_tmp.name) / "server.log"
        self._log_file = open(self.log_path, "w", encoding="utf-8")
        self.process = subprocess.Popen(
            [sys.executable, str(ROOT / "app.py"), "--host", "127.0.0.1", "--port", str(self.port), "--no-browser"],
            cwd=str(ROOT),
            env=env,
            stdout=self._log_file,
            stderr=subprocess.STDOUT,
        )
        # The first import of the data libraries can be slow on macOS runners.
        start_timeout = 90 if sys.platform == "darwin" else 20
        if not wait_for_http(self.base + "/api/health", timeout=start_timeout, process=self.process):
            log = self.log_text()[-500:]
            self.stop()
            raise RuntimeError(f"Could not start the browser test server: {log}")
        return self

    def log_text(self) -> str:
        if self.log_path is None or not self.log_path.exists():
            return ""
        return self.log_path.read_text(encoding="utf-8", errors="replace")

    def stop(self) -> None:
        process, self.process = self.process, None
        if process is not None:
            try:
                process.terminate()
                process.wait(timeout=5)
            except Exception:
                try:
                    process.kill()
                except Exception:
                    pass
        if self._log_file is not None:
            try:
                self._log_file.close()
            except Exception:
                pass
            self._log_file = None
        for attr in ("_data_tmp", "_home_tmp"):
            tmp = getattr(self, attr)
            if tmp is not None:
                try:
                    tmp.cleanup()
                except Exception:
                    pass
                setattr(self, attr, None)
