"""Tests for incremental loads with a persisted watermark."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from pymorph.runner import run_project
from pymorph.table import StepError, Table
from pymorph.watermark import (
    STATE_FILE_NAME,
    apply_incremental,
    clean_incremental,
    is_newer,
    load_state,
    save_state,
)

CSV_HEAD = "id,updated_at,value\n"
CSV_ROWS = ["1,2026-01-01,10\n", "2,2026-01-02,20\n", "3,2026-01-03,30\n"]


class WatermarkUnitTests(unittest.TestCase):
    def test_clean_incremental(self):
        self.assertEqual(clean_incremental({}), ("", None))
        self.assertEqual(clean_incremental({"incremental_column": " id ", "incremental_initial": ""}), ("id", None))
        self.assertEqual(clean_incremental({"incremental_column": "id", "incremental_initial": "10"}), ("id", 10))
        self.assertEqual(clean_incremental({"incremental_column": "id", "incremental_initial": "1.5"}), ("id", 1.5))
        self.assertEqual(clean_incremental({"incremental_column": "id", "incremental_initial": "2026-01-01"}), ("id", "2026-01-01"))

    def test_is_newer(self):
        self.assertTrue(is_newer(2, 1))
        self.assertFalse(is_newer(1, 1))
        self.assertFalse(is_newer(0, 1))
        self.assertTrue(is_newer("b", "a"))
        self.assertTrue(is_newer("2026-01-04", "2026-01-03"))
        self.assertTrue(is_newer(5, "4"))
        self.assertTrue(is_newer("anything", None))
        self.assertFalse(is_newer(None, None))
        self.assertFalse(is_newer(None, 1))
        self.assertFalse(is_newer("", 1))
        self.assertFalse(is_newer("   ", 1))
        self.assertFalse(is_newer(2.5, 2.5))

    def test_apply_incremental(self):
        table = Table(["id", "name"], [[1, "a"], [2, "b"], [3, "c"], [None, "d"]])
        filtered, kept, best, total = apply_incremental(table, "id", 1)
        self.assertEqual(filtered.rows, [[2, "b"], [3, "c"]])
        self.assertEqual((kept, best, total), (2, 3, 4))
        filtered, kept, best, total = apply_incremental(table, "id", 3)
        self.assertEqual((filtered.rows, kept, best, total), ([], 0, 3, 4))
        filtered, kept, best, total = apply_incremental(table, "id", None)
        self.assertEqual((kept, best, total), (3, 3, 4))
        with self.assertRaisesRegex(StepError, "Incremental column 'nope' was not found in the current data"):
            apply_incremental(table, "nope", None)

    def test_load_and_save_state_file(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(load_state(folder), {})
            save_state(folder, {"a::b": {"column": "id", "value": 5}})
            self.assertEqual(load_state(folder), {"a::b": {"column": "id", "value": 5}})
            saved = json.loads((Path(folder) / STATE_FILE_NAME).read_text(encoding="utf-8"))
            self.assertEqual(saved["a::b"]["value"], 5)
            (Path(folder) / STATE_FILE_NAME).write_text("{broken", encoding="utf-8")
            self.assertEqual(load_state(folder), {})


class IncrementalRunTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        (self.tmp / "data.csv").write_text(CSV_HEAD + "".join(CSV_ROWS), encoding="utf-8")
        self.project_path = self.tmp / "flow.pymorph"
        self.key = f"{self.project_path.resolve()}::src"

    def tearDown(self):
        self._tmp.cleanup()

    def append_row(self, row: str) -> None:
        with open(self.tmp / "data.csv", "a", encoding="utf-8") as handle:
            handle.write(row)

    def make_project(self, source_config: dict, extra_steps=None, source_id: str = "src") -> dict:
        steps = [
            {"id": source_id, "type": "source", "name": "Load data", "config": {"path": "data.csv", "format": "csv", **source_config}}
        ]
        steps.extend(extra_steps or [])
        steps.append({"id": "exp", "type": "export", "name": "Export", "config": {"path": "out/data.csv", "format": "csv"}})
        return {"name": "Incremental flow", "steps": steps}

    def test_run_with_initial_value_commits_watermark_and_preview_does_not(self):
        project = self.make_project({"incremental_column": "id", "incremental_initial": "1"})
        preview = run_project(project, str(self.tmp), execute_exports=False, project_path=str(self.project_path))
        self.assertTrue(preview["ok"], preview)
        self.assertEqual(preview["results"][0]["row_count"], 2)
        self.assertEqual([row[0] for row in preview["results"][0]["rows"]], [2, 3])
        self.assertIn("Incremental load kept 2 of 3 rows newer than 1 in column 'id'.", preview["results"][0]["warnings"])
        self.assertFalse((self.tmp / STATE_FILE_NAME).exists())

        run = run_project(project, str(self.tmp), execute_exports=True, project_path=str(self.project_path))
        self.assertTrue(run["ok"], run)
        self.assertEqual(run["exported"], [{"step_id": "exp", "path": "out/data.csv", "rows": 2}])
        state = load_state(str(self.tmp))
        self.assertEqual(state[self.key]["column"], "id")
        self.assertEqual(state[self.key]["value"], 3)
        self.assertIn("updated_at", state[self.key])
        lines = (self.tmp / "out" / "data.csv").read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual([line.split(",")[0] for line in lines], ["id", "2", "3"])

        self.append_row("4,2026-01-04,40\n")
        preview = run_project(project, str(self.tmp), execute_exports=False, project_path=str(self.project_path))
        self.assertEqual([row[0] for row in preview["results"][0]["rows"]], [4])
        self.assertIn("Incremental load kept 1 of 4 rows newer than 3 in column 'id'.", preview["results"][0]["warnings"])
        self.assertEqual(load_state(str(self.tmp))[self.key]["value"], 3)

        run = run_project(project, str(self.tmp), execute_exports=True, project_path=str(self.project_path))
        self.assertTrue(run["ok"], run)
        self.assertEqual(run["exported"], [{"step_id": "exp", "path": "out/data.csv", "rows": 1}])
        self.assertEqual(load_state(str(self.tmp))[self.key]["value"], 4)

    def test_first_run_without_initial_loads_everything_then_tracks(self):
        project = self.make_project({"incremental_column": "id"})
        preview = run_project(project, str(self.tmp), execute_exports=False, project_path=str(self.project_path))
        self.assertEqual(preview["results"][0]["row_count"], 3)
        self.assertEqual(preview["results"][0]["warnings"], [])
        run = run_project(project, str(self.tmp), execute_exports=True, project_path=str(self.project_path))
        self.assertEqual(run["exported"][0]["rows"], 3)
        self.assertEqual(load_state(str(self.tmp))[self.key]["value"], 3)
        self.append_row("4,2026-01-04,40\n")
        run = run_project(project, str(self.tmp), execute_exports=True, project_path=str(self.project_path))
        self.assertEqual(run["exported"][0]["rows"], 1)
        self.assertEqual(load_state(str(self.tmp))[self.key]["value"], 4)

    def test_no_new_rows_and_text_watermark(self):
        save_state(str(self.tmp), {self.key: {"column": "id", "value": 3}})
        project = self.make_project({"incremental_column": "id"})
        preview = run_project(project, str(self.tmp), execute_exports=False, project_path=str(self.project_path))
        self.assertEqual(preview["results"][0]["row_count"], 0)
        self.assertIn("Incremental load kept 0 of 3 rows newer than 3 in column 'id'.", preview["results"][0]["warnings"])

        text_project = self.make_project({"incremental_column": "updated_at", "incremental_initial": "2026-01-02"})
        preview = run_project(text_project, str(self.tmp), execute_exports=False, project_path=str(self.project_path))
        self.assertEqual([row[0] for row in preview["results"][0]["rows"]], [3])
        run = run_project(text_project, str(self.tmp), execute_exports=True, project_path=str(self.project_path))
        self.assertTrue(run["ok"], run)
        entry = load_state(str(self.tmp))[self.key]
        self.assertEqual(entry["column"], "updated_at")
        self.assertEqual(entry["value"], "2026-01-03")

    def test_failed_run_does_not_commit_state(self):
        check = {"id": "chk", "type": "check", "name": "Check rows", "config": {"checks": [{"type": "row_count", "op": "gte", "value": 100}]}}
        project = self.make_project({"incremental_column": "id"}, extra_steps=[check])
        run = run_project(project, str(self.tmp), execute_exports=True, project_path=str(self.project_path))
        self.assertFalse(run["ok"])
        self.assertFalse((self.tmp / STATE_FILE_NAME).exists())

        save_state(str(self.tmp), {self.key: {"column": "id", "value": 3}})
        before = (self.tmp / STATE_FILE_NAME).read_text(encoding="utf-8")
        self.append_row("4,2026-01-04,40\n")
        run = run_project(project, str(self.tmp), execute_exports=True, project_path=str(self.project_path))
        self.assertFalse(run["ok"])
        self.assertEqual((self.tmp / STATE_FILE_NAME).read_text(encoding="utf-8"), before)
        self.assertEqual(load_state(str(self.tmp))[self.key]["value"], 3)

    def test_missing_column_reports_step_error(self):
        project = self.make_project({"incremental_column": "nope"})
        preview = run_project(project, str(self.tmp), execute_exports=False, project_path=str(self.project_path))
        self.assertFalse(preview["ok"])
        error = preview["results"][0]["error"]
        self.assertIn("Incremental column 'nope' was not found in the current data.", error)
        self.assertIn("Available columns", error)
        self.assertEqual(preview["results"][0]["status"], "error")
        self.assertIn("Skipped because 'Load data' has an error.", preview["results"][1]["error"])

    def test_blank_watermark_column_is_off(self):
        project = self.make_project({"incremental_column": ""})
        run = run_project(project, str(self.tmp), execute_exports=True, project_path=str(self.project_path))
        self.assertTrue(run["ok"], run)
        self.assertEqual(run["exported"][0]["rows"], 3)
        self.assertFalse((self.tmp / STATE_FILE_NAME).exists())

    def test_each_source_step_keeps_its_own_state(self):
        steps = [
            {"id": "a", "type": "source", "name": "First", "config": {"path": "data.csv", "format": "csv", "incremental_column": "id", "incremental_initial": "1"}},
            {"id": "b", "type": "source", "name": "Second", "config": {"path": "data.csv", "format": "csv", "incremental_column": "id"}},
            {"id": "exp", "type": "export", "name": "Export", "config": {"path": "out/data.csv", "format": "csv"}},
        ]
        project = {"name": "Two sources", "steps": steps}
        run = run_project(project, str(self.tmp), execute_exports=True, project_path=str(self.project_path))
        self.assertTrue(run["ok"], run)
        state = load_state(str(self.tmp))
        self.assertEqual(state[f"{self.project_path.resolve()}::a"]["value"], 3)
        self.assertEqual(state[f"{self.project_path.resolve()}::b"]["value"], 3)
        self.assertEqual(run["exported"][0]["rows"], 3)
        self.append_row("4,2026-01-04,40\n")
        run = run_project(project, str(self.tmp), execute_exports=True, project_path=str(self.project_path))
        state = load_state(str(self.tmp))
        self.assertEqual(state[f"{self.project_path.resolve()}::a"]["value"], 4)
        self.assertEqual(state[f"{self.project_path.resolve()}::b"]["value"], 4)
        self.assertEqual([item["row_count"] for item in run["results"][:2]], [1, 1])

    def test_database_source_incremental_with_sqlite(self):
        db_path = self.tmp / "data.db"
        db = sqlite3.connect(db_path)
        db.execute("CREATE TABLE orders (id INTEGER, updated_at TEXT)")
        db.executemany("INSERT INTO orders VALUES (?, ?)", [(1, "2026-01-01"), (2, "2026-01-02"), (3, "2026-01-03")])
        db.commit()
        db.close()
        project = {
            "name": "DB incremental",
            "connections": [{"id": "conn_local", "name": "Local", "kind": "sqlite", "path": "data.db"}],
            "steps": [
                {
                    "id": "db",
                    "type": "database",
                    "name": "Load orders",
                    "config": {"connection": "conn_local", "mode": "query", "query": "SELECT id, updated_at FROM orders ORDER BY id", "incremental_column": "id"},
                },
                {"id": "exp", "type": "export", "name": "Export", "config": {"path": "out/orders.csv", "format": "csv"}},
            ],
        }
        run = run_project(project, str(self.tmp), execute_exports=True, project_path=str(self.project_path))
        self.assertTrue(run["ok"], run)
        self.assertEqual(run["exported"][0]["rows"], 3)
        db_key = f"{self.project_path.resolve()}::db"
        self.assertEqual(load_state(str(self.tmp))[db_key]["value"], 3)

        db = sqlite3.connect(db_path)
        db.execute("INSERT INTO orders VALUES (4, '2026-01-04')")
        db.commit()
        db.close()
        preview = run_project(project, str(self.tmp), execute_exports=False, project_path=str(self.project_path))
        self.assertEqual([row[0] for row in preview["results"][0]["rows"]], [4])
        run = run_project(project, str(self.tmp), execute_exports=True, project_path=str(self.project_path))
        self.assertEqual(run["exported"][0]["rows"], 1)
        self.assertEqual(load_state(str(self.tmp))[db_key]["value"], 4)


if __name__ == "__main__":
    unittest.main()
