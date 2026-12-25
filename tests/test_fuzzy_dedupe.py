"""Tests for fuzzy and exact duplicate removal."""

from __future__ import annotations

import unittest

from pymorph.table import StepError, Table
from tests.support import run_step


def run_dedupe(table: Table, config: dict) -> Table:
    return run_step("dedupe", table, config, step_id="d")


class ExactDedupeTests(unittest.TestCase):
    def setUp(self):
        self.table = Table(
            ["name", "city"],
            [["Alice", "Paris"], ["Bob", "Berlin"], ["Alice", "Paris"], ["bob", "Berlin"]],
        )

    def test_exact_is_the_default_and_unchanged(self):
        first = run_dedupe(self.table, {})
        self.assertEqual(first.rows, [["Alice", "Paris"], ["Bob", "Berlin"], ["bob", "Berlin"]])
        last = run_dedupe(self.table, {"keep": "last"})
        self.assertEqual(last.rows, [["Bob", "Berlin"], ["Alice", "Paris"], ["bob", "Berlin"]])
        explicit = run_dedupe(self.table, {"match": "exact", "threshold": 0.1})
        self.assertEqual(explicit.rows, first.rows)

    def test_column_alias_works_for_exact_and_fuzzy(self):
        table = Table(["name"], [["Alice"], ["Alicia"], ["Bob"]])
        exact = run_dedupe(table, {"column": "name"})
        self.assertEqual(exact.rows, [["Alice"], ["Alicia"], ["Bob"]])
        fuzzy = run_dedupe(table, {"match": "fuzzy", "column": "name", "threshold": 0.7})
        self.assertEqual(fuzzy.rows, [["Alice"], ["Bob"]])

    def test_subset_list_validation_is_kept(self):
        with self.assertRaisesRegex(StepError, "list of columns to compare must be a list"):
            run_dedupe(self.table, {"subset": "name"})
        with self.assertRaisesRegex(StepError, "Column 'missing' was not found"):
            run_dedupe(self.table, {"match": "fuzzy", "subset": ["missing"]})
        with self.assertRaisesRegex(StepError, "Column 'missing' was not found"):
            run_dedupe(self.table, {"match": "fuzzy", "column": "missing"})
        with self.assertRaisesRegex(StepError, "Unknown duplicate option"):
            run_dedupe(self.table, {"keep": "middle"})


class FuzzyDedupeTests(unittest.TestCase):
    def test_groups_near_duplicates_with_default_threshold(self):
        table = Table(
            ["name"],
            [["Alice Smith"], ["Alicia Smith"], ["Bob Jones"], ["Robert Jones"], ["bob jones"], ["Zoe Quinn"]],
        )
        out = run_dedupe(table, {"match": "fuzzy", "subset": ["name"]})
        # Alice/Alicia are similar enough. "bob jones" matches "Bob Jones" after normalization.
        # "Robert Jones" stays separate at the default threshold of 0.85.
        self.assertEqual(out.rows, [["Alice Smith"], ["Bob Jones"], ["Robert Jones"], ["Zoe Quinn"]])

    def test_default_uses_text_columns_and_ignores_numbers(self):
        table = Table(
            ["id", "name", "note"],
            [[1, "Alice Smith", "alpha"], [2, "Alicia Smith", "alpha"], [3, "Zoe Quinn", "omega"]],
        )
        out = run_dedupe(table, {"match": "fuzzy", "threshold": 0.8})
        self.assertEqual(out.rows, [[1, "Alice Smith", "alpha"], [3, "Zoe Quinn", "omega"]])
        # At threshold 1.0 only normalized exact matches group.
        self.assertEqual(len(run_dedupe(table, {"match": "fuzzy", "threshold": 1.0}).rows), 3)
        # No empty subset: [] falls back to all text columns.
        self.assertEqual(len(run_dedupe(table, {"match": "fuzzy", "subset": []}).rows), 2)

    def test_fuzzy_needs_at_least_one_text_column(self):
        table = Table(["id", "amount"], [[1, 10.5], [2, 20.0]])
        with self.assertRaisesRegex(StepError, "needs at least one text column"):
            run_dedupe(table, {"match": "fuzzy"})
        empty = Table(["id", "amount"], [])
        self.assertEqual(run_dedupe(empty, {"match": "fuzzy"}).rows, [])
        self.assertEqual(run_dedupe(Table([], []), {"match": "fuzzy"}).rows, [])
        # Explicit numeric columns are allowed and converted to text.
        numbers = Table(["amount"], [[100.0], [101.0]])
        self.assertEqual(run_dedupe(numbers, {"match": "fuzzy", "subset": ["amount"], "threshold": 0.6}).rows, [[100.0]])

    def test_threshold_boundary_is_inclusive(self):
        # SequenceMatcher ratio("abcd", "abce") is 0.75.
        table = Table(["name"], [["abcd"], ["abce"], ["zzzz"]])
        self.assertEqual(run_dedupe(table, {"match": "fuzzy", "subset": ["name"], "threshold": 0.75}).rows, [["abcd"], ["zzzz"]])
        self.assertEqual(
            run_dedupe(table, {"match": "fuzzy", "subset": ["name"], "threshold": 0.76}).rows,
            [["abcd"], ["abce"], ["zzzz"]],
        )
        self.assertEqual(
            run_dedupe(table, {"match": "fuzzy", "subset": ["name"], "threshold": "0.75"}).rows,
            [["abcd"], ["zzzz"]],
        )
        self.assertEqual(run_dedupe(table, {"match": "fuzzy", "subset": ["name"], "threshold": 0}).rows, [["abcd"]])
        # Threshold 0 and 1 are valid.
        self.assertEqual(len(run_dedupe(table, {"match": "fuzzy", "subset": ["name"], "threshold": 1}).rows), 3)

    def test_threshold_validation(self):
        table = Table(["name"], [["abcd"], ["abce"]])
        for bad in ("abc", -0.01, 1.01, True, "nan", "inf", float("inf")):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(StepError, "similarity threshold must be a number between 0 and 1"):
                    run_dedupe(table, {"match": "fuzzy", "subset": ["name"], "threshold": bad})
        with self.assertRaisesRegex(StepError, "Unknown duplicate match mode 'similar'. Use 'exact' or 'fuzzy'"):
            run_dedupe(table, {"match": "similar"})

    def test_normalize_trims_collapses_spaces_and_casefolds(self):
        table = Table(["name"], [["  ACME   Corp "], ["acme corp"], ["Beta Inc"]])
        self.assertEqual(run_dedupe(table, {"match": "fuzzy", "subset": ["name"]}).rows, [["  ACME   Corp "], ["Beta Inc"]])
        raw = run_dedupe(table, {"match": "fuzzy", "subset": ["name"], "normalize": False, "threshold": 0.99})
        self.assertEqual(raw.rows, [["  ACME   Corp "], ["acme corp"], ["Beta Inc"]])
        # "normalize" as a string follows the engine's true/false flag parsing.
        self.assertEqual(
            len(run_dedupe(table, {"match": "fuzzy", "subset": ["name"], "normalize": "false", "threshold": 0.99}).rows),
            3,
        )
        self.assertEqual(
            len(run_dedupe(table, {"match": "fuzzy", "subset": ["name"], "normalize": "yes"}).rows), 2
        )

    def test_keep_last_outputs_original_order_of_last_rows(self):
        table = Table(["id", "name"], [[1, "Alice Smith"], [2, "Bob Jones"], [3, "Alicia Smith"], [4, "Bob Jones"]])
        out = run_dedupe(table, {"match": "fuzzy", "subset": ["name"], "keep": "last", "threshold": 0.8})
        # Group Alice/Alicia keeps row 3; group Bob keeps row 4. Rows stay in original order.
        self.assertEqual(out.rows, [[3, "Alicia Smith"], [4, "Bob Jones"]])
        first = run_dedupe(table, {"match": "fuzzy", "subset": ["name"], "keep": "first", "threshold": 0.8})
        self.assertEqual(first.rows, [[1, "Alice Smith"], [2, "Bob Jones"]])

    def test_identical_exact_keys_always_group_together(self):
        table = Table(["id", "name"], [[1, "Acme"], [2, "Acme"], [3, "Acne"], [4, "Acne"]])
        out = run_dedupe(table, {"match": "fuzzy", "subset": ["name"], "threshold": 1.0})
        self.assertEqual(out.rows, [[1, "Acme"], [3, "Acne"]])
        with self.assertRaisesRegex(StepError, "was not found"):
            run_dedupe(table, {"match": "fuzzy", "subset": ["nope"], "threshold": 1.0})

    def test_non_string_values_use_text_and_none_is_empty(self):
        table = Table(["code", "name"], [[100, "Alpha"], [200, "Alpha"], [True, "Beta"], [None, "Gamma"], ["", "Gamma"]])
        out = run_dedupe(table, {"match": "fuzzy", "subset": ["code", "name"], "threshold": 0.5, "normalize": False})
        # 100/200 Alpha match at 0.5; None and "" both become empty and match exactly after conversion.
        self.assertEqual(len(out.rows), 3)
        self.assertIn([True, "Beta"], out.rows)
        with self.assertRaisesRegex(StepError, "was not found"):
            run_dedupe(table, {"match": "fuzzy", "subset": ["name", "missing"]})

    def test_greedy_scan_order_and_multiple_columns(self):
        table = Table(
            ["first", "last", "dept"],
            [
                ["Jon", "Smith", "Sales"],
                ["John", "Smith", "Sales"],
                ["Jane", "Doe", "Sales"],
                ["Jon", "Smyth", "Sales"],
            ],
        )
        out = run_dedupe(table, {"match": "fuzzy", "subset": ["first", "last"], "threshold": 0.85})
        self.assertEqual(out.rows, [["Jon", "Smith", "Sales"], ["Jane", "Doe", "Sales"]])


if __name__ == "__main__":
    unittest.main()
