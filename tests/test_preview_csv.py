"""Tests for the 20,000-row preview cap on CSV and TSV sources."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from pymorph.runner import run_project
from pymorph.sources import load_table_info
from pymorph.steps import PREVIEW_SCAN_ROWS

PREVIEW_ROWS = 20000


class CsvPreviewCapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls._tmp.name)
        rows = ["id,value\n"] + [f"{index},row {index}\n" for index in range(1, PREVIEW_ROWS + 6)]
        cls.csv_path = cls.tmp / "big.csv"
        cls.csv_path.write_text("".join(rows), encoding="utf-8")
        cls.tsv_path = cls.tmp / "big.tsv"
        cls.tsv_path.write_text("".join(rows).replace(",", "\t"), encoding="utf-8")
        cls.small_path = cls.tmp / "small.csv"
        cls.small_path.write_text("id,value\n1,a\n2,b\n", encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_preview_reads_at_most_20000_rows(self):
        self.assertEqual(PREVIEW_SCAN_ROWS, PREVIEW_ROWS)
        table, warnings = load_table_info(str(self.csv_path), {"format": "csv"}, str(self.tmp), preview_rows=PREVIEW_ROWS)
        self.assertEqual(len(table.rows), PREVIEW_ROWS)
        self.assertEqual(table.rows[0], [1, "row 1"])
        self.assertEqual(table.rows[-1], [PREVIEW_ROWS, f"row {PREVIEW_ROWS}"])
        self.assertEqual(
            warnings,
            ["Preview read the first 20,000 rows of this CSV source. Press Run to use all 20,005 rows."],
        )

    def test_tsv_preview_cap_and_warning(self):
        table, warnings = load_table_info(str(self.tsv_path), {"format": "auto"}, str(self.tmp), preview_rows=PREVIEW_ROWS)
        self.assertEqual(len(table.rows), PREVIEW_ROWS)
        self.assertEqual(
            warnings,
            ["Preview read the first 20,000 rows of this TSV source. Press Run to use all 20,005 rows."],
        )

    def test_run_reads_every_row_and_small_files_have_no_warning(self):
        table, warnings = load_table_info(str(self.csv_path), {"format": "csv"}, str(self.tmp), preview_rows=None)
        self.assertEqual(len(table.rows), PREVIEW_ROWS + 5)
        self.assertEqual(warnings, [])
        small, small_warnings = load_table_info(str(self.small_path), {"format": "csv"}, str(self.tmp), preview_rows=PREVIEW_ROWS)
        self.assertEqual((len(small.rows), small_warnings), (2, []))

    def test_run_project_preview_cap_and_run_uses_all_rows(self):
        project = {
            "name": "Big CSV",
            "steps": [
                {"id": "src", "type": "source", "name": "Load big CSV", "config": {"path": "big.csv", "format": "csv"}},
                {"id": "exp", "type": "export", "name": "Export", "config": {"path": "out/big.csv", "format": "csv"}},
            ],
        }
        preview = run_project(project, str(self.tmp), execute_exports=False, preview_limit=5)
        self.assertTrue(preview["ok"], preview)
        source = preview["results"][0]
        self.assertEqual(len(source["rows"]), 5)
        self.assertEqual(source["row_count"], PREVIEW_ROWS)
        self.assertIn(
            "Preview read the first 20,000 rows of this CSV source. Press Run to use all 20,005 rows.",
            source["warnings"],
        )
        self.assertEqual(preview["results"][1]["row_count"], PREVIEW_ROWS)
        self.assertEqual(preview["results"][1]["warnings"], ["The file will be written when you press Run."])
        self.assertFalse((self.tmp / "out").exists())

        run = run_project(project, str(self.tmp), execute_exports=True, preview_limit=5)
        self.assertTrue(run["ok"], run)
        self.assertEqual(run["results"][0]["row_count"], PREVIEW_ROWS + 5)
        self.assertEqual(run["results"][0]["warnings"], [])
        self.assertEqual(len(run["results"][0]["rows"]), 5)
        self.assertEqual(run["exported"], [{"step_id": "exp", "path": "out/big.csv", "rows": PREVIEW_ROWS + 5}])
        lines = (self.tmp / "out" / "big.csv").read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(len(lines), PREVIEW_ROWS + 6)


if __name__ == "__main__":
    unittest.main()
