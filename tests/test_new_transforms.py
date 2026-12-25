"""Tests for the new transforms: split, merge, date, top N."""

from __future__ import annotations

import unittest
from datetime import date, datetime

from pymorph.table import StepError, Table
from tests.support import run_step


class SplitTests(unittest.TestCase):
    def test_splits_text_and_keeps_original(self):
        table = Table(["id", "tags"], [[1, "a, b, c"], [2, "x"], [3, None], [4, " p ,, q "]])
        result = run_step("split", table, {"column": "tags", "delimiter": ",", "keep_original": True})
        self.assertEqual(result.columns, ["id", "tags", "tags_1", "tags_2", "tags_3"])
        self.assertEqual(result.rows, [
            [1, "a, b, c", "a", "b", "c"],
            [2, "x", "x", None, None],
            [3, None, None, None, None],
            [4, " p ,, q ", "p", "", "q"],
        ])

    def test_replaces_original_by_default_and_avoids_name_clashes(self):
        table = Table(["tags_1", "tags"], [["keep", "a|b"]])
        result = run_step("split", table, {"column": "tags", "delimiter": "|", "trim": False})
        self.assertEqual(result.columns, ["tags_1", "tags_1_2", "tags_2"])
        self.assertEqual(result.rows, [["keep", "a", "b"]])

    def test_empty_rows_and_tab_delimiter(self):
        table = Table(["value"], [])
        empty = run_step("split", table, {"column": "value"})
        self.assertEqual(empty.columns, ["value_1"])
        self.assertEqual(empty.rows, [])
        tabbed = Table(["value"], [["a\tb"]])
        self.assertEqual(run_step("split", tabbed, {"column": "value", "delimiter": "\\t"}).rows, [["a", "b"]])

    def test_errors(self):
        table = Table(["value"], [["a,b"]])
        with self.assertRaisesRegex(StepError, "Choose a column to split"):
            run_step("split", table, {"column": ""})
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found"):
            run_step("split", table, {"column": "nope"})
        with self.assertRaisesRegex(StepError, "Enter a delimiter"):
            run_step("split", table, {"column": "value", "delimiter": ""})


class MergeTests(unittest.TestCase):
    def test_merges_columns_and_skips_empty_parts(self):
        table = Table(["first", "middle", "last", "id"], [["Ada", None, "Lovelace", 1], ["", "  ", None, 2], ["A", "B", "C", 3]])
        result = run_step("merge", table, {"columns": ["first", "middle", "last"], "separator": " ", "target": "full_name"})
        self.assertEqual(result.columns, ["full_name", "id"])
        self.assertEqual(result.rows, [["Ada Lovelace", 1], [None, 2], ["A B C", 3]])

    def test_keep_original_adds_target_at_end(self):
        table = Table(["a", "b"], [["x", "y"]])
        kept = run_step("merge", table, {"columns": ["a", "b"], "separator": "-", "target": "ab", "keep_original": True})
        self.assertEqual(kept.columns, ["a", "b", "ab"])
        self.assertEqual(kept.rows, [["x", "y", "x-y"]])
        dropped = run_step("merge", table, {"columns": ["a", "b"], "separator": "-", "target": "ab", "keep_original": False})
        self.assertEqual(dropped.columns, ["ab"])
        self.assertEqual(dropped.rows, [["x-y"]])

    def test_existing_target_is_replaced_in_place(self):
        table = Table(["id", "first", "last"], [[1, "Ada", "Lovelace"], [2, "Grace", "Hopper"]])
        result = run_step("merge", table, {"columns": ["first", "last"], "separator": " ", "target": "first", "keep_original": False})
        self.assertEqual(result.columns, ["id", "first"])
        self.assertEqual(result.rows, [[1, "Ada Lovelace"], [2, "Grace Hopper"]])
        keep = run_step("merge", table, {"columns": ["first", "last"], "separator": " ", "target": "first", "keep_original": True})
        self.assertEqual(keep.columns, ["id", "first", "last"])
        self.assertEqual(keep.rows, [[1, "Ada Lovelace", "Lovelace"], [2, "Grace Hopper", "Hopper"]])

    def test_number_values_and_default_separator(self):
        table = Table(["a", "b"], [[1, 2.5], [None, 3]])
        result = run_step("merge", table, {"columns": ["a", "b"], "target": "joined"})
        self.assertEqual(result.rows, [["1 2.5"], ["3"]])

    def test_errors(self):
        table = Table(["a", "b"], [[1, 2]])
        with self.assertRaisesRegex(StepError, "Enter a name for the merged column"):
            run_step("merge", table, {"columns": ["a", "b"], "target": " "})
        with self.assertRaisesRegex(StepError, "Choose at least one column to merge"):
            run_step("merge", table, {"columns": [], "target": "x"})
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found"):
            run_step("merge", table, {"columns": ["a", "nope"], "target": "x"})
        with self.assertRaisesRegex(StepError, "must be a list"):
            run_step("merge", table, {"columns": "a", "target": "x"})


class DateTests(unittest.TestCase):
    def test_auto_detect_and_format(self):
        table = Table(["id", "day"], [[1, "2026-03-05"], [2, "2026/03/06"], [3, "07.03.2026"], [4, "2026-03-08 14:30:00"], [5, None], [6, ""]])
        result = run_step("date", table, {"column": "day", "output_format": "dd/MM/yyyy"})
        self.assertEqual(result.columns, ["id", "day"])
        self.assertEqual([row[1] for row in result.rows], ["05/03/2026", "06/03/2026", "07/03/2026", "08/03/2026", None, None])

    def test_default_output_is_iso_date(self):
        table = Table(["day"], [["2026-03-05 14:30"]])
        result = run_step("date", table, {"column": "day"})
        self.assertEqual(result.rows, [["2026-03-05"]])

    def test_explicit_input_and_output_with_time(self):
        table = Table(["day"], [["05/03/2026 14:05:09"], ["31/12/2025 00:00:00"]])
        result = run_step(
            "date",
            table,
            {"column": "day", "input_format": "dd/MM/yyyy HH:mm:ss", "output_format": "yyyy-MM-dd HH:mm:ss", "target": "day_iso"},
        )
        self.assertEqual(result.columns, ["day", "day_iso"])
        self.assertEqual(result.rows, [
            ["05/03/2026 14:05:09", "2026-03-05 14:05:09"],
            ["31/12/2025 00:00:00", "2025-12-31 00:00:00"],
        ])

    def test_existing_target_replaced_and_date_objects_accepted(self):
        table = Table(["day", "other"], [[datetime(2026, 1, 2, 3, 4, 5), "x"], [date(2026, 1, 3), "y"]])
        result = run_step("date", table, {"column": "day", "output_format": "yyyy-MM-dd", "target": "other"})
        self.assertEqual(result.columns, ["day", "other"])
        self.assertEqual(result.rows, [[datetime(2026, 1, 2, 3, 4, 5), "2026-01-02"], [date(2026, 1, 3), "2026-01-03"]])

    def test_bad_values_and_formats(self):
        table = Table(["day"], [["2026-03-05"], ["not a date"]])
        with self.assertRaisesRegex(StepError, "Data row 2: 'not a date' in column 'day' is not a date"):
            run_step("date", table, {"column": "day"})
        with self.assertRaisesRegex(StepError, "does not match the input format 'yyyy/MM/dd'"):
            run_step("date", Table(["day"], [["2026-03-05"]]), {"column": "day", "input_format": "yyyy/MM/dd"})
        with self.assertRaisesRegex(StepError, "not % signs"):
            run_step("date", Table(["day"], [["2026-03-05"]]), {"column": "day", "output_format": "%Y"})
        with self.assertRaisesRegex(StepError, "needs at least one date token"):
            run_step("date", Table(["day"], [["2026-03-05"]]), {"column": "day", "output_format": "no tokens"})
        with self.assertRaisesRegex(StepError, "needs at least one date token"):
            run_step("date", Table(["day"], [["2026-03-05"]]), {"column": "day", "input_format": "fixed"})
        with self.assertRaisesRegex(StepError, "Choose a date column"):
            run_step("date", Table(["day"], [["2026-03-05"]]), {"column": ""})
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found"):
            run_step("date", Table(["day"], [["2026-03-05"]]), {"column": "nope"})


class TopNTests(unittest.TestCase):
    def setUp(self):
        self.table = Table(
            ["region", "rep", "amount"],
            [
                ["West", "Ada", 10],
                ["East", "Grace", 40],
                ["West", "Linus", 30],
                ["East", "Alan", 20],
                ["West", "Edsger", 20],
                ["East", "Barbara", 10],
            ],
        )

    def test_top_and_bottom(self):
        top = run_step("top_n", self.table, {"count": 2, "column": "amount", "direction": "desc"})
        self.assertEqual(top.rows, [["East", "Grace", 40], ["West", "Linus", 30]])
        bottom = run_step("top_n", self.table, {"count": 2, "column": "amount", "direction": "asc"})
        self.assertEqual(bottom.rows, [["West", "Ada", 10], ["East", "Barbara", 10]])

    def test_grouped_keeps_original_row_order(self):
        grouped = run_step("top_n", self.table, {"count": 2, "column": "amount", "direction": "desc", "group_by": ["region"]})
        self.assertEqual(grouped.columns, self.table.columns)
        self.assertEqual(grouped.rows, [
            ["East", "Grace", 40],
            ["West", "Linus", 30],
            ["East", "Alan", 20],
            ["West", "Edsger", 20],
        ])
        grouped_one = run_step("top_n", self.table, {"count": 1, "column": "amount", "direction": "desc", "group_by": ["region"]})
        self.assertEqual(grouped_one.rows, [["East", "Grace", 40], ["West", "Linus", 30]])

    def test_nulls_sort_last_and_count_over_size(self):
        table = Table(["v"], [[None], [5], [1], [None]])
        result = run_step("top_n", table, {"count": 2, "column": "v", "direction": "asc"})
        self.assertEqual(result.rows, [[5], [1]])
        all_rows = run_step("top_n", table, {"count": 10, "column": "v", "direction": "desc"})
        self.assertEqual(len(all_rows.rows), 4)

    def test_errors(self):
        with self.assertRaisesRegex(StepError, "Enter how many rows"):
            run_step("top_n", self.table, {"count": "", "column": "amount"})
        with self.assertRaisesRegex(StepError, "whole number of 1 or more"):
            run_step("top_n", self.table, {"count": 0, "column": "amount"})
        with self.assertRaisesRegex(StepError, "whole number of 1 or more"):
            run_step("top_n", self.table, {"count": "two", "column": "amount"})
        with self.assertRaisesRegex(StepError, "Choose a column to rank rows by"):
            run_step("top_n", self.table, {"count": 2, "column": ""})
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found"):
            run_step("top_n", self.table, {"count": 2, "column": "nope"})
        with self.assertRaisesRegex(StepError, "Unknown sort direction"):
            run_step("top_n", self.table, {"count": 2, "column": "amount", "direction": "up"})
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found"):
            run_step("top_n", self.table, {"count": 2, "column": "amount", "group_by": ["nope"]})
        with self.assertRaisesRegex(StepError, "must be a list"):
            run_step("top_n", self.table, {"count": 2, "column": "amount", "group_by": "region"})


if __name__ == "__main__":
    unittest.main()
