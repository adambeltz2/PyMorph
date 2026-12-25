"""Tests for the tutorial projects in examples/tutorials and their how-to guide."""

from __future__ import annotations

import contextlib
import csv
import io
import json
import re
import shutil
import sqlite3
import tempfile
import threading
import types
import unittest
from pathlib import Path

from pymorph.cli import main as cli_main
from pymorph.projects import load_project_file
from pymorph.runner import run_project
from pymorph.steps import STEP_TYPES
from tests.support import ROOT, env_overrides

TUTORIALS = ROOT / "examples" / "tutorials"
GUIDE = ROOT / "tutorial" / "Tutorial-Projects.md"
MAIN_TUTORIAL = ROOT / "tutorial" / "PyMorph-Studio-Tutorial.md"
GENERATOR = ROOT / "tutorial_build" / "build_tutorial_projects.py"

PROJECTS = {
    "01": "01_sales_report.pymorph",
    "02": "02_clean_and_check.pymorph",
    "03": "03_parameters_and_pivot.pymorph",
    "04": "04_batches_sql_parquet.pymorph",
    "05": "05_files_formats_sqlite.pymorph",
    "06": "06_incremental_topn.pymorph",
    "07": "07_api_load_send.pymorph",
    "08": "08_text_dates_ranking.pymorph",
}

EXPECTED_ROW_COUNTS = {
    "01": [4, 40, 40, 24, 24, 4, 4, 4, 4, 4],
    "02": [30, 30, 30, 30, 30, 30, 28, 8, 8, 8],
    "03": [40, 10, 10, 6, 24, 9, 9, 9, 9, 9],
    "04": [4, 12, 12, 24, 20, 20, 4, 4, 4, 4, 4, 4, 4, 4],
    "05": [4, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6],
    "06": [9, 8, 8, 4, 4, 4, 4],
    "07": [12, 8, 8, 4, 4, 4, 4, 4],
    "08": [12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12],
}

EXPECTED_FINAL_ROWS = {
    "01": [
        ["West", "Mei Tanaka", 6, 14, 2951.0],
        ["East", "Priya Nair", 6, 14, 2876.0],
        ["South", "Diego Alvarez", 6, 13, 1742.0],
        ["North", "Amara Okafor", 6, 9, 1565.0],
    ],
    "02": [
        ["ORD-2003", "03/03/2026", "North", "Drift", "Office Chair", "Cancelled", 4, 219.5, 878.0],
        ["ORD-2008", "08/02/2026", "South", "Cedar", "Standing Desk", "Refunded", 2, 389, 778],
        ["ORD-2009", "09/03/2026", "South", "Drift", "Office Chair", "Paid", 4, 219.5, 878.0],
        ["ORD-2015", "15/03/2026", "East", "Drift", "Office Chair", "Cancelled", 3, 219.5, 658.5],
        ["ORD-2017", "17/02/2026", "East", "Nook", "Storage Cabinet", "Paid", 3, 156, 468],
        ["ORD-2026", "26/02/2026", "West", "Cedar", "Standing Desk", "Pending", 3, 389, 1167],
        ["ORD-2027", "27/03/2026", "West", "Drift", "Office Chair", "Cancelled", 4, 219.5, 878.0],
        ["ORD-2005", "05/02/2026", "North", "Nook", "Storage Cabinet", "Paid", 3, 156, 468],
    ],
    "04": [
        ["South", "Diego Alvarez", 4, 10, 1355.5],
        ["East", "Priya Nair", 3, 6, 672.0],
        ["North", "Amara Okafor", 3, 4, 559.0],
        ["West", "Mei Tanaka", 3, 4, 559.0],
    ],
    "05": [
        ["C-01", "Northwind Retail", "North", "Amara Okafor", "Gold", 50000, 50.0],
        ["C-02", "Summit Supply", "North", "Amara Okafor", "Standard", 20000, 20.0],
        ["C-03", "Harbor Goods", "South", "Diego Alvarez", "Standard", 35000, 35.0],
        ["C-04", "Pine & Co", "East", "Priya Nair", "Gold", 60000, 60.0],
        ["C-05", "Metro Mart", "East", "Priya Nair", "Gold", 45000, 45.0],
        ["C-06", "Canyon Traders", "West", "Mei Tanaka", "Standard", 25000, 25.0],
    ],
    "07": [
        ["West", 828.0, 2],
        ["East", 500, 2],
        ["North", 485, 2],
        ["South", 460, 2],
    ],
}

BANNED_BRAND = re.compile(r"easy[\s_-]*morph", re.IGNORECASE)


def copy_tutorials(destination: Path) -> Path:
    target = destination / "tutorials"
    shutil.copytree(
        TUTORIALS,
        target,
        ignore=shutil.ignore_patterns("exports", "__pycache__", "*.pyc", ".pymorph_state.json"),
    )
    return target


def run_tutorial(root: Path, key: str, *, exports: bool, params: dict[str, str] | None = None) -> dict:
    path = root / PROJECTS[key]
    project = load_project_file(str(path))
    return run_project(
        project,
        str(root),
        execute_exports=exports,
        preview_limit=250,
        project_path=str(path),
        params=params,
    )


class TutorialProjectsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # Start the local tutorial API for project 07 without writing a bytecode cache.
        source = (TUTORIALS / "mock_api.py").read_text(encoding="utf-8")
        cls.mock_api = types.ModuleType("tutorial_mock_api")
        exec(compile(source, str(TUTORIALS / "mock_api.py"), "exec"), cls.mock_api.__dict__)
        try:
            cls.api_server = cls.mock_api.make_server(port=8765)
        except OSError as exc:
            raise unittest.SkipTest(f"Port 8765 is busy ({exc}). Stop any running mock_api.py and rerun the tests.") from None
        cls.api_thread = threading.Thread(target=cls.api_server.serve_forever, daemon=True)
        cls.api_thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.api_server.shutdown()
        cls.api_thread.join(timeout=5)
        cls.api_server.server_close()

    def test_expected_projects_exist_and_cover_every_step_type(self):
        for key, filename in PROJECTS.items():
            path = TUTORIALS / filename
            self.assertTrue(path.is_file(), f"Missing tutorial project {filename}")
            project = load_project_file(str(path))
            self.assertTrue(project["name"].startswith(f"Tutorial {key}"), project["name"])
            self.assertTrue(project["description"].strip(), f"{filename} has no description")
            self.assertTrue(project["steps"], f"{filename} has no steps")
        used_types: set[str] = set()
        for filename in PROJECTS.values():
            project = load_project_file(str(TUTORIALS / filename))
            used_types.update(step["type"] for step in project["steps"])
        self.assertEqual(used_types, set(STEP_TYPES), "Tutorial projects must use every step type")
        self.assertTrue((TUTORIALS / "mock_api.py").is_file())
        self.assertTrue((TUTORIALS / "data" / "tutorial.sqlite").is_file())
        self.assertTrue((TUTORIALS / "data" / "tutorial_output.sqlite").is_file())
        self.assertTrue((TUTORIALS / "data" / "messy_orders.xlsx").is_file())
        self.assertTrue((TUTORIALS / "data" / "regions.parquet").is_file())
        self.assertTrue(GENERATOR.is_file(), "The tutorial project generator is missing")

    def test_preview_all_projects_without_side_effects(self):
        with tempfile.TemporaryDirectory() as folder:
            root = copy_tutorials(Path(folder))
            for key, filename in PROJECTS.items():
                with self.subTest(project=filename):
                    result = run_tutorial(root, key, exports=False)
                    self.assertTrue(result["ok"], f"{filename} preview failed: {[r['error'] for r in result['results'] if r.get('error')]}")
                    self.assertEqual(result["error_count"], 0)
                    self.assertEqual([r["row_count"] for r in result["results"]], EXPECTED_ROW_COUNTS[key], f"{filename} row counts changed")
                    self.assertEqual([r["status"] for r in result["results"]], ["ok"] * len(EXPECTED_ROW_COUNTS[key]))
                    self.assertEqual(result["executed_exports"], False)
                    for step in result["results"]:
                        if step["type"] == "export":
                            self.assertFalse(step.get("export_written"), f"{filename} preview wrote {step['name']}")
                    if key in EXPECTED_FINAL_ROWS:
                        self.assertEqual(result["results"][-1]["rows"], EXPECTED_FINAL_ROWS[key], f"{filename} final rows changed")
            self.assertFalse((root / "exports").exists(), "Preview must not create an export folder")
            self.assertFalse((root / ".pymorph_state.json").exists(), "Preview must not write incremental state")
            connection = sqlite3.connect(root / "data" / "tutorial_output.sqlite")
            try:
                old_rows = connection.execute("SELECT customer_id FROM customer_report").fetchall()
            finally:
                connection.close()
            self.assertEqual(old_rows, [("C-00",)], "Preview must not change the tutorial output database")

    def test_preview_details_for_each_project(self):
        with tempfile.TemporaryDirectory() as folder:
            root = copy_tutorials(Path(folder))

            one = run_tutorial(root, "01", exports=False)
            self.assertEqual(one["results"][-1]["columns"], ["region", "manager_name", "orders", "units_sold", "revenue"])

            two = run_tutorial(root, "02", exports=False)
            self.assertEqual(two["results"][1]["columns"][3:6], ["product_1", "product_2", "product_3"])
            two_project = load_project_file(str(root / PROJECTS["02"]))
            self.assertEqual(two_project["steps"][2]["config"]["target"], "product_name")
            self.assertEqual([r["row_count"] for r in two["results"][6:9]], [28, 8, 8])
            self.assertEqual(two["results"][8]["status"], "ok")

            three = run_tutorial(root, "03", exports=False)
            self.assertEqual(three["results"][3]["columns"], ["product", "Paid", "Cancelled", "Refunded", "Pending"])
            self.assertEqual(three["results"][4]["columns"], ["product", "status", "revenue"])
            self.assertEqual(three["results"][9]["warnings"], ["The file will be written when you press Run."])

            four = run_tutorial(root, "04", exports=False)
            self.assertEqual(four["results"][6]["columns"], ["region", "orders", "units_sold", "revenue"])
            self.assertEqual(four["results"][7]["columns"], ["region", "orders", "units_sold", "revenue", "manager", "target"])
            self.assertEqual(four["results"][-1]["warnings"], ["The folder will be written when you press Run."])

            five = run_tutorial(root, "05", exports=False)
            self.assertEqual(five["results"][0]["columns"], ["code", "manager", "target"])
            self.assertEqual(five["results"][2]["columns"], ["customer_id", "name", "region.code", "contact"])
            self.assertEqual(five["results"][-1]["columns"], ["customer_id", "name", "region", "manager", "tier", "credit_limit", "credit_limit_k"])
            self.assertIn("Preview does not change the database. Press Run to replace table customer_report.", five["results"][-1]["warnings"])

            six = run_tutorial(root, "06", exports=False)
            self.assertEqual(six["results"][0]["warnings"], ["Incremental load kept 9 of 17 rows newer than 2026-03-05 in column 'updated_at'."])
            self.assertEqual(six["results"][1]["row_count"], 8)
            self.assertEqual(six["results"][3]["row_count"], 4)

            seven = run_tutorial(root, "07", exports=False)
            self.assertEqual(seven["results"][0]["row_count"], 12)
            self.assertEqual(seven["results"][3]["columns"], ["region", "revenue", "orders"])
            self.assertIn("Preview does not send the table. Press Run to send 4 rows to http://127.0.0.1:8765/received.", seven["results"][6]["warnings"])

    def test_run_all_projects_writes_expected_exports(self):
        with tempfile.TemporaryDirectory() as folder:
            root = copy_tutorials(Path(folder))
            self.mock_api.RECEIVED.clear()

            # 01: CSV export
            one = run_tutorial(root, "01", exports=True)
            self.assertTrue(one["ok"], [r["error"] for r in one["results"] if r.get("error")])
            self.assertEqual(one["exported"], [{"step_id": "t01_export", "path": "exports/01_region_summary.csv", "rows": 4}])
            text = (root / "exports" / "01_region_summary.csv").read_text(encoding="utf-8-sig").replace("\r\n", "\n")
            self.assertEqual(
                text.splitlines(),
                [
                    "region,manager_name,orders,units_sold,revenue",
                    "West,Mei Tanaka,6,14,2951",
                    "East,Priya Nair,6,14,2876",
                    "South,Diego Alvarez,6,13,1742",
                    "North,Amara Okafor,6,9,1565",
                ],
            )

            # 02: cleaned top orders
            two = run_tutorial(root, "02", exports=True)
            self.assertTrue(two["ok"], [r["error"] for r in two["results"] if r.get("error")])
            self.assertEqual(two["exported"], [{"step_id": "t02_export", "path": "exports/02_top_orders.csv", "rows": 8}])
            with open(root / "exports" / "02_top_orders.csv", encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.reader(handle))
            self.assertEqual(len(rows), 9)
            self.assertEqual(rows[0], ["order_id", "order_date", "region", "category", "product", "status", "units", "unit_price", "revenue"])
            self.assertEqual(rows[1], ["ORD-2003", "03/03/2026", "North", "Drift", "Office Chair", "Cancelled", "4", "219.5", "878"])

            # 03: default parameters write West_product_status.csv
            three = run_tutorial(root, "03", exports=True)
            self.assertTrue(three["ok"], [r["error"] for r in three["results"] if r.get("error")])
            self.assertEqual(three["exported"], [{"step_id": "t03_export", "path": "exports/West_product_status.csv", "rows": 9}])
            self.assertTrue((root / "exports" / "West_product_status.csv").is_file())

            # 04: CSV, Parquet, and a Parquet folder split by region
            four = run_tutorial(root, "04", exports=True)
            self.assertTrue(four["ok"], [r["error"] for r in four["results"] if r.get("error")])
            self.assertEqual(
                [(item["path"], item["rows"]) for item in four["exported"]],
                [("exports/04_paid_by_region.csv", 4), ("exports/04_paid_by_region.parquet", 4), ("exports/04_by_region", 4)],
            )
            import pyarrow.parquet as pq

            parquet_table = pq.read_table(root / "exports" / "04_paid_by_region.parquet")
            self.assertEqual(parquet_table.num_rows, 4)
            self.assertEqual(parquet_table.column_names, ["region", "manager", "orders", "units_sold", "revenue"])
            for region in ("South", "East", "North", "West"):
                self.assertTrue((root / "exports" / "04_by_region" / f"region={region}" / "part-0001.parquet").is_file(), region)
            folder_table = pq.read_table(root / "exports" / "04_by_region")
            self.assertEqual(folder_table.num_rows, 4)
            self.assertIn("region", folder_table.column_names)

            # 05: Excel, JSON, TSV files and the SQLite table
            five = run_tutorial(root, "05", exports=True)
            self.assertTrue(five["ok"], [r["error"] for r in five["results"] if r.get("error")])
            self.assertEqual(
                [(item.get("path") or item.get("target"), item["rows"]) for item in five["exported"]],
                [("exports/05_customers.xlsx", 6), ("exports/05_customers.json", 6), ("exports/05_customers.tsv", 6), ("customer_report", 6)],
            )
            self.assertTrue((root / "exports" / "05_customers.xlsx").is_file())
            self.assertTrue((root / "exports" / "05_customers.tsv").is_file())
            json_rows = json.loads((root / "exports" / "05_customers.json").read_text(encoding="utf-8"))
            self.assertEqual(len(json_rows), 6)
            self.assertEqual(json_rows[0], {
                "customer_id": "C-01", "name": "Northwind Retail", "region": "North", "manager": "Amara Okafor",
                "tier": "Gold", "credit_limit": 50000, "credit_limit_k": 50.0,
            })
            tsv_lines = (root / "exports" / "05_customers.tsv").read_text(encoding="utf-8-sig").splitlines()
            self.assertEqual(len(tsv_lines), 7)
            self.assertIn("\t", tsv_lines[0])
            connection = sqlite3.connect(root / "data" / "tutorial_output.sqlite")
            try:
                table_rows = connection.execute("SELECT customer_id, region, tier FROM customer_report ORDER BY customer_id").fetchall()
            finally:
                connection.close()
            self.assertEqual(len(table_rows), 6)
            self.assertEqual(table_rows[0], ("C-01", "North", "Gold"))
            self.assertNotIn("C-00", [row[0] for row in table_rows])

            # 06: incremental export and saved watermark
            six = run_tutorial(root, "06", exports=True)
            self.assertTrue(six["ok"], [r["error"] for r in six["results"] if r.get("error")])
            self.assertEqual(six["exported"], [{"step_id": "t06_export", "path": "exports/06_new_orders_top.csv", "rows": 4}])
            state_file = root / ".pymorph_state.json"
            self.assertTrue(state_file.is_file(), "A successful Run must save the incremental watermark")
            state = json.loads(state_file.read_text(encoding="utf-8"))
            self.assertEqual(len(state), 1)
            key, entry = next(iter(state.items()))
            self.assertTrue(key.endswith("06_incremental_topn.pymorph::t06_source"), key)
            self.assertEqual((entry["column"], entry["value"]), ("updated_at", "2026-03-15"))
            with open(root / "exports" / "06_new_orders_top.csv", encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.reader(handle))
            self.assertEqual(len(rows), 5)
            self.assertEqual([rows[1][2], rows[2][2], rows[3][2], rows[4][2]], ["ORD-3009", "ORD-3014", "ORD-3005", "ORD-3011"])

            # 07: mock API receives the 4 summary rows and a CSV is written
            seven = run_tutorial(root, "07", exports=True)
            self.assertTrue(seven["ok"], [r["error"] for r in seven["results"] if r.get("error")])
            self.assertEqual(
                [(item.get("path") or item.get("target"), item["rows"]) for item in seven["exported"]],
                [("http://127.0.0.1:8765/received", 4), ("exports/07_api_summary.csv", 4)],
            )
            self.assertTrue(self.mock_api.RECEIVED, "The mock API did not receive a batch")
            batch = self.mock_api.RECEIVED[-1]
            self.assertEqual(batch["count"], 4)
            self.assertEqual([row["region"] for row in batch["rows"]], ["West", "East", "North", "South"])
            self.assertEqual([row["revenue"] for row in batch["rows"]], [828.0, 500, 485, 460])

    def test_project_03_parameter_override_changes_rows_and_export_name(self):
        with tempfile.TemporaryDirectory() as folder:
            root = copy_tutorials(Path(folder))
            result = run_tutorial(root, "03", exports=True, params={"region": "East", "min_units": "2"})
            self.assertTrue(result["ok"], [r["error"] for r in result["results"] if r.get("error")])
            self.assertEqual(result["results"][1]["row_count"], 7)
            self.assertEqual(result["results"][4]["row_count"], 16)
            self.assertEqual(result["results"][5]["row_count"], 6)
            self.assertEqual(result["exported"], [{"step_id": "t03_export", "path": "exports/East_product_status.csv", "rows": 6}])
            self.assertTrue((root / "exports" / "East_product_status.csv").is_file())
            self.assertFalse((root / "exports" / "West_product_status.csv").exists())
            self.assertEqual(result["results"][-1]["rows"][:2], [
                ["Cedar Standing Desk", "Paid", 1945.0],
                ["Nook Storage Cabinet", "Pending", 780.0],
            ])

    def test_project_03_high_min_units_shows_clear_unpivot_error(self):
        with tempfile.TemporaryDirectory() as folder:
            root = copy_tutorials(Path(folder))
            result = run_tutorial(root, "03", exports=False, params={"region": "West", "min_units": "5"})
            self.assertFalse(result["ok"])
            unpivot = result["results"][4]
            self.assertEqual(unpivot["type"], "unpivot")
            self.assertEqual(unpivot["status"], "error")
            self.assertIn("not found", unpivot["error"])
            self.assertIn("column", unpivot["error"].lower())

    def test_project_06_saved_watermark_blocks_empty_rerun_and_reset_restores_it(self):
        with tempfile.TemporaryDirectory() as folder:
            root = copy_tutorials(Path(folder))
            first = run_tutorial(root, "06", exports=False)
            self.assertTrue(first["ok"])
            self.assertFalse((root / ".pymorph_state.json").exists())
            run = run_tutorial(root, "06", exports=True)
            self.assertTrue(run["ok"])
            state_file = root / ".pymorph_state.json"
            self.assertTrue(state_file.is_file())
            second = run_tutorial(root, "06", exports=False)
            self.assertFalse(second["ok"])
            self.assertEqual(second["results"][0]["row_count"], 0)
            self.assertEqual(second["results"][0]["warnings"], ["Incremental load kept 0 of 17 rows newer than 2026-03-15 in column 'updated_at'."])
            check = second["results"][4]
            self.assertEqual(check["type"], "check")
            self.assertEqual(check["status"], "error")
            self.assertTrue(check["error"].startswith("Check failed:"), check["error"])
            self.assertEqual(second["results"][-1]["status"], "error")
            state_file.unlink()
            third = run_tutorial(root, "06", exports=False)
            self.assertTrue(third["ok"])
            self.assertEqual(third["results"][0]["row_count"], 9)

    def test_tutorial_project_runs_from_the_command_line(self):
        with tempfile.TemporaryDirectory() as folder:
            root = copy_tutorials(Path(folder))
            data_dir = Path(folder) / "data"
            out, err = io.StringIO(), io.StringIO()
            with env_overrides(PYMORPH_DATA_DIR=str(data_dir)):
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = cli_main(["run", str(root / PROJECTS["01"]), "--no-history"])
            self.assertEqual(code, 0, err.getvalue())
            text = out.getvalue()
            self.assertIn("Done: 10 steps OK, 0 errors, 1 export.", text)
            self.assertTrue((root / "exports" / "01_region_summary.csv").is_file())
            self.assertFalse((data_dir / "runs.json").exists(), "--no-history must not record a run")

            out, err = io.StringIO(), io.StringIO()
            with env_overrides(PYMORPH_DATA_DIR=str(data_dir)):
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = cli_main(["run", str(root / PROJECTS["03"]), "--param", "region=East", "--param", "min_units=2"])
            self.assertEqual(code, 0, err.getvalue())
            self.assertTrue((root / "exports" / "East_product_status.csv").is_file())
            self.assertTrue((data_dir / "runs.json").is_file())
            history = json.loads((data_dir / "runs.json").read_text(encoding="utf-8"))
            entry = next(iter(history.values()))[0]
            self.assertEqual(entry["params"], {"region": "East", "min_units": "2"})
            self.assertEqual(entry["trigger"], "cli")

    def test_guide_and_main_tutorial_review_every_feature(self):
        self.assertTrue(GUIDE.is_file(), "tutorial/Tutorial-Projects.md is missing")
        guide = GUIDE.read_text(encoding="utf-8")
        tutorial = MAIN_TUTORIAL.read_text(encoding="utf-8")
        for key, filename in PROJECTS.items():
            self.assertIn(filename, guide, f"The guide does not mention {filename}")
            self.assertIn(f"## Project {key} - ", guide, f"The guide has no section for project {key}")
            self.assertIn(filename, tutorial, f"The main tutorial does not mention {filename}")
        self.assertIn("## 37. Tutorial projects: practice each feature", tutorial)
        self.assertIn("## Feature-by-feature how-to review", guide)
        for phrase in (
            "Feature | How to use it | Review it",
            "Load a file", "Load from database", "Load from API", "Filter rows", "Choose columns",
            "Clean text", "Extract with regex", "Date math", "Fill empty values", "Rank rows", "Running total",
            "Rename columns", "Add or edit a column", "SQL query", "Sort rows", "Summarize rows",
            "Pivot columns", "Unpivot columns", "Split column", "Merge columns", "Format dates",
            "Top N rows", "Check data", "Join two tables", "Append rows", "Remove duplicate rows",
            "Export a file", "Export to database", "Send to API",
            "Project parameters", "Run history", "Schedule while the app is open", "Always-on schedule",
            "Incremental loads", "CSV and TSV preview cap", "Parquet and DuckDB preview cap",
            "Column summary and preview rows", "Undo and redo", "Copy, paste, drag", "`.env` secrets",
            "Command line", "Install and start scripts", "Regression checks", "Troubleshooting the tutorial projects",
            "Plugin step", "Daily and weekly schedules", "Secrets key store", "Project bundles",
            "Update or insert rows", "Fuzzy dedupe", "Backup Compare", "Workflow docs export",
            "Canvas zoom and multi-select", "High contrast", "Release workflow", "Live database CI",
        ):
            self.assertIn(phrase, guide, f"The how-to guide does not cover: {phrase}")
        self.assertIn("Tutorial-Projects.md", tutorial)
        for step_type in STEP_TYPES:
            label = {
                "source": "Load a file", "database": "Load from database", "api": "Load from API",
                "filter": "Filter rows", "select": "Choose columns", "rename": "Rename columns",
                "derive": "Add or edit a column", "sql": "SQL query", "sort": "Sort rows",
                "aggregate": "Summarize rows", "pivot": "Pivot columns", "unpivot": "Unpivot columns",
                "split": "Split column", "merge": "Merge columns", "date": "Format dates",
                "top_n": "Top N rows", "check": "Check data", "join": "Join two tables",
                "union": "Append rows", "dedupe": "Remove duplicate rows", "export": "Export a file",
                "db_export": "Export to database", "api_export": "Send to API",
                "date_math": "Date math", "regex_extract": "Extract with regex",
                "fill_empty": "Fill empty values", "rank": "Rank rows",
                "running_total": "Running total", "clean_text": "Clean text",
                "plugin": "Plugin step",
            }[step_type]
            self.assertIn(label, guide, f"The guide does not review step type {step_type} ({label})")

    def test_install_guide_covers_windows_macos_and_linux(self):
        guide = GUIDE.read_text(encoding="utf-8")
        tutorial = MAIN_TUTORIAL.read_text(encoding="utf-8")
        required = (
            "## Install PyMorph Studio on Windows, macOS, and Linux",
            "### Windows",
            "### macOS",
            "### Linux",
            "### Check that it works",
            "### Common install problems",
            "Python 3.10 or newer",
            "py -m venv .venv",
            ".venv\\Scripts\\Activate.ps1",
            "activate.bat",
            "Set-ExecutionPolicy -Scope CurrentUser",
            "python3 -m venv .venv",
            "source .venv/bin/activate",
            "python -m pip install .",
            "pymorph --version",
            "pymorph test",
            "Self-test passed",
            "start-pymorph.bat",
            "start-pymorph.command",
            "start-pymorph.sh",
        )
        for name, text in (("main tutorial", tutorial), ("tutorial projects guide", guide)):
            for phrase in required:
                self.assertIn(phrase, text, f"The {name} install guide is missing: {phrase}")
            self.assertGreaterEqual(text.count("python -m pip install ."), 4, f"{name} must show pip install for every system and the check")

    def test_no_brand_mention_in_project_text_files(self):
        extensions = {
            ".py", ".md", ".js", ".html", ".css", ".json", ".pymorph", ".srt", ".toml",
            ".txt", ".bat", ".sh", ".command", ".csv", ".xml", ".tsv",
        }
        skip_dirs = {".venv", ".git", "__pycache__", "node_modules", "screenshots", "build", "dist", ".pymorph_data"}
        offenders: list[str] = []
        for path in ROOT.rglob("*"):
            if any(part in skip_dirs for part in path.parts):
                continue
            if path.is_dir() or path.suffix.lower() not in extensions:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if BANNED_BRAND.search(text):
                offenders.append(str(path.relative_to(ROOT)))
        self.assertEqual(offenders, [], f"Found a mention of a proprietary product in: {offenders}")


if __name__ == "__main__":
    unittest.main()
