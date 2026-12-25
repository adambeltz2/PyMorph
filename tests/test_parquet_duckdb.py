"""Parquet file and DuckDB database tests."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from pymorph.databases import (
    clean_connection,
    list_connection_tables,
    load_database,
    plan_database_export,
    test_connection,
    write_database_table,
)
from pymorph.projects import normalize_project
from pymorph.runner import run_project
from pymorph.sources import load_table, write_table
from pymorph.table import StepError, Table

try:
    import duckdb  # type: ignore

    HAVE_DUCKDB = True
except ImportError:  # pragma: no cover - depends on optional packages
    HAVE_DUCKDB = False


class ParquetFileTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_parquet_roundtrip_with_auto_and_explicit_format(self):
        table = Table(
            ["id", "name", "amount", "paid", "note"],
            [
                [1, "A", 12.5, True, '{"x":1}'],
                [2, "B", None, False, None],
                [3, "00417", 3.0, None, "plain"],
            ],
        )
        path, row_count, written_fmt = write_table(table, "out/data.parquet", {"format": "auto"}, str(self.tmp))
        self.assertEqual((row_count, written_fmt), (3, "parquet"))
        self.assertTrue(Path(path).exists())
        back = load_table(path, {"format": "auto"}, str(self.tmp))
        self.assertEqual(back.columns, table.columns)
        self.assertEqual(back.rows, table.rows)

        explicit, _, fmt = write_table(table, "out/explicit", {"format": "parquet"}, str(self.tmp))
        self.assertEqual(fmt, "parquet")
        self.assertTrue(explicit.endswith("explicit.parquet"))
        self.assertEqual(load_table(explicit, {"format": "parquet"}, str(self.tmp)).rows, table.rows)

    def test_empty_parquet_keeps_columns_and_errors_are_clear(self):
        empty = Table(["name", "value"], [])
        path, rows, _fmt = write_table(empty, "out/empty.parquet", {"format": "parquet"}, str(self.tmp))
        self.assertEqual(rows, 0)
        loaded = load_table(path, {"format": "auto"}, str(self.tmp))
        self.assertEqual(loaded.columns, ["name", "value"])
        self.assertEqual(loaded.rows, [])

        with self.assertRaisesRegex(StepError, "no columns"):
            write_table(Table([], []), "out/none.parquet", {"format": "parquet"}, str(self.tmp))
        bad = self.tmp / "bad.parquet"
        bad.write_bytes(b"not a parquet file")
        with self.assertRaisesRegex(StepError, "Could not read Parquet file"):
            load_table(str(bad), {"format": "auto"}, str(self.tmp))

    def test_parquet_preview_and_run_with_export_step(self):
        source = Table(["region", "total"], [["West", 15.5], ["East", 7.25]])
        write_table(source, "source.parquet", {"format": "parquet"}, str(self.tmp))
        project = {
            "name": "Parquet flow",
            "steps": [
                {"id": "src", "type": "source", "name": "Load Parquet", "config": {"path": "source.parquet", "format": "auto"}},
                {"id": "out", "type": "export", "name": "Export Parquet", "config": {"path": "out/copy.parquet", "format": "auto"}},
            ],
        }
        preview = run_project(project, str(self.tmp), execute_exports=False)
        self.assertTrue(preview["ok"], [item["error"] for item in preview["results"]])
        self.assertEqual(preview["results"][0]["rows"], [["West", 15.5], ["East", 7.25]])
        self.assertFalse((self.tmp / "out" / "copy.parquet").exists())

        run = run_project(project, str(self.tmp), execute_exports=True)
        self.assertTrue(run["ok"], [item["error"] for item in run["results"]])
        self.assertTrue((self.tmp / "out" / "copy.parquet").exists())
        self.assertEqual(run["exported"][0]["path"], "out/copy.parquet")
        back = load_table(str(self.tmp / "out" / "copy.parquet"), {"format": "auto"}, str(self.tmp))
        self.assertEqual(back.rows, [["West", 15.5], ["East", 7.25]])


@unittest.skipUnless(HAVE_DUCKDB, "duckdb is needed for DuckDB tests")
class DuckdbDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.db_path = self.tmp / "warehouse.duckdb"
        db = duckdb.connect(str(self.db_path))
        db.execute("CREATE TABLE regions (region VARCHAR PRIMARY KEY, manager VARCHAR)")
        db.execute("INSERT INTO regions VALUES ('West', 'Mei Tanaka'), ('East', 'Priya Nair'), ('South', 'Diego Alvarez')")
        db.execute(
            "CREATE TABLE orders (id INTEGER PRIMARY KEY, region VARCHAR, amount DOUBLE, qty INTEGER, "
            "code VARCHAR, paid BOOLEAN, order_date DATE)"
        )
        db.execute(
            "INSERT INTO orders VALUES "
            "(1, 'West', 10.5, 2, '00417', true, DATE '2026-01-02'), "
            "(2, 'East', 20.0, 1, '00418', false, DATE '2026-01-03'), "
            "(3, 'West', 5.25, 4, '00419', true, NULL)"
        )
        db.execute("CREATE VIEW paid_orders AS SELECT id, region, amount FROM orders WHERE paid")
        db.close()
        self.connection = {"id": "conn_wh", "name": "Sales warehouse", "kind": "duckdb", "path": "warehouse.duckdb"}

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_test_connection_and_list_tables(self):
        info = test_connection(self.connection, str(self.tmp))
        self.assertTrue(info["ok"])
        self.assertIn("DuckDB", info["message"])
        self.assertEqual(info["tables"], 3)
        tables = list_connection_tables(self.connection, str(self.tmp))
        self.assertEqual(
            tables,
            [
                {"schema": "main", "name": "orders", "type": "table"},
                {"schema": "main", "name": "paid_orders", "type": "view"},
                {"schema": "main", "name": "regions", "type": "table"},
            ],
        )

    def test_load_table_view_query_and_parquet(self):
        table = load_database(self.connection, {"mode": "table", "schema": "main", "table": "orders"}, str(self.tmp))
        self.assertEqual(table.columns, ["id", "region", "amount", "qty", "code", "paid", "order_date"])
        self.assertEqual(table.rows[0], [1, "West", 10.5, 2, "00417", True, "2026-01-02"])
        self.assertEqual(table.rows[1][5], False)
        self.assertIsNone(table.rows[2][6])

        view = load_database(self.connection, {"mode": "table", "table": "paid_orders"}, str(self.tmp))
        self.assertEqual(view.rows, [[1, "West", 10.5], [3, "West", 5.25]])

        summary = load_database(
            self.connection,
            {
                "mode": "query",
                "query": "WITH paid AS (SELECT * FROM orders WHERE paid) "
                "SELECT region, sum(amount) AS total, count(*) AS n FROM paid GROUP BY region ORDER BY total DESC",
            },
            str(self.tmp),
        )
        self.assertEqual(summary.columns, ["region", "total", "n"])
        self.assertEqual(summary.rows, [["West", 15.75, 2]])

        duplicates = load_database(
            self.connection, {"mode": "query", "query": "SELECT 1 AS x, 2 AS x, 3 AS ''"}, str(self.tmp)
        )
        self.assertEqual(duplicates.columns, ["x", "x_2", "3"])
        self.assertEqual(duplicates.rows, [[1, 2, 3]])

        parquet_path = self.tmp / "orders.parquet"
        write_table(
            Table(["id", "region", "paid"], [[1, "West", True], [2, "East", False]]),
            str(parquet_path),
            {"format": "parquet"},
            str(self.tmp),
        )
        parquet = load_database(
            self.connection, {"mode": "query", "query": "SELECT * FROM read_parquet('orders.parquet') ORDER BY id"}, str(self.tmp)
        )
        self.assertEqual(parquet.columns, ["id", "region", "paid"])
        self.assertEqual(parquet.rows, [[1, "West", True], [2, "East", False]])

    def test_read_only_queries_cannot_change_duckdb_or_write_files(self):
        copy_target = self.tmp / "copied.csv"
        attached = self.tmp / "attached.duckdb"
        exported = self.tmp / "exported"
        statements = [
            "INSERT INTO orders (id, region) VALUES (4, 'North')",
            "UPDATE orders SET amount = 0",
            "DELETE FROM orders",
            "DROP TABLE orders",
            "CREATE TABLE hacked (x INTEGER)",
            "SELECT 1; DELETE FROM orders",
            f"COPY (SELECT * FROM orders) TO '{copy_target}' (FORMAT CSV)",
            f"ATTACH '{attached}' AS other",
            f"EXPORT DATABASE '{exported}'",
        ]
        for sql in statements:
            with self.subTest(sql=sql):
                with self.assertRaises(StepError):
                    load_database(self.connection, {"mode": "query", "query": sql}, str(self.tmp))
        self.assertFalse(copy_target.exists())
        self.assertFalse(attached.exists())
        self.assertFalse(exported.exists())
        verify = duckdb.connect(str(self.db_path), read_only=True)
        try:
            self.assertEqual(verify.execute("SELECT count(*) FROM orders").fetchone()[0], 3)
            self.assertEqual(verify.execute("SELECT sum(amount) FROM orders").fetchone()[0], 35.75)
            self.assertIsNone(verify.execute("SELECT table_name FROM information_schema.tables WHERE table_name = 'hacked'").fetchone())
        finally:
            verify.close()

    def test_database_export_replace_append_preview_and_types(self):
        source = Table(
            ["region", "total", "paid", "note"],
            [["West", 15.5, True, "alpha"], ["East", None, False, None]],
        )
        write_table(source, "source.parquet", {"format": "parquet"}, str(self.tmp))
        project = {
            "name": "DuckDB export",
            "connections": [self.connection],
            "steps": [
                {"id": "src", "type": "source", "name": "Source", "config": {"path": "source.parquet", "format": "auto"}},
                {
                    "id": "out",
                    "type": "db_export",
                    "name": "Write summary",
                    "config": {"connection": "conn_wh", "mode": "replace", "schema": "", "table": "summary"},
                },
            ],
        }
        preview = run_project(project, str(self.tmp), execute_exports=False)
        self.assertTrue(preview["ok"], [item["error"] for item in preview["results"]])
        self.assertFalse(preview["results"][1]["exported"])
        self.assertTrue(preview["results"][1]["will_export"])
        self.assertEqual(
            preview["results"][1]["warnings"][0],
            "Preview does not change the database. Press Run to replace table summary.",
        )
        db = duckdb.connect(str(self.db_path), read_only=True)
        try:
            self.assertIsNone(
                db.execute("SELECT table_name FROM information_schema.tables WHERE table_name = 'summary'").fetchone()
            )
        finally:
            db.close()

        run = run_project(project, str(self.tmp), execute_exports=True)
        self.assertTrue(run["ok"], [item["error"] for item in run["results"]])
        self.assertEqual(run["exported"], [{"step_id": "out", "kind": "database", "target": "summary", "rows": 2}])
        written = load_database(self.connection, {"mode": "table", "table": "summary"}, str(self.tmp))
        self.assertEqual(written.columns, ["region", "total", "paid", "note"])
        self.assertEqual(written.rows, [["West", 15.5, True, "alpha"], ["East", None, False, None]])

        append_project = {
            **project,
            "steps": [
                project["steps"][0],
                {**project["steps"][1], "config": {"connection": "conn_wh", "mode": "append", "schema": "main", "table": "summary"}},
            ],
        }
        append = run_project(append_project, str(self.tmp), execute_exports=True)
        self.assertTrue(append["ok"], [item["error"] for item in append["results"]])
        self.assertEqual(append["exported"], [{"step_id": "out", "kind": "database", "target": "main.summary", "rows": 2}])
        self.assertEqual(
            load_database(self.connection, {"mode": "table", "table": "summary"}, str(self.tmp)).rows,
            [["West", 15.5, True, "alpha"], ["East", None, False, None]] * 2,
        )

        missing = run_project(
            {
                **project,
                "steps": [
                    project["steps"][0],
                    {**project["steps"][1], "config": {"connection": "conn_wh", "mode": "append", "table": "no_such_table"}},
                ],
            },
            str(self.tmp),
            execute_exports=True,
        )
        self.assertIn("was not found in the DuckDB database", missing["results"][1]["error"])
        self.assertEqual(plan_database_export(self.connection, {"mode": "replace", "schema": "main", "table": "x"}), ("replace", "main.x"))

        with self.assertRaisesRegex(StepError, "does not have these columns"):
            write_database_table(
                Table(["region", "extra"], [["West", 1]]),
                self.connection,
                {"mode": "append", "table": "summary"},
                str(self.tmp),
            )
        self.assertEqual(
            len(load_database(self.connection, {"mode": "table", "table": "summary"}, str(self.tmp)).rows), 4
        )

    def test_duckdb_errors_and_project_connections(self):
        cases = [
            ({"kind": "duckdb", "path": ""}, {"mode": "table", "table": "orders"}, "Choose a DuckDB database file"),
            ({"kind": "duckdb", "path": "missing.duckdb"}, {"mode": "table", "table": "orders"}, "not found"),
            (self.connection, {"mode": "table", "table": ""}, "Choose a table or view"),
            (self.connection, {"mode": "table", "table": "missing_table"}, "DuckDB query failed"),
            (self.connection, {"mode": "query", "query": "   "}, "Enter a SQL query"),
            (self.connection, {"mode": "query", "query": "SELECT FROM WHERE"}, "DuckDB query failed"),
            (self.connection, {"mode": "bogus"}, "Choose whether to pick a table or run a SQL query"),
        ]
        for connection, config, message in cases:
            with self.subTest(config=config, message=message):
                with self.assertRaisesRegex(StepError, message):
                    load_database(connection, config, str(self.tmp))

        with self.assertRaisesRegex(StepError, "not found"):
            test_connection({"kind": "duckdb", "path": "missing.duckdb"}, str(self.tmp))
        not_db = self.tmp / "notes.duckdb"
        not_db.write_text("this is not a database", encoding="utf-8")
        with self.assertRaisesRegex(StepError, "Could not open DuckDB|Could not read DuckDB"):
            list_connection_tables({"kind": "duckdb", "path": "notes.duckdb"}, str(self.tmp))

        cleaned = clean_connection({"name": "", "kind": "duckdb", "path": " warehouse.duckdb "})
        self.assertEqual(cleaned, {"id": "", "name": "DuckDB connection", "kind": "duckdb", "path": "warehouse.duckdb"})
        project = normalize_project(
            {
                "name": "With DuckDB",
                "connections": [
                    {"id": "conn_wh", "name": "Sales warehouse", "kind": "duckdb", "path": "warehouse.duckdb"},
                    {"name": "Second", "kind": "duckdb", "path": "other.duckdb"},
                ],
                "steps": [],
            }
        )
        self.assertEqual([item["id"] for item in project["connections"]], ["conn_wh", "conn_2"])
        self.assertEqual(project["connections"][0], self.connection)
        self.assertEqual(project["connections"][1]["path"], "other.duckdb")
