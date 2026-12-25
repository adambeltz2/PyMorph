"""Workspace and runner tests for the follow-up features (groups, notes, backups, disabled steps)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pymorph.backups import list_backups, restore_backup
from pymorph.projects import load_project_file, new_project, normalize_project, save_project_file
from pymorph.runner import run_project
from pymorph.runtime import memory_usage_mb

try:
    from tests.support import ROOT, env_overrides
except ImportError:  # unittest discovery with tests/ as the top-level folder
    from support import ROOT, env_overrides

TUTORIALS = ROOT / "examples" / "tutorials"

SOURCE_CONFIG = {
    "path": "items.csv",
    "format": "auto",
    "delimiter": ",",
    "encoding": "",
    "sheet": "",
    "record_path": "",
    "row_path": "",
    "flatten": False,
    "columns": "",
    "limit": "",
    "incremental_column": "",
    "incremental_initial": "",
}


def source_step(step_id: str = "src", path: str = "items.csv") -> dict:
    config = dict(SOURCE_CONFIG, path=path)
    return {"id": step_id, "type": "source", "name": "Load items", "config": config}


def filter_step(step_id: str = "flt", disabled: bool = False) -> dict:
    step = {
        "id": step_id,
        "type": "filter",
        "name": "Keep paid rows",
        "config": {
            "match": "all",
            "case_sensitive": False,
            "conditions": [{"column": "status", "op": "eq", "value": "Paid"}],
        },
    }
    if disabled:
        step["disabled"] = True
    return step


def derive_step(step_id: str = "drv") -> dict:
    return {
        "id": step_id,
        "type": "derive",
        "name": "Double the amount",
        "config": {"column": "double", "expression": "[amount] * 2", "type": "number"},
    }


def export_step(step_id: str = "exp", path: str = "out/items.csv", disabled: bool = False) -> dict:
    step = {
        "id": step_id,
        "type": "export",
        "name": "Export items",
        "config": {"path": path, "format": "csv", "delimiter": ",", "auto_export": True},
    }
    if disabled:
        step["disabled"] = True
    return step


def base_project(steps: list[dict], **extra) -> dict:
    project = new_project("Follow-up test project")
    project["steps"] = steps
    project.update(extra)
    return project


class ProjectExtrasTests(unittest.TestCase):
    def test_normalize_keeps_groups_notes_and_disabled_steps(self):
        raw = base_project(
            [source_step(), filter_step(disabled=True)],
            groups=[
                {"id": "g1", "name": "Load and filter", "color": "#14b8a6", "step_ids": ["src", "flt", "gone"], "collapsed": True},
                {"id": "g2", "name": "Empty", "step_ids": "bad"},
            ],
            notes=[{"id": "n1", "text": "Remember the filter"}, {"id": "n2", "text": ""}],
        )
        project = normalize_project(raw)
        self.assertEqual(project["groups"][0]["step_ids"], ["src", "flt"])
        self.assertEqual(project["groups"][0]["color"], "#14b8a6")
        self.assertEqual(project["groups"][0]["collapsed"], True)
        self.assertEqual(project["groups"][1]["step_ids"], [])
        self.assertEqual([note["text"] for note in project["notes"]], ["Remember the filter", ""])
        self.assertEqual(project["steps"][1]["disabled"], True)
        self.assertNotIn("disabled", project["steps"][0])
        fresh = new_project("Fresh")
        self.assertEqual((fresh["groups"], fresh["notes"]), ([], []))
        self.assertIn("groups", load_project_file(str(ROOT / "examples" / "regional_sales.pymorph")))

    def test_invalid_groups_and_notes_types_are_rejected(self):
        from pymorph.table import ProjectError

        with self.assertRaises(ProjectError):
            normalize_project(base_project([], groups="nope"))
        with self.assertRaises(ProjectError):
            normalize_project(base_project([], notes={"text": "nope"}))

    def test_save_creates_rotating_backups_and_restore_reverts_file(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "flow.pymorph"
            project = base_project([source_step()])
            for index in range(4):
                project["name"] = f"Version {index + 1}"
                save_project_file(project, str(target))
            backups = list_backups(target)
            self.assertEqual(len(backups), 3, "The first save has no backup; three later saves make three")
            backup_dir = Path(folder) / ".pymorph_backups"
            self.assertTrue(backup_dir.is_dir())
            self.assertTrue(backups[0]["name"].endswith(".pymorph.bak"))
            # Saving the same content again does not create another backup.
            count_before = len(backups)
            save_project_file(project, str(target))
            self.assertEqual(len(list_backups(target)), count_before)
            # Restore the oldest copy (version 1, before the second save).
            oldest = list_backups(target)[-1]
            restore_backup(target, oldest["name"])
            self.assertEqual(load_project_file(str(target))["name"], "Version 1")
            with self.assertRaises(Exception):
                restore_backup(target, "../flow.pymorph")


class RunnerFollowupTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        (self.tmp / "items.csv").write_text("name,status,amount\nA,Paid,10\nB,Open,20\nC,Paid,30\n", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_progress_callback_receives_start_and_done_for_every_step(self):
        events: list[dict] = []
        project = base_project([source_step(), filter_step()])
        result = run_project(project, str(self.tmp), progress=events.append)
        self.assertTrue(result["ok"])
        self.assertEqual(
            [(event["index"], event["phase"], event["name"]) for event in events],
            [
                (0, "start", "Load items"),
                (0, "done", "Load items"),
                (1, "start", "Keep paid rows"),
                (1, "done", "Keep paid rows"),
            ],
        )

    def test_disabled_filter_passes_rows_through_and_export_still_writes(self):
        project = base_project([source_step(), filter_step(disabled=True), export_step()])
        result = run_project(project, str(self.tmp), execute_exports=True)
        self.assertTrue(result["ok"])
        self.assertEqual([item["status"] for item in result["results"]], ["ok", "disabled", "ok"])
        self.assertEqual(result["disabled_count"], 1)
        self.assertEqual(result["ok_count"], 2)
        filtered = result["results"][1]
        self.assertEqual(filtered["warnings"], ["Step is turned off."])
        self.assertEqual(filtered["row_count"], 3, "A disabled step passes the previous table through")
        self.assertEqual(len(filtered["rows"]), 3)
        lines = (self.tmp / "out" / "items.csv").read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(len(lines), 4)

    def test_disabled_export_does_not_write_a_file(self):
        project = base_project([source_step(), export_step(disabled=True)])
        result = run_project(project, str(self.tmp), execute_exports=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["results"][1]["status"], "disabled")
        self.assertEqual(result["exported"], [])
        self.assertFalse((self.tmp / "out" / "items.csv").exists())

    def test_memory_limit_env_adds_warning(self):
        if memory_usage_mb() <= 0:
            self.skipTest("Process memory use is not available on this platform")
        project = base_project([source_step()])
        with env_overrides(PYMORPH_MEMORY_LIMIT_MB="0.001"):
            result = run_project(project, str(self.tmp))
        self.assertTrue(result["ok"])
        self.assertTrue(any("PYMORPH_MEMORY_LIMIT_MB" in warning for warning in result["warnings"]))
        self.assertTrue(any("PYMORPH_MEMORY_LIMIT_MB" in warning for warning in result["results"][-1]["warnings"]))

    def test_check_failure_returns_failing_rows_and_table(self):
        project = base_project(
            [
                source_step(),
                {
                    "id": "chk",
                    "type": "check",
                    "name": "Check unique status",
                    "config": {"checks": [{"type": "unique", "columns": ["status"]}]},
                },
            ]
        )
        result = run_project(project, str(self.tmp))
        self.assertFalse(result["ok"])
        checked = result["results"][1]
        self.assertEqual(checked["status"], "error")
        self.assertTrue(checked["error_rows"])
        self.assertEqual(len(checked["rows"]), 3)
        self.assertEqual(checked["columns"], ["name", "status", "amount"])

    def test_api_step_passes_pagination_warnings_into_result(self):
        from pymorph import steps
        from pymorph.table import Table

        def fake_fetch(connection, config, base_dir, warnings=None):
            if warnings is not None:
                warnings.append("Read the first 1 pages and stopped at the max_pages limit.")
            return Table(["id"], [[1]])

        project = base_project(
            [
                {
                    "id": "api1",
                    "type": "api",
                    "name": "Load page",
                    "config": {"connection": "api1", "method": "GET", "path": "/paged", "pagination": "page"},
                }
            ],
            api_connections=[{"id": "api1", "name": "Local", "base_url": "http://127.0.0.1:1"}],
        )
        with mock.patch.object(steps, "_need_api_connection", return_value={"id": "api1"}), mock.patch.object(
            steps, "plan_api_request", return_value=("GET", "http://127.0.0.1:1/paged")
        ), mock.patch.object(steps, "fetch_api_table", side_effect=fake_fetch):
            result = run_project(project, str(self.tmp))
        self.assertTrue(result["ok"], result["results"])
        self.assertIn("max_pages", result["results"][0]["warnings"][0])


if __name__ == "__main__":
    unittest.main()
