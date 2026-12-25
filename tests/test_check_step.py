"""Tests for the Check data step: row count, no empty, unique, allowed values."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from pymorph.runner import run_project
from pymorph.table import StepError, Table
from tests.support import run_check_rules as run_check


class CheckRuleTests(unittest.TestCase):
    def setUp(self):
        self.table = Table(
            ["id", "region", "amount"],
            [[1, "West", 10], [2, "East", 20], [3, "West", 30]],
        )

    def test_passes_table_through_unchanged(self):
        result = run_check(
            self.table,
            [
                {"type": "row_count", "op": "eq", "value": 3},
                {"type": "no_empty", "column": "region"},
                {"type": "unique", "columns": ["id"]},
                {"type": "allowed", "column": "region", "values": ["West", "East"]},
            ],
        )
        self.assertEqual(result.columns, self.table.columns)
        self.assertEqual(result.rows, self.table.rows)
        self.assertIsNot(result, self.table)

    def test_row_count_rules(self):
        self.assertEqual(len(run_check(self.table, [{"type": "row_count", "op": "gte", "value": 3}]).rows), 3)
        self.assertEqual(len(run_check(self.table, [{"type": "row_count", "op": "gt", "value": 2}]).rows), 3)
        self.assertEqual(len(run_check(self.table, [{"type": "row_count", "op": "lte", "value": 3}]).rows), 3)
        self.assertEqual(len(run_check(self.table, [{"type": "row_count", "op": "eq", "value": 3}]).rows), 3)
        cases = [
            ("gt", 3, "row count is 3, expected more than 3"),
            ("gte", 4, "row count is 3, expected at least 4"),
            ("lt", 3, "row count is 3, expected fewer than 3"),
            ("lte", 2, "row count is 3, expected at most 2"),
            ("eq", 4, "row count is 3, expected exactly 4"),
        ]
        for op, value, message in cases:
            with self.subTest(op=op):
                with self.assertRaisesRegex(StepError, "Check failed: " + message):
                    run_check(self.table, [{"type": "row_count", "op": op, "value": value}])
        with self.assertRaisesRegex(StepError, "enter a whole number"):
            run_check(self.table, [{"type": "row_count", "op": "gte", "value": "many"}])
        with self.assertRaisesRegex(StepError, "cannot be negative"):
            run_check(self.table, [{"type": "row_count", "op": "gte", "value": -1}])
        with self.assertRaisesRegex(StepError, "unknown comparison"):
            run_check(self.table, [{"type": "row_count", "op": "between", "value": 3}])

    def test_no_empty_rule(self):
        self.assertEqual(len(run_check(self.table, [{"type": "no_empty", "column": "region"}]).rows), 3)
        table = Table(["id", "region"], [[1, "West"], [2, None], [3, "  "]])
        with self.assertRaisesRegex(StepError, "Check failed: column 'region' has 2 empty values \\(first at row 2\\)"):
            run_check(table, [{"type": "no_empty", "column": "region"}])
        single = Table(["id", "region"], [[1, None]])
        with self.assertRaisesRegex(StepError, "1 empty value \\(first at row 1\\)"):
            run_check(single, [{"type": "no_empty", "column": "region"}])
        with self.assertRaisesRegex(StepError, "Column 'missing' was not found"):
            run_check(self.table, [{"type": "no_empty", "column": "missing"}])
        with self.assertRaisesRegex(StepError, "Choose a column"):
            run_check(self.table, [{"type": "no_empty", "column": ""}])

    def test_unique_rule(self):
        with self.assertRaisesRegex(StepError, "Check failed: found 1 duplicate row by column region \\(first at row 3\\)"):
            run_check(self.table, [{"type": "unique", "columns": ["region"]}])
        with self.assertRaisesRegex(StepError, "found 2 duplicate rows by columns a, b"):
            run_check(Table(["a", "b"], [[1, 1], [1, 1], [1, 1]]), [{"type": "unique", "columns": ["a", "b"]}])
        # Combining columns that are unique together passes.
        self.assertEqual(len(run_check(self.table, [{"type": "unique", "columns": ["region", "amount"]}]).rows), 3)
        # A single column in the "column" field is accepted too.
        with self.assertRaisesRegex(StepError, "duplicate row by column id"):
            run_check(Table(["id"], [[1], [1]]), [{"type": "unique", "column": "id"}])
        with self.assertRaisesRegex(StepError, "choose at least one column"):
            run_check(self.table, [{"type": "unique", "columns": []}])
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found"):
            run_check(self.table, [{"type": "unique", "columns": ["nope"]}])

    def test_allowed_values_rule(self):
        self.assertEqual(len(run_check(self.table, [{"type": "allowed", "column": "region", "values": ["west", "EAST"]}]).rows), 3)
        with self.assertRaisesRegex(StepError, "Check failed: column 'region' has 2 values not in the allowed list: 'North', 'South'"):
            run_check(
                Table(["region"], [["West"], ["North"], ["South"]]),
                [{"type": "allowed", "column": "region", "values": ["West"]}],
            )
        table = Table(["region"], [["West"], ["North"], [None], ["South"]])
        with self.assertRaisesRegex(StepError, "has 2 values not in the allowed list: 'North', 'South'"):
            run_check(table, [{"type": "allowed", "column": "region", "values": ["West"]}])
        # Empty values are ignored by this rule and numbers compare as text.
        self.assertEqual(len(run_check(table, [{"type": "allowed", "column": "region", "values": ["West", "North", "South"]}]).rows), 4)
        self.assertEqual(len(run_check(Table(["n"], [[1], [2], [None]]), [{"type": "allowed", "column": "n", "values": ["1", "2"]}]).rows), 3)
        # A comma-separated text value is accepted too.
        self.assertEqual(len(run_check(self.table, [{"type": "allowed", "column": "region", "values": "West, East"}]).rows), 3)
        with self.assertRaisesRegex(StepError, "add at least one allowed value"):
            run_check(self.table, [{"type": "allowed", "column": "region", "values": []}])
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found"):
            run_check(self.table, [{"type": "allowed", "column": "nope", "values": ["x"]}])

    def test_rule_list_errors_and_order(self):
        with self.assertRaisesRegex(StepError, "Add at least one check rule"):
            run_check(self.table, [])
        with self.assertRaisesRegex(StepError, "Check rule 1 is not valid"):
            run_check(self.table, ["row_count"])
        with self.assertRaisesRegex(StepError, "unknown type 'other'"):
            run_check(self.table, [{"type": "other"}])
        with self.assertRaisesRegex(StepError, "Check failed: row count is 3, expected exactly 9"):
            run_check(
                self.table,
                [{"type": "row_count", "op": "eq", "value": 9}, {"type": "unique", "columns": ["region"]}],
            )
        # The first failing rule is reported.
        table = Table(["id", "region"], [[1, None], [1, "West"]])
        with self.assertRaisesRegex(StepError, "column 'region' has 1 empty value"):
            run_check(table, [{"type": "no_empty", "column": "region"}, {"type": "unique", "columns": ["id"]}])


class CheckRunTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        (self.tmp / "orders.csv").write_text("id,region,amount\n1,West,10\n2,East,20\n3,East,30\n", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def make_project(self, checks, export=True):
        steps = [
            {"id": "src", "type": "source", "name": "Load orders", "config": {"path": "orders.csv", "format": "csv"}},
            {"id": "chk", "type": "check", "name": "Check data", "config": {"checks": checks}},
        ]
        if export:
            steps.append({"id": "exp", "type": "export", "name": "Export", "config": {"path": "out/orders.csv", "format": "csv"}})
        return {"name": "Checked flow", "steps": steps}

    def test_preview_fails_check_and_skips_later_steps(self):
        project = self.make_project([{"type": "unique", "columns": ["region"]}])
        preview = run_project(project, str(self.tmp), execute_exports=False)
        self.assertFalse(preview["ok"])
        self.assertEqual(preview["error_count"], 2)
        check_result = preview["results"][1]
        self.assertEqual(check_result["status"], "error")
        self.assertIn("Check failed: found 1 duplicate row by column region", check_result["error"])
        self.assertEqual(len(check_result["rows"]), 3)
        self.assertTrue(check_result["error_rows"], "A failed check must report the failing row numbers")
        self.assertIn(check_result["error_rows"][0], (2, 3))
        export_result = preview["results"][2]
        self.assertEqual(export_result["status"], "error")
        self.assertIn("Skipped because 'Check data' has an error.", export_result["error"])
        self.assertEqual(preview["exported"], [])
        self.assertFalse((self.tmp / "out").exists())

    def test_failed_run_blocks_exports_and_passing_run_writes(self):
        failing = self.make_project([{"type": "row_count", "op": "gte", "value": 10}])
        run = run_project(failing, str(self.tmp), execute_exports=True)
        self.assertFalse(run["ok"])
        self.assertEqual(run["exported"], [])
        self.assertFalse((self.tmp / "out" / "orders.csv").exists())
        self.assertTrue(run["results"][1]["will_export"] is False)

        passing = self.make_project(
            [
                {"type": "row_count", "op": "eq", "value": 3},
                {"type": "no_empty", "column": "region"},
                {"type": "unique", "columns": ["id"]},
                {"type": "allowed", "column": "region", "values": ["West", "East"]},
            ]
        )
        preview = run_project(passing, str(self.tmp), execute_exports=False)
        self.assertTrue(preview["ok"], preview)
        self.assertEqual(preview["results"][1]["row_count"], 3)
        self.assertEqual(preview["results"][1]["columns"], ["id", "region", "amount"])
        run = run_project(passing, str(self.tmp), execute_exports=True)
        self.assertTrue(run["ok"], run)
        self.assertEqual(run["exported"][0]["rows"], 3)
        lines = (self.tmp / "out" / "orders.csv").read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(len(lines), 4)


if __name__ == "__main__":
    unittest.main()
