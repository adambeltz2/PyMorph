"""Tests for the data catalog, the SQL editor, and the MIT license."""

from __future__ import annotations

import tempfile
import textwrap
import unittest
from pathlib import Path

from pymorph.catalog import build_catalog, run_catalog_sql, sql_table_names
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
        for phrase in ("Data catalog", "SQL editor", "Catalog", "Query in SQL editor", "500 rows"):
            self.assertIn(phrase, readme, f"README is missing: {phrase}")
        for phrase in ("MIT License", "**Data catalog.**", "**SQL editor.**", "POST /api/catalog", "POST /api/sql"):
            self.assertIn(phrase, changelog, f"CHANGELOG is missing: {phrase}")
        for phrase in (
            "Flowfile-inspired features",
            "MIT License",
            "Preview data at every step",
            "Data catalog",
            "SQL editor",
            "How to work the next parts in",
            "Saved catalog tables and versions",
        ):
            self.assertIn(phrase, roadmap, f"ROADMAP is missing: {phrase}")
        for phrase in (
            "## 44. Data catalog and SQL editor",
            "Preview data at every step",
            "Query project tables in the SQL editor",
            "Query in SQL editor",
            "MIT License",
            "summarize_by_region",
            "LIMIT 100",
        ):
            self.assertIn(phrase, tutorial, f"Tutorial is missing: {phrase}")


if __name__ == "__main__":
    unittest.main()
