"""Tests for the follow-up transforms and structured check failures."""

from __future__ import annotations

import unittest

from pymorph.projects import DEFAULT_STEP_NAMES
from pymorph.steps import STEP_TYPES, CheckError
from pymorph.table import StepError, Table
from tests.support import run_check_rules as run_check
from tests.support import run_step

NEW_STEP_TYPES = ("date_math", "regex_extract", "fill_empty", "rank", "running_total", "clean_text")


class RegistryTests(unittest.TestCase):
    def test_new_types_are_registered(self):
        for step_type in NEW_STEP_TYPES:
            with self.subTest(step_type=step_type):
                self.assertIn(step_type, STEP_TYPES)
                self.assertIn(step_type, DEFAULT_STEP_NAMES)
                self.assertTrue(DEFAULT_STEP_NAMES[step_type])


class DateMathTests(unittest.TestCase):
    def test_shift_days_and_time_preserved(self):
        table = Table(
            ["id", "day"],
            [[1, "2026-03-05"], [2, None], [3, ""], [4, "2026-03-05 14:30:00"]],
        )
        result = run_step("date_math", table, {"column": "day", "amount": 10, "unit": "days"})
        self.assertEqual(result.columns, ["id", "day"])
        self.assertEqual(
            result.rows,
            [[1, "2026-03-15"], [2, None], [3, None], [4, "2026-03-15 14:30:00"]],
        )

    def test_negative_weeks_and_target(self):
        table = Table(["day"], [["2026-03-05"]])
        result = run_step(
            "date_math",
            table,
            {"column": "day", "mode": "shift", "unit": "weeks", "amount": -2, "target": "new_day"},
        )
        self.assertEqual(result.columns, ["day", "new_day"])
        self.assertEqual(result.rows, [["2026-03-05", "2026-02-19"]])

    def test_months_and_years_clamp_end_of_month(self):
        table = Table(["day"], [["2024-01-31"], ["2025-01-31"], ["2026-03-31"]])
        plus_month = run_step("date_math", table, {"column": "day", "unit": "months", "amount": 1})
        self.assertEqual(plus_month.rows, [["2024-02-29"], ["2025-02-28"], ["2026-04-30"]])
        minus_month = run_step("date_math", table, {"column": "day", "unit": "months", "amount": -1, "target": "prev"})
        self.assertEqual(minus_month.rows[-1], ["2026-03-31", "2026-02-28"])
        plus_year = run_step("date_math", Table(["day"], [["2024-02-29"]]), {"column": "day", "unit": "years", "amount": 1})
        self.assertEqual(plus_year.rows, [["2025-02-28"]])

    def test_diff_days_and_default_target(self):
        table = Table(
            ["start", "end"],
            [["2026-03-01", "2026-03-05"], ["2026-03-05", "2026-03-01"], [None, "2026-03-01"], ["", ""]],
        )
        result = run_step("date_math", table, {"column": "end", "mode": "diff", "other_column": "start"})
        self.assertEqual(result.columns, ["start", "end", "end_diff_days"])
        self.assertEqual(result.rows, [["2026-03-01", "2026-03-05", 4], ["2026-03-05", "2026-03-01", -4], [None, "2026-03-01", None], ["", "", None]])
        custom = run_step(
            "date_math",
            table,
            {"column": "end", "mode": "diff", "other_column": "start", "target": "days"},
        )
        self.assertEqual(custom.columns[-1], "days")
        replaced = run_step(
            "date_math",
            Table(["end", "start"], [["2026-03-05", "2026-03-01"]]),
            {"column": "end", "mode": "diff", "other_column": "start", "target": "end"},
        )
        self.assertEqual(replaced.columns, ["end", "start"])
        self.assertEqual(replaced.rows, [[4, "2026-03-01"]])

    def test_errors(self):
        table = Table(["day"], [["2026-03-05"]])
        with self.assertRaisesRegex(StepError, "Choose a date column"):
            run_step("date_math", table, {"column": ""})
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found"):
            run_step("date_math", table, {"column": "nope"})
        with self.assertRaisesRegex(StepError, "Unknown date math mode"):
            run_step("date_math", table, {"column": "day", "mode": "add"})
        with self.assertRaisesRegex(StepError, "Unknown date unit"):
            run_step("date_math", table, {"column": "day", "mode": "shift", "unit": "hours"})
        with self.assertRaisesRegex(StepError, "whole number"):
            run_step("date_math", table, {"column": "day", "mode": "shift", "amount": "ten"})
        with self.assertRaisesRegex(StepError, "Choose a second date column"):
            run_step("date_math", table, {"column": "day", "mode": "diff"})
        with self.assertRaisesRegex(StepError, "Data row 2"):
            run_step("date_math", Table(["day"], [["2026-03-05"], ["not a date"]]), {"column": "day", "mode": "shift", "amount": 1})
        with self.assertRaisesRegex(StepError, "is not a date"):
            run_step("date_math", Table(["day"], [["not a date"]]), {"column": "day", "mode": "shift"})


class RegexExtractTests(unittest.TestCase):
    def test_extract_groups_and_unmatched(self):
        table = Table(["id", "code"], [[1, "AB-123"], [2, "XY-999"], [3, None], [4, "bad"]])
        result = run_step("regex_extract", table, {"column": "code", "pattern": r"([A-Z]+)-(\d+)", "group": 1})
        self.assertEqual(result.columns, ["id", "code", "code_match"])
        self.assertEqual(result.rows, [[1, "AB-123", "AB"], [2, "XY-999", "XY"], [3, None, ""], [4, "bad", ""]])
        whole = run_step("regex_extract", table, {"column": "code", "pattern": r"[A-Z]+-\d+", "group": 0, "target": "found"})
        self.assertEqual(whole.rows[0], [1, "AB-123", "AB-123"])
        self.assertEqual(whole.rows[3], [4, "bad", ""])
        groups = run_step("regex_extract", table, {"column": "code", "pattern": r"([A-Z]+)-(\d+)", "group": 2, "target": "code"})
        self.assertEqual(groups.columns, ["id", "code"])
        self.assertEqual(groups.rows[0], [1, "123"])
        self.assertEqual(groups.rows[3], [4, ""])

    def test_ignore_case(self):
        table = Table(["code"], [["ab-12"]])
        without = run_step("regex_extract", table, {"column": "code", "pattern": r"([A-Z]+)-(\d+)", "ignore_case": False})
        self.assertEqual(without.rows, [["ab-12", ""]])
        with_flag = run_step("regex_extract", table, {"column": "code", "pattern": r"([A-Z]+)-(\d+)", "ignore_case": True})
        self.assertEqual(with_flag.rows, [["ab-12", "ab"]])

    def test_errors(self):
        table = Table(["code"], [["AB-1"]])
        with self.assertRaisesRegex(StepError, "Choose a column"):
            run_step("regex_extract", table, {"column": "", "pattern": "x"})
        with self.assertRaisesRegex(StepError, "Enter a regular expression pattern"):
            run_step("regex_extract", table, {"column": "code", "pattern": ""})
        with self.assertRaisesRegex(StepError, "Invalid regular expression"):
            run_step("regex_extract", table, {"column": "code", "pattern": "("})
        with self.assertRaisesRegex(StepError, "whole number"):
            run_step("regex_extract", table, {"column": "code", "pattern": "x", "group": "one"})
        with self.assertRaisesRegex(StepError, "whole number"):
            run_step("regex_extract", table, {"column": "code", "pattern": "x", "group": -1})
        with self.assertRaisesRegex(StepError, "Regex group 2 does not exist"):
            run_step("regex_extract", table, {"column": "code", "pattern": "(x)" , "group": 2})
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found"):
            run_step("regex_extract", table, {"column": "nope", "pattern": "x"})


class FillEmptyTests(unittest.TestCase):
    def test_fill_value_and_all_columns(self):
        table = Table(["id", "city", "backup"], [[1, "", "A"], [2, None, "B"], [3, "Rome", None], [4, "  ", None]])
        result = run_step("fill_empty", table, {"columns": ["city"], "method": "value", "value": "Unknown"})
        self.assertEqual(result.rows, [[1, "Unknown", "A"], [2, "Unknown", "B"], [3, "Rome", None], [4, "Unknown", None]])
        all_columns = run_step("fill_empty", table, {"method": "value", "value": "N/A"})
        self.assertEqual(all_columns.rows[0], [1, "N/A", "A"])
        self.assertEqual(all_columns.rows[1], [2, "N/A", "B"])
        self.assertEqual(all_columns.rows[3], [4, "N/A", "N/A"])
        numeric = run_step("fill_empty", Table(["n"], [[None], [5]]), {"method": "value", "value": 0})
        self.assertEqual(numeric.rows, [["0"], [5]])

    def test_fill_from_column(self):
        table = Table(["id", "city", "backup"], [[1, "", "A"], [2, None, "B"], [3, "Rome", None], [4, "  ", None]])
        result = run_step("fill_empty", table, {"columns": ["city"], "method": "column", "source_column": "backup"})
        self.assertEqual(result.rows, [[1, "A", "A"], [2, "B", "B"], [3, "Rome", None], [4, "  ", None]])
        numeric_source = run_step(
            "fill_empty",
            Table(["a", "b"], [[None, 7]]),
            {"columns": ["a"], "method": "column", "source_column": "b"},
        )
        self.assertEqual(numeric_source.rows, [[7, 7]])

    def test_forward_and_backward(self):
        table = Table(["id", "city"], [[1, None], [2, "A"], [3, ""], [4, "B"], [5, None]])
        forward = run_step("fill_empty", table, {"columns": ["city"], "method": "forward"})
        self.assertEqual(forward.rows, [[1, None], [2, "A"], [3, "A"], [4, "B"], [5, "B"]])
        backward = run_step("fill_empty", table, {"columns": ["city"], "method": "backward"})
        self.assertEqual(backward.rows, [[1, "A"], [2, "A"], [3, "B"], [4, "B"], [5, None]])

    def test_errors(self):
        table = Table(["a", "b"], [[None, 1]])
        with self.assertRaisesRegex(StepError, "must be a list"):
            run_step("fill_empty", table, {"columns": "a", "method": "value", "value": "x"})
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found"):
            run_step("fill_empty", table, {"columns": ["nope"], "method": "value", "value": "x"})
        with self.assertRaisesRegex(StepError, "Unknown fill method"):
            run_step("fill_empty", table, {"columns": ["a"], "method": "mean"})
        with self.assertRaisesRegex(StepError, "Choose a source column"):
            run_step("fill_empty", table, {"columns": ["a"], "method": "column"})
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found"):
            run_step("fill_empty", table, {"columns": ["a"], "method": "column", "source_column": "nope"})


class RankTests(unittest.TestCase):
    def setUp(self):
        self.table = Table(
            ["region", "person", "amount"],
            [
                ["East", "Grace", 40],
                ["East", "Alan", 20],
                ["East", "Barbara", 20],
                ["East", "Ada", 10],
                ["West", "Linus", 30],
                ["West", "Edsger", 20],
            ],
        )

    def test_row_number_grouped(self):
        result = run_step("rank", self.table, {"mode": "row_number", "column": "amount", "direction": "desc", "group_by": ["region"]})
        self.assertEqual(result.columns, self.table.columns + ["rank"])
        self.assertEqual([row[-1] for row in result.rows], [1, 2, 3, 4, 1, 2])
        self.assertEqual([row[1] for row in result.rows], ["Grace", "Alan", "Barbara", "Ada", "Linus", "Edsger"])

    def test_rank_with_ties_grouped(self):
        result = run_step("rank", self.table, {"mode": "rank", "column": "amount", "direction": "desc", "group_by": ["region"]})
        self.assertEqual([row[-1] for row in result.rows], [1, 2, 2, 4, 1, 2])

    def test_dense_rank_with_ties_grouped(self):
        result = run_step("rank", self.table, {"mode": "dense_rank", "column": "amount", "direction": "desc", "group_by": ["region"]})
        self.assertEqual([row[-1] for row in result.rows], [1, 2, 2, 3, 1, 2])

    def test_ascending_ungrouped_and_empties_last(self):
        result = run_step("rank", self.table, {"mode": "rank", "column": "amount", "direction": "asc"})
        self.assertEqual([row[-1] for row in result.rows], [6, 2, 2, 1, 5, 2])
        table = Table(["v"], [[None], [5], [1]])
        ranked = run_step("rank", table, {"mode": "row_number", "column": "v", "direction": "asc", "target": "pos"})
        self.assertEqual(ranked.rows, [[None, 3], [5, 2], [1, 1]])

    def test_row_number_without_column_and_existing_target(self):
        table = Table(["id", "v"], [[1, "b"], [2, "a"]])
        result = run_step("rank", table, {"mode": "row_number", "target": "v"})
        self.assertEqual(result.columns, ["id", "v"])
        self.assertEqual(result.rows, [[1, 1], [2, 2]])

    def test_errors(self):
        table = Table(["v"], [[1]])
        with self.assertRaisesRegex(StepError, "Unknown rank mode"):
            run_step("rank", table, {"mode": "median", "column": "v"})
        with self.assertRaisesRegex(StepError, "Unknown sort direction"):
            run_step("rank", table, {"mode": "row_number", "column": "v", "direction": "up"})
        with self.assertRaisesRegex(StepError, "Choose a column to rank rows by"):
            run_step("rank", table, {"mode": "rank"})
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found"):
            run_step("rank", table, {"mode": "row_number", "column": "nope"})
        with self.assertRaisesRegex(StepError, "must be a list"):
            run_step("rank", table, {"mode": "row_number", "column": "v", "group_by": "v"})
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found"):
            run_step("rank", table, {"mode": "row_number", "column": "v", "group_by": ["nope"]})


class RunningTotalTests(unittest.TestCase):
    def test_grouped_running_total_and_mixed_numbers(self):
        table = Table(
            ["region", "name", "amount"],
            [
                ["East", "A", 10],
                ["West", "A", 5],
                ["East", "B", ""],
                ["East", "C", 2.5],
                ["West", "B", "bad"],
                ["East", "D", "5"],
                ["West", "C", 2.0],
            ],
        )
        result = run_step("running_total", table, {"column": "amount", "group_by": ["region"]})
        self.assertEqual(result.columns, table.columns + ["amount_running"])
        self.assertEqual([row[-1] for row in result.rows], [10, 5, 10, 12.5, 5, 17.5, 7])
        self.assertEqual([row[1] for row in result.rows], ["A", "A", "B", "C", "B", "D", "C"])

    def test_whole_numbers_and_custom_target(self):
        table = Table(["n"], [[2.0], [3.0], [None], [True], [1.5]])
        result = run_step("running_total", table, {"column": "n", "target": "n"})
        self.assertEqual(result.columns, ["n"])
        self.assertEqual(result.rows, [[2], [5], [5], [5], [6.5]])
        ungrouped = run_step("running_total", Table(["v"], [[1], [2], [3]]), {"column": "v"})
        self.assertEqual(ungrouped.rows, [[1, 1], [2, 3], [3, 6]])

    def test_errors(self):
        table = Table(["v"], [[1]])
        with self.assertRaisesRegex(StepError, "Choose a column to total"):
            run_step("running_total", table, {"column": ""})
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found"):
            run_step("running_total", table, {"column": "nope"})
        with self.assertRaisesRegex(StepError, "must be a list"):
            run_step("running_total", table, {"column": "v", "group_by": "v"})
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found"):
            run_step("running_total", table, {"column": "v", "group_by": ["nope"]})


class CleanTextTests(unittest.TestCase):
    def setUp(self):
        self.table = Table(
            ["name", "note", "n"],
            [["  Ada   Lovelace  ", "  Hello   World  ", 1], ["grace", None, 2], [None, "a-b-a", 3]],
        )

    def test_default_trim_only(self):
        result = run_step("clean_text", self.table, {"columns": ["name", "note"]})
        self.assertEqual(result.columns, ["name", "note", "n"])
        self.assertEqual(result.rows[0], ["Ada   Lovelace", "Hello   World", 1])
        self.assertEqual(result.rows[1], ["grace", None, 2])
        self.assertEqual(result.rows[2], [None, "a-b-a", 3])

    def test_collapse_spaces_and_case(self):
        result = run_step(
            "clean_text",
            self.table,
            {"columns": ["name"], "collapse_spaces": True, "case": "title"},
        )
        self.assertEqual([row[0] for row in result.rows], ["Ada Lovelace", "Grace", None])
        lower = run_step("clean_text", self.table, {"columns": ["name"], "collapse_spaces": True, "case": "lower"})
        self.assertEqual(lower.rows[0][0], "ada lovelace")
        upper = run_step("clean_text", self.table, {"columns": ["name"], "case": "upper"})
        self.assertEqual(upper.rows[0][0], "ADA   LOVELACE")

    def test_find_replace_is_literal_and_all_columns_default(self):
        result = run_step("clean_text", self.table, {"find": "-", "replace": " "})
        self.assertEqual(result.rows[0], ["Ada   Lovelace", "Hello   World", 1])
        self.assertEqual(result.rows[2], [None, "a b a", 3])
        literal = run_step("clean_text", Table(["v"], [["a.b.c"]]), {"find": ".", "replace": " "})
        self.assertEqual(literal.rows, [["a b c"]])
        no_trim = run_step("clean_text", Table(["v"], [["  x  "]]), {"trim": False})
        self.assertEqual(no_trim.rows, [["  x  "]])

    def test_errors(self):
        table = Table(["v"], [["x"]])
        with self.assertRaisesRegex(StepError, "must be a list"):
            run_step("clean_text", table, {"columns": "v"})
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found"):
            run_step("clean_text", table, {"columns": ["nope"]})
        with self.assertRaisesRegex(StepError, "Unknown text case"):
            run_step("clean_text", table, {"columns": ["v"], "case": "camel"})


class CheckErrorTests(unittest.TestCase):
    def test_no_empty_reports_rows_and_table(self):
        table = Table(["id", "region"], [[1, "West"], [2, None], [3, "  "], [4, "East"], [5, None]])
        with self.assertRaises(CheckError) as caught:
            run_check(table, [{"type": "no_empty", "column": "region"}])
        error = caught.exception
        self.assertIsInstance(error, StepError)
        self.assertEqual(error.rows, [2, 3, 5])
        self.assertIs(error.table, table)
        self.assertIn("3 empty values (first at row 2)", str(error))

    def test_unique_reports_duplicate_rows(self):
        table = Table(["id", "region"], [[1, "West"], [2, "East"], [3, "West"], [4, "West"], [5, "East"]])
        with self.assertRaises(CheckError) as caught:
            run_check(table, [{"type": "unique", "columns": ["region"]}])
        self.assertEqual(caught.exception.rows, [3, 4, 5])
        self.assertIs(caught.exception.table, table)
        self.assertIn("found 3 duplicate rows by column region (first at row 3)", str(caught.exception))

    def test_allowed_reports_bad_rows(self):
        table = Table(["id", "region"], [[1, "West"], [2, "North"], [3, None], [4, "South"], [5, "North"]])
        with self.assertRaises(CheckError) as caught:
            run_check(table, [{"type": "allowed", "column": "region", "values": ["West", "East"]}])
        self.assertEqual(caught.exception.rows, [2, 4, 5])
        self.assertIs(caught.exception.table, table)
        self.assertIn("has 3 values not in the allowed list", str(caught.exception))

    def test_row_count_failure_has_no_failing_rows(self):
        table = Table(["id"], [[1], [2]])
        with self.assertRaises(CheckError) as caught:
            run_check(table, [{"type": "row_count", "op": "eq", "value": 3}])
        self.assertEqual(caught.exception.rows, [])
        self.assertIs(caught.exception.table, table)
        self.assertIn("row count is 2, expected exactly 3", str(caught.exception))

    def test_rows_are_limited_to_twenty(self):
        table = Table(["id", "v"], [[idx, None] for idx in range(1, 27)])
        with self.assertRaises(CheckError) as caught:
            run_check(table, [{"type": "no_empty", "column": "v"}])
        self.assertEqual(caught.exception.rows, list(range(1, 21)))
        self.assertIn("26 empty values (first at row 1)", str(caught.exception))

    def test_configuration_errors_stay_plain_step_errors(self):
        table = Table(["id"], [[1]])
        with self.assertRaises(StepError) as caught:
            run_check(table, [{"type": "no_empty", "column": "missing"}])
        self.assertNotIsInstance(caught.exception, CheckError)
        with self.assertRaises(StepError) as caught:
            run_check(table, [{"type": "other"}])
        self.assertNotIsInstance(caught.exception, CheckError)


if __name__ == "__main__":
    unittest.main()
