"""CLI, launcher check, and Tutorial 08 tests for the follow-up features."""

from __future__ import annotations

import contextlib
import csv
import io
import json
import shutil
import socket
import tempfile
import unittest
from pathlib import Path

from pymorph import launcher
from pymorph.cli import main as cli_main
from pymorph.locks import acquire_project_lock
from pymorph.projects import load_project_file, save_project_file
from pymorph.runner import run_project

try:
    from tests.support import env_overrides, free_port
    from tests.test_followup_features import TUTORIALS, base_project, filter_step, source_step
except ImportError:  # unittest discovery with tests/ as the top-level folder
    from support import env_overrides, free_port
    from test_followup_features import TUTORIALS, base_project, filter_step, source_step


class CliAndInstallCheckTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        (self.tmp / "items.csv").write_text("name,status,amount\nA,Paid,10\nB,Open,20\n", encoding="utf-8")
        self.project_file = self.tmp / "flow.pymorph"
        project = base_project([source_step(), filter_step()])
        save_project_file(project, str(self.project_file))

    def tearDown(self):
        self._tmp.cleanup()

    def test_cli_progress_writes_step_lines_to_stderr_and_keeps_json_on_stdout(self):
        out, err = io.StringIO(), io.StringIO()
        with env_overrides(PYMORPH_DATA_DIR=str(self.tmp / "data")):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli_main(["run", str(self.project_file), "--progress", "--json", "--no-history"])
        self.assertEqual(code, 0, err.getvalue())
        payload = json.loads(out.getvalue())
        self.assertTrue(payload["ok"])
        self.assertIn("Step 1/2: Load items...", err.getvalue())
        self.assertIn("Step 2/2: Keep paid rows...", err.getvalue())

    def test_cli_respects_active_run_lock(self):
        with env_overrides(PYMORPH_DATA_DIR=str(self.tmp / "data")):
            lock = acquire_project_lock(str(self.project_file), owner="other")
            try:
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = cli_main(["run", str(self.project_file), "--no-history"])
                self.assertEqual(code, 1)
                self.assertIn("already active", err.getvalue())
            finally:
                lock.release()

    def test_launcher_check_helpers_and_output(self):
        self.assertEqual(launcher.check_python()[0], True)

        def fake_importer(name):
            if name == "duckdb":
                raise ImportError(name)
            return object()

        ok, message = launcher.check_packages(importer=fake_importer)
        self.assertFalse(ok)
        self.assertIn("duckdb", message)
        self.assertIn("python -m pip install .", message)
        self.assertTrue(launcher.check_packages(importer=lambda name: object())[0])

        self.assertTrue(launcher.check_write_access(self.tmp)[0])
        blocker = self.tmp / "not-a-folder"
        blocker.write_text("x", encoding="utf-8")
        self.assertFalse(launcher.check_write_access(blocker)[0])

        # Pick a free port, then occupy it and check again.
        port = free_port()
        self.assertTrue(launcher.check_port("127.0.0.1", port)[0])
        occupied = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        occupied.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        occupied.bind(("127.0.0.1", port))
        occupied.listen(1)
        try:
            self.assertFalse(launcher.check_port("127.0.0.1", port)[0])
        finally:
            occupied.close()

        out = io.StringIO()
        code = launcher.run_check("127.0.0.1", port, out=out, importer=lambda name: object(), folder=self.tmp)
        text = out.getvalue()
        self.assertEqual(code, 0, text)
        for expected in ("[OK] Python:", "[OK] Packages:", "[OK] Write access:", "[OK] Port:", "All checks passed."):
            self.assertIn(expected, text)

        out = io.StringIO()
        code = launcher.run_check("127.0.0.1", port, out=out, importer=fake_importer, folder=self.tmp)
        self.assertEqual(code, 1)
        self.assertIn("[FAIL] Packages:", out.getvalue())


class Tutorial08FollowupTests(unittest.TestCase):
    def test_tutorial_08_runs_and_exports_enriched_orders(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "tutorials"
            shutil.copytree(
                TUTORIALS,
                target,
                ignore=shutil.ignore_patterns("exports", "__pycache__", "*.pyc", ".pymorph_state.json"),
            )
            path = target / "08_text_dates_ranking.pymorph"
            project = load_project_file(str(path))
            preview = run_project(project, str(target), execute_exports=False, preview_limit=250, project_path=str(path))
            self.assertTrue(preview["ok"], [item["error"] for item in preview["results"] if item.get("error")])
            self.assertEqual([item["row_count"] for item in preview["results"]], [12] * 14)
            final = preview["results"][-1]
            self.assertEqual(final["type"], "plugin")
            self.assertEqual(
                final["columns"],
                [
                    "order_id", "order_date", "region", "product", "status", "units", "unit_price",
                    "support_rep", "order_number", "ship_date", "shipping_days", "revenue",
                    "region_rank", "running_revenue", "priority",
                ],
            )
            self.assertEqual(final["rows"][0], [
                "ORD-8009", "2026-04-02", "East", "Drift Office Chair", "Paid", 3, 219.5,
                "Priya Nair", "8009", "2026-04-05", 3, 658.5, 1, 658.5, "High",
            ])
            self.assertEqual({row[0]: row[-1] for row in final["rows"]}["ORD-8011"], "Standard")
            east = [row for row in final["rows"] if row[2] == "East"]
            self.assertTrue(all(row[10] == 3 for row in east))
            self.assertTrue(all(row[4] in ("Paid", "Pending") for row in final["rows"]))
            north_desk = next(row for row in final["rows"] if row[0] == "ORD-8002")
            self.assertEqual(north_desk[4], "Pending")
            self.assertEqual(north_desk[7], "Mei Tanaka")
            self.assertFalse((target / "exports").exists())

            run = run_project(project, str(target), execute_exports=True, preview_limit=250, project_path=str(path))
            self.assertTrue(run["ok"], [item["error"] for item in run["results"] if item.get("error")])
            self.assertEqual(
                run["exported"], [{"step_id": "t08_export", "path": "exports/08_orders_enriched.csv", "rows": 12}]
            )
            with open(target / "exports" / "08_orders_enriched.csv", encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.reader(handle))
            self.assertEqual(len(rows), 13)
            self.assertIn("region_rank", rows[0])
            self.assertIn("running_revenue", rows[0])


if __name__ == "__main__":
    unittest.main()
