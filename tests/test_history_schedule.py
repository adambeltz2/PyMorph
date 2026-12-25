"""Tests for run history, schedules, the scheduler thread, CLI history, and endpoints."""

from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pymorph import history as history_module
from pymorph.cli import main as cli_main
from pymorph.history import load_runs, make_entry, record_run
from pymorph.projects import normalize_project, save_project_file
from pymorph.scheduler import SchedulerThread, get_schedule, run_due, set_schedule
from pymorph.server import create_server
from pymorph.table import ProjectError, StepError

UTC = timezone.utc
NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)

SALES_CSV = "region,amount\nWest,10\nEast,20\nWest,5\n"


def sample_result(rows: int = 3) -> dict:
    return {
        "ok": True,
        "step_count": 2,
        "ok_count": 2,
        "error_count": 0,
        "duration_ms": 12.346,
        "exported": [
            {"step_id": "exp", "path": "out/a.csv", "rows": rows},
            {"step_id": "db", "kind": "database", "target": "orders", "rows": 2},
            {"step_id": "api", "kind": "api", "target": "https://example.test/rows", "rows": 1},
        ],
        "results": [
            {"id": "s1", "name": "Load", "status": "ok"},
            {"id": "s2", "name": "Bad step", "status": "error", "error": "Boom"},
        ],
    }


def real_project() -> dict:
    return normalize_project(
        {
            "name": "Scheduled flow",
            "steps": [
                {"id": "src", "type": "source", "name": "Load sales", "config": {"path": "sales.csv", "format": "csv"}},
                {"id": "exp", "type": "export", "name": "Export", "config": {"path": "out/summary.csv", "format": "csv"}},
            ],
        }
    )


class HistoryStorageTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()

    def tearDown(self):
        self._tmp.cleanup()

    def test_make_entry_from_result_and_failure(self):
        entry = make_entry(sample_result(), trigger="schedule", params={"region": "West"})
        self.assertTrue(entry["at"].endswith("Z"))
        self.assertEqual(entry["trigger"], "schedule")
        self.assertTrue(entry["ok"])
        self.assertEqual(entry["step_count"], 2)
        self.assertEqual(entry["ok_count"], 2)
        self.assertEqual(entry["error_count"], 0)
        self.assertAlmostEqual(entry["duration_ms"], 12.35, places=2)
        self.assertEqual(entry["params"], {"region": "West"})
        self.assertEqual(len(entry["exported"]), 3)
        self.assertEqual(entry["exported"][1], {"step_id": "db", "kind": "database", "path": None, "target": "orders", "rows": 2})
        self.assertEqual(entry["errors"], [{"step_id": "s2", "name": "Bad step", "error": "Boom"}])
        self.assertIsNone(entry["error"])
        failure = make_entry(None, trigger="unknown", error="No file")
        self.assertFalse(failure["ok"])
        self.assertEqual(failure["trigger"], "run")
        self.assertEqual(failure["error"], "No file")
        self.assertEqual(failure["step_count"], 0)

    def test_record_and_load_runs(self):
        path = self.tmp / "flow.pymorph"
        self.assertEqual(load_runs(str(path), folder=self.tmp), {"entries": [], "total": 0})
        self.assertEqual(load_runs("", folder=self.tmp), {"entries": [], "total": 0})
        self.assertIsNone(record_run("", sample_result(), folder=self.tmp))
        entry = record_run(str(path), sample_result(rows=5), trigger="run", params={"region": "West"}, folder=self.tmp)
        self.assertIsNotNone(entry)
        loaded = load_runs(str(path), folder=self.tmp)
        self.assertEqual(loaded["total"], 1)
        self.assertEqual(loaded["entries"][0], entry)
        self.assertTrue((self.tmp / "runs.json").is_file())
        # A different project has its own history.
        other = self.tmp / "other.pymorph"
        self.assertEqual(load_runs(str(other), folder=self.tmp)["total"], 0)
        record_run(str(other), None, trigger="cli", error="Project not found", folder=self.tmp)
        self.assertEqual(load_runs(str(other), folder=self.tmp)["entries"][0]["error"], "Project not found")
        self.assertEqual(load_runs(str(path), folder=self.tmp)["total"], 1)

    def test_history_is_newest_first_limited_and_capped(self):
        path = self.tmp / "flow.pymorph"
        for index in range(55):
            record_run(str(path), sample_result(rows=index), params={"run": str(index)}, folder=self.tmp)
        loaded = load_runs(str(path), limit=100, folder=self.tmp)
        self.assertEqual(loaded["total"], history_module.HISTORY_LIMIT)
        self.assertEqual(len(loaded["entries"]), 50)
        self.assertEqual(loaded["entries"][0]["params"]["run"], "54")
        self.assertEqual(loaded["entries"][0]["exported"][0]["rows"], 54)
        self.assertEqual(loaded["entries"][-1]["params"]["run"], "5")
        limited = load_runs(str(path), limit=3, folder=self.tmp)
        self.assertEqual(limited["total"], 50)
        self.assertEqual([item["params"]["run"] for item in limited["entries"]], ["54", "53", "52"])

    def test_corrupt_history_file_is_ignored(self):
        path = self.tmp / "flow.pymorph"
        (self.tmp / "runs.json").write_text("{not json", encoding="utf-8")
        self.assertEqual(load_runs(str(path), folder=self.tmp)["total"], 0)
        record_run(str(path), sample_result(), folder=self.tmp)
        self.assertEqual(load_runs(str(path), folder=self.tmp)["total"], 1)
        (self.tmp / "runs.json").write_text("[]", encoding="utf-8")
        self.assertEqual(load_runs(str(path), folder=self.tmp)["total"], 0)


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self._old_data = os.environ.get("PYMORPH_DATA_DIR")
        os.environ["PYMORPH_DATA_DIR"] = str(self.tmp / "runtime")
        self.folder = self.tmp / "sched"
        (self.tmp / "sales.csv").write_text(SALES_CSV, encoding="utf-8")

    def tearDown(self):
        if self._old_data is None:
            os.environ.pop("PYMORPH_DATA_DIR", None)
        else:
            os.environ["PYMORPH_DATA_DIR"] = self._old_data
        self._tmp.cleanup()

    def test_get_and_set_schedule(self):
        path = self.tmp / "flow.pymorph"
        default = get_schedule(str(path), folder=self.folder)
        self.assertFalse(default["enabled"])
        self.assertEqual(default["every_minutes"], 60)
        self.assertIsNone(default["next_run_at"])
        self.assertEqual(default["project_path"], str(path.resolve()))

        with self.assertRaisesRegex(ProjectError, "Choose a saved project"):
            set_schedule("", True, 5, folder=self.folder)
        for bad in (0, 10081, "abc", ""):
            with self.assertRaisesRegex(ProjectError, "whole number|must be between"):
                set_schedule(str(path), True, bad, folder=self.folder)

        entry = set_schedule(str(path), True, 15, folder=self.folder, now=NOW)
        self.assertTrue(entry["enabled"])
        self.assertEqual(entry["every_minutes"], 15)
        self.assertEqual(entry["next_run_at"], "2026-01-01T12:15:00Z")
        self.assertIsNone(entry["last_run_at"])
        self.assertTrue((self.folder / "schedules.json").is_file())

        kept = set_schedule(str(path), True, 15, folder=self.folder, now=NOW + timedelta(minutes=5))
        self.assertEqual(kept["next_run_at"], "2026-01-01T12:15:00Z")
        changed = set_schedule(str(path), True, 30, folder=self.folder, now=NOW + timedelta(minutes=5))
        self.assertEqual(changed["next_run_at"], "2026-01-01T12:35:00Z")

        off = set_schedule(str(path), False, 30, folder=self.folder, now=NOW + timedelta(minutes=10))
        self.assertFalse(off["enabled"])
        self.assertIsNone(off["next_run_at"])
        self.assertIsNone(off["last_run_at"])
        self.assertEqual(get_schedule(str(path), folder=self.folder)["next_run_at"], None)

        again = set_schedule(str(path), True, 30, folder=self.folder, now=NOW + timedelta(minutes=10))
        self.assertEqual(again["next_run_at"], "2026-01-01T12:40:00Z")

    def test_run_due_with_injected_runner(self):
        path = (self.tmp / "flow.pymorph").resolve()
        path.write_text("{}", encoding="utf-8")
        set_schedule(str(path), True, 10, folder=self.folder, now=NOW)
        calls: list[str] = []

        def ok_runner(project_path: str) -> dict:
            calls.append(project_path)
            return sample_result(rows=3)

        self.assertEqual(run_due(now=NOW + timedelta(minutes=9), folder=self.folder, execute=ok_runner), [])
        self.assertEqual(calls, [])
        due = NOW + timedelta(minutes=10)
        reports = run_due(now=due, folder=self.folder, execute=ok_runner)
        self.assertEqual(reports, [{"project_path": str(path), "ok": True, "error": None}])
        self.assertEqual(calls, [str(path)])
        history = load_runs(str(path))
        self.assertEqual(history["total"], 1)
        entry = history["entries"][0]
        self.assertEqual(entry["trigger"], "schedule")
        self.assertTrue(entry["ok"])
        self.assertEqual(entry["exported"][0]["path"], "out/a.csv")
        schedule = get_schedule(str(path), folder=self.folder)
        self.assertEqual(schedule["last_run_at"], "2026-01-01T12:10:00Z")
        self.assertEqual(schedule["next_run_at"], "2026-01-01T12:20:00Z")
        self.assertEqual(run_due(now=due, folder=self.folder, execute=ok_runner), [])
        self.assertEqual(len(calls), 1)

        def failing(project_path: str) -> dict:
            raise StepError("Boom from the project")

        reports = run_due(now=due + timedelta(minutes=10), folder=self.folder, execute=failing)
        self.assertFalse(reports[0]["ok"])
        self.assertEqual(reports[0]["error"], "Boom from the project")
        newest = load_runs(str(path))["entries"][0]
        self.assertFalse(newest["ok"])
        self.assertEqual(newest["trigger"], "schedule")
        self.assertEqual(newest["error"], "Boom from the project")

        def exploding(project_path: str) -> dict:
            raise RuntimeError("kaput")

        reports = run_due(now=due + timedelta(minutes=20), folder=self.folder, execute=exploding)
        self.assertFalse(reports[0]["ok"])
        self.assertIn("Unexpected error (RuntimeError): kaput", reports[0]["error"])

        missing = (self.tmp / "missing.pymorph").resolve()
        set_schedule(str(missing), True, 5, folder=self.folder, now=NOW)
        reports = run_due(now=NOW + timedelta(minutes=5), folder=self.folder, execute=ok_runner)
        self.assertEqual(len(reports), 1)
        self.assertFalse(reports[0]["ok"])
        self.assertEqual(reports[0]["error"], f"Project file not found: {missing}")
        self.assertFalse(load_runs(str(missing))["entries"][0]["ok"])

        set_schedule(str(missing), False, 5, folder=self.folder, now=NOW)
        set_schedule(str(path), False, 10, folder=self.folder, now=NOW)
        self.assertEqual(run_due(now=NOW + timedelta(days=30), folder=self.folder, execute=ok_runner), [])

    def test_real_scheduled_run_writes_exports_and_uses_defaults(self):
        _saved, path = save_project_file(real_project(), str(self.tmp / "real.pymorph"))
        set_schedule(path, True, 1, now=NOW)
        reports = run_due(now=NOW + timedelta(minutes=1))
        self.assertEqual(reports, [{"project_path": path, "ok": True, "error": None}])
        self.assertTrue((self.tmp / "out" / "summary.csv").is_file())
        lines = (self.tmp / "out" / "summary.csv").read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(len(lines), 4)
        history = load_runs(path)
        self.assertEqual(history["total"], 1)
        self.assertEqual(history["entries"][0]["trigger"], "schedule")
        self.assertEqual(history["entries"][0]["exported"][0]["path"], "out/summary.csv")
        self.assertEqual(history["entries"][0]["exported"][0]["rows"], 3)

        # A project that needs a parameter without a default fails as a scheduled run.
        need_param = real_project()
        need_param["params"] = [{"name": "region", "default": "", "description": "Needed"}]
        _saved, param_path = save_project_file(need_param, str(self.tmp / "needs_param.pymorph"))
        set_schedule(param_path, True, 1, now=NOW)
        reports = run_due(now=NOW + timedelta(minutes=1))
        self.assertEqual(len(reports), 1)
        self.assertFalse(reports[0]["ok"])
        self.assertIn("Parameter 'region' has no value", reports[0]["error"])
        self.assertTrue(load_runs(param_path)["entries"][0]["trigger"] == "schedule")

    def test_cli_records_history_and_no_history_flag(self):
        _saved, path = save_project_file(real_project(), str(self.tmp / "cli.pymorph"))
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli_main(["run", path]), 0)
        history = load_runs(path)
        self.assertEqual(history["total"], 1)
        self.assertEqual(history["entries"][0]["trigger"], "cli")
        self.assertTrue(history["entries"][0]["ok"])
        self.assertTrue((self.tmp / "out" / "summary.csv").is_file())
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli_main(["run", path, "--no-history"]), 0)
        self.assertEqual(load_runs(path)["total"], 1)

    def test_scheduler_thread_runs_due_and_stops(self):
        project = real_project()
        project["steps"][1]["config"]["path"] = "out/thread.csv"
        _saved, path = save_project_file(project, str(self.tmp / "thread.pymorph"))
        set_schedule(path, True, 1, now=datetime.now(UTC) - timedelta(minutes=2))
        thread = SchedulerThread(0.05)
        thread.start()
        try:
            deadline = time.time() + 8
            while time.time() < deadline and load_runs(path)["total"] < 1:
                time.sleep(0.05)
        finally:
            thread.stop()
            thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        history = load_runs(path)
        self.assertGreaterEqual(history["total"], 1)
        self.assertEqual(history["entries"][-1]["trigger"], "schedule")
        self.assertTrue((self.tmp / "out" / "thread.csv").is_file())
        self.assertEqual(get_schedule(path)["last_run_at"] is not None, True)


class ScheduleServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._data = tempfile.TemporaryDirectory()
        cls._old_data = os.environ.get("PYMORPH_DATA_DIR")
        cls._old_interval = os.environ.get("PYMORPH_SCHEDULER_INTERVAL")
        os.environ["PYMORPH_DATA_DIR"] = cls._data.name
        os.environ["PYMORPH_SCHEDULER_INTERVAL"] = "3600"
        cls.server = create_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(timeout=5)
        scheduler = cls.server.scheduler
        cls.server.server_close()
        cls.scheduler_alive_after_close = bool(scheduler and scheduler.is_alive())
        for key, old in (("PYMORPH_DATA_DIR", cls._old_data), ("PYMORPH_SCHEDULER_INTERVAL", cls._old_interval)):
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old
        cls._data.cleanup()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        (self.tmp / "sales.csv").write_text(SALES_CSV, encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def request(self, method, path, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read().decode("utf-8"))

    def test_schedule_and_history_endpoints(self):
        self.assertIsNotNone(self.server.scheduler)
        self.assertTrue(self.server.scheduler.is_alive())
        status, error = self.request("GET", "/api/history")
        self.assertEqual(status, 400)
        self.assertIn("Choose a project", error["error"])
        status, error = self.request("GET", "/api/schedule")
        self.assertEqual(status, 400)
        self.assertIn("Choose a project", error["error"])

        saved, path = save_project_file(real_project(), str(self.tmp / "endpoint.pymorph"))
        query = "?project_path=" + urllib.parse.quote(path)
        status, schedule = self.request("GET", "/api/schedule" + query)
        self.assertEqual(status, 200)
        self.assertFalse(schedule["enabled"])
        self.assertEqual(schedule["every_minutes"], 60)
        self.assertEqual(schedule["project_path"], Path(path).as_posix())

        status, schedule = self.request("POST", "/api/schedule", {"project_path": path, "enabled": True, "every_minutes": 5})
        self.assertEqual(status, 200, schedule)
        self.assertTrue(schedule["enabled"])
        self.assertEqual(schedule["every_minutes"], 5)
        self.assertTrue(schedule["next_run_at"].endswith("Z"))
        status, again = self.request("GET", "/api/schedule" + query)
        self.assertEqual(again["next_run_at"], schedule["next_run_at"])
        status, bad = self.request("POST", "/api/schedule", {"project_path": path, "enabled": True, "every_minutes": 0})
        self.assertEqual(status, 400)
        self.assertIn("interval must be between", bad["error"])
        status, missing = self.request("POST", "/api/schedule", {"enabled": True, "every_minutes": 5})
        self.assertEqual(status, 400)
        status, off = self.request("POST", "/api/schedule", {"project_path": path, "enabled": False, "every_minutes": 5})
        self.assertEqual(status, 200)
        self.assertFalse(off["enabled"])
        self.assertIsNone(off["next_run_at"])

        status, history = self.request("GET", "/api/history" + query)
        self.assertEqual(status, 200)
        self.assertEqual(history["total"], 0)
        status, run = self.request(
            "POST", "/api/run", {"project": saved, "project_dir": str(self.tmp), "project_path": path, "preview_limit": 25}
        )
        self.assertEqual(status, 200, run)
        self.assertTrue(run["ok"])
        self.assertTrue((self.tmp / "out" / "summary.csv").is_file())
        status, history = self.request("GET", "/api/history" + query + "&limit=1")
        self.assertEqual(status, 200)
        self.assertEqual(history["total"], 1)
        self.assertEqual(history["project_path"], Path(path).as_posix())
        entry = history["entries"][0]
        self.assertEqual(entry["trigger"], "run")
        self.assertTrue(entry["ok"])
        self.assertEqual(entry["exported"][0]["path"], "out/summary.csv")
        self.assertEqual(entry["params"], {})


if __name__ == "__main__":
    unittest.main()
