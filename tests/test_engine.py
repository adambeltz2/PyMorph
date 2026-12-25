"""Engine tests for PyMorph Studio."""

from __future__ import annotations

import csv
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from pymorph.expressions import ExpressionError, compile_expression
from pymorph.projects import load_project_file, new_project, normalize_project, save_project_file
from pymorph.runner import run_project
from pymorph.sources import load_table, write_table
from pymorph.steps import StepContext, execute_step
from pymorph.table import ProjectError, StepError, Table

from tests.support import ROOT


class EngineTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def step(self, step_type: str, config: dict, prev: Table | None = None, outputs: dict | None = None, **ctx):
        step = {"id": "s", "type": step_type, "name": "Test step", "config": config}
        context = StepContext(base_dir=str(self.tmp), execute_exports=ctx.get("execute_exports", False))
        return execute_step(step, prev, outputs or {}, context)

    def write_csv(self, name: str, rows: list[list], delimiter: str = ",", encoding: str = "utf-8") -> Path:
        path = self.tmp / name
        with open(path, "w", encoding=encoding, newline="") as handle:
            writer = csv.writer(handle, delimiter=delimiter)
            writer.writerows(rows)
        return path


class SourceTests(EngineTestCase):
    def test_csv_type_inference_and_leading_zero_codes(self):
        path = self.write_csv("orders.csv", [
            ["id", "code", "qty", "price", "note", "blank"],
            ["A1", "00417", "3", "12.50", "hello", ""],
            ["A2", "00418", "0", "-2", "  padded  ", ""],
        ])
        table = load_table(str(path), {"format": "auto"}, str(self.tmp))
        self.assertEqual(table.columns, ["id", "code", "qty", "price", "note", "blank"])
        self.assertEqual(table.rows[0], ["A1", "00417", 3, 12.5, "hello", None])
        self.assertEqual(table.rows[1], ["A2", "00418", 0, -2, "  padded  ", None])
        self.assertIsInstance(table.rows[0][2], int)
        self.assertIsInstance(table.rows[0][3], float)

    def test_csv_delimiters_and_duplicate_blank_headers(self):
        path = self.write_csv("semi.csv", [
            ["name", "", "name", "name"],
            ["a", "b", "c", "d"],
        ], delimiter=";")
        table = load_table(str(path), {"format": "csv", "delimiter": ";"}, str(self.tmp))
        self.assertEqual(table.columns, ["name", "Column 2", "name_2", "name_3"])
        self.assertEqual(table.rows, [["a", "b", "c", "d"]])

    def test_json_and_binary_xlsx_roundtrip(self):
        json_path = self.tmp / "records.json"
        json_path.write_text(json.dumps([
            {"id": 1, "name": "A", "meta": {"x": 1}},
            {"id": 2, "name": "B"},
        ]), encoding="utf-8")
        table = load_table(str(json_path), {"format": "auto"}, str(self.tmp))
        self.assertEqual(table.columns, ["id", "name", "meta"])
        self.assertEqual(table.rows[0], [1, "A", '{"x":1}'])
        self.assertEqual(table.rows[1], [2, "B", None])

        missing_path = self.tmp / "missing.json"
        missing_path.write_text(json.dumps({"rows": [{"a": 1}, {"a": 2, "b": "x"}]}), encoding="utf-8")
        self.assertEqual(load_table(str(missing_path), {}, str(self.tmp)).columns, ["a", "b"])

        xlsx_path = self.tmp / "book.xlsx"
        write_table(table, str(xlsx_path), {"format": "xlsx"}, str(self.tmp))
        back = load_table(str(xlsx_path), {"format": "auto"}, str(self.tmp))
        self.assertEqual(back.columns, ["id", "name", "meta"])
        self.assertEqual(back.rows, [[1, "A", '{"x":1}'], [2, "B", None]])

        bad = self.tmp / "bad.json"
        bad.write_text("{not json", encoding="utf-8")
        with self.assertRaisesRegex(StepError, "Invalid JSON"):
            load_table(str(bad), {}, str(self.tmp))

    def test_source_errors_are_clear(self):
        with self.assertRaisesRegex(StepError, "Choose a data file"):
            load_table("", {}, str(self.tmp))
        with self.assertRaisesRegex(StepError, "File not found"):
            load_table("nope.csv", {}, str(self.tmp))
        unknown = self.tmp / "data.xyz"
        unknown.write_text("a,b\n1,2\n", encoding="utf-8")
        with self.assertRaisesRegex(StepError, "Cannot detect the format"):
            load_table(str(unknown), {}, str(self.tmp))


class FilterTests(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.table = Table(
            ["name", "city", "amount", "status"],
            [
                ["Alice", "Lagos", 120, "Paid"],
                ["bob", "london", 80.5, "paid"],
                ["Carol", "Paris", None, "Pending"],
                ["Dan", "Berlin", 200, ""],
                [None, "Lagos", 50, "Cancelled"],
            ],
        )

    def run_filter(self, conditions, **extra):
        config = {"match": extra.pop("match", "all"), "conditions": conditions, **extra}
        return self.step("filter", config, self.table).table

    def test_comparison_and_text_operators(self):
        self.assertEqual(len(self.run_filter([{"column": "status", "op": "eq", "value": "paid"}]).rows), 2)
        self.assertEqual(len(self.run_filter([{"column": "status", "op": "eq", "value": "paid"}], case_sensitive=True).rows), 1)
        self.assertEqual(len(self.run_filter([{"column": "city", "op": "contains", "value": "ON"}]).rows), 1)
        self.assertEqual(len(self.run_filter([{"column": "city", "op": "starts_with", "value": "L"}]).rows), 3)
        self.assertEqual(len(self.run_filter([{"column": "city", "op": "ends_with", "value": "s"}]).rows), 3)
        self.assertEqual(len(self.run_filter([{"column": "amount", "op": "gte", "value": "120"}]).rows), 2)
        self.assertEqual(len(self.run_filter([{"column": "amount", "op": "lt", "value": "100"}]).rows), 2)
        self.assertEqual(len(self.run_filter([{"column": "status", "op": "not_contains", "value": "a"}]).rows), 2)
        self.assertEqual(len(self.run_filter([{"column": "name", "op": "neq", "value": "alice"}]).rows), 4)

    def test_empty_in_and_or(self):
        self.assertEqual(len(self.run_filter([{"column": "amount", "op": "is_empty"}]).rows), 1)
        self.assertEqual(len(self.run_filter([{"column": "status", "op": "not_empty"}]).rows), 4)
        self.assertEqual(len(self.run_filter([{"column": "city", "op": "in", "value": "Lagos, Paris"}]).rows), 3)
        self.assertEqual(len(self.run_filter([{"column": "city", "op": "not_in", "value": "Lagos,Paris"}]).rows), 2)
        any_rows = self.run_filter([
            {"column": "city", "op": "eq", "value": "Paris"},
            {"column": "amount", "op": "gt", "value": "150"},
        ], match="any")
        self.assertEqual([row[0] for row in any_rows.rows], ["Carol", "Dan"])
        no_conditions = self.run_filter([])
        self.assertEqual(len(no_conditions.rows), 5)

    def test_invalid_filter_config(self):
        with self.assertRaisesRegex(StepError, "was not found"):
            self.run_filter([{"column": "nope", "op": "eq", "value": "x"}])
        with self.assertRaisesRegex(StepError, "unknown operator"):
            self.run_filter([{"column": "city", "op": "bogus", "value": "x"}])
        with self.assertRaisesRegex(StepError, "needs a previous step"):
            self.step("filter", {"conditions": []}, None)


class TransformTests(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.table = Table(
            ["First Name", "last name", "dept", "salary", "bonus"],
            [
                ["Ada", "Lovelace", "Eng", 120, 10],
                ["Grace", "Hopper", "Eng", 140, None],
                ["Alan", "Turing", "Eng", 120, 15],
                ["Katherine", "Johnson", "Math", 110, 12],
                ["Edsger", "Dijkstra", "Math", None, 5],
                ["Grace", "Hopper", "Eng", 140, None],
            ],
        )

    def test_select_reorders_and_validates(self):
        out = self.step("select", {"columns": ["salary", "First Name"]}, self.table).table
        self.assertEqual(out.columns, ["salary", "First Name"])
        self.assertEqual(out.rows[0], [120, "Ada"])
        with self.assertRaisesRegex(StepError, "Choose at least one column"):
            self.step("select", {"columns": []}, self.table)
        with self.assertRaisesRegex(StepError, "selected more than once"):
            self.step("select", {"columns": ["dept", "dept"]}, self.table)
        with self.assertRaisesRegex(StepError, "was not found"):
            self.step("select", {"columns": ["missing"]}, self.table)

    def test_rename_columns_and_errors(self):
        out = self.step("rename", {"renames": [{"from": "First Name", "to": "first"}, {"from": "last name", "to": "last"}, {"from": "dept", "to": "  "}]}, self.table).table
        self.assertEqual(out.columns, ["first", "last", "dept", "salary", "bonus"])
        with self.assertRaisesRegex(StepError, "same name"):
            self.step("rename", {"renames": [{"from": "First Name", "to": "last name"}]}, self.table)
        with self.assertRaisesRegex(StepError, "was not found"):
            self.step("rename", {"renames": [{"from": "nope", "to": "x"}]}, self.table)

    def test_derive_arithmetic_text_logic_and_replace(self):
        config = {"column": "total", "expression": "round(salary + coalesce(bonus, 0), 2)", "type": "number"}
        out = self.step("derive", config, self.table).table
        self.assertEqual(out.columns[-1], "total")
        self.assertEqual(out.rows[0][-1], 130)
        self.assertEqual(out.rows[1][-1], 140)
        self.assertIsNone(out.rows[4][-1])  # empty salary makes the whole sum empty

        config = {"column": "label", "expression": "upper(left([First Name], 1)) + '. ' + trim([last name])", "type": "text"}
        out = self.step("derive", config, self.table).table
        self.assertEqual(out.rows[0][-1], "A. Lovelace")

        config = {"column": "band", "expression": "ifelse([salary] >= 130, 'Senior', 'Core')", "type": "text"}
        out = self.step("derive", config, self.table).table
        self.assertEqual([row[-1] for row in out.rows], ["Core", "Senior", "Core", "Core", "Core", "Senior"])

        config = {"column": "dept", "expression": "lower([dept])", "type": "text"}
        out = self.step("derive", config, self.table).table
        self.assertEqual(out.columns[2], "dept")
        self.assertEqual(out.rows[0][2], "eng")
        self.assertEqual(out.rows[3][2], "math")

        config = {"column": "nicename", "expression": "replace(concat([First Name], ' ', [last name]), ' ', '-')"}
        out = self.step("derive", config, self.table).table
        self.assertEqual(out.rows[0][-1], "Ada-Lovelace")

    def test_derive_numeric_conversion_and_nulls(self):
        config = {"column": "pay", "expression": "coalesce([salary], 0) + coalesce([bonus], 0)", "type": "integer"}
        out = self.step("derive", config, self.table).table
        self.assertEqual([row[-1] for row in out.rows], [130, 140, 135, 122, 5, 140])
        config = {"column": "pay", "expression": "coalesce([salary], 0) + coalesce([bonus], 0)", "type": "text"}
        out = self.step("derive", config, self.table).table
        self.assertEqual(out.rows[0][-1], "130")

    def test_expression_safety_and_errors(self):
        with self.assertRaisesRegex(StepError, "Data row 1: Division by zero"):
            self.step("derive", {"column": "x", "expression": "[salary] / 0"}, self.table)
        with self.assertRaisesRegex(StepError, "Invalid expression"):
            self.step("derive", {"column": "x", "expression": "[salary] +"}, self.table)
        with self.assertRaisesRegex(StepError, "Unknown column"):
            self.step("derive", {"column": "x", "expression": "[missing] + 1"}, self.table)
        with self.assertRaisesRegex(StepError, "Unknown function"):
            self.step("derive", {"column": "x", "expression": "evil(1)"}, self.table)
        with self.assertRaisesRegex(ExpressionError, "Only built-in functions"):
            compile_expression("__import__('os').system('echo hi')", ["a"])
        with self.assertRaisesRegex(ExpressionError, "Only built-in functions"):
            compile_expression("[a].upper()", ["a"])
        with self.assertRaisesRegex(ExpressionError, "unsupported syntax"):
            compile_expression("(x for x in [1, 2])", ["a"])
        with self.assertRaisesRegex(StepError, "Enter a name for the new column"):
            self.step("derive", {"column": "", "expression": "1"}, self.table)
        with self.assertRaisesRegex(StepError, "Cannot use '\\*'"):
            self.step("derive", {"column": "x", "expression": "[First Name] * 2"}, self.table)
        compiled = compile_expression("[First Name] is not None and len([First Name]) > 2", ["First Name"])
        self.assertTrue(compiled(["Ada"]))
        compiled = compile_expression("a in ['x', 'y']", ["a"])
        self.assertTrue(compiled(["y"]))

    def test_sort_multiple_keys_and_empty_last(self):
        keys = [{"column": "dept", "direction": "asc"}, {"column": "salary", "direction": "desc"}]
        out = self.step("sort", {"keys": keys}, self.table).table
        self.assertEqual([row[2] for row in out.rows], ["Eng", "Eng", "Eng", "Eng", "Math", "Math"])
        self.assertEqual([row[3] for row in out.rows], [140, 140, 120, 120, 110, None])
        with self.assertRaisesRegex(StepError, "Add at least one sort key"):
            self.step("sort", {"keys": []}, self.table)

    def test_aggregate_group_by(self):
        config = {
            "group_by": ["dept"],
            "aggregations": [
                {"column": "salary", "op": "sum", "as": "salary_total"},
                {"column": "salary", "op": "avg", "as": "salary_avg"},
                {"column": "salary", "op": "min", "as": "salary_min"},
                {"column": "salary", "op": "max", "as": "salary_max"},
                {"column": "*", "op": "count", "as": "rows"},
                {"column": "last name", "op": "count", "as": "names"},
                {"column": "last name", "op": "count_distinct", "as": "unique_names"},
                {"column": "First Name", "op": "first", "as": "first_name"},
                {"column": "First Name", "op": "last", "as": "last_name"},
            ],
        }
        out = self.step("aggregate", config, self.table).table
        self.assertEqual(out.columns, ["dept", "salary_total", "salary_avg", "salary_min", "salary_max", "rows", "names", "unique_names", "first_name", "last_name"])
        self.assertEqual(out.rows[0], ["Eng", 520, 130, 120, 140, 4, 4, 3, "Ada", "Grace"])
        self.assertEqual(out.rows[1], ["Math", 110, 110, 110, 110, 2, 2, 2, "Katherine", "Edsger"])

    def test_aggregate_whole_table_and_empty_input(self):
        config = {"group_by": [], "aggregations": [{"column": "*", "op": "count", "as": "rows"}, {"column": "salary", "op": "sum", "as": "total"}]}
        out = self.step("aggregate", config, self.table).table
        self.assertEqual(out.rows, [[6, 630]])
        empty = Table(self.table.columns, [])
        out = self.step("aggregate", config, empty).table
        self.assertEqual(out.rows, [[0, 0]])
        config["aggregations"].append({"column": "salary", "op": "avg", "as": "avg"})
        self.assertEqual(self.step("aggregate", config, empty).table.rows, [[0, 0, None]])

    def test_aggregate_errors(self):
        with self.assertRaisesRegex(StepError, "Add at least one summary"):
            self.step("aggregate", {"group_by": []}, self.table)
        with self.assertRaisesRegex(StepError, "not a number"):
            self.step("aggregate", {"group_by": [], "aggregations": [{"column": "dept", "op": "sum", "as": "x"}]}, self.table)
        with self.assertRaisesRegex(StepError, "same name"):
            self.step("aggregate", {"group_by": ["dept"], "aggregations": [{"column": "salary", "op": "sum", "as": "dept"}]}, self.table)

    def test_dedupe_first_last_and_subset(self):
        out = self.step("dedupe", {"keep": "first"}, self.table).table
        self.assertEqual(len(out.rows), 5)
        out = self.step("dedupe", {"keep": "first", "subset": ["First Name", "last name"]}, self.table).table
        self.assertEqual(len(out.rows), 5)
        out = self.step("dedupe", {"keep": "last", "subset": ["dept", "salary"]}, self.table).table
        self.assertEqual([row[0] for row in out.rows], ["Alan", "Katherine", "Edsger", "Grace"])
        with self.assertRaisesRegex(StepError, "was not found"):
            self.step("dedupe", {"keep": "first", "subset": ["missing"]}, self.table)


class JoinUnionTests(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.left = Table(["id", "region", "amount", "name"], [
            [1, "North", 10, "a"],
            [2, "South", 20, "b"],
            [3, None, 30, "c"],
            [4, "West", 40, "d"],
        ])
        self.right = Table(["id", "region", "manager", "name"], [
            [1, "North", "Amara", "x"],
            [1, "North", "Backup", "y"],
            [2, "South", "Diego", "z"],
            [5, "East", "Priya", "q"],
            [3, "North", "NoNullMatch", "n"],
        ])
        self.outputs = {"right": self.right}

    def join(self, how="left", **extra):
        config = {"right_step": "right", "how": how, "left_on": ["id"], "right_on": ["id"], "suffix": "_r", **extra}
        return self.step("join", config, self.left, self.outputs).table

    def test_left_and_inner_join_with_duplicate_right_matches(self):
        left = self.join("left")
        self.assertEqual(left.columns, ["id", "region", "amount", "name", "region_r", "manager", "name_r"])
        self.assertEqual(len(left.rows), 5)
        self.assertEqual(left.rows[0], [1, "North", 10, "a", "North", "Amara", "x"])
        self.assertEqual(left.rows[1], [1, "North", 10, "a", "North", "Backup", "y"])
        self.assertEqual(left.rows[2], [2, "South", 20, "b", "South", "Diego", "z"])
        self.assertEqual(left.rows[3], [3, None, 30, "c", "North", "NoNullMatch", "n"])
        self.assertEqual(left.rows[4], [4, "West", 40, "d", None, None, None])
        inner = self.join("inner")
        self.assertEqual(len(inner.rows), 4)

    def test_null_join_keys_never_match(self):
        left = Table(["id", "name"], [[None, "left-null"], [1, "left-one"]])
        right = Table(["id", "value"], [[None, "right-null"], [1, "right-one"]])
        out = self.step("join", {"right_step": "r", "how": "left", "left_on": ["id"], "right_on": ["id"]}, left, {"r": right}).table
        self.assertEqual(out.rows, [[None, "left-null", None], [1, "left-one", "right-one"]])

    def test_right_and_full_join_include_unmatched_right_rows(self):
        right = self.join("right")
        self.assertEqual(len(right.rows), 5)
        self.assertEqual(right.rows[-1], [5, None, None, None, "East", "Priya", "q"])
        full = self.join("full")
        self.assertEqual(len(full.rows), 6)
        self.assertEqual(full.rows[-1], [5, None, None, None, "East", "Priya", "q"])
        self.assertIn([4, "West", 40, "d", None, None, None], full.rows)

    def test_join_same_key_name_is_not_repeated(self):
        table = self.step("join", {"right_step": "right", "how": "left", "left_on": ["id"], "right_on": ["id"], "suffix": "_r"}, self.left, self.outputs).table
        self.assertEqual(table.columns.count("id"), 1)
        region_join = self.step("join", {"right_step": "right", "how": "inner", "left_on": ["region"], "right_on": ["region"], "suffix": ""}, self.left, self.outputs).table
        self.assertEqual(region_join.columns.count("region"), 1)
        self.assertIn("name_2", region_join.columns)  # empty suffix falls back to a numbered name

    def test_join_errors(self):
        with self.assertRaisesRegex(StepError, "Choose a step to join with"):
            self.step("join", {"right_step": "", "left_on": ["id"], "right_on": ["id"]}, self.left, self.outputs)
        with self.assertRaisesRegex(StepError, "must come earlier"):
            self.step("join", {"right_step": "later", "left_on": ["id"], "right_on": ["id"]}, self.left, self.outputs)
        with self.assertRaisesRegex(StepError, "Add at least one join key"):
            self.step("join", {"right_step": "right", "left_on": [], "right_on": []}, self.left, self.outputs)
        with self.assertRaisesRegex(StepError, "was not found"):
            self.step("join", {"right_step": "right", "left_on": ["nope"], "right_on": ["id"]}, self.left, self.outputs)

    def test_union_by_name_and_position(self):
        other = Table(["name", "id", "extra"], [["e", 9, "ignored"]])
        outputs = {"other": other}
        by_name = self.step("union", {"other_step": "other", "strategy": "by_name"}, self.left, outputs).table
        self.assertEqual(by_name.columns, self.left.columns)
        self.assertEqual(by_name.rows[-1], [9, None, None, "e"])
        positional = Table(["x", "y", "z", "w"], [[9, "North", 1, "pos"]])
        by_position = self.step("union", {"other_step": "p", "strategy": "by_position"}, self.left, {"p": positional}).table
        self.assertEqual(by_position.rows[-1], [9, "North", 1, "pos"])
        with self.assertRaisesRegex(StepError, "same number of columns"):
            self.step("union", {"other_step": "other", "strategy": "by_position"}, self.left, outputs)
        with self.assertRaisesRegex(StepError, "Choose a step"):
            self.step("union", {"other_step": ""}, self.left, outputs)


class ExportAndRunnerTests(EngineTestCase):
    def test_export_modes_and_formats(self):
        table = Table(["name", "value"], [["a", 1], ["b", None], ["c", 2.5]])
        data_config = {"path": "out/data.csv", "format": "csv", "delimiter": ";"}
        preview = self.step("export", data_config, table)
        self.assertFalse((self.tmp / "out" / "data.csv").exists())
        self.assertEqual(preview.warnings, ["The file will be written when you press Run."])
        self.assertEqual(preview.export_kind, "file")
        self.assertFalse(preview.export_written)
        run = self.step("export", data_config, table, execute_exports=True)
        self.assertTrue((self.tmp / "out" / "data.csv").exists())
        self.assertEqual(run.export_kind, "file")
        self.assertTrue(run.export_written)
        self.assertEqual(run.exported_rows, 3)
        self.assertEqual((self.tmp / "out" / "data.csv").read_text(encoding="utf-8-sig"), "name;value\na;1\nb;\nc;2.5\n")

        off = self.step("export", {**data_config, "path": "out/off.csv", "auto_export": False}, table, execute_exports=True)
        self.assertFalse((self.tmp / "out" / "off.csv").exists())
        self.assertIn("Automatic export is off", off.warnings[0])

        for fmt, name in (("tsv", "data.tsv"), ("json", "data.json"), ("xlsx", "data.xlsx")):
            path, rows, written_fmt = write_table(table, f"out/{name}", {"format": fmt}, str(self.tmp))
            self.assertEqual((rows, written_fmt), (3, fmt))
            self.assertTrue(Path(path).exists())
        self.assertEqual(json.loads((self.tmp / "out" / "data.json").read_text(encoding="utf-8"))[1], {"name": "b", "value": None})
        with self.assertRaisesRegex(StepError, "Choose where to save"):
            self.step("export", {"path": "", "format": "csv"}, table)

    def test_runner_skips_dependants_and_keeps_independent_sources(self):
        self.write_csv("good.csv", [["a"], ["1"], ["2"]])
        project = {
            "name": "Flow",
            "steps": [
                {"id": "bad", "type": "source", "name": "Missing file", "config": {"path": "missing.csv"}},
                {"id": "f1", "type": "filter", "name": "Filter after bad", "config": {"conditions": []}},
                {"id": "good", "type": "source", "name": "Good file", "config": {"path": "good.csv"}},
                {"id": "derive", "type": "derive", "name": "Double", "config": {"column": "b", "expression": "[a] * 2"}},
            ],
        }
        result = run_project(project, str(self.tmp), execute_exports=False)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error_count"], 2)
        by_id = {item["id"]: item for item in result["results"]}
        self.assertEqual(by_id["bad"]["status"], "error")
        self.assertIn("File not found", by_id["bad"]["error"])
        self.assertEqual(by_id["f1"]["status"], "error")
        self.assertIn("Skipped because 'Missing file' has an error", by_id["f1"]["error"])
        self.assertEqual(by_id["good"]["status"], "ok")
        self.assertEqual(by_id["derive"]["rows"], [[1, 2], [2, 4]])
        self.assertEqual(result["ok_count"], 2)
        self.assertEqual(result["exported"], [])

    def test_runner_join_reference_error_blocks_dependants(self):
        good_csv = self.write_csv("good.csv", [["a"], ["1"]])
        project = {
            "name": "Flow",
            "steps": [
                {"id": "src", "type": "source", "name": "Good", "config": {"path": "good.csv"}},
                {"id": "badjoin", "type": "join", "name": "Bad join", "config": {"right_step": "", "left_on": ["a"], "right_on": ["a"]}},
                {"id": "sort", "type": "sort", "name": "Sort", "config": {"keys": [{"column": "a", "direction": "asc"}]}},
            ],
        }
        result = run_project(project, str(self.tmp), execute_exports=False)
        self.assertEqual(result["error_count"], 2)
        self.assertIn("Choose a step to join with", result["results"][1]["error"])
        self.assertIn("Skipped because 'Bad join' has an error", result["results"][2]["error"])
        self.assertTrue(good_csv.exists())

    def test_preview_limit_applies_to_rows_but_not_exports(self):
        rows = [["n"]] + [[i] for i in range(12)]
        self.write_csv("many.csv", rows)
        project = {
            "name": "Limit",
            "steps": [
                {"id": "src", "type": "source", "name": "Many", "config": {"path": "many.csv"}},
                {"id": "exp", "type": "export", "name": "Out", "config": {"path": "out/all.csv", "format": "csv"}},
            ],
        }
        preview = run_project(project, str(self.tmp), execute_exports=False, preview_limit=5)
        self.assertEqual(len(preview["results"][0]["rows"]), 5)
        self.assertEqual(preview["results"][0]["row_count"], 12)
        self.assertFalse((self.tmp / "out" / "all.csv").exists())
        run = run_project(project, str(self.tmp), execute_exports=True, preview_limit=5)
        self.assertEqual(run["exported"], [{"step_id": "exp", "path": "out/all.csv", "rows": 12}])
        self.assertEqual(len((self.tmp / "out" / "all.csv").read_text(encoding="utf-8-sig").splitlines()), 13)

    def test_demo_project_runs_and_exports_in_temp_copy(self):
        examples_copy = self.tmp / "examples"
        shutil.copytree(ROOT / "examples", examples_copy, ignore=shutil.ignore_patterns("*.pymorph.bak", "__pycache__"))
        project = load_project_file(str(examples_copy / "regional_sales.pymorph"))
        preview = run_project(project, str(examples_copy), execute_exports=False)
        self.assertTrue(preview["ok"], [item["error"] for item in preview["results"]])
        self.assertEqual(preview["step_count"], 8)
        last = preview["results"][-1]
        self.assertEqual(last["columns"], ["region", "manager", "revenue", "units_sold", "orders"])
        self.assertEqual([row[0] for row in last["rows"]], ["West", "East", "South", "North"])
        self.assertEqual([row[2] for row in last["rows"]], [2951, 2876, 1742, 1565])
        self.assertFalse(last["exported"])
        self.assertTrue(last["will_export"])
        run = run_project(project, str(examples_copy), execute_exports=True)
        self.assertTrue(run["ok"])
        self.assertEqual(run["exported"][0]["rows"], 4)
        exported = (examples_copy / "exports" / "region_summary.csv").read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(exported[0], "region,manager,revenue,units_sold,orders")
        self.assertEqual(exported[1], "West,Mei Tanaka,2951,14,6")


class ProjectFileTests(EngineTestCase):
    def test_new_and_normalize_project(self):
        project = new_project("Demo")
        self.assertEqual(project["steps"], [])
        self.assertEqual(project["version"], 1)
        raw = {"name": "  ", "steps": [{"type": "filter"}, {"id": "x", "type": "sort", "name": "Order", "config": {"keys": []}}, {"id": "x", "type": "dedupe"}]}
        clean = normalize_project(raw)
        self.assertEqual(clean["name"], "Untitled project")
        ids = [step["id"] for step in clean["steps"]]
        self.assertEqual(len(set(ids)), 3)
        self.assertEqual(clean["steps"][0]["name"], "Filter rows")
        self.assertEqual(clean["steps"][1]["id"], "x")
        self.assertEqual(clean["steps"][2]["name"], "Remove duplicates")
        with self.assertRaises(ProjectError):
            normalize_project([])
        with self.assertRaises(ProjectError):
            normalize_project({"steps": [{"name": "no type"}]})

    def test_save_and_load_roundtrip(self):
        project = new_project("My Flow")
        project["description"] = "Notes"
        project["steps"] = [{"id": "s1", "type": "source", "name": "Load", "config": {"path": "a.csv"}}]
        saved, path = save_project_file(project, str(self.tmp / "myflow"))
        self.assertTrue(path.endswith("myflow.pymorph"))
        if os.name != "nt":  # Windows chmod only changes the read-only flag.
            self.assertEqual(Path(path).stat().st_mode & 0o777, 0o644)
        loaded = load_project_file(path)
        self.assertEqual(loaded, saved)
        with self.assertRaisesRegex(ProjectError, "not a valid"):
            bad = self.tmp / "bad.pymorph"
            bad.write_text("{nope", encoding="utf-8")
            load_project_file(str(bad))
        with self.assertRaisesRegex(ProjectError, "not found"):
            load_project_file(str(self.tmp / "absent.pymorph"))
        with self.assertRaisesRegex(ProjectError, "not a PyMorph"):
            (self.tmp / "list.pymorph").write_text("[]", encoding="utf-8")
            load_project_file(str(self.tmp / "list.pymorph"))


if __name__ == "__main__":
    unittest.main()
