"""Tests for the run dashboard across projects (engine, HTTP route, and docs)."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from pymorph.dashboard import dashboard_summary
from pymorph.history import record_run
from pymorph.projects import normalize_project, save_project_file
from pymorph.recent import record_recent
from pymorph.scheduler import set_schedule
from pymorph.server import create_server

try:
    from tests.support import ROOT, env_overrides
except ImportError:  # unittest discovery with tests/ as the top-level folder
    from support import ROOT, env_overrides

UTC = timezone.utc
NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
SALES_CSV = "region,amount\nWest,10\nEast,20\n"


def make_project(folder: Path, name: str, source: str = "sales.csv") -> str:
    project = normalize_project(
        {
            "name": name,
            "steps": [
                {
                    "id": "src",
                    "type": "source",
                    "name": "Load sales",
                    "config": {"path": source, "format": "csv"},
                }
            ],
        }
    )
    _saved, path = save_project_file(project, str(folder / f"{name.lower().replace(' ', '_')}.pymorph"))
    return path


def run_result(ok: bool, error: str | None = None) -> dict:
    return {
        "ok": ok,
        "step_count": 1,
        "ok_count": 1 if ok else 0,
        "error_count": 0 if ok else 1,
        "duration_ms": 12.5,
        "exported": [],
        "results": [
            {
                "id": "src",
                "name": "Load sales",
                "type": "source",
                "status": "ok" if ok else "error",
                "error": None if ok else (error or "Could not read the file."),
            }
        ],
    }


class DashboardSummaryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.data = self.tmp / "data"
        self._env = env_overrides(PYMORPH_DATA_DIR=str(self.data))
        self._env.__enter__()
        (self.tmp / "sales.csv").write_text(SALES_CSV, encoding="utf-8")

    def tearDown(self):
        self._env.__exit__(None, None, None)
        self._tmp.cleanup()

    def test_empty_dashboard(self):
        summary = dashboard_summary(now=NOW)
        self.assertEqual(summary["projects"], [])
        self.assertEqual(
            summary["counts"],
            {"projects": 0, "ok": 0, "failed": 0, "never": 0, "scheduled": 0},
        )
        self.assertEqual(summary["scheduler"]["message"], "Runs without the app: off")
        self.assertTrue(summary["generated_at"].endswith("Z"))

    def test_joins_recent_history_schedules_and_orders_rows(self):
        good = make_project(self.tmp, "Good flow")
        failed = make_project(self.tmp, "Failed flow", source="missing.csv")
        idle = make_project(self.tmp, "Idle flow")
        scheduled = make_project(self.tmp, "Scheduled flow")
        history_only = make_project(self.tmp, "History only")
        record_recent(good, "Good flow")
        record_recent(idle, "Idle flow")
        record_recent(scheduled, "Scheduled flow")

        record_run(good, run_result(True), trigger="run")
        record_run(good, run_result(False, "First run failed."), trigger="cli")
        record_run(failed, run_result(False, "Missing source file."), trigger="schedule")
        record_run(history_only, run_result(True), trigger="cli")
        set_schedule(
            scheduled,
            True,
            60,
            schedule_mode="daily",
            time_of_day="09:00",
            timezone="UTC",
            alert_webhook="https://hooks.example.test/secret-token",
            alert_email="ops@example.test",
            now=NOW,
        )
        set_schedule(
            failed,
            True,
            30,
            alert_webhook="https://hooks.example.test/failed-token",
            now=NOW,
        )

        summary = dashboard_summary(now=NOW)
        names = [item["name"] for item in summary["projects"]]
        self.assertEqual(
            names,
            ["Failed flow", "Good flow", "Scheduled flow", "History only", "Idle flow"],
        )
        self.assertEqual(
            summary["counts"],
            {"projects": 5, "ok": 1, "failed": 2, "never": 2, "scheduled": 2},
        )
        by_name = {item["name"]: item for item in summary["projects"]}

        failed_row = by_name["Failed flow"]
        self.assertEqual(failed_row["last_status"], "failed")
        self.assertEqual(failed_row["total_runs"], 1)
        self.assertEqual(failed_row["last_run"]["trigger"], "schedule")
        self.assertEqual(failed_row["last_run"]["error"], "Missing source file.")
        self.assertEqual(failed_row["last_run"]["errors"][0]["name"], "Load sales")
        self.assertEqual(failed_row["last_run"]["errors"][0]["error"], "Missing source file.")
        self.assertTrue(failed_row["schedule_enabled"])
        self.assertEqual(failed_row["next_run_at"], "2026-01-01T12:30:00Z")

        good_row = by_name["Good flow"]
        self.assertEqual(good_row["last_status"], "failed")
        self.assertEqual(good_row["total_runs"], 2)
        self.assertEqual(good_row["last_run"]["trigger"], "cli")
        self.assertFalse(good_row["schedule_enabled"])
        self.assertIsNone(good_row["next_run_at"])
        self.assertEqual(good_row["schedule_mode"], "")

        scheduled_row = by_name["Scheduled flow"]
        self.assertEqual(scheduled_row["last_status"], "never")
        self.assertIsNone(scheduled_row["last_run"])
        self.assertEqual(scheduled_row["total_runs"], 0)
        self.assertTrue(scheduled_row["schedule_enabled"])
        self.assertEqual(scheduled_row["schedule_mode"], "daily")
        self.assertEqual(scheduled_row["next_run_at"], "2026-01-02T09:00:00Z")
        self.assertIsNone(scheduled_row["last_scheduled_run_at"])

        idle_row = by_name["Idle flow"]
        self.assertEqual(idle_row["last_status"], "never")
        self.assertEqual(idle_row["path"], str(Path(idle).resolve()))

        self.assertEqual(by_name["History only"]["last_status"], "ok")
        self.assertTrue(by_name["History only"]["last_run"]["ok"])

        text = json.dumps(summary)
        self.assertNotIn("hooks.example.test", text)
        self.assertNotIn("secret-token", text)
        self.assertNotIn("ops@example.test", text)
        self.assertEqual(summary["scheduler"]["message"], "Runs without the app: off")

    def test_missing_and_broken_files_are_skipped_or_fallback(self):
        broken = self.tmp / "broken.pymorph"
        broken.write_text("{not json", encoding="utf-8")
        record_recent(str(broken), "Broken flow")
        record_run(str(self.tmp / "gone.pymorph"), run_result(True), trigger="run")
        summary = dashboard_summary(now=NOW)
        self.assertEqual(len(summary["projects"]), 1)
        row = summary["projects"][0]
        self.assertEqual(row["path"], str(broken.resolve()))
        self.assertEqual(row["name"], "Broken flow")
        self.assertEqual(row["last_status"], "never")
        self.assertEqual(row["total_runs"], 0)

    def test_projects_folder_scan_adds_saved_projects(self):
        projects_dir = self.tmp / "projects"
        projects_dir.mkdir()
        saved = make_project(projects_dir, "Folder flow")
        (projects_dir / "ignored.txt").write_text("x", encoding="utf-8")
        summary = dashboard_summary(now=NOW, folders=[projects_dir])
        self.assertEqual([item["name"] for item in summary["projects"]], ["Folder flow"])
        self.assertEqual(summary["projects"][0]["path"], str(Path(saved).resolve()))

    def test_failed_projects_sort_by_newest_failure_first(self):
        older = make_project(self.tmp, "Older failure", source="missing.csv")
        newer = make_project(self.tmp, "Newer failure", source="missing.csv")
        record_run(older, run_result(False, "old"), trigger="run")
        record_run(
            newer,
            run_result(False, "new"),
            trigger="run",
            extra={"at": "2030-01-01T00:00:00Z"},
        )
        # record_run sets "at" to now; overwrite the newest entry time in the file.
        runs_file = self.data / "runs.json"
        data = json.loads(runs_file.read_text(encoding="utf-8"))
        data[str(Path(newer).resolve())][0]["at"] = "2030-01-01T00:00:00Z"
        runs_file.write_text(json.dumps(data), encoding="utf-8")
        summary = dashboard_summary(now=NOW)
        self.assertEqual([item["name"] for item in summary["projects"]], ["Newer failure", "Older failure"])


class DashboardServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._data_tmp = tempfile.TemporaryDirectory()
        cls._env = mock.patch.dict(
            os.environ,
            {"PYMORPH_DATA_DIR": cls._data_tmp.name, "PYMORPH_SCHEDULER_INTERVAL": "3600"},
        )
        cls._env.start()
        cls.server = create_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)
        cls._env.stop()
        cls._data_tmp.cleanup()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        (self.tmp / "sales.csv").write_text(SALES_CSV, encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def request(self, method: str, path: str, body=None):
        data = None
        headers = {}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                text = response.read().decode("utf-8")
                try:
                    return response.status, json.loads(text)
                except json.JSONDecodeError:
                    return response.status, text
        except urllib.error.HTTPError as error:
            text = error.read().decode("utf-8")
            try:
                return error.code, json.loads(text)
            except json.JSONDecodeError:
                return error.code, text

    def project_payload(self, name: str, source: str = "sales.csv") -> dict:
        return {
            "version": 1,
            "name": name,
            "description": "",
            "params": [],
            "connections": [],
            "api_connections": [],
            "steps": [
                {
                    "id": "src",
                    "type": "source",
                    "name": "Load sales",
                    "config": {"path": source, "format": "csv"},
                }
            ],
            "groups": [],
            "notes": [],
        }

    def test_dashboard_endpoint_shows_last_run_status_and_next_run(self):
        good_target = self.tmp / "good.pymorph"
        status, saved = self.request(
            "POST", "/api/project/save", {"project": self.project_payload("Good endpoint"), "path": str(good_target)}
        )
        self.assertEqual(status, 200, saved)
        status, ran = self.request(
            "POST",
            "/api/run",
            {
                "project": saved["project"],
                "project_dir": saved["project_dir"],
                "project_path": saved["path"],
            },
        )
        self.assertEqual(status, 200, ran)
        self.assertTrue(ran["ok"])
        status, schedule = self.request(
            "POST",
            "/api/schedule",
            {
                "project_path": saved["path"],
                "path": saved["path"],
                "enabled": True,
                "every_minutes": 60,
                "alert_webhook": "https://hooks.example.test/endpoint-secret",
            },
        )
        self.assertEqual(status, 200, schedule)
        self.assertTrue(schedule["next_run_at"])

        bad_target = self.tmp / "bad.pymorph"
        status, bad_saved = self.request(
            "POST",
            "/api/project/save",
            {"project": self.project_payload("Bad endpoint", source="missing.csv"), "path": str(bad_target)},
        )
        self.assertEqual(status, 200, bad_saved)
        status, bad_run = self.request(
            "POST",
            "/api/run",
            {
                "project": bad_saved["project"],
                "project_dir": bad_saved["project_dir"],
                "project_path": bad_saved["path"],
            },
        )
        self.assertEqual(status, 200, bad_run)
        self.assertFalse(bad_run["ok"])

        status, payload = self.request("GET", "/api/dashboard")
        self.assertEqual(status, 200, payload)
        self.assertTrue(payload["generated_at"].endswith("Z"))
        self.assertIn("Runs without the app:", payload["scheduler"]["message"])
        by_name = {item["name"]: item for item in payload["projects"]}
        self.assertIn("Good endpoint", by_name)
        self.assertIn("Bad endpoint", by_name)
        good_row = by_name["Good endpoint"]
        self.assertEqual(good_row["last_status"], "ok")
        self.assertEqual(good_row["last_run"]["trigger"], "run")
        self.assertTrue(good_row["schedule_enabled"])
        self.assertEqual(good_row["next_run_at"], schedule["next_run_at"])
        bad_row = by_name["Bad endpoint"]
        self.assertEqual(bad_row["last_status"], "failed")
        self.assertTrue(bad_row["last_run"]["errors"])
        self.assertGreaterEqual(payload["counts"]["projects"], 2)
        self.assertGreaterEqual(payload["counts"]["failed"], 1)
        self.assertGreaterEqual(payload["counts"]["scheduled"], 1)
        self.assertNotIn("endpoint-secret", json.dumps(payload))

    def test_docs_mention_the_run_dashboard(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        tutorial = (ROOT / "tutorial" / "PyMorph-Studio-Tutorial.md").read_text(encoding="utf-8")
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        roadmap = (ROOT / "ROADMAP.md").read_text(encoding="utf-8")
        for text, label in ((readme, "README.md"), (tutorial, "Tutorial"), (changelog, "CHANGELOG.md")):
            self.assertIn("Dashboard", text, f"{label} is missing Dashboard docs")
            self.assertIn("last run", text.lower(), f"{label} is missing last run docs")
            self.assertIn("next run", text.lower(), f"{label} is missing next run docs")
        self.assertIn("Run dashboard across projects", roadmap)
        self.assertIn("/api/dashboard", roadmap)
        index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
        app = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn('id="dashboardBtn"', index)
        self.assertIn("/api/dashboard", app)
        self.assertIn("dashboard-open", app)


if __name__ == "__main__":
    unittest.main()
