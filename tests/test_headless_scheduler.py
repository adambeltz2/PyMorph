"""Tests for the headless scheduler, its lock, and its state in the app."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pymorph.history import load_runs
from pymorph.projects import normalize_project, save_project_file
from pymorph.schedule_cli import main as schedule_main
from pymorph.scheduler import (
    SchedulerLockBusy,
    SchedulerThread,
    acquire_scheduler_lock,
    clear_scheduler_state,
    get_schedule,
    list_schedules,
    scheduler_status,
    set_schedule,
    try_acquire_scheduler_lock,
    write_scheduler_state,
)
from pymorph.server import create_server

try:
    from tests.support import ROOT
except ImportError:  # unittest discovery with tests/ as the top-level folder
    from support import ROOT

UTC = timezone.utc
SALES_CSV = "region,amount\nWest,10\nEast,20\nWest,5\n"


def real_project(name: str = "Headless flow") -> dict:
    return normalize_project(
        {
            "name": name,
            "steps": [
                {"id": "src", "type": "source", "name": "Load sales", "config": {"path": "sales.csv", "format": "csv"}},
                {"id": "exp", "type": "export", "name": "Export", "config": {"path": "out/summary.csv", "format": "csv"}},
            ],
        }
    )


class WebhookServer:
    def __init__(self) -> None:
        self.requests: list[dict] = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length).decode("utf-8")
                try:
                    parsed = json.loads(body)
                except ValueError:
                    parsed = None
                owner.requests.append(
                    {
                        "path": self.path,
                        "headers": {key.lower(): value for key, value in self.headers.items()},
                        "body": parsed,
                    }
                )
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"ok")

            def log_message(self, format, *args):  # noqa: A002
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/hook"

    def close(self) -> None:
        self.server.shutdown()
        self.thread.join(timeout=5)
        self.server.server_close()


class HeadlessSchedulerTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self._old_data = os.environ.get("PYMORPH_DATA_DIR")
        self.runtime = self.tmp / "runtime"
        os.environ["PYMORPH_DATA_DIR"] = str(self.runtime)
        (self.tmp / "sales.csv").write_text(SALES_CSV, encoding="utf-8")
        self.webhook = WebhookServer()
        self.procs: list[subprocess.Popen] = []
        self.servers: list = []

    def tearDown(self):
        for proc in self.procs:
            if proc.poll() is None:
                proc.kill()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
        for server, thread in self.servers:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()
        self.webhook.close()
        if self._old_data is None:
            os.environ.pop("PYMORPH_DATA_DIR", None)
        else:
            os.environ["PYMORPH_DATA_DIR"] = self._old_data
        self._tmp.cleanup()

    def save_project(self, name: str, project: dict | None = None) -> str:
        target = self.tmp / f"{name}.pymorph"
        save_project_file(project or real_project(), str(target))
        return str(target)

    def due_daily_schedule(self, path: str, **extra) -> dict:
        yesterday = datetime.now(UTC) - timedelta(days=1)
        start = yesterday.replace(hour=8, minute=0, second=0, microsecond=0)
        return set_schedule(
            path,
            True,
            60,
            schedule_mode="daily",
            time_of_day="09:00",
            timezone="UTC",
            alert_webhook=self.webhook.url,
            alert_retries=0,
            now=start,
            **extra,
        )

    def test_scheduler_lock_and_status(self):
        folder = self.tmp / "lock-folder"
        self.assertEqual(scheduler_status(folder=folder)["message"], "Runs without the app: off")
        self.assertFalse(scheduler_status(folder=folder)["headless"])
        lock = acquire_scheduler_lock(owner="headless", folder=folder)
        try:
            with self.assertRaises(SchedulerLockBusy) as caught:
                acquire_scheduler_lock(owner="second", folder=folder, wait=0.0)
            self.assertIn("Another PyMorph scheduler is already running", str(caught.exception))
            self.assertEqual(caught.exception.owner, "headless")
            self.assertIsNone(try_acquire_scheduler_lock(owner="app", folder=folder))
            # The state file alone is not enough: the same PID must own the lock.
            write_scheduler_state(started_at="2026-01-01T00:00:00Z", last_check_at="2026-01-01T00:00:01Z", folder=folder)
            started = scheduler_status(folder=folder)
            self.assertTrue(started["headless"])
            self.assertEqual(started["message"], "Runs without the app: on")
            self.assertEqual(started["pid"], os.getpid())
            clear_scheduler_state(pid=os.getpid(), folder=folder)
            self.assertFalse(scheduler_status(folder=folder)["headless"])
        finally:
            lock.release()
        again = try_acquire_scheduler_lock(owner="app", folder=folder)
        self.assertIsNotNone(again)
        again.release()

    def test_run_once_runs_due_daily_schedule_writes_history_and_sends_alert(self):
        path = self.save_project("daily")
        self.due_daily_schedule(path, alert_on_success=True)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = schedule_main(["run", "--once"])
        self.assertEqual(code, 0, out.getvalue())
        self.assertIn("OK", out.getvalue())
        self.assertTrue((self.tmp / "out" / "summary.csv").is_file())
        history = load_runs(path)
        self.assertEqual(history["total"], 1)
        entry = history["entries"][0]
        self.assertEqual(entry["trigger"], "schedule")
        self.assertTrue(entry["ok"])
        self.assertEqual(entry["exported"][0]["path"], "out/summary.csv")
        self.assertEqual(len(self.webhook.requests), 1)
        payload = self.webhook.requests[0]["body"]
        self.assertEqual(payload["event"], "run-succeeded")
        self.assertEqual(payload["project_name"], "Headless flow")
        self.assertEqual(payload["trigger"], "schedule")
        self.assertEqual(self.webhook.requests[0]["headers"].get("x-pymorph-event"), "run-succeeded")
        entry_after = get_schedule(path)
        self.assertIsNotNone(entry_after["last_run_at"])
        self.assertGreater(entry_after["next_run_at"], datetime.now(UTC).isoformat(timespec="seconds"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(schedule_main(["run", "--once"]), 0)
        self.assertIn("No schedules are due.", out.getvalue())
        self.assertEqual(load_runs(path)["total"], 1)

    def test_run_once_failure_returns_1_and_sends_failure_alert(self):
        project = real_project("Needs a parameter")
        project["params"] = [{"name": "region", "default": "", "description": "Needed"}]
        path = self.save_project("needs_param", project)
        self.due_daily_schedule(path)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = schedule_main(["run", "--once"])
        self.assertEqual(code, 1)
        self.assertIn("FAILED", out.getvalue())
        history = load_runs(path)
        self.assertEqual(history["total"], 1)
        self.assertFalse(history["entries"][0]["ok"])
        self.assertEqual(len(self.webhook.requests), 1)
        payload = self.webhook.requests[0]["body"]
        self.assertEqual(payload["event"], "run-failed")
        self.assertIn("Parameter 'region' has no value", payload["error"])
        self.assertEqual(history["entries"][0]["alert"]["ok"], True)

    def test_schedule_status_command(self):
        path = self.save_project("status", real_project("Status flow"))
        self.due_daily_schedule(path)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = schedule_main(["status"])
        self.assertEqual(code, 0)
        text = out.getvalue()
        self.assertIn("Runs without the app: off", text)
        self.assertIn("Status flow", text)
        self.assertIn("next", text)
        schedules = list_schedules()
        self.assertEqual(len(schedules), 1)
        self.assertEqual(schedules[0]["project_path"], path)
        self.assertTrue(schedules[0]["enabled"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(schedule_main([]), 2)

    def test_app_scheduler_skips_runs_while_another_scheduler_holds_the_lock(self):
        path = self.save_project("thread", real_project("Thread flow"))
        self.due_daily_schedule(path)
        lock = acquire_scheduler_lock(owner="headless", folder=self.runtime)
        thread = SchedulerThread(0.05)
        thread.start()
        try:
            time.sleep(0.3)
            self.assertEqual(load_runs(path)["total"], 0)
        finally:
            lock.release()
        try:
            deadline = time.time() + 8
            while time.time() < deadline and load_runs(path)["total"] < 1:
                time.sleep(0.05)
        finally:
            thread.stop()
            thread.join(timeout=3)
        self.assertGreaterEqual(load_runs(path)["total"], 1)

    def test_headless_process_holds_lock_and_is_shown_in_the_app(self):
        path = self.save_project("process", real_project("Process flow"))
        env = dict(os.environ)
        env["PYMORPH_DATA_DIR"] = str(self.runtime)
        env["PYTHONPATH"] = str(ROOT) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        proc = subprocess.Popen(
            [sys.executable, "-m", "pymorph.launcher", "schedule", "run", "--interval", "0.2"],
            cwd=str(ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        self.procs.append(proc)
        deadline = time.time() + 12
        while time.time() < deadline and not scheduler_status()["headless"]:
            if proc.poll() is not None:
                self.fail(f"The headless scheduler exited early: {proc.stdout.read() if proc.stdout else ''}")
            time.sleep(0.05)
        self.assertTrue(scheduler_status()["headless"], "The headless scheduler did not start")
        self.assertEqual(scheduler_status()["message"], "Runs without the app: on")

        second = subprocess.run(
            [sys.executable, "-m", "pymorph.launcher", "schedule", "run", "--once"],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(second.returncode, 1, second.stdout)
        self.assertIn("Another PyMorph scheduler is already running", second.stderr)

        server = create_server("127.0.0.1", 0)
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        self.servers.append((server, server_thread))
        query = "?project_path=" + urllib.request.quote(path)
        with urllib.request.urlopen(f"http://127.0.0.1:{server.server_address[1]}/api/schedule{query}", timeout=15) as response:
            payload = json.loads(response.read().decode("utf-8"))
        self.assertTrue(payload["scheduler"]["headless"])
        self.assertEqual(payload["scheduler"]["message"], "Runs without the app: on")
        self.assertEqual(payload["scheduler"]["pid"], proc.pid)

        proc.terminate()
        output, _ = proc.communicate(timeout=8)
        self.procs.remove(proc)
        if os.name != "nt":
            self.assertEqual(proc.returncode, 0, output)
            self.assertIn("Stopped the PyMorph Studio scheduler.", output)
        deadline = time.time() + 5
        while time.time() < deadline and scheduler_status()["headless"]:
            time.sleep(0.05)
        self.assertFalse(scheduler_status()["headless"])
        self.assertEqual(scheduler_status()["message"], "Runs without the app: off")
        lock = try_acquire_scheduler_lock(owner="test")
        self.assertIsNotNone(lock)
        if lock is not None:
            lock.release()


if __name__ == "__main__":
    unittest.main()
