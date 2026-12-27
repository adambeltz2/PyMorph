"""HTTP endpoint tests for the follow-up features (expressions, diff, backups, progress, locks, schedules)."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from pymorph.locks import acquire_project_lock
from pymorph.projects import load_project_file
from pymorph.server import create_server

try:
    from tests.test_followup_features import (
        TUTORIALS,
        base_project,
        derive_step,
        filter_step,
        source_step,
    )
except ImportError:  # unittest discovery with tests/ as the top-level folder
    from test_followup_features import (
        TUTORIALS,
        base_project,
        derive_step,
        filter_step,
        source_step,
    )


class ServerFollowupTests(unittest.TestCase):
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

    def make_items(self) -> None:
        (self.tmp / "items.csv").write_text("name,status,amount\nA,Paid,10\nB,Open,20\nC,Paid,30\n", encoding="utf-8")

    def test_validate_expression_endpoint(self):
        status, payload = self.request(
            "POST", "/api/validate-expression", {"expression": "round([amount] * 2, 2)", "columns": ["amount"]}
        )
        self.assertEqual(status, 200)
        self.assertEqual((payload["ok"], payload["error"]), (True, None))

        status, payload = self.request(
            "POST", "/api/validate-expression", {"expression": "round([amount]", "columns": ["amount"]}
        )
        self.assertEqual(status, 200)
        self.assertFalse(payload["ok"])
        self.assertTrue(payload["error"])

        status, payload = self.request(
            "POST", "/api/validate-expression", {"expression": "[missing] + 1", "columns": ["amount"]}
        )
        self.assertEqual(status, 200)
        self.assertFalse(payload["ok"])

        status, payload = self.request("POST", "/api/validate-expression", {"expression": "", "columns": ["amount"]})
        self.assertEqual(status, 200)
        self.assertEqual(payload["error"], "Enter an expression.")

        status, payload = self.request("POST", "/api/validate-expression", {"expression": "[x]", "columns": "amount"})
        self.assertEqual(status, 400)

    def test_diff_endpoint_reports_removed_rows_added_columns_and_errors(self):
        self.make_items()
        project = base_project([source_step(), filter_step(), derive_step()])
        status, diff = self.request(
            "POST",
            "/api/diff",
            {"project": project, "project_dir": str(self.tmp), "from_step_id": "src", "to_step_id": "flt"},
        )
        self.assertEqual(status, 200, diff)
        self.assertFalse(diff["same"])
        self.assertEqual(diff["row_count_before"], 3)
        self.assertEqual(diff["row_count_after"], 2)
        self.assertEqual(diff["removed_count"], 1)
        self.assertEqual(diff["removed_rows"], [["B", "Open", 20]])
        self.assertEqual(diff["added_count"], 0)
        self.assertEqual(diff["from"]["id"], "src")
        self.assertEqual(diff["to"]["name"], "Keep paid rows")

        status, diff = self.request(
            "POST",
            "/api/diff",
            {"project": project, "project_dir": str(self.tmp), "from_step_id": "flt", "to_step_id": "drv"},
        )
        self.assertEqual(status, 200, diff)
        self.assertEqual(diff["columns_added"], ["double"])
        self.assertEqual((diff["added_count"], diff["removed_count"], diff["changed_count"]), (0, 0, 0))

        status, status_same = self.request(
            "POST",
            "/api/diff",
            {"project": project, "project_dir": str(self.tmp), "from_step_id": "flt", "to_step_id": "flt"},
        )
        self.assertEqual(status, 400)
        self.assertIn("different steps", status_same["error"])

        broken = base_project(
            [
                source_step(),
                {
                    "id": "chk",
                    "type": "check",
                    "name": "Failing check",
                    "config": {"checks": [{"type": "row_count", "op": "eq", "value": 99}]},
                },
            ]
        )
        status, error = self.request(
            "POST",
            "/api/diff",
            {"project": broken, "project_dir": str(self.tmp), "from_step_id": "src", "to_step_id": "chk"},
        )
        self.assertEqual(status, 400)
        self.assertIn("Cannot compare", error["error"])

    def test_save_backups_recent_and_restore_endpoints(self):
        target = self.tmp / "flow.pymorph"
        project = base_project([source_step()])
        project["name"] = "First name"
        status, saved = self.request("POST", "/api/project/save", {"project": project, "path": str(target)})
        self.assertEqual(status, 200, saved)
        project["name"] = "Second name"
        status, saved = self.request("POST", "/api/project/save", {"project": project, "path": str(target)})
        self.assertEqual(status, 200, saved)

        status, listing = self.request("GET", "/api/backups?path=" + urllib.request.quote(saved["path"], safe=""))
        self.assertEqual(status, 200, listing)
        self.assertGreaterEqual(len(listing["backups"]), 1)
        backup_name = listing["backups"][0]["name"]
        status, restored = self.request("POST", "/api/backups/restore", {"path": saved["path"], "name": backup_name})
        self.assertEqual(status, 200, restored)
        self.assertEqual(restored["project"]["name"], "First name")
        self.assertEqual(load_project_file(str(target))["name"], "First name")

        status, missing = self.request("POST", "/api/backups/restore", {"path": saved["path"], "name": "../evil.pymorph"})
        self.assertEqual(status, 400)

        status, recent = self.request("GET", "/api/recent")
        self.assertEqual(status, 200, recent)
        paths = [Path(item["path"]).name for item in recent["projects"]]
        self.assertIn("flow.pymorph", paths)

    def test_help_and_changelog_endpoints(self):
        status, payload = self.request("GET", "/api/help")
        self.assertEqual(status, 200)
        self.assertEqual(payload["version"], "0.6.0")
        self.assertIn("Install PyMorph Studio on Windows, macOS, and Linux", payload["tutorial"])
        self.assertIn("08_text_dates_ranking.pymorph", payload["tutorial_projects"])
        self.assertIn("## Project 08", payload["tutorial_projects"])
        self.assertIn("## 0.6.0", payload["changelog"])
        self.assertIn("## 0.4.0", payload["changelog"])
        self.assertIn("## 0.3.0", payload["changelog"])

    def test_run_progress_endpoint_and_run_id(self):
        self.make_items()
        project = base_project([source_step(), filter_step()])
        status, result = self.request(
            "POST", "/api/run", {"project": project, "project_dir": str(self.tmp), "run_id": "test-run-progress"}
        )
        self.assertEqual(status, 200, result)
        self.assertTrue(result["ok"])
        status, progress = self.request("GET", "/api/run-progress?id=test-run-progress")
        self.assertEqual(status, 200)
        self.assertFalse(progress["running"])
        self.assertEqual((progress["total"], progress["done"], progress["percent"]), (2, 2, 100))
        status, unknown = self.request("GET", "/api/run-progress?id=missing")
        self.assertEqual(status, 200)
        self.assertFalse(unknown["running"])

    def test_run_lock_returns_409_until_released(self):
        self.make_items()
        target = self.tmp / "locked.pymorph"
        project = base_project([source_step()])
        _, saved = self.request("POST", "/api/project/save", {"project": project, "path": str(target)})
        lock = acquire_project_lock(str(target), owner="other")
        try:
            status, busy = self.request(
                "POST",
                "/api/run",
                {"project": saved["project"], "project_dir": str(self.tmp), "project_path": saved["path"]},
            )
            self.assertEqual(status, 409)
            self.assertIn("already active", busy["error"])
        finally:
            lock.release()
        status, ok = self.request(
            "POST",
            "/api/run",
            {"project": saved["project"], "project_dir": str(self.tmp), "project_path": saved["path"]},
        )
        self.assertEqual(status, 200, ok)
        self.assertTrue(ok["ok"])

    def test_schedule_endpoint_stores_params_webhook_and_missed_policy(self):
        project_path = str(TUTORIALS / "03_parameters_and_pivot.pymorph")
        body = {
            "project_path": project_path,
            "path": project_path,
            "enabled": False,
            "every_minutes": 15,
            "params": {"region": "East", "min_units": "2"},
            "alert_webhook": "https://example.test/hook",
            "missed_policy": "skip",
        }
        status, entry = self.request("POST", "/api/schedule", body)
        self.assertEqual(status, 200, entry)
        self.assertEqual(entry["params"], {"region": "East", "min_units": "2"})
        self.assertEqual(entry["alert_webhook"], "https://example.test/hook")
        self.assertEqual(entry["missed_policy"], "skip")

        status, fetched = self.request("GET", "/api/schedule?path=" + urllib.request.quote(project_path, safe=""))
        self.assertEqual(status, 200, fetched)
        self.assertEqual(fetched["params"], {"region": "East", "min_units": "2"})
        self.assertEqual(fetched["every_minutes"], 15)

        for bad in (
            {"params": {"bogus": "1"}},
            {"alert_webhook": "ftp://example.test/hook"},
            {"missed_policy": "sometimes"},
            {"every_minutes": 0},
        ):
            status, error = self.request("POST", "/api/schedule", dict(body, **bad))
            self.assertEqual(status, 400, (bad, error))
            self.assertTrue(error["error"])


if __name__ == "__main__":
    unittest.main()
