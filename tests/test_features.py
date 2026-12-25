"""Tests for SQL step, pivot/unpivot, Parquet options, preview caps, column stats, and CLI."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pymorph import cli
from pymorph.databases import write_database_table
from pymorph.projects import save_project_file
from pymorph.runner import column_stats, run_project
from pymorph.sources import load_table, load_table_info, write_table
from pymorph.table import StepError, Table
from tests.support import ROOT, run_step

try:
    import duckdb  # type: ignore

    HAVE_DUCKDB = True
except ImportError:  # pragma: no cover - depends on optional packages
    HAVE_DUCKDB = False

def _run_step(step_type: str, config: dict, prev: Table, base_dir: str):
    # Callers pass (config, prev) in the reverse order of the shared helper.
    return run_step(step_type, prev, config, base_dir=base_dir)


class SqlStepTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.prev = Table(
            ["region", "product", "amount", "note"],
            [
                ["West", "A", 10.0, "x"],
                ["West", "B", 5.5, None],
                ["East", "A", 7.0, "y"],
                ["East", "B", 2.0, "z"],
            ],
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_select_group_window_and_with(self):
        grouped = _run_step(
            "sql",
            {"query": "SELECT region, sum(amount) AS total, count(*) AS n FROM input GROUP BY region ORDER BY region"},
            self.prev,
            str(self.tmp),
        )
        self.assertEqual(grouped.columns, ["region", "total", "n"])
        self.assertEqual(grouped.rows, [["East", 9.0, 2], ["West", 15.5, 2]])

        window = _run_step(
            "sql",
            {
                "query": "WITH ranked AS (SELECT region, product, amount, "
                "row_number() OVER (PARTITION BY region ORDER BY amount DESC) AS rn FROM input) "
                "SELECT region, product, amount FROM ranked WHERE rn = 1 ORDER BY region"
            },
            self.prev,
            str(self.tmp),
        )
        self.assertEqual(window.rows, [["East", "A", 7.0], ["West", "A", 10.0]])

        quoted = _run_step("sql", {"query": 'SELECT "region", "amount" * 2 AS doubled FROM input ORDER BY amount'}, self.prev, str(self.tmp))
        self.assertEqual(quoted.columns, ["region", "doubled"])
        self.assertEqual(quoted.rows[0], ["East", 4.0])

    def test_sql_errors_and_read_only_guards(self):
        for query in (
            "",
            "DELETE FROM input",
            "UPDATE input SET amount = 0",
            "DROP TABLE input",
            "SELECT * FROM input; SELECT 1",
            "SELECT * FROM read_csv('data.csv')",
            "SELECT * FROM missing_table",
        ):
            with self.subTest(query=query):
                with self.assertRaises(StepError):
                    _run_step("sql", {"query": query}, self.prev, str(self.tmp))
        with self.assertRaises(StepError):
            _run_step("sql", {"query": "SELECT * FROM input"}, Table([], []), str(self.tmp))

        project = {"name": "Bad SQL", "steps": [{"id": "q", "type": "sql", "name": "SQL", "config": {"query": "SELECT 1"}}]}
        result = run_project(project, str(self.tmp))
        self.assertIn("needs a previous step", result["results"][0]["error"])

    def test_sql_step_in_project_and_types(self):
        data = Table(["id", "flag", "value"], [[1, True, 2], [2, False, 3], [3, None, None]])
        export = self.tmp / "result.csv"
        write_table(data, "input.csv", {"format": "csv"}, str(self.tmp))
        project = {
            "name": "SQL flow",
            "steps": [
                {"id": "src", "type": "source", "name": "Load", "config": {"path": "input.csv"}},
                {"id": "q", "type": "sql", "name": "SQL", "config": {"query": "SELECT id, value FROM input WHERE id >= 2 ORDER BY id"}},
                {"id": "out", "type": "export", "name": "Export", "config": {"path": "result.csv", "format": "csv"}},
            ],
        }
        preview = run_project(project, str(self.tmp), execute_exports=False)
        self.assertTrue(preview["ok"], [item["error"] for item in preview["results"]])
        self.assertEqual(preview["results"][1]["rows"], [[2, 3], [3, None]])
        run = run_project(project, str(self.tmp), execute_exports=True)
        self.assertTrue(run["ok"], [item["error"] for item in run["results"]])
        self.assertEqual(export.read_text(encoding="utf-8-sig").splitlines(), ["id,value", "2,3", "3,"])


class PivotUnpivotTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.prev = Table(
            ["region", "product", "amount"],
            [
                ["West", "A", 10],
                ["West", "B", 5.5],
                ["East", "A", 7],
                ["West", "A", 2],
            ],
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_pivot_sum_count_and_labels(self):
        pivoted = _run_step(
            "pivot",
            {"row_keys": ["region"], "column": "product", "value_column": "amount", "agg": "sum"},
            self.prev,
            str(self.tmp),
        )
        self.assertEqual(pivoted.columns, ["region", "A", "B"])
        self.assertEqual(pivoted.rows, [["West", 12, 5.5], ["East", 7, None]])

        counted = _run_step(
            "pivot",
            {"row_keys": [], "column": "product", "value_column": "amount", "agg": "count"},
            self.prev,
            str(self.tmp),
        )
        self.assertEqual(counted.columns, ["A", "B"])
        self.assertEqual(counted.rows, [[3, 1]])

    def test_pivot_blank_duplicate_and_key_collision_labels(self):
        table = Table(
            ["region", "kind", "value"],
            [
                ["West", None, 1],
                ["West", "", 2],
                ["West", 1, 3],
                ["West", "1", 4],
                ["East", "region", 5],
            ],
        )
        result = _run_step("pivot", {"row_keys": ["region"], "column": "kind", "value_column": "value"}, table, str(self.tmp))
        self.assertEqual(result.columns, ["region", "(empty)", "(empty)_2", "1", "1_2", "region_2"])
        west = next(row for row in result.rows if row[0] == "West")
        east = next(row for row in result.rows if row[0] == "East")
        self.assertEqual(west, ["West", 1, 2, 3, 4, None])
        self.assertEqual(east, ["East", None, None, None, None, 5])

    def test_pivot_errors_and_limit(self):
        with self.assertRaisesRegex(StepError, "Choose the column whose values become new columns"):
            _run_step("pivot", {"row_keys": ["region"], "column": "", "value_column": "amount"}, self.prev, str(self.tmp))
        with self.assertRaisesRegex(StepError, "was not found"):
            _run_step("pivot", {"row_keys": ["nope"], "column": "product", "value_column": "amount"}, self.prev, str(self.tmp))
        with self.assertRaisesRegex(StepError, "more than 500 distinct values"):
            big = Table(["k", "v"], [[f"k{i}", 1] for i in range(501)])
            _run_step("pivot", {"row_keys": [], "column": "k", "value_column": "v"}, big, str(self.tmp))

    def test_unpivot_basic_and_errors(self):
        result = _run_step(
            "unpivot",
            {"keep": ["region"], "value_columns": ["product", "amount"], "variable_name": "field", "value_name": "val"},
            self.prev,
            str(self.tmp),
        )
        self.assertEqual(result.columns, ["region", "field", "val"])
        self.assertEqual(result.rows[0], ["West", "product", "A"])
        self.assertEqual(result.rows[1], ["West", "amount", 10])
        self.assertEqual(len(result.rows), len(self.prev.rows) * 2)

        defaults = _run_step("unpivot", {"keep": ["region"], "value_columns": ["amount"]}, self.prev, str(self.tmp))
        self.assertEqual(defaults.columns, ["region", "variable", "value"])

        cases = [
            ({"keep": ["region"], "value_columns": ["region"]}, "cannot be both kept and unpivoted"),
            ({"keep": ["region"], "value_columns": []}, "Choose at least one column to unpivot"),
            ({"keep": ["region"], "value_columns": ["nope"]}, "was not found"),
            ({"keep": ["region"], "value_columns": ["amount"], "variable_name": "x", "value_name": "x"}, "must be different"),
            ({"keep": ["region"], "value_columns": ["amount"], "variable_name": "region"}, "already used by a kept column"),
            ({"keep": ["region"], "value_columns": ["amount"], "variable_name": " "}, "Enter a name"),
        ]
        for config, message in cases:
            with self.subTest(config=config):
                with self.assertRaisesRegex(StepError, message):
                    _run_step("unpivot", config, self.prev, str(self.tmp))


class ParquetFolderAndOptionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_folder_load_with_hive_columns_and_column_union(self):
        write_table(Table(["id", "amount"], [[1, 10.0], [2, 20.0]]), "data/region=West/part-0001.parquet", {"format": "parquet"}, str(self.tmp))
        write_table(Table(["id", "note"], [[3, "x"]]), "data/region=New%20York/part-0001.parquet", {"format": "parquet"}, str(self.tmp))
        write_table(Table(["id", "region"], [[4, "Inside"]]), "collide/region=South/part-0001.parquet", {"format": "parquet"}, str(self.tmp))
        folder = load_table("data", {"format": "auto"}, str(self.tmp))
        # Files are read in sorted path order: New%20York, then West. Hive columns are added at the end.
        picked = load_table("data", {"format": "parquet", "columns": "note,id"}, str(self.tmp))
        self.assertEqual(picked.columns, ["note", "id", "region"])

        rows = sorted(folder.rows, key=lambda row: row[0])
        self.assertEqual(
            rows,
            [
                [1, None, 10.0, "West"],
                [2, None, 20.0, "West"],
                [3, "x", None, "New York"],
            ],
        )
        # A file column with the same name as a folder key wins; the folder key is not added.
        collide = load_table("collide", {"format": "parquet"}, str(self.tmp))
        self.assertEqual(collide.columns, ["id", "region"])
        self.assertEqual(collide.rows, [[4, "Inside"]])

        with self.assertRaisesRegex(StepError, "Column 'nope' was not found in the Parquet folder"):
            load_table("data", {"format": "parquet", "columns": "nope"}, str(self.tmp))
        (self.tmp / "empty").mkdir()
        with self.assertRaisesRegex(StepError, "No .parquet files were found"):
            load_table("empty", {"format": "auto"}, str(self.tmp))

    def test_parquet_columns_limit_and_preview_caps(self):
        path, _, _fmt = write_table(Table(["a", "b"], [[1, "x"], [2, "y"], [3, "z"], [4, "w"], [5, "v"]]), "five.parquet", {"format": "parquet"}, str(self.tmp))
        capped, warnings = load_table_info(path, {"format": "parquet"}, str(self.tmp), preview_rows=3)
        self.assertEqual(capped.rows, [[1, "x"], [2, "y"], [3, "z"]])
        self.assertEqual(warnings, ["Preview read the first 3 rows of this Parquet source. Press Run to use all 5 rows."])

        limited, warnings = load_table_info(path, {"format": "parquet", "columns": "b, a", "limit": "2"}, str(self.tmp), preview_rows=4)
        self.assertEqual(limited.columns, ["b", "a"])
        self.assertEqual(limited.rows, [["x", 1], ["y", 2]])
        self.assertEqual(warnings, ["Row limit kept the first 2 rows of this Parquet source (5 rows in total)."])

        with self.assertRaisesRegex(StepError, "Row limit must be a whole number of 1 or more"):
            load_table(path, {"format": "parquet", "limit": "0"}, str(self.tmp))
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found in Parquet file 'five.parquet'"):
            load_table(path, {"format": "parquet", "columns": "nope"}, str(self.tmp))

    def test_big_parquet_preview_cap_and_run_all_rows(self):
        rows = [[i, f"row-{i}"] for i in range(1, 20006)]
        write_table(Table(["id", "label"], rows), "big.parquet", {"format": "parquet"}, str(self.tmp))
        project = {
            "name": "Big Parquet",
            "steps": [{"id": "src", "type": "source", "name": "Load big", "config": {"path": "big.parquet"}}],
        }
        preview = run_project(project, str(self.tmp), execute_exports=False, preview_limit=10)
        self.assertTrue(preview["ok"], [item["error"] for item in preview["results"]])
        first = preview["results"][0]
        self.assertEqual(first["row_count"], 20000)
        self.assertEqual(len(first["rows"]), 10)
        self.assertEqual(
            first["warnings"],
            ["Preview read the first 20,000 rows of this Parquet source. Press Run to use all 20,005 rows."],
        )
        full = run_project(project, str(self.tmp), execute_exports=True, preview_limit=10)
        self.assertEqual(full["results"][0]["row_count"], 20005)
        self.assertEqual(full["results"][0]["warnings"], [])

    def test_partitioned_parquet_export_roundtrip_and_errors(self):
        import pyarrow.parquet as pq

        table = Table(["id", "region", "amount"], [[1, "West", 1.0], [2, "East", 2.0], [3, "West", 3.0]])
        folder, rows, fmt = write_table(table, "parts", {"format": "parquet", "partition_by": "region"}, str(self.tmp))
        self.assertEqual((rows, fmt), (3, "parquet"))
        self.assertTrue((self.tmp / "parts" / "region=East" / "part-0001.parquet").exists())
        self.assertTrue((self.tmp / "parts" / "region=West" / "part-0001.parquet").exists())
        part = pq.read_table(self.tmp / "parts" / "region=West" / "part-0001.parquet")
        self.assertEqual(part.column_names, ["id", "amount"])

        back = load_table("parts", {"format": "auto"}, str(self.tmp))
        self.assertEqual(back.columns, ["id", "amount", "region"])
        self.assertEqual(sorted(back.rows, key=lambda row: row[0]), [[1, 1.0, "West"], [2, 2.0, "East"], [3, 3.0, "West"]])

        # Writing again replaces the folder and removes old partition folders.
        write_table(Table(["id", "region", "amount"], [[9, "East", 9.0]]), "parts", {"format": "parquet", "partition_by": "region"}, str(self.tmp))
        self.assertFalse((self.tmp / "parts" / "region=West").exists())
        self.assertEqual(load_table("parts", {"format": "parquet"}, str(self.tmp)).rows, [[9, 9.0, "East"]])

        special = Table(["id", "region"], [[1, None], [2, ""], [3, "A/B"], [4, "a b"]])
        write_table(special, "special", {"format": "parquet", "partition_by": "region"}, str(self.tmp))
        names = sorted(path.name for path in (self.tmp / "special").iterdir())
        self.assertIn("region=__HIVE_DEFAULT_PARTITION__", names)
        self.assertIn("region=__EMPTY__", names)
        self.assertEqual(sum(1 for name in names if name.lower().startswith("region=a")), 2)

        with self.assertRaisesRegex(StepError, "only available for Parquet exports"):
            write_table(table, "bad.csv", {"format": "csv", "partition_by": "region"}, str(self.tmp))
        with self.assertRaisesRegex(StepError, "Column 'nope' was not found in the current data"):
            write_table(table, "bad2", {"format": "parquet", "partition_by": "nope"}, str(self.tmp))
        with self.assertRaisesRegex(StepError, "needs at least one column besides the split column"):
            write_table(Table(["region"], [["West"]]), "one", {"format": "parquet", "partition_by": "region"}, str(self.tmp))
        taken = self.tmp / "taken"
        taken.write_text("x", encoding="utf-8")
        with self.assertRaisesRegex(StepError, "is a file"):
            write_table(table, "taken", {"format": "parquet", "partition_by": "region"}, str(self.tmp))

    def test_partition_export_in_project(self):
        write_table(Table(["id", "region", "amount"], [[1, "West", 1.0], [2, "East", 2.0]]), "src.parquet", {"format": "parquet"}, str(self.tmp))
        project = {
            "name": "Split",
            "steps": [
                {"id": "src", "type": "source", "name": "Source", "config": {"path": "src.parquet"}},
                {"id": "out", "type": "export", "name": "Export", "config": {"path": "split_out", "format": "parquet", "partition_by": "region"}},
            ],
        }
        preview = run_project(project, str(self.tmp), execute_exports=False)
        self.assertTrue(preview["ok"], [item["error"] for item in preview["results"]])
        self.assertFalse((self.tmp / "split_out").exists())
        run = run_project(project, str(self.tmp), execute_exports=True)
        self.assertTrue(run["ok"], [item["error"] for item in run["results"]])
        self.assertEqual(run["results"][1]["export_rows"], 2)
        self.assertTrue((self.tmp / "split_out" / "region=West" / "part-0001.parquet").exists())


@unittest.skipUnless(HAVE_DUCKDB, "duckdb is not installed")
class DuckDbPreviewCapTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.connection = {"id": "conn_wh", "name": "Warehouse", "kind": "duckdb", "path": "warehouse.duckdb"}
        duckdb.connect(str(self.tmp / "warehouse.duckdb")).close()
        write_database_table(
            Table(["id", "label"], [[i, f"row-{i}"] for i in range(1, 20006)]),
            self.connection,
            {"mode": "replace", "schema": "main", "table": "big"},
            str(self.tmp),
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_duckdb_preview_cap_and_run_all_rows(self):
        project = {
            "name": "Big DuckDB",
            "connections": [self.connection],
            "steps": [{"id": "db", "type": "database", "name": "Load big", "config": {"connection": "conn_wh", "mode": "table", "table": "big"}}],
        }
        preview = run_project(project, str(self.tmp), execute_exports=False, preview_limit=5)
        self.assertTrue(preview["ok"], [item["error"] for item in preview["results"]])
        self.assertEqual(preview["results"][0]["row_count"], 20000)
        self.assertEqual(len(preview["results"][0]["rows"]), 5)
        self.assertEqual(
            preview["results"][0]["warnings"],
            ["Preview read the first 20,000 rows of this DuckDB source. Press Run to use all rows."],
        )
        full = run_project(project, str(self.tmp), execute_exports=True, preview_limit=5)
        self.assertEqual(full["results"][0]["row_count"], 20005)
        self.assertEqual(full["results"][0]["warnings"], [])


class ColumnStatsTests(unittest.TestCase):
    def test_column_stats_labels_and_values(self):
        table = Table(
            ["num", "text", "flag", "blank", "mix"],
            [[3, "b", True, None, 1], [1, "a", False, "", "x"], [2, "c", None, None, 2], [None, "a", True, "", None]],
        )
        stats = {item["name"]: item for item in column_stats(table.columns, table.rows)}
        self.assertEqual(stats["num"], {"name": "num", "type": "number", "empty": 1, "distinct": 3, "min": 1, "max": 3})
        self.assertEqual(stats["text"], {"name": "text", "type": "text", "empty": 0, "distinct": 3, "min": "a", "max": "c"})
        self.assertEqual(stats["flag"]["type"], "true/false")
        self.assertEqual((stats["flag"]["distinct"], stats["flag"]["min"], stats["flag"]["max"]), (2, False, True))
        self.assertEqual(stats["blank"], {"name": "blank", "type": "empty", "empty": 4, "distinct": 0, "min": None, "max": None})
        self.assertEqual((stats["mix"]["type"], stats["mix"]["distinct"], stats["mix"]["min"], stats["mix"]["max"]), ("mixed", 3, None, None))

    def test_runner_returns_stats_and_preview_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_table(Table(["id", "name", "amount"], [[i, f"n{i}", i * 1.5] for i in range(1, 8)]), "rows.parquet", {"format": "parquet"}, tmp)
            project = {"name": "Stats", "steps": [{"id": "src", "type": "source", "name": "Source", "config": {"path": "rows.parquet"}}]}
            preview = run_project(project, tmp, preview_limit=3)
            result = preview["results"][0]
            self.assertEqual(len(result["rows"]), 3)
            self.assertEqual(result["row_count"], 7)
            self.assertEqual(preview["preview_limit"], 3)
            self.assertEqual([item["name"] for item in result["column_stats"]], ["id", "name", "amount"])
            self.assertEqual(result["column_stats"][0]["type"], "number")
            self.assertEqual(result["column_stats"][0]["min"], 1)
            self.assertEqual(result["column_stats"][0]["max"], 7)
            self.assertEqual(result["column_stats"][0]["distinct"], 7)

            large = run_project(project, tmp, preview_limit=5000)
            self.assertEqual(large["preview_limit"], 2000)

            failing = {"name": "Bad", "steps": [{"id": "q", "type": "filter", "name": "Filter", "config": {}}]}
            bad = run_project(failing, tmp)
            self.assertEqual(bad["results"][0]["column_stats"], [])


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        data_patch = mock.patch.dict(os.environ, {"PYMORPH_DATA_DIR": str(self.tmp / ".data")})
        data_patch.start()
        self.addCleanup(data_patch.stop)
        (self.tmp / "data.csv").write_text("region,amount\nWest,10\nEast,4\nWest,7\n", encoding="utf-8")
        self.project = {
            "version": 1,
            "name": "CLI flow",
            "steps": [
                {"id": "src", "type": "source", "name": "Load sales", "config": {"path": "data.csv", "format": "auto"}},
                {"id": "flt", "type": "filter", "name": "Keep large", "config": {"conditions": [{"column": "amount", "op": "gte", "value": "5"}]}},
                {"id": "out", "type": "export", "name": "Write result", "config": {"path": "out/result.csv", "format": "csv"}},
            ],
        }
        _saved, self.project_path = save_project_file(self.project, str(self.tmp / "flow"))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run_cli(self, argv: list[str]):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_cli_run_writes_exports_and_prints_steps(self):
        code, out, err = self._run_cli(["run", str(self.project_path)])
        self.assertEqual(code, 0, err)
        export = self.tmp / "out" / "result.csv"
        self.assertTrue(export.exists())
        self.assertEqual(export.read_text(encoding="utf-8-sig").splitlines(), ["region,amount", "West,10", "West,7"])
        self.assertIn(f"Project: {self.project_path}", out)
        self.assertIn("[2/3] OK    Keep large - 2 rows x 2 columns", out)
        self.assertIn("wrote 2 rows to out/result.csv", out)
        self.assertIn("Done: 3 steps OK, 0 errors, 1 export.", out)
        self.assertEqual(err, "")

    def test_cli_json_and_implicit_run(self):
        code, out, err = self._run_cli([str(self.project_path), "--json"])
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["base_dir"], str(self.tmp.resolve()))
        self.assertEqual(payload["step_count"], 3)
        self.assertEqual(payload["exported"], [{"step_id": "out", "path": "out/result.csv", "rows": 2}])
        self.assertEqual(payload["results"][1]["row_count"], 2)
        self.assertEqual(payload["results"][1]["column_stats"][0]["name"], "region")

    def test_cli_base_dir_option(self):
        project_dir = self.tmp / "projects"
        project_dir.mkdir()
        other = dict(self.project)
        other["steps"] = [dict(self.project["steps"][0]), dict(self.project["steps"][2], config={"path": "out/from_base.csv", "format": "csv"})]
        _saved, moved_path = save_project_file(other, str(project_dir / "flow"))
        code, out, err = self._run_cli(["run", str(moved_path), "--base-dir", str(self.tmp)])
        self.assertEqual(code, 0, err)
        self.assertTrue((self.tmp / "out" / "from_base.csv").exists())

    def test_cli_step_error_and_load_errors(self):
        bad = {
            "version": 1,
            "name": "Broken flow",
            "steps": [
                {"id": "src", "type": "source", "name": "Load", "config": {"path": "data.csv"}},
                {"id": "flt", "type": "filter", "name": "Bad filter", "config": {"conditions": [{"column": "missing", "op": "gte", "value": "1"}]}},
                {"id": "out", "type": "export", "name": "After error", "config": {"path": "out/never.csv"}},
            ],
        }
        _saved, bad_path = save_project_file(bad, str(self.tmp / "broken"))
        code, out, err = self._run_cli(["run", str(bad_path)])
        self.assertEqual(code, 1)
        self.assertIn("[2/3] ERROR Bad filter -", out)
        self.assertIn("[3/3] ERROR After error - Skipped because 'Bad filter' has an error.", out)
        self.assertIn("Failed: 1 step OK, 2 errors, 0 exports.", out)
        self.assertIn("Run failed with 2 errors.", err)
        self.assertFalse((self.tmp / "out" / "never.csv").exists())

        code, out, err = self._run_cli(["run", str(self.tmp / "missing.pymorph")])
        self.assertEqual(code, 2)
        self.assertIn("project file not found", err)
        self.assertEqual(out, "")

        invalid = self.tmp / "bad.pymorph"
        invalid.write_text("{nope", encoding="utf-8")
        code, _out, err = self._run_cli(["run", str(invalid)])
        self.assertEqual(code, 2)
        self.assertIn("Error:", err)

        code, _out, err = self._run_cli(["run", str(bad_path), "--base-dir", str(self.tmp / "no_folder")])
        self.assertEqual(code, 2)
        self.assertIn("base folder not found", err)

    def test_app_py_run_subprocess(self):
        export = self.tmp / "out" / "result.csv"
        if export.exists():
            export.unlink()
        result = subprocess.run(
            [sys.executable, str(ROOT / "app.py"), "run", str(self.project_path)],
            cwd=str(ROOT), capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Done: 3 steps OK", result.stdout)
        self.assertTrue(export.exists())
        self.assertTrue(result.stdout.startswith("PyMorph Studio - run workflow"))


if __name__ == "__main__":
    unittest.main()
