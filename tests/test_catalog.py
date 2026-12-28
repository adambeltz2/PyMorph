"""Tests for the data catalog, the SQL editor, and the MIT license."""

from __future__ import annotations

import json
import tempfile
import textwrap
import unittest
from pathlib import Path

from pymorph.catalog import (
    build_catalog,
    catalog_across_projects,
    delete_saved_catalog,
    delete_saved_view,
    list_saved_tables,
    list_saved_views,
    run_catalog_sql,
    save_catalog_table,
    save_view,
    sql_query_for_step,
    sql_table_names,
    sql_tables_used,
)
from pymorph.projects import load_project_file
from pymorph.runner import run_project
from pymorph.table import StepError
from tests import test_server as server_tests
from tests.support import ROOT, env_overrides

DEMO = ROOT / "examples" / "regional_sales.pymorph"
DEMO_BASE = ROOT / "examples"
LICENSE = ROOT / "LICENSE"


def write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text).strip() + "\n", encoding="utf-8")
    return path


class CatalogNamingTests(unittest.TestCase):
    def test_sql_table_names_are_stable_and_unique(self):
        project = {
            "name": "Names",
            "steps": [
                {"id": "a", "type": "source", "name": "Orders"},
                {"id": "b", "type": "filter", "name": "orders"},
                {"id": "c", "type": "filter", "name": "2024 Sales!"},
                {"id": "d", "type": "filter", "name": ""},
                {"id": "e", "type": "sql", "name": "Select"},
                {"id": "", "type": "filter", "name": "No id"},
                "not a step",
            ],
        }
        names = sql_table_names(project)
        self.assertEqual(
            names,
            {
                "a": "orders",
                "b": "orders_2",
                "c": "step_2024_sales",
                "d": "filter_rows",
                "e": "select",
            },
        )
        self.assertEqual(sql_table_names({"name": "No steps"}), {})
        self.assertEqual(sql_table_names({}), {})

    def test_demo_table_names_come_from_step_names(self):
        project = load_project_file(str(DEMO))
        names = sql_table_names(project)
        self.assertEqual(names["step_load_regions"], "load_regions_csv")
        self.assertEqual(names["step_join"], "join_orders_with_regions")
        self.assertEqual(names["step_summary"], "summarize_by_region")
        self.assertEqual(names["step_export"], "export_summary_csv")
        self.assertEqual(len(set(names.values())), len(project["steps"]))


class CatalogTests(unittest.TestCase):
    def test_catalog_lists_step_tables_preview_and_lineage(self):
        project = load_project_file(str(DEMO))
        payload = build_catalog(project, str(DEMO_BASE), preview_rows=2)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["table_count"], 8)
        self.assertEqual(payload["errors"], [])
        self.assertEqual(payload["preview_rows"], 2)
        entries = {entry["sql_name"]: entry for entry in payload["entries"]}

        summary = entries["summarize_by_region"]
        self.assertEqual(summary["step_id"], "step_summary")
        self.assertEqual(summary["name"], "Summarize by region")
        self.assertEqual(summary["type"], "aggregate")
        self.assertEqual(summary["row_count"], 4)
        self.assertEqual(summary["col_count"], 5)
        self.assertEqual(summary["row_count"], 4)
        self.assertEqual(len(summary["rows"]), 2)
        self.assertEqual([item["name"] for item in summary["column_stats"]], summary["columns"])
        self.assertEqual(summary["upstream"], ["step_revenue"])
        self.assertEqual(summary["downstream"], ["step_sort"])
        self.assertFalse(summary["disabled"])

        join = entries["join_orders_with_regions"]
        self.assertEqual(join["row_count"], 40)
        self.assertEqual(len(join["rows"]), 2)
        self.assertEqual(join["upstream"], ["step_load_orders", "step_load_regions"])
        self.assertEqual(entries["load_regions_csv"]["upstream"], [])
        self.assertEqual(entries["load_regions_csv"]["downstream"], ["step_join"])
        self.assertEqual(join["downstream"], ["step_filter_paid"])

        export = entries["export_summary_csv"]
        self.assertEqual(export["downstream"], [])
        self.assertEqual(export["export"]["kind"], "file")
        self.assertEqual(export["export"]["path"], "exports/region_summary.csv")
        self.assertFalse(export["export"]["written"])

    def test_catalog_marks_errors_and_disabled_steps(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_text(root / "orders.csv", "id,amount\n1,10\n2,20\n")
            project = {
                "name": "Broken",
                "steps": [
                    {"id": "load", "type": "source", "name": "Load orders", "config": {"path": "orders.csv", "format": "csv"}},
                    {
                        "id": "off",
                        "type": "filter",
                        "name": "Off step",
                        "disabled": True,
                        "config": {"conditions": [{"column": "amount", "op": "gt", "value": "1000"}]},
                    },
                    {
                        "id": "bad",
                        "type": "filter",
                        "name": "Bad filter",
                        "config": {"conditions": [{"column": "missing", "op": "gt", "value": "1"}]},
                    },
                ],
            }
            payload = build_catalog(project, str(root), preview_rows=5)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error_count"], 1)
            entries = {entry["step_id"]: entry for entry in payload["entries"]}
            self.assertEqual(set(entries), {"load", "off"})
            self.assertEqual(entries["load"]["row_count"], 2)
            self.assertTrue(entries["off"]["disabled"])
            self.assertEqual(entries["off"]["row_count"], 2)
            self.assertIn("turned off", " ".join(entries["off"]["warnings"]).lower())
            self.assertEqual(len(payload["errors"]), 1)
            self.assertEqual(payload["errors"][0]["step_id"], "bad")
            self.assertEqual(payload["errors"][0]["name"], "Bad filter")
            self.assertIn("missing", payload["errors"][0]["error"])

            tables = run_catalog_sql(project, str(root), "")["tables"]
            self.assertEqual([table["name"] for table in tables], ["load_orders", "off_step"])

    def test_run_project_collect_outputs_returns_full_tables(self):
        project = load_project_file(str(DEMO))
        collected = {}
        run = run_project(
            project,
            str(DEMO_BASE),
            execute_exports=False,
            preview_limit=2,
            collect_outputs=collected,
        )
        self.assertTrue(run["ok"])
        self.assertEqual(len(collected), 8)
        self.assertEqual(len(run["results"][2]["rows"]), 2)
        self.assertEqual(len(collected["step_join"].rows), 40)
        self.assertEqual(len(collected["step_summary"].rows), 4)


class CatalogSqlTests(unittest.TestCase):
    def setUp(self):
        self.project = load_project_file(str(DEMO))
        self.base = str(DEMO_BASE)

    def test_empty_query_lists_tables_only(self):
        payload = run_catalog_sql(self.project, self.base, "")
        self.assertEqual(payload["rows"], [])
        self.assertEqual(payload["columns"], [])
        self.assertEqual(payload["tables"][0]["name"], "load_regions_csv")
        self.assertEqual(payload["returned"], 0)
        self.assertEqual(len(payload["tables"]), 8)
        names = [table["name"] for table in payload["tables"]]
        self.assertIn("summarize_by_region", names)
        summary = next(table for table in payload["tables"] if table["name"] == "summarize_by_region")
        self.assertEqual(summary["row_count"], 4)
        self.assertEqual(summary["label"], "Summarize by region")
        self.assertEqual(summary["step_id"], "step_summary")

    def test_select_over_one_table_and_across_tables(self):
        payload = run_catalog_sql(
            self.project,
            self.base,
            'SELECT region, SUM(revenue) AS total FROM "summarize_by_region" GROUP BY region ORDER BY total DESC LIMIT 2',
        )
        self.assertEqual(payload["columns"], ["region", "total"])
        self.assertEqual(payload["rows"], [["West", 2951.0], ["East", 2876.0]])
        self.assertEqual(payload["returned"], 2)
        self.assertFalse(payload["truncated"])
        self.assertEqual(len(payload["tables"]), 8)
        self.assertGreaterEqual(payload["duration_ms"], 0)

        counted = run_catalog_sql(
            self.project,
            self.base,
            'SELECT r.region, COUNT(*) AS orders FROM "load_orders_csv" o '
            'JOIN "load_regions_csv" r ON o.region = r.region GROUP BY r.region ORDER BY r.region',
        )
        self.assertEqual(counted["columns"], ["region", "orders"])
        self.assertEqual(counted["rows"], [["East", 10], ["North", 10], ["South", 10], ["West", 10]])

    def test_used_tables_and_step_query_for_one_table(self):
        single = run_catalog_sql(
            self.project,
            self.base,
            'SELECT region, revenue FROM "summarize_by_region" ORDER BY revenue DESC LIMIT 2',
        )
        self.assertEqual(single["used_tables"], ["summarize_by_region"])
        self.assertEqual(
            single["step_query"],
            "SELECT region, revenue FROM input ORDER BY revenue DESC LIMIT 2",
        )

        two = run_catalog_sql(
            self.project,
            self.base,
            'SELECT r.region FROM "load_regions_csv" r JOIN "load_orders_csv" o ON o.region = r.region LIMIT 1',
        )
        self.assertEqual(two["used_tables"], ["load_regions_csv", "load_orders_csv"])
        self.assertEqual(two["step_query"], "")

        scalar = run_catalog_sql(self.project, self.base, "SELECT 1 AS n")
        self.assertEqual(scalar["used_tables"], [])
        self.assertEqual(scalar["step_query"], "")
        empty = run_catalog_sql(self.project, self.base, "")
        self.assertEqual(empty["used_tables"], [])
        self.assertEqual(empty["step_query"], "")

        # Strings, comments, and other identifiers do not count as tables.
        names = ["load_regions_csv", "summarize_by_region", "input"]
        self.assertEqual(
            sql_tables_used("SELECT 'summarize_by_region' AS note FROM \"load_regions_csv\"", names),
            ["load_regions_csv"],
        )
        self.assertEqual(
            sql_tables_used("-- summarize_by_region\nSELECT * FROM load_regions_csv", names),
            ["load_regions_csv"],
        )
        self.assertEqual(sql_tables_used("/* load_regions_csv */ SELECT 1 AS total", names), [])
        # Case does not change the match, and repeated use counts once.
        self.assertEqual(
            sql_tables_used('SELECT * FROM "Load_Regions_Csv" a JOIN load_regions_csv b ON 1 = 1', names),
            ["load_regions_csv"],
        )
        # Only references outside strings and comments change to input.
        self.assertEqual(
            sql_query_for_step(
                'SELECT * FROM "summarize_by_region" WHERE region <> \'summarize_by_region\'',
                "summarize_by_region",
            ),
            "SELECT * FROM input WHERE region <> 'summarize_by_region'",
        )
        self.assertEqual(
            sql_query_for_step(
                "SELECT SUM(revenue) FROM summarize_by_region -- summarize_by_region",
                "summarize_by_region",
            ),
            "SELECT SUM(revenue) FROM input -- summarize_by_region",
        )
        self.assertEqual(sql_query_for_step("SELECT * FROM input", "input"), "SELECT * FROM input")
        self.assertEqual(
            sql_query_for_step('SELECT * FROM "load_regions_csv"', ""),
            'SELECT * FROM "load_regions_csv"',
        )

    def test_row_limit_and_truncated_flag(self):
        payload = run_catalog_sql(self.project, self.base, 'SELECT * FROM "join_orders_with_regions"', max_rows=5)
        self.assertEqual(payload["returned"], 5)
        self.assertEqual(len(payload["rows"]), 5)
        self.assertTrue(payload["truncated"])
        self.assertEqual(payload["max_rows"], 5)
        capped = run_catalog_sql(self.project, self.base, 'SELECT * FROM "join_orders_with_regions"', max_rows=99999)
        self.assertEqual(capped["max_rows"], 2000)
        self.assertEqual(capped["returned"], 40)
        self.assertFalse(capped["truncated"])

    def test_writes_and_file_access_are_blocked(self):
        cases = {
            'DELETE FROM "summarize_by_region"': "The SQL editor only reads data.",
            'COPY (SELECT 1 AS n) TO \'out.csv\'': "The SQL editor only reads data.",
            'CREATE TABLE hacked AS SELECT 1 AS n': "The SQL editor only reads data.",
            'SELECT 1; SELECT 2': "more than one SQL statement",
        }
        for sql, expected in cases.items():
            with self.subTest(sql=sql):
                with self.assertRaises(StepError) as caught:
                    run_catalog_sql(self.project, self.base, sql)
                self.assertIn(expected, str(caught.exception))

        with self.assertRaises(StepError) as caught:
            run_catalog_sql(self.project, self.base, "SELECT * FROM read_csv_auto('examples/data/orders.csv')")
        self.assertIn("SQL error", str(caught.exception))
        self.assertIn("disabled", str(caught.exception).lower())

        with self.assertRaises(StepError) as caught:
            run_catalog_sql(self.project, self.base, 'SELECT * FROM "no_such_table"')
        self.assertIn("SQL error", str(caught.exception))

    def test_disabled_step_after_an_error_has_nothing_to_query(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_text(root / "orders.csv", "id,amount\n1,10\n2,20\n")
            project = {
                "name": "Broken",
                "steps": [
                    {"id": "load", "type": "source", "name": "Load orders", "config": {"path": "orders.csv", "format": "csv"}},
                    {
                        "id": "bad",
                        "type": "filter",
                        "name": "Bad filter",
                        "config": {"conditions": [{"column": "missing", "op": "gt", "value": "1"}]},
                    },
                    {"id": "off", "type": "sort", "name": "Off sort", "disabled": True, "config": {"keys": []}},
                ],
            }
            result = run_catalog_sql(project, str(root), 'SELECT COUNT(*) AS n FROM "load_orders"')
            self.assertEqual([table["name"] for table in result["tables"]], ["load_orders"])
            self.assertEqual(result["rows"], [[2]])

    def test_comment_only_query_uses_editor_wording(self):
        for text in ("-- just a comment", "/* nothing here */"):
            with self.subTest(sql=text):
                with self.assertRaises(StepError) as caught:
                    run_catalog_sql(self.project, self.base, text)
                message = str(caught.exception)
                self.assertIn("Enter a SQL query", message)
                self.assertNotIn("Pick a table or view", message)
        whitespace = run_catalog_sql(self.project, self.base, "   ")
        self.assertEqual(whitespace["rows"], [])
        self.assertEqual(len(whitespace["tables"]), 8)

    def test_project_without_tables_gives_a_clear_error(self):
        empty = {"name": "Empty", "steps": []}
        self.assertEqual(run_catalog_sql(empty, self.base, "")["tables"], [])
        with self.assertRaises(StepError) as caught:
            run_catalog_sql(empty, self.base, "SELECT 1 AS n")
        self.assertIn("No tables are ready to query.", str(caught.exception))
        with self.assertRaises(StepError):
            run_catalog_sql("not a project", self.base, "SELECT 1")  # type: ignore[arg-type]

    def test_params_are_used_in_the_preview_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_text(
                root / "sales.csv",
                "region,amount\nWest,10\nEast,7\nWest,5\n",
            )
            project = {
                "name": "Params",
                "params": [{"name": "min_amount", "default": "7"}],
                "steps": [
                    {"id": "load", "type": "source", "name": "Load sales", "config": {"path": "sales.csv", "format": "csv"}},
                    {
                        "id": "cut",
                        "type": "filter",
                        "name": "Keep big",
                        "config": {"conditions": [{"column": "amount", "op": "gte", "value": "${min_amount}"}]},
                    },
                ],
            }
            default = run_catalog_sql(project, str(root), 'SELECT COUNT(*) AS n FROM "keep_big"')
            self.assertEqual(default["rows"], [[2]])
            override = run_catalog_sql(project, str(root), 'SELECT COUNT(*) AS n FROM "keep_big"', params={"min_amount": "10"})
            self.assertEqual(override["rows"], [[1]])


class CatalogProjectsTests(unittest.TestCase):
    def setUp(self):
        self.project = load_project_file(str(DEMO))
        self.base = str(DEMO_BASE)

    def make_project(self, folder: Path, file_name: str, name: str, csv_name: str, csv_text: str, step_name: str) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / csv_name).write_text(csv_text, encoding="utf-8")
        project = {
            "name": name,
            "steps": [
                {"id": "load", "type": "source", "name": step_name, "config": {"path": csv_name, "format": "csv"}},
            ],
        }
        path = folder / file_name
        path.write_text(json.dumps(project), encoding="utf-8")
        return path

    def test_search_matches_table_names_and_column_names(self):
        by_column = build_catalog(self.project, self.base, search="unit_price")
        self.assertEqual(
            [entry["sql_name"] for entry in by_column["entries"]],
            ["load_orders_csv", "join_orders_with_regions", "keep_paid_orders", "calculate_revenue"],
        )
        self.assertEqual(by_column["table_count"], 4)
        self.assertEqual(by_column["total_table_count"], 8)
        self.assertEqual(by_column["matched_count"], 4)
        self.assertEqual(by_column["search"], "unit_price")

        by_name = build_catalog(self.project, self.base, search="SUMMARIZE BY REGION")
        self.assertEqual([entry["sql_name"] for entry in by_name["entries"]], ["summarize_by_region"])
        by_sql_name = build_catalog(self.project, self.base, search="sort_by")
        self.assertEqual([entry["sql_name"] for entry in by_sql_name["entries"]], ["sort_by_revenue"])

        none = build_catalog(self.project, self.base, search="zzz_no_match")
        self.assertEqual(none["entries"], [])
        self.assertEqual(none["saved"], [])
        self.assertEqual(none["table_count"], 0)
        self.assertEqual(none["total_table_count"], 8)

    def test_search_filters_saved_tables_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with env_overrides(PYMORPH_DATA_DIR=str(root / "data")):
                project_path = str(root / "search_saved.pymorph")
                save_catalog_table(
                    self.project,
                    self.base,
                    source={"kind": "sql", "sql": 'SELECT region AS zone, revenue AS total FROM "summarize_by_region"'},
                    name="Zone totals",
                    project_path=project_path,
                )
                by_zone = build_catalog(self.project, self.base, project_path=project_path, search="zone")
                self.assertEqual(by_zone["entries"], [])
                self.assertEqual([item["sql_name"] for item in by_zone["saved"]], ["zone_totals"])
                self.assertEqual(by_zone["saved_count"], 1)
                self.assertEqual(by_zone["total_saved_count"], 1)

                by_manager = build_catalog(self.project, self.base, project_path=project_path, search="manager")
                self.assertEqual(by_manager["saved"], [])
                self.assertEqual(by_manager["saved_count"], 0)
                self.assertEqual(by_manager["total_saved_count"], 1)
                self.assertEqual(by_manager["table_count"], 7)

    def test_catalog_across_projects_lists_tables_and_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            projects = root / "projects"
            alpha = self.make_project(
                projects, "alpha.pymorph", "Alpha Sales", "alpha.csv", "region,manager\nWest,Mai\nEast,Ana\n", "Load alpha"
            )
            self.make_project(
                projects, "beta.pymorph", "Beta Orders", "beta.csv", "order_id,status_code\n1,ok\n", "Load beta"
            )
            broken = projects / "broken.pymorph"
            broken.write_text("{not valid json", encoding="utf-8")
            (projects / "notes.txt").write_text("ignore me", encoding="utf-8")

            payload = catalog_across_projects([projects])
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["scope"], "projects")
            self.assertEqual(payload["search"], "")
            self.assertEqual(payload["project_count"], 3)
            self.assertEqual(payload["loaded_count"], 2)
            self.assertEqual(payload["failed_count"], 1)
            self.assertEqual(payload["table_count"], 2)
            self.assertEqual(payload["total_table_count"], 2)
            self.assertEqual([item["name"] for item in payload["projects"]], ["Alpha Sales", "Beta Orders", "broken"])

            alpha_item = payload["projects"][0]
            self.assertTrue(alpha_item["ok"])
            self.assertEqual(alpha_item["path"], str(alpha.resolve()))
            self.assertEqual(alpha_item["table_count"], 1)
            entry = alpha_item["entries"][0]
            self.assertEqual(entry["sql_name"], "load_alpha")
            self.assertEqual(entry["columns"], ["region", "manager"])
            self.assertEqual(entry["project_name"], "Alpha Sales")
            self.assertEqual(entry["project_path"], str(alpha.resolve()))

            broken_item = payload["projects"][2]
            self.assertFalse(broken_item["ok"])
            self.assertEqual(broken_item["entries"], [])
            self.assertEqual(broken_item["path"], str(broken.resolve()))
            self.assertIn("Could not load the project", broken_item["error"])
            self.assertIn("not a valid project file", broken_item["error"])

            # Search finds a column in one project and keeps the failed project listed.
            by_column = catalog_across_projects([projects], search="manager")
            self.assertEqual(by_column["table_count"], 1)
            self.assertEqual(by_column["total_table_count"], 2)
            self.assertEqual(by_column["failed_count"], 1)
            found = {
                item["name"]: [entry["sql_name"] for entry in item["entries"]]
                for item in by_column["projects"]
                if item["ok"]
            }
            self.assertEqual(found, {"Alpha Sales": ["load_alpha"], "Beta Orders": []})
            other = catalog_across_projects([projects], search="STATUS_CODE")
            self.assertEqual(
                [entry["sql_name"] for item in other["projects"] if item["ok"] for entry in item["entries"]],
                ["load_beta"],
            )
            # Search matches the project name too.
            by_project = catalog_across_projects([projects], search="beta")
            self.assertEqual(
                [entry["sql_name"] for item in by_project["projects"] if item["ok"] for entry in item["entries"]],
                ["load_beta"],
            )
            none = catalog_across_projects([projects], search="no_such_column")
            self.assertEqual(none["table_count"], 0)
            self.assertEqual(none["total_table_count"], 2)
            self.assertEqual(none["failed_count"], 1)

    def test_catalog_across_projects_handles_empty_and_missing_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            missing = catalog_across_projects([root / "missing"])
            self.assertTrue(missing["ok"])
            self.assertEqual(missing["projects"], [])
            self.assertEqual(missing["project_count"], 0)
            self.assertEqual(missing["table_count"], 0)
            empty_dir = root / "projects"
            empty_dir.mkdir()
            empty = catalog_across_projects([empty_dir])
            self.assertEqual(empty["projects"], [])
            self.assertEqual(empty["failed_count"], 0)

    def test_catalog_across_projects_reports_project_step_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            projects = root / "projects"
            projects.mkdir()
            (projects / "no_data.pymorph").write_text(
                json.dumps(
                    {
                        "name": "Missing data",
                        "steps": [
                            {
                                "id": "load",
                                "type": "source",
                                "name": "Load missing",
                                "config": {"path": "missing.csv", "format": "csv"},
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            payload = catalog_across_projects([projects])
            self.assertEqual(payload["loaded_count"], 1)
            item = payload["projects"][0]
            self.assertTrue(item["ok"])
            self.assertEqual(item["entries"], [])
            self.assertEqual(item["table_count"], 0)
            self.assertEqual(item["errors"][0]["name"], "Load missing")


class SavedCatalogTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.data = self.tmp / "data"
        self.env = env_overrides(PYMORPH_DATA_DIR=str(self.data))
        self.env.__enter__()
        self.project = load_project_file(str(DEMO))
        self.base = str(DEMO_BASE)
        self.demo_path = str(DEMO.resolve())

    def tearDown(self):
        self.env.__exit__(None, None, None)
        self._tmp.cleanup()

    def test_step_table_persists_and_lists_in_catalog(self):
        before = build_catalog(self.project, self.base, project_path=self.demo_path)
        self.assertEqual(before["saved"], [])
        self.assertEqual(before["saved_count"], 0)

        saved = save_catalog_table(
            self.project,
            self.base,
            source={"kind": "step", "step_id": "step_summary"},
            project_path=self.demo_path,
        )
        self.assertEqual(saved["version"], 1)
        self.assertTrue(saved["created"])
        entry = saved["entry"]
        self.assertEqual(entry["sql_name"], "summarize_by_region")
        self.assertEqual(entry["name"], "Summarize by region")
        self.assertEqual(entry["latest_version"], 1)
        self.assertEqual(entry["version_count"], 1)
        self.assertEqual(entry["row_count"], 4)
        self.assertEqual(entry["col_count"], 5)
        self.assertEqual(len(entry["rows"]), 4)
        self.assertEqual([item["name"] for item in entry["column_stats"]], entry["columns"])
        self.assertEqual(
            entry["source"],
            {"kind": "step", "step_id": "step_summary", "label": "Summarize by region"},
        )
        self.assertTrue(entry["created_at"].endswith("Z"))
        version = entry["versions"][0]
        self.assertEqual(version["file"], "summarize_by_region/v1.parquet")
        self.assertTrue(version["saved_at"].endswith("Z"))
        self.assertGreater(version["size_bytes"], 0)
        self.assertFalse(version["missing"])
        self.assertEqual(saved["saved"], [entry])

        # The copy and metadata are on disk under the app data folder.
        parquet_files = sorted(self.data.rglob("*.parquet"))
        self.assertEqual([path.name for path in parquet_files], ["v1.parquet"])
        meta_files = list(self.data.rglob("catalog.json"))
        self.assertEqual(len(meta_files), 1)
        self.assertEqual(json.loads(meta_files[0].read_text(encoding="utf-8"))["project"], self.demo_path)

        # A fresh read (as after a reload) still lists the saved table.
        listed = list_saved_tables(self.demo_path)
        self.assertEqual([item["sql_name"] for item in listed], ["summarize_by_region"])
        self.assertEqual(listed[0]["rows"], entry["rows"])

        catalog = build_catalog(self.project, self.base, project_path=self.demo_path, preview_rows=2)
        self.assertEqual(len(catalog["entries"]), 8)
        self.assertEqual(catalog["saved_count"], 1)
        self.assertEqual(catalog["saved"][0]["sql_name"], "summarize_by_region")
        self.assertEqual(len(catalog["saved"][0]["rows"]), 2)
        self.assertEqual(len(catalog["saved"][0]["versions"][0]["rows"]), 2)
        self.assertEqual(sorted(row[0] for row in catalog["saved"][0]["rows"]), ["North", "South"])

        # Saved tables are separate for each project and need a project path.
        self.assertEqual(list_saved_tables(str(self.tmp / "other.pymorph")), [])
        self.assertEqual(build_catalog(self.project, self.base, project_path=None)["saved"], [])

    def test_second_save_keeps_the_previous_version(self):
        (self.tmp / "sales.csv").write_text("region,amount\nWest,10\nEast,7\nWest,5\n", encoding="utf-8")
        project = {
            "name": "Params",
            "params": [{"name": "min_amount", "default": "7"}],
            "steps": [
                {"id": "load", "type": "source", "name": "Load sales", "config": {"path": "sales.csv", "format": "csv"}},
                {
                    "id": "cut",
                    "type": "filter",
                    "name": "Keep big",
                    "config": {"conditions": [{"column": "amount", "op": "gte", "value": "${min_amount}"}]},
                },
            ],
        }
        path = self.tmp / "sales.pymorph"
        path.write_text(json.dumps(project), encoding="utf-8")
        first = save_catalog_table(
            project, str(self.tmp), source={"kind": "step", "step_id": "cut"},
            project_path=str(path), params={"min_amount": "7"},
        )
        self.assertEqual(first["version"], 1)
        self.assertEqual(first["entry"]["row_count"], 2)
        self.assertEqual([row[0] for row in first["entry"]["rows"]], ["West", "East"])

        second = save_catalog_table(
            project, str(self.tmp), source={"kind": "step", "step_id": "cut"},
            project_path=str(path), params={"min_amount": "10"},
        )
        self.assertEqual(second["version"], 2)
        self.assertFalse(second["created"])
        entry = second["entry"]
        self.assertEqual(entry["latest_version"], 2)
        self.assertEqual(entry["version_count"], 2)
        self.assertEqual(entry["row_count"], 1)
        self.assertEqual([version["version"] for version in entry["versions"]], [2, 1])
        self.assertEqual(entry["versions"][0]["row_count"], 1)
        self.assertEqual([row[0] for row in entry["versions"][0]["rows"]], ["West"])
        self.assertEqual(entry["versions"][1]["row_count"], 2)
        self.assertEqual(entry["versions"][1]["rows"], first["entry"]["rows"])
        self.assertTrue(all(version["saved_at"].endswith("Z") for version in entry["versions"]))
        self.assertEqual(sorted(item.name for item in self.data.rglob("*.parquet")), ["v1.parquet", "v2.parquet"])

        # Reloading the metadata lists both versions with their own previews.
        listed = list_saved_tables(str(path))
        self.assertEqual(listed[0]["version_count"], 2)
        self.assertEqual(len(listed[0]["versions"][1]["rows"]), 2)

    def test_sql_results_save_under_a_name_with_versions(self):
        query = 'SELECT region, revenue FROM "summarize_by_region" ORDER BY revenue DESC LIMIT 2'
        first = save_catalog_table(
            self.project, self.base, source={"kind": "sql", "sql": query},
            project_path=self.demo_path, name="Top regions",
        )
        self.assertEqual(first["version"], 1)
        entry = first["entry"]
        self.assertEqual(entry["sql_name"], "top_regions")
        self.assertEqual(entry["name"], "Top regions")
        self.assertEqual(entry["columns"], ["region", "revenue"])
        self.assertEqual(entry["rows"], [["West", 2951.0], ["East", 2876.0]])
        self.assertEqual(entry["source"]["kind"], "sql")
        self.assertEqual(entry["source"]["query"], query)

        second = save_catalog_table(
            self.project, self.base,
            source={"kind": "sql", "sql": 'SELECT region, revenue FROM "summarize_by_region" ORDER BY revenue DESC'},
            project_path=self.demo_path, name="Top regions",
        )
        self.assertEqual(second["version"], 2)
        self.assertFalse(second["created"])
        self.assertEqual(second["entry"]["version_count"], 2)
        self.assertEqual(second["entry"]["row_count"], 4)
        self.assertEqual(len(second["entry"]["versions"][1]["rows"]), 2)

        # SQL saves store every row, not only the editor preview limit.
        big = save_catalog_table(
            self.project, self.base, source={"kind": "sql", "sql": 'SELECT * FROM "join_orders_with_regions"'},
            project_path=self.demo_path, name="All orders",
        )
        self.assertEqual(big["entry"]["row_count"], 40)

        default = save_catalog_table(
            self.project, self.base, source={"kind": "sql", "sql": "SELECT 1 AS n"}, project_path=self.demo_path,
        )
        self.assertEqual(default["entry"]["sql_name"], "sql_result")
        self.assertEqual(default["entry"]["name"], "SQL result")
        self.assertEqual(default["entry"]["rows"], [[1]])

        symbols = save_catalog_table(
            self.project, self.base, source={"kind": "sql", "sql": "SELECT 2 AS n"},
            project_path=self.demo_path, name="!!!",
        )
        self.assertEqual(symbols["entry"]["sql_name"], "sql_result")
        self.assertEqual(symbols["version"], 2)
        self.assertEqual(symbols["entry"]["version_count"], 2)

        long_name = save_catalog_table(
            self.project, self.base, source={"kind": "sql", "sql": "SELECT 3 AS n"},
            project_path=self.demo_path, name="x" * 80,
        )
        self.assertEqual(len(long_name["entry"]["name"]), 60)
        self.assertEqual(long_name["entry"]["sql_name"], "x" * 60)

    def test_save_rejects_bad_sources_and_unsaved_projects(self):
        with self.assertRaises(StepError) as caught:
            save_catalog_table(
                self.project, self.base, source={"kind": "step", "step_id": "step_summary"}, project_path="",
            )
        self.assertIn("Save the project file before you save a catalog table.", str(caught.exception))
        with self.assertRaises(StepError) as caught:
            save_catalog_table(
                "not a project", self.base, source={"kind": "step", "step_id": "x"}, project_path=self.demo_path,  # type: ignore[arg-type]
            )
        self.assertIn("must be an object", str(caught.exception))
        cases = [
            ({"kind": "weird"}, "Choose a step table or a SQL result to save."),
            ({"kind": "step"}, "Choose a step table to save."),
            ({"kind": "step", "step_id": "nope"}, "The step was not found in the project."),
            ({"kind": "sql", "sql": "   "}, "Enter a SQL query"),
            ({"kind": "sql", "sql": 'DELETE FROM "sort_by_revenue"'}, "The SQL editor only reads data."),
            ({"kind": "sql", "sql": 'SELECT * FROM "no_such_table"'}, "SQL error"),
        ]
        for source, expected in cases:
            with self.subTest(source=source):
                with self.assertRaises(StepError) as caught:
                    save_catalog_table(self.project, self.base, source=source, project_path=self.demo_path)
                self.assertIn(expected, str(caught.exception))
        with self.assertRaises(StepError):
            save_catalog_table(self.project, self.base, source="step", project_path=self.demo_path)  # type: ignore[arg-type]
        self.assertEqual(list_saved_tables(self.demo_path), [])

    def test_failed_step_has_nothing_to_save(self):
        root = self.tmp
        (root / "orders.csv").write_text("id,amount\n1,10\n2,20\n", encoding="utf-8")
        project = {
            "name": "Broken",
            "steps": [
                {"id": "load", "type": "source", "name": "Load orders", "config": {"path": "orders.csv", "format": "csv"}},
                {
                    "id": "bad",
                    "type": "filter",
                    "name": "Bad filter",
                    "config": {"conditions": [{"column": "missing", "op": "gt", "value": "1"}]},
                },
                {"id": "off", "type": "sort", "name": "Off sort", "disabled": True, "config": {"keys": []}},
            ],
        }
        path = root / "broken.pymorph"
        path.write_text(json.dumps(project), encoding="utf-8")
        with self.assertRaises(StepError) as caught:
            save_catalog_table(project, str(root), source={"kind": "step", "step_id": "bad"}, project_path=str(path))
        message = str(caught.exception)
        self.assertIn("This step has an error, so there is no table to save.", message)
        self.assertIn("missing", message)
        with self.assertRaises(StepError) as caught:
            save_catalog_table(project, str(root), source={"kind": "step", "step_id": "off"}, project_path=str(path))
        self.assertIn("no table to save", str(caught.exception))
        self.assertEqual(list_saved_tables(str(path)), [])

    def test_missing_copy_is_flagged_and_next_save_continues(self):
        save_catalog_table(
            self.project, self.base, source={"kind": "step", "step_id": "step_summary"}, project_path=self.demo_path,
        )
        parquet = next(self.data.rglob("v1.parquet"))
        parquet.unlink()
        listed = list_saved_tables(self.demo_path)
        self.assertEqual(len(listed), 1)
        self.assertTrue(listed[0]["missing"])
        self.assertEqual(listed[0]["rows"], [])
        self.assertIn("missing", listed[0]["error"].lower())
        self.assertTrue(listed[0]["versions"][0]["missing"])
        self.assertEqual(listed[0]["versions"][0]["rows"], [])

        second = save_catalog_table(
            self.project, self.base, source={"kind": "step", "step_id": "step_summary"}, project_path=self.demo_path,
        )
        self.assertEqual(second["version"], 2)
        entry = second["entry"]
        self.assertFalse(entry["missing"])
        self.assertEqual(len(entry["rows"]), 4)
        self.assertEqual(entry["version_count"], 2)
        self.assertFalse(entry["versions"][0]["missing"])
        self.assertTrue(entry["versions"][1]["missing"])

    def test_corrupt_metadata_and_bad_table_keys_are_ignored(self):
        save_catalog_table(
            self.project, self.base, source={"kind": "step", "step_id": "step_summary"}, project_path=self.demo_path,
        )
        meta_file = next(self.data.rglob("catalog.json"))
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        meta["tables"].append({"sql_name": "../escape", "name": "Bad", "versions": [{"version": 1}]})
        meta["tables"].append({"sql_name": "empty", "name": "Empty", "versions": []})
        meta_file.write_text(json.dumps(meta), encoding="utf-8")
        listed = list_saved_tables(self.demo_path)
        self.assertEqual([item["sql_name"] for item in listed], ["summarize_by_region"])

        meta_file.write_text("not json", encoding="utf-8")
        self.assertEqual(list_saved_tables(self.demo_path), [])

    def test_remove_one_version_keeps_other_copies(self):
        query_two = 'SELECT region, revenue FROM "summarize_by_region" ORDER BY revenue DESC LIMIT 2'
        query_all = 'SELECT region, revenue FROM "summarize_by_region" ORDER BY revenue DESC'
        save_catalog_table(
            self.project, self.base, source={"kind": "sql", "sql": query_two},
            project_path=self.demo_path, name="Top regions",
        )
        save_catalog_table(
            self.project, self.base, source={"kind": "sql", "sql": query_all},
            project_path=self.demo_path, name="Top regions",
        )
        save_catalog_table(
            self.project, self.base, source={"kind": "step", "step_id": "step_summary"},
            project_path=self.demo_path,
        )
        top_dir = next(self.data.rglob("top_regions"))
        self.assertEqual(sorted(path.name for path in top_dir.glob("*.parquet")), ["v1.parquet", "v2.parquet"])

        removed = delete_saved_catalog(self.demo_path, "top_regions", version=1)
        self.assertFalse(removed["removed_table"])
        self.assertEqual(removed["removed_version"], 1)
        self.assertEqual(removed["removed_versions"], [1])
        self.assertEqual(removed["sql_name"], "top_regions")
        self.assertEqual(removed["name"], "Top regions")
        entry = removed["entry"]
        self.assertEqual(entry["latest_version"], 2)
        self.assertEqual(entry["version_count"], 1)
        self.assertEqual(entry["row_count"], 4)
        self.assertEqual([version["version"] for version in entry["versions"]], [2])
        self.assertEqual(
            sorted(item["sql_name"] for item in removed["saved"]),
            ["summarize_by_region", "top_regions"],
        )
        self.assertEqual([path.name for path in top_dir.glob("*.parquet")], ["v2.parquet"])
        listed = {item["sql_name"]: item for item in list_saved_tables(self.demo_path)}
        self.assertEqual(listed["top_regions"]["version_count"], 1)
        self.assertEqual(listed["top_regions"]["latest_version"], 2)
        self.assertEqual(listed["summarize_by_region"]["latest_version"], 1)

        with self.assertRaises(StepError) as caught:
            delete_saved_catalog(self.demo_path, "top_regions", version=1)
        self.assertIn("Version 1 was not found", str(caught.exception))

        # Removing the last version removes the saved table and its folder.
        last = delete_saved_catalog(self.demo_path, "top_regions", version=2)
        self.assertTrue(last["removed_table"])
        self.assertEqual(last["removed_version"], 2)
        self.assertEqual(last["removed_versions"], [2])
        self.assertIsNone(last["entry"])
        self.assertEqual([item["sql_name"] for item in last["saved"]], ["summarize_by_region"])
        self.assertFalse(top_dir.exists())
        self.assertEqual([path.name for path in self.data.rglob("*.parquet")], ["v1.parquet"])

    def test_remove_whole_table_deletes_all_copies(self):
        for _ in range(2):
            save_catalog_table(
                self.project, self.base, source={"kind": "step", "step_id": "step_summary"},
                project_path=self.demo_path,
            )
        save_catalog_table(
            self.project, self.base, source={"kind": "sql", "sql": "SELECT 1 AS n"}, project_path=self.demo_path,
        )
        table_dir = next(self.data.rglob("summarize_by_region"))
        self.assertEqual(len(list(table_dir.glob("*.parquet"))), 2)

        removed = delete_saved_catalog(self.demo_path, "summarize_by_region")
        self.assertTrue(removed["removed_table"])
        self.assertIsNone(removed["removed_version"])
        self.assertEqual(removed["removed_versions"], [2, 1])
        self.assertIsNone(removed["entry"])
        self.assertEqual([item["sql_name"] for item in removed["saved"]], ["sql_result"])
        self.assertFalse(table_dir.exists())
        self.assertEqual([path.name for path in self.data.rglob("*.parquet")], ["v1.parquet"])

        with self.assertRaises(StepError) as caught:
            delete_saved_catalog(self.demo_path, "summarize_by_region")
        self.assertIn("was not found", str(caught.exception))

        # Saving the same name again starts a new table at version 1.
        again = save_catalog_table(
            self.project, self.base, source={"kind": "step", "step_id": "step_summary"},
            project_path=self.demo_path,
        )
        self.assertTrue(again["created"])
        self.assertEqual(again["version"], 1)
        self.assertEqual(again["entry"]["version_count"], 1)

    def test_remove_rejects_bad_input(self):
        save_catalog_table(
            self.project, self.base, source={"kind": "step", "step_id": "step_summary"},
            project_path=self.demo_path,
        )
        for path in ("", None):
            with self.subTest(path=path):
                with self.assertRaises(StepError) as caught:
                    delete_saved_catalog(path, "summarize_by_region")
                self.assertIn("no saved file path", str(caught.exception))
        for key in ("", "../escape", "Bad Name", "x; DROP TABLE t"):
            with self.subTest(key=key):
                with self.assertRaises(StepError) as caught:
                    delete_saved_catalog(self.demo_path, key)
                self.assertIn("Choose a saved catalog table to remove.", str(caught.exception))
        with self.assertRaises(StepError) as caught:
            delete_saved_catalog(self.demo_path, "nope")
        self.assertIn("The saved catalog table 'nope' was not found.", str(caught.exception))
        for bad_version in (0, -1, "x", True):
            with self.subTest(version=bad_version):
                with self.assertRaises(StepError) as caught:
                    delete_saved_catalog(self.demo_path, "summarize_by_region", version=bad_version)  # type: ignore[arg-type]
                self.assertIn("Choose a saved version to remove.", str(caught.exception))
        with self.assertRaises(StepError) as caught:
            delete_saved_catalog(self.demo_path, "summarize_by_region", version=7)
        self.assertIn("Version 7 was not found", str(caught.exception))
        self.assertEqual([item["sql_name"] for item in list_saved_tables(self.demo_path)], ["summarize_by_region"])
        self.assertEqual(len(list(self.data.rglob("*.parquet"))), 1)


class SavedViewsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.data = self.tmp / "data"
        self.env = env_overrides(PYMORPH_DATA_DIR=str(self.data))
        self.env.__enter__()
        self.project = load_project_file(str(DEMO))
        self.base = str(DEMO_BASE)
        self.demo_path = str(DEMO.resolve())
        self.query = 'SELECT region, revenue FROM "summarize_by_region" ORDER BY revenue DESC;'

    def tearDown(self):
        self.env.__exit__(None, None, None)
        self._tmp.cleanup()

    def test_table_view_persists_and_lists_after_reload(self):
        self.assertEqual(list_saved_views(self.demo_path), [])
        saved = save_view(self.demo_path, name="Top regions", sql=self.query)
        self.assertTrue(saved["created"])
        view = saved["view"]
        self.assertEqual(view["sql_name"], "top_regions")
        self.assertEqual(view["name"], "Top regions")
        self.assertEqual(view["kind"], "table")
        self.assertEqual(view["sql"], self.query)
        self.assertEqual(view["chart"], {"x": "", "y": ""})
        self.assertTrue(view["created_at"].endswith("Z"))
        self.assertEqual(saved["views"], [view])

        # The view file is on disk under the app data folder.
        files = list((self.tmp / "data").rglob("views.json"))
        self.assertEqual(len(files), 1)
        raw = json.loads(files[0].read_text(encoding="utf-8"))
        self.assertEqual(raw["project"], self.demo_path)
        self.assertEqual([item["sql_name"] for item in raw["views"]], ["top_regions"])

        # A fresh read (as after a reload) lists the view and the SQL editor payload has it.
        listed = list_saved_views(self.demo_path)
        self.assertEqual([item["sql_name"] for item in listed], ["top_regions"])
        payload = run_catalog_sql(self.project, self.base, sql="", project_path=self.demo_path)
        self.assertEqual([item["sql_name"] for item in payload["views"]], ["top_regions"])

        # The view's query runs again and gives the saved result.
        rerun = run_catalog_sql(self.project, self.base, sql=view["sql"], project_path=self.demo_path)
        self.assertEqual(rerun["columns"], ["region", "revenue"])
        self.assertEqual(rerun["rows"][0][0], "West")
        self.assertEqual(len(rerun["rows"]), 4)

        # Views belong to one project, and a project without a file path has none.
        self.assertEqual(list_saved_views(str(self.tmp / "other.pymorph")), [])
        self.assertEqual(list_saved_views(None), [])
        self.assertEqual(run_catalog_sql(self.project, self.base, sql="", project_path=None)["views"], [])

    def test_chart_view_keeps_columns_and_save_again_updates_in_place(self):
        saved = save_view(
            self.demo_path,
            name="Revenue by region",
            sql=self.query,
            kind="chart",
            chart={"x": "region", "y": "revenue"},
        )
        self.assertTrue(saved["created"])
        self.assertEqual(saved["view"]["kind"], "chart")
        self.assertEqual(saved["view"]["chart"], {"x": "region", "y": "revenue"})
        created_at = saved["view"]["created_at"]

        # Row count charts have an empty y column.
        counted = save_view(
            self.demo_path,
            name="Regions counted",
            sql=self.query,
            kind="chart",
            chart={"x": "region", "y": ""},
        )
        self.assertEqual(counted["view"]["chart"], {"x": "region", "y": ""})
        self.assertEqual(
            [item["sql_name"] for item in counted["views"]], ["regions_counted", "revenue_by_region"]
        )

        # Saving the same name again updates the view and keeps one entry per name.
        updated = save_view(
            self.demo_path,
            name="Revenue by region",
            sql='SELECT region, revenue FROM "summarize_by_region" WHERE revenue > 2000;',
            kind="table",
        )
        self.assertFalse(updated["created"])
        self.assertEqual(updated["view"]["kind"], "table")
        self.assertEqual(updated["view"]["chart"], {"x": "", "y": ""})
        self.assertEqual(updated["view"]["created_at"], created_at)
        self.assertEqual(len(updated["views"]), 2)
        self.assertEqual(
            next(item for item in updated["views"] if item["sql_name"] == "revenue_by_region")["sql"],
            'SELECT region, revenue FROM "summarize_by_region" WHERE revenue > 2000;',
        )

        # A bad kind falls back to a table view.
        fallback = save_view(self.demo_path, name="Odd kind", sql=self.query, kind="pie")
        self.assertEqual(fallback["view"]["kind"], "table")

    def test_save_and_remove_reject_bad_input(self):
        with self.assertRaises(StepError) as ctx:
            save_view(None, name="Top", sql=self.query)
        self.assertIn("Save the project file before you save a view.", str(ctx.exception))
        cases = [
            ({"name": " ", "sql": self.query}, "Enter a name for the view."),
            ({"name": "---", "sql": self.query}, "Enter a name with letters or numbers for the view."),
            ({"name": "Top", "sql": "  "}, "Enter a SQL query"),
            (
                {"name": "Top", "sql": self.query, "kind": "chart", "chart": {"x": "", "y": "revenue"}},
                "Choose a column for the chart X axis.",
            ),
            ({"name": "Top", "sql": self.query, "kind": "chart", "chart": None}, "Choose a column for the chart X axis."),
        ]
        for kwargs, expected in cases:
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(StepError) as ctx:
                    save_view(self.demo_path, **kwargs)
                self.assertIn(expected, str(ctx.exception))
        self.assertEqual(list((self.tmp / "data").rglob("views.json")), [])

        save_view(self.demo_path, name="Top", sql=self.query)
        with self.assertRaises(StepError) as ctx:
            delete_saved_view(None, "top")
        self.assertIn("no saved file path", str(ctx.exception))
        for bad in ("", "Bad Key!"):
            with self.subTest(bad=bad):
                with self.assertRaises(StepError) as ctx:
                    delete_saved_view(self.demo_path, bad)
                self.assertIn("Choose a saved view to remove.", str(ctx.exception))
        with self.assertRaises(StepError) as ctx:
            delete_saved_view(self.demo_path, "missing")
        self.assertIn("The saved view 'missing' was not found.", str(ctx.exception))

    def test_remove_view_keeps_other_views_and_corrupt_file_counts_as_empty(self):
        save_view(self.demo_path, name="Alpha", sql=self.query)
        save_view(self.demo_path, name="Beta", sql=self.query, kind="chart", chart={"x": "region", "y": "revenue"})
        removed = delete_saved_view(self.demo_path, "alpha")
        self.assertEqual(removed["removed"]["sql_name"], "alpha")
        self.assertEqual([item["sql_name"] for item in removed["views"]], ["beta"])
        self.assertEqual([item["sql_name"] for item in list_saved_views(self.demo_path)], ["beta"])

        file = next((self.tmp / "data").rglob("views.json"))
        file.write_text("{not json", encoding="utf-8")
        self.assertEqual(list_saved_views(self.demo_path), [])
        # Bad entries inside a good file are skipped.
        file.write_text(
            json.dumps(
                {
                    "project": self.demo_path,
                    "views": [
                        {"sql_name": "Bad Key", "name": "Bad", "sql": "SELECT 1"},
                        {"sql_name": "empty_sql", "name": "Empty", "sql": " "},
                        {"sql_name": "good", "name": "Good", "kind": "chart", "sql": "SELECT 1", "chart": {"x": "region"}},
                    ],
                }
            ),
            encoding="utf-8",
        )
        views = list_saved_views(self.demo_path)
        self.assertEqual([item["sql_name"] for item in views], ["good"])
        self.assertEqual(views[0]["chart"], {"x": "region", "y": ""})


class CatalogServerTests(server_tests.ServerTestCase):
    def setUp(self):
        super().setUp()
        with env_overrides(PYMORPH_DATA_DIR=str(self.tmp / "data")):
            status, state = self.request("GET", "/api/state")
        self.assertEqual(status, 200)
        self.state = state

    def test_catalog_and_sql_routes(self):
        with env_overrides(PYMORPH_DATA_DIR=str(self.tmp / "data")):
            status, catalog = self.request(
                "POST",
                "/api/catalog",
                {"project": self.state["project"], "project_dir": self.state["project_dir"], "preview_rows": 3},
            )
            self.assertEqual(status, 200)
            self.assertTrue(catalog["ok"])
            self.assertEqual(catalog["table_count"], 8)
            self.assertEqual(catalog["preview_rows"], 3)
            self.assertEqual(len(catalog["entries"][2]["rows"]), 3)

            base = {"project": self.state["project"], "project_dir": self.state["project_dir"]}
            status, listing = self.request("POST", "/api/sql", {**base, "sql": ""})
            self.assertEqual(status, 200)
            self.assertEqual(len(listing["tables"]), 8)

            status, result = self.request(
                "POST",
                "/api/sql",
                {**base, "sql": 'SELECT region, revenue FROM "sort_by_revenue" ORDER BY revenue DESC LIMIT 2'},
            )
            self.assertEqual(status, 200)
            self.assertEqual(result["columns"], ["region", "revenue"])
            self.assertEqual(result["rows"], [["West", 2951.0], ["East", 2876.0]])
            self.assertEqual(result["returned"], 2)

            status, blocked = self.request("POST", "/api/sql", {**base, "sql": 'DELETE FROM "sort_by_revenue"'})
            self.assertEqual(status, 400)
            self.assertIn("The SQL editor only reads data.", blocked["error"])

            status, bad = self.request("POST", "/api/sql", {"sql": "SELECT 1"})
            self.assertEqual(status, 400)
            self.assertIn("project object", bad["error"])

            status, bad_catalog = self.request("POST", "/api/catalog", {"project": "not an object"})
            self.assertEqual(status, 400)
            self.assertIn("project object", bad_catalog["error"])

    def test_catalog_projects_scope_search_and_route(self):
        from unittest import mock

        from pymorph import server as server_module

        with tempfile.TemporaryDirectory() as tmp:
            app_root = Path(tmp)
            projects = app_root / "projects"
            projects.mkdir()
            (projects / "alpha.csv").write_text("region,manager\nWest,Mai\n", encoding="utf-8")
            (projects / "alpha.pymorph").write_text(
                json.dumps(
                    {
                        "name": "Alpha Sales",
                        "steps": [
                            {
                                "id": "load_alpha",
                                "type": "source",
                                "name": "Load alpha",
                                "config": {"path": "alpha.csv", "format": "csv"},
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (projects / "broken.pymorph").write_text("{not valid json", encoding="utf-8")

            with env_overrides(PYMORPH_DATA_DIR=str(self.tmp / "data")), mock.patch.object(
                server_module, "APP_ROOT", app_root
            ):
                status, payload = self.request("POST", "/api/catalog", {"scope": "projects", "preview_rows": 3})
                self.assertEqual(status, 200)
                self.assertEqual(payload["scope"], "projects")
                self.assertEqual(payload["project_count"], 2)
                self.assertEqual(payload["loaded_count"], 1)
                self.assertEqual(payload["failed_count"], 1)
                self.assertEqual(payload["table_count"], 1)
                alpha = next(item for item in payload["projects"] if item["ok"])
                self.assertEqual(alpha["name"], "Alpha Sales")
                self.assertEqual(alpha["path"], "projects/alpha.pymorph")
                self.assertEqual(alpha["entries"][0]["project_path"], "projects/alpha.pymorph")
                self.assertEqual(alpha["entries"][0]["project_name"], "Alpha Sales")
                broken = next(item for item in payload["projects"] if not item["ok"])
                self.assertEqual(broken["path"], "projects/broken.pymorph")
                self.assertIn("Could not load the project", broken["error"])

                status, searched = self.request("POST", "/api/catalog", {"scope": "projects", "search": "manager"})
                self.assertEqual(status, 200)
                self.assertEqual(searched["search"], "manager")
                self.assertEqual(searched["table_count"], 1)
                status, none = self.request("POST", "/api/catalog", {"scope": "projects", "search": "zzz"})
                self.assertEqual(status, 200)
                self.assertEqual(none["table_count"], 0)
                self.assertEqual(none["failed_count"], 1)

            # The current project scope uses the same search field.
            with env_overrides(PYMORPH_DATA_DIR=str(self.tmp / "data")):
                base = {"project": self.state["project"], "project_dir": self.state["project_dir"]}
                status, filtered = self.request("POST", "/api/catalog", {**base, "search": "unit_price"})
                self.assertEqual(status, 200)
                self.assertEqual(filtered["search"], "unit_price")
                self.assertEqual(filtered["table_count"], 4)
                self.assertEqual(filtered["total_table_count"], 8)
                status, bad_scope = self.request("POST", "/api/catalog", {"scope": "weird"})
                self.assertEqual(status, 400)
                self.assertIn("project object", bad_scope["error"])

    def test_catalog_save_route_keeps_versions(self):
        base = {
            "project": self.state["project"],
            "project_dir": self.state["project_dir"],
            "project_path": self.state["path"],
        }
        with env_overrides(PYMORPH_DATA_DIR=str(self.tmp / "data")):
            status, catalog = self.request("POST", "/api/catalog", base)
            self.assertEqual(status, 200)
            self.assertEqual(catalog["saved"], [])
            self.assertEqual(catalog["saved_count"], 0)

            status, first = self.request(
                "POST", "/api/catalog/save", {**base, "source": {"kind": "step", "step_id": "step_summary"}}
            )
            self.assertEqual(status, 200)
            self.assertEqual(first["version"], 1)
            self.assertTrue(first["created"])
            self.assertEqual(first["entry"]["sql_name"], "summarize_by_region")
            self.assertEqual(first["entry"]["row_count"], 4)
            self.assertEqual(len(first["entry"]["rows"]), 4)

            status, second = self.request(
                "POST", "/api/catalog/save", {**base, "source": {"kind": "step", "step_id": "step_summary"}}
            )
            self.assertEqual(status, 200)
            self.assertEqual(second["version"], 2)
            self.assertFalse(second["created"])
            self.assertEqual(second["entry"]["version_count"], 2)

            status, sql_save = self.request(
                "POST",
                "/api/catalog/save",
                {
                    **base,
                    "source": {"kind": "sql", "sql": 'SELECT region, revenue FROM "sort_by_revenue" ORDER BY revenue DESC LIMIT 2'},
                    "name": "Top regions",
                },
            )
            self.assertEqual(status, 200)
            self.assertEqual(sql_save["entry"]["sql_name"], "top_regions")
            self.assertEqual(sql_save["entry"]["rows"], [["West", 2951.0], ["East", 2876.0]])

            status, catalog = self.request("POST", "/api/catalog", base)
            self.assertEqual(status, 200)
            self.assertEqual(catalog["saved_count"], 2)
            saved = {item["sql_name"]: item for item in catalog["saved"]}
            self.assertEqual(saved["summarize_by_region"]["version_count"], 2)
            self.assertEqual(saved["summarize_by_region"]["latest_version"], 2)
            self.assertEqual(saved["top_regions"]["latest_version"], 1)

            status, bad = self.request(
                "POST", "/api/catalog/save", {**base, "source": {"kind": "step", "step_id": "nope"}}
            )
            self.assertEqual(status, 400)
            self.assertIn("not found", bad["error"])
            status, missing = self.request("POST", "/api/catalog/save", base)
            self.assertEqual(status, 400)
            self.assertIn("source object", missing["error"])
            status, bad_project = self.request(
                "POST", "/api/catalog/save", {"project": "x", "source": {"kind": "step", "step_id": "a"}}
            )
            self.assertEqual(status, 400)
            self.assertIn("project object", bad_project["error"])
            status, unsaved = self.request(
                "POST",
                "/api/catalog/save",
                {
                    "project": self.state["project"],
                    "project_dir": self.state["project_dir"],
                    "source": {"kind": "step", "step_id": "step_summary"},
                },
            )
            self.assertEqual(status, 400)
            self.assertIn("Save the project file", unsaved["error"])

    def test_catalog_delete_route_removes_versions_and_tables(self):
        base = {
            "project": self.state["project"],
            "project_dir": self.state["project_dir"],
            "project_path": self.state["path"],
        }
        with env_overrides(PYMORPH_DATA_DIR=str(self.tmp / "data")):
            for _ in range(2):
                status, saved = self.request(
                    "POST", "/api/catalog/save", {**base, "source": {"kind": "step", "step_id": "step_summary"}}
                )
                self.assertEqual(status, 200)
            self.assertEqual(saved["version"], 2)

            status, removed = self.request(
                "POST", "/api/catalog/delete", {**base, "sql_name": "summarize_by_region", "version": 1}
            )
            self.assertEqual(status, 200)
            self.assertFalse(removed["removed_table"])
            self.assertEqual(removed["removed_version"], 1)
            self.assertEqual(removed["removed_versions"], [1])
            self.assertEqual(removed["entry"]["version_count"], 1)
            self.assertEqual(removed["entry"]["latest_version"], 2)
            self.assertEqual([item["sql_name"] for item in removed["saved"]], ["summarize_by_region"])

            status, removed = self.request(
                "POST", "/api/catalog/delete", {**base, "sql_name": "summarize_by_region"}
            )
            self.assertEqual(status, 200)
            self.assertTrue(removed["removed_table"])
            self.assertIsNone(removed["removed_version"])
            self.assertEqual(removed["removed_versions"], [2])
            self.assertIsNone(removed["entry"])
            self.assertEqual(removed["saved"], [])

            status, catalog = self.request("POST", "/api/catalog", base)
            self.assertEqual(status, 200)
            self.assertEqual(catalog["saved"], [])
            self.assertEqual(catalog["saved_count"], 0)
            self.assertEqual(list((self.tmp / "data").rglob("*.parquet")), [])

            status, missing = self.request(
                "POST", "/api/catalog/delete", {**base, "sql_name": "summarize_by_region"}
            )
            self.assertEqual(status, 400)
            self.assertIn("was not found", missing["error"])
            for bad_version in ("abc", 0, True):
                with self.subTest(version=bad_version):
                    status, bad = self.request(
                        "POST",
                        "/api/catalog/delete",
                        {**base, "sql_name": "summarize_by_region", "version": bad_version},
                    )
                    self.assertEqual(status, 400)
                    self.assertIn("whole number", bad["error"])
            status, no_name = self.request("POST", "/api/catalog/delete", base)
            self.assertEqual(status, 400)
            self.assertIn("Choose a saved catalog table to remove.", no_name["error"])
            status, unsaved = self.request(
                "POST",
                "/api/catalog/delete",
                {
                    "project": self.state["project"],
                    "project_dir": self.state["project_dir"],
                    "sql_name": "summarize_by_region",
                },
            )
            self.assertEqual(status, 400)
            self.assertIn("no saved file path", unsaved["error"])
            status, bad_project = self.request(
                "POST", "/api/catalog/delete", {"project": "x", "sql_name": "summarize_by_region"}
            )
            self.assertEqual(status, 400)
            self.assertIn("project object", bad_project["error"])


    def test_views_routes_save_list_and_delete(self):
        base = {
            "project": self.state["project"],
            "project_dir": self.state["project_dir"],
            "project_path": self.state["path"],
        }
        query = 'SELECT region, revenue FROM "summarize_by_region" ORDER BY revenue DESC;'
        with env_overrides(PYMORPH_DATA_DIR=str(self.tmp / "data")):
            status, empty = self.request("POST", "/api/sql", {**base, "sql": ""})
            self.assertEqual(status, 200)
            self.assertEqual(empty["views"], [])

            status, saved = self.request(
                "POST",
                "/api/views/save",
                {**base, "name": "Top regions", "sql": query, "kind": "chart", "chart": {"x": "region", "y": "revenue"}},
            )
            self.assertEqual(status, 200)
            self.assertTrue(saved["created"])
            self.assertEqual(saved["view"]["sql_name"], "top_regions")
            self.assertEqual(saved["view"]["kind"], "chart")
            self.assertEqual(saved["view"]["chart"], {"x": "region", "y": "revenue"})
            self.assertEqual(len(list((self.tmp / "data").rglob("views.json"))), 1)

            status, listed = self.request("POST", "/api/sql", {**base, "sql": ""})
            self.assertEqual(status, 200)
            self.assertEqual([item["sql_name"] for item in listed["views"]], ["top_regions"])

            status, updated = self.request(
                "POST", "/api/views/save", {**base, "name": "Top regions", "sql": query, "kind": "table"}
            )
            self.assertEqual(status, 200)
            self.assertFalse(updated["created"])
            self.assertEqual(updated["view"]["kind"], "table")
            self.assertEqual(len(updated["views"]), 1)

            status, removed = self.request("POST", "/api/views/delete", {**base, "sql_name": "top_regions"})
            self.assertEqual(status, 200)
            self.assertEqual(removed["removed"]["sql_name"], "top_regions")
            self.assertEqual(removed["views"], [])

            status, missing = self.request("POST", "/api/views/delete", {**base, "sql_name": "top_regions"})
            self.assertEqual(status, 400)
            self.assertIn("was not found", missing["error"])

            status, unsaved = self.request(
                "POST",
                "/api/views/save",
                {"project": self.state["project"], "project_dir": self.state["project_dir"], "name": "Top", "sql": query},
            )
            self.assertEqual(status, 400)
            self.assertIn("Save the project file before you save a view.", unsaved["error"])

            status, no_name = self.request("POST", "/api/views/save", {**base, "name": "", "sql": query})
            self.assertEqual(status, 400)
            self.assertIn("Enter a name for the view.", no_name["error"])

            status, no_sql = self.request("POST", "/api/views/save", {**base, "name": "Top", "sql": 5})
            self.assertEqual(status, 400)
            self.assertIn("Enter a SQL query", no_sql["error"])

            status, no_x = self.request(
                "POST", "/api/views/save", {**base, "name": "Top", "sql": query, "kind": "chart", "chart": {}}
            )
            self.assertEqual(status, 400)
            self.assertIn("Choose a column for the chart X axis.", no_x["error"])

            status, bad_delete = self.request("POST", "/api/views/delete", base)
            self.assertEqual(status, 400)
            self.assertIn("Choose a saved view to remove.", bad_delete["error"])


class LicenseAndDocsTests(unittest.TestCase):
    def test_mit_license_file_and_metadata(self):
        self.assertTrue(LICENSE.is_file(), "LICENSE file is missing")
        text = LICENSE.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("MIT License"))
        self.assertIn("Copyright (c) 2026", text)
        self.assertIn("Permission is hereby granted, free of charge", text)
        self.assertIn("THE SOFTWARE IS PROVIDED \"AS IS\"", text)

        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('license = {text = "MIT"}', pyproject)
        self.assertIn("License :: OSI Approved :: MIT License", pyproject)
        self.assertIn('"share/pymorph" = ["CHANGELOG.md", "LICENSE"]', pyproject)
        spec = (ROOT / "packaging" / "pymorph.spec").read_text(encoding="utf-8")
        self.assertIn('(str(ROOT / "LICENSE"), ".")', spec)

    def test_docs_cover_license_catalog_and_sql_editor(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        roadmap = (ROOT / "ROADMAP.md").read_text(encoding="utf-8")
        tutorial = (ROOT / "tutorial" / "PyMorph-Studio-Tutorial.md").read_text(encoding="utf-8")

        self.assertIn("## License", readme)
        self.assertIn("MIT License", readme)
        self.assertIn("[LICENSE](LICENSE)", readme)
        for phrase in (
            "Data catalog",
            "SQL editor",
            "Catalog",
            "Query in SQL editor",
            "500 rows",
            "Save to catalog",
            "Save result as",
            ".pymorph_data/catalog",
            "Saved tables stay",
            "Remove version",
            "Remove saved table",
            "confirm",
            "Copy CSV",
            "Use as SQL step",
            "Recent",
            "Saved projects (projects/)",
            "Scope",
            "Search",
            "Save view",
            "Bar chart",
            "Remove view",
            ".pymorph_data/views",
        ):
            self.assertIn(phrase, readme, f"README is missing: {phrase}")
        for phrase in (
            "MIT License",
            "**Data catalog.**",
            "**SQL editor.**",
            "**Saved catalog tables and versions.**",
            "**Remove saved catalog tables and versions.**",
            "**SQL editor extras.**",
            "used_tables",
            "step_query",
            "**Catalog across projects and search.**",
            "failed_count",
            "**SQL editor views and charts.**",
            "POST /api/views/save",
            "POST /api/views/delete",
            ".pymorph_data/views",
            "POST /api/catalog",
            "POST /api/catalog/save",
            "POST /api/catalog/delete",
            "POST /api/sql",
        ):
            self.assertIn(phrase, changelog, f"CHANGELOG is missing: {phrase}")
        for phrase in (
            "Flowfile-inspired features",
            "MIT License",
            "Preview data at every step",
            "Data catalog",
            "SQL editor",
            "How to work the next parts in",
            "Saved catalog tables and versions",
            "Done when",
            "POST /api/catalog/save",
            "POST /api/catalog/delete",
            "SQL editor extras",
            "used_tables",
            "Catalog across projects and search",
            "Saved projects (projects/)",
            "SQL editor views and charts",
            "Save view",
            "Bar chart",
            "POST /api/views/save",
            "POST /api/views/delete",
        ):
            self.assertIn(phrase, roadmap, f"ROADMAP is missing: {phrase}")
        for phrase in (
            "## 44. Data catalog and SQL editor",
            "Preview data at every step",
            "Query project tables in the SQL editor",
            "Query in SQL editor",
            "### Save catalog tables and versions",
            "Save to catalog",
            "Save result as",
            "Remove version",
            "Remove saved table",
            "MIT License",
            "summarize_by_region",
            "LIMIT 100",
            "Copy CSV",
            "Use as SQL step",
            "Recent",
            "### Catalog across projects and search",
            "Saved projects (projects/)",
            "### Save SQL editor views and charts",
            "Save view",
            "Bar chart",
            "Remove view",
            ".pymorph_data/views",
        ):
            self.assertIn(phrase, tutorial, f"Tutorial is missing: {phrase}")


if __name__ == "__main__":
    unittest.main()
