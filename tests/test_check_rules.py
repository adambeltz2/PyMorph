"""Tests for regex and cross-step reference checks."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from pymorph.runner import run_project
from pymorph.steps import CheckError
from pymorph.table import StepError, Table
from tests.support import run_check_rules


def run_check(table: Table, checks, outputs: dict[str, Table] | None = None) -> Table:
    return run_check_rules(table, checks, outputs=outputs)


class RegexCheckTests(unittest.TestCase):
    def test_regex_match_mode_requires_a_full_match(self):
        table = Table(["code"], [["AB-12"], ["AB-123"], ["ab-12"]])
        with self.assertRaises(CheckError) as caught:
            run_check(table, [{"type": "regex", "column": "code", "pattern": r"[A-Z]{2}-\d{2}"}])
        error = caught.exception
        self.assertEqual(
            str(error),
            "Check failed: column 'code' has 2 values that do not fully match the pattern (first at row 2).",
        )
        self.assertEqual(error.rows, [2, 3])
        self.assertEqual(error.table.rows, table.rows)
        self.assertEqual(
            len(run_check(Table(["code"], [["AB-12"], ["CD-34"]]), [{"type": "regex", "column": "code", "pattern": r"[A-Z]{2}-\d{2}"}]).rows),
            2,
        )

    def test_regex_find_mode_allows_extra_text(self):
        table = Table(["note"], [["order 2024-05-01 shipped"], ["order pending"]])
        with self.assertRaisesRegex(
            CheckError,
            r"Check failed: column 'note' has 1 value that does not contain a match for the pattern \(first at row 2\)\.",
        ):
            run_check(table, [{"type": "regex", "column": "note", "pattern": r"\d{4}-\d{2}-\d{2}", "mode": "find"}])
        with_year = Table(["note"], [["order 2024-05-01 shipped"], ["order 2024 pending"]])
        passed = run_check(
            with_year,
            [{"type": "regex", "column": "note", "pattern": r"\d{4}", "mode": "find"}],
        )
        self.assertEqual(len(passed.rows), 2)
        # Full match mode would reject the same rows.
        with self.assertRaises(CheckError):
            run_check(with_year, [{"type": "regex", "column": "note", "pattern": r"\d{4}"}])

    def test_regex_empty_values_and_allow_empty(self):
        table = Table(["code"], [["AB-12"], [None], ["  "], [12345]])
        with self.assertRaises(CheckError) as caught:
            run_check(table, [{"type": "regex", "column": "code", "pattern": r"[A-Z]{2}-\d{2}"}])
        self.assertEqual(caught.exception.rows, [2, 3, 4])
        self.assertIn("has 3 values that do not fully match", str(caught.exception))
        # Numbers use their text form for matching.
        numbers = Table(["code"], [[12345], [67890]])
        self.assertEqual(
            len(run_check(numbers, [{"type": "regex", "column": "code", "pattern": r"\d{5}"}]).rows),
            2,
        )
        with self.assertRaises(CheckError) as caught:
            run_check(table, [{"type": "regex", "column": "code", "pattern": r"[A-Z]{2}-\d{2}", "allow_empty": True}])
        self.assertEqual(caught.exception.rows, [4])
        self.assertEqual(
            len(run_check(table, [{"type": "regex", "column": "code", "pattern": r"(\d+|AB-12)", "allow_empty": True}]).rows),
            4,
        )

    def test_regex_failing_rows_are_capped_at_twenty(self):
        table = Table(["code"], [[f"bad-{number}"] for number in range(25)])
        with self.assertRaises(CheckError) as caught:
            run_check(table, [{"type": "regex", "column": "code", "pattern": r"ok", "mode": "find"}])
        self.assertEqual(len(caught.exception.rows), 20)
        self.assertEqual(caught.exception.rows[0], 1)
        self.assertIn("has 25 values", str(caught.exception))

    def test_regex_configuration_errors(self):
        table = Table(["code"], [["AB-12"]])
        with self.assertRaisesRegex(StepError, "Choose a column for check rule 1"):
            run_check(table, [{"type": "regex", "column": "", "pattern": "x"}])
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found"):
            run_check(table, [{"type": "regex", "column": "nope", "pattern": "x"}])
        with self.assertRaisesRegex(StepError, "Check rule 1: enter a regular expression pattern"):
            run_check(table, [{"type": "regex", "column": "code"}])
        with self.assertRaisesRegex(StepError, "Check rule 1: enter a regular expression pattern"):
            run_check(table, [{"type": "regex", "column": "code", "pattern": ""}])
        with self.assertRaisesRegex(StepError, "Check rule 2: invalid regular expression"):
            run_check(
                table,
                [
                    {"type": "regex", "column": "code", "pattern": "AB", "mode": "find"},
                    {"type": "regex", "column": "code", "pattern": "("},
                ],
            )
        with self.assertRaisesRegex(StepError, "Check rule 1: unknown regex mode 'contains'. Use 'match' or 'find'"):
            run_check(table, [{"type": "regex", "column": "code", "pattern": "AB", "mode": "contains"}])


class ReferenceCheckTests(unittest.TestCase):
    def setUp(self):
        self.customers = Table(["id", "name"], [[1, "Ann"], [2, "Bob"], [3, "Cy"]])
        self.orders = Table(["order_id", "customer_id"], [[10, 1], [11, 4], [12, None], [13, 2], [14, 2]])

    def test_reference_fails_rows_not_found_in_the_other_step(self):
        with self.assertRaises(CheckError) as caught:
            run_check(
                self.orders,
                [{"type": "reference", "column": "customer_id", "other_step": "customers", "other_column": "id"}],
                {"customers": self.customers},
            )
        error = caught.exception
        self.assertEqual(
            str(error),
            "Check failed: column 'customer_id' has 1 value not found in column 'id' of step 'customers' (first at row 2).",
        )
        self.assertEqual(error.rows, [2])
        self.assertEqual(error.table.rows, self.orders.rows)

    def test_reference_allow_empty_controls_empty_values(self):
        table = Table(["customer_id"], [[1], [None], ["  "], [9]])
        with self.assertRaises(CheckError) as caught:
            run_check(
                table,
                [
                    {
                        "type": "reference",
                        "column": "customer_id",
                        "other_step": "customers",
                        "other_column": "id",
                        "allow_empty": False,
                    }
                ],
                {"customers": self.customers},
            )
        self.assertEqual(caught.exception.rows, [2, 3, 4])
        self.assertIn("has 3 values not found", str(caught.exception))
        with self.assertRaises(CheckError) as caught:
            run_check(
                table,
                [{"type": "reference", "column": "customer_id", "other_step": "customers", "other_column": "id"}],
                {"customers": self.customers},
            )
        self.assertEqual(caught.exception.rows, [4])
        self.assertIn("has 1 value not found", str(caught.exception))

    def test_reference_passes_and_uses_type_aware_matching(self):
        table = Table(["customer_id"], [[1], [2], [3], [None], [""]])
        passed = run_check(
            table,
            [{"type": "reference", "column": "customer_id", "other_step": "customers", "other_column": "id"}],
            {"customers": self.customers},
        )
        self.assertEqual(len(passed.rows), 5)
        # "2" as text is not the same value as the number 2.
        with self.assertRaises(CheckError):
            run_check(
                Table(["customer_id"], [["2"]]),
                [{"type": "reference", "column": "customer_id", "other_step": "customers", "other_column": "id"}],
                {"customers": self.customers},
            )

    def test_reference_configuration_errors(self):
        outputs = {"customers": self.customers}
        cases = [
            (
                {"type": "reference", "column": "customer_id", "other_column": "id"},
                "Check rule 1: choose an earlier step to check against",
            ),
            (
                {"type": "reference", "column": "customer_id", "other_step": "missing", "other_column": "id"},
                "Check rule 1: step 'missing' must come earlier in the workflow and run without errors",
            ),
            (
                {"type": "reference", "column": "customer_id", "other_step": "customers"},
                "Check rule 1: choose a column in step 'customers' to match",
            ),
            (
                {"type": "reference", "column": "customer_id", "other_step": "customers", "other_column": "nope"},
                "Column 'nope' was not found",
            ),
            (
                {"type": "reference", "column": "nope", "other_step": "customers", "other_column": "id"},
                "Column 'nope' was not found",
            ),
        ]
        for rule, message in cases:
            with self.subTest(message=message):
                with self.assertRaisesRegex(StepError, message):
                    run_check(self.orders, [rule], outputs)

    def test_reference_works_in_a_project_run_and_reports_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "customers.csv").write_text("id,name\n1,Ann\n2,Bob\n", encoding="utf-8")
            (root / "orders.csv").write_text("order_id,customer_id\n10,1\n11,2\n12,9\n", encoding="utf-8")
            project = {
                "name": "Reference check",
                "steps": [
                    {"id": "cust", "type": "source", "name": "Load customers", "config": {"path": "customers.csv", "format": "csv"}},
                    {"id": "src", "type": "source", "name": "Load orders", "config": {"path": "orders.csv", "format": "csv"}},
                    {
                        "id": "chk",
                        "type": "check",
                        "name": "Check customers exist",
                        "config": {
                            "checks": [
                                {"type": "reference", "column": "customer_id", "other_step": "cust", "other_column": "id"}
                            ]
                        },
                    },
                    {"id": "exp", "type": "export", "name": "Export", "config": {"path": "out/orders.csv", "format": "csv"}},
                ],
            }
            result = run_project(project, str(root), execute_exports=True)
            self.assertFalse(result["ok"])
            check_result = result["results"][2]
            self.assertEqual(check_result["status"], "error")
            self.assertEqual(check_result["error_rows"], [3])
            self.assertIn("first at row 3", check_result["error"])
            self.assertEqual(result["results"][3]["status"], "error")
            self.assertFalse((root / "out" / "orders.csv").exists())

            project["steps"] = project["steps"][:2] + [
                {
                    "id": "chk",
                    "type": "check",
                    "name": "Check customers exist",
                    "config": {
                        "checks": [
                            {"type": "reference", "column": "customer_id", "other_step": "cust", "other_column": "id"},
                            {"type": "regex", "column": "customer_id", "pattern": r"\d+", "mode": "find"},
                        ]
                    },
                }
            ]
            (root / "orders.csv").write_text("order_id,customer_id\n10,1\n11,2\n", encoding="utf-8")
            passing = run_project(project, str(root), execute_exports=False)
            self.assertTrue(passing["ok"], [item.get("error") for item in passing["results"]])

    def test_unknown_rule_type_message_lists_new_types(self):
        with self.assertRaisesRegex(StepError, "regex pattern, or reference values"):
            run_check(self.orders, [{"type": "bogus"}])


if __name__ == "__main__":
    unittest.main()
