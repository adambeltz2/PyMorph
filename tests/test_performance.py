"""Large-file performance checks with generous time limits.

These tests catch accidental full-file previews or very slow row loops. The
limits are wide so they stay reliable on slow machines and CI runners.
"""

from __future__ import annotations

import csv
import tempfile
import time
import unittest
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from pymorph.projects import new_project
from pymorph.runner import run_project

SOURCE_CONFIG = {
    "path": "big.csv",
    "format": "auto",
    "delimiter": ",",
    "encoding": "",
    "sheet": "",
    "record_path": "",
    "row_path": "",
    "flatten": False,
    "columns": "",
    "limit": "",
    "incremental_column": "",
    "incremental_initial": "",
}


class LargeFilePerformanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls._tmp.name)
        csv_path = cls.tmp / "big.csv"
        with open(csv_path, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["order_id", "region", "status", "units", "unit_price"])
            regions = ["North", "South", "East", "West"]
            statuses = ["Paid", "Open", "Paid", "Paid"]
            for index in range(50000):
                writer.writerow(
                    [
                        f"ORD-{index:06d}",
                        regions[index % 4],
                        statuses[index % 4],
                        (index % 9) + 1,
                        round(10.0 + (index % 20) * 2.5, 2),
                    ]
                )
        cls.csv_path = csv_path

        parquet_path = cls.tmp / "big.parquet"
        count = 30000
        table = pa.table(
            {
                "order_id": pa.array([f"P-{index:06d}" for index in range(count)]),
                "region": pa.array([regions[index % 4] for index in range(count)]),
                "units": pa.array([(index % 7) + 1 for index in range(count)], type=pa.int64()),
            }
        )
        pq.write_table(table, parquet_path)
        cls.parquet_path = parquet_path

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def project(self, path: str, filename: str) -> dict:
        project = new_project("Large file")
        project["steps"] = [
            {
                "id": "src",
                "type": "source",
                "name": "Load big file",
                "config": dict(SOURCE_CONFIG, path=filename, format=path),
            },
            {
                "id": "flt",
                "type": "filter",
                "name": "Keep paid",
                "config": {
                    "match": "all",
                    "case_sensitive": False,
                    "conditions": [{"column": "status", "op": "eq", "value": "Paid"}],
                },
            },
            {
                "id": "agg",
                "type": "aggregate",
                "name": "Sum by region",
                "config": {
                    "group_by": ["region"],
                    "aggregations": [{"column": "units", "op": "sum", "as": "units_sum"}],
                },
            },
        ]
        return project

    def test_large_csv_preview_is_capped_and_fast(self):
        project = self.project("csv", "big.csv")
        started = time.perf_counter()
        preview = run_project(project, str(self.tmp), execute_exports=False, preview_limit=250)
        elapsed = time.perf_counter() - started
        self.assertTrue(preview["ok"], [item["error"] for item in preview["results"] if item.get("error")])
        self.assertLessEqual(preview["results"][0]["row_count"], 20000, "CSV preview must not load the whole file")
        self.assertEqual(len(preview["results"][0]["rows"]), 250)
        self.assertLess(elapsed, 20.0, f"CSV preview took {elapsed:.1f} s")

    def test_large_csv_run_processes_every_row_within_limit(self):
        project = self.project("csv", "big.csv")
        started = time.perf_counter()
        run = run_project(project, str(self.tmp), execute_exports=True, preview_limit=250)
        elapsed = time.perf_counter() - started
        self.assertTrue(run["ok"], [item["error"] for item in run["results"] if item.get("error")])
        self.assertEqual(run["results"][0]["row_count"], 50000)
        self.assertEqual(run["results"][1]["row_count"], 37500)
        self.assertEqual(run["results"][2]["row_count"], 3)
        self.assertLess(elapsed, 25.0, f"Large CSV run took {elapsed:.1f} s")

    def test_large_parquet_preview_streams_until_cap(self):
        project = new_project("Large parquet")
        project["steps"] = [
            {
                "id": "src",
                "type": "source",
                "name": "Load parquet",
                "config": dict(SOURCE_CONFIG, path="big.parquet", format="parquet"),
            }
        ]
        started = time.perf_counter()
        preview = run_project(project, str(self.tmp), execute_exports=False, preview_limit=250)
        elapsed = time.perf_counter() - started
        self.assertTrue(preview["ok"], preview["results"][0].get("error"))
        self.assertEqual(preview["results"][0]["row_count"], 20000, "Parquet preview must stop at the 20,000 row cap")
        self.assertEqual(len(preview["results"][0]["rows"]), 250)
        self.assertLess(elapsed, 15.0, f"Parquet preview took {elapsed:.1f} s")

        started = time.perf_counter()
        run = run_project(project, str(self.tmp), execute_exports=True, preview_limit=250)
        elapsed = time.perf_counter() - started
        self.assertTrue(run["ok"], run["results"][0].get("error"))
        self.assertEqual(run["results"][0]["row_count"], 30000)
        self.assertLess(elapsed, 20.0, f"Parquet run took {elapsed:.1f} s")


if __name__ == "__main__":
    unittest.main()
