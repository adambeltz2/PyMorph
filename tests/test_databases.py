"""Database connection tests for SQLite and PostgreSQL."""

from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from pymorph.databases import list_connection_tables, load_database, test_connection, write_database_table
from pymorph.projects import load_project_file, new_project, normalize_project, save_project_file
from pymorph.runner import run_project
from pymorph.table import ProjectError, StepError, Table

try:  # PostgreSQL integration tests use a temporary embedded server.
    import pgserver  # type: ignore
    import psycopg  # type: ignore
    from psycopg.conninfo import conninfo_to_dict

    HAVE_POSTGRES_TEST_SERVER = True
except ImportError:  # pragma: no cover - depends on optional test packages
    HAVE_POSTGRES_TEST_SERVER = False


class SqliteDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.db_path = self.tmp / "sales.db"
        db = sqlite3.connect(self.db_path)
        db.executescript(
            """
            CREATE TABLE regions (region TEXT PRIMARY KEY, manager TEXT);
            INSERT INTO regions VALUES ('West', 'Mei Tanaka'), ('East', 'Priya Nair'), ('South', 'Diego Alvarez');
            CREATE TABLE orders (
                id INTEGER PRIMARY KEY, region TEXT, amount REAL, qty INTEGER, code TEXT, paid INTEGER, blob_col BLOB
            );
            INSERT INTO orders VALUES
                (1, 'West', 10.5, 2, '00417', 1, x'4142'),
                (2, 'East', 20.0, 1, '00418', 0, NULL),
                (3, 'West', 5.25, 4, '00419', 1, x'00ff');
            CREATE VIEW paid_orders AS SELECT id, region, amount FROM orders WHERE paid = 1;
            """
        )
        db.commit()
        db.close()
        self.connection = {"id": "conn_sales", "name": "Sales data", "kind": "sqlite", "path": "sales.db"}

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_test_connection_and_list_tables(self):
        info = test_connection(self.connection, str(self.tmp))
        self.assertTrue(info["ok"])
        self.assertIn("SQLite", info["message"])
        self.assertEqual(info["tables"], 3)
        tables = list_connection_tables(self.connection, str(self.tmp))
        self.assertEqual(
            tables,
            [
                {"schema": "", "name": "orders", "type": "table"},
                {"schema": "", "name": "paid_orders", "type": "view"},
                {"schema": "", "name": "regions", "type": "table"},
            ],
        )

    def test_load_table_view_and_query(self):
        table = load_database(self.connection, {"mode": "table", "table": "orders"}, str(self.tmp))
        self.assertEqual(table.columns, ["id", "region", "amount", "qty", "code", "paid", "blob_col"])
        self.assertEqual(table.rows[0], [1, "West", 10.5, 2, "00417", 1, "AB"])
        self.assertEqual(table.rows[1], [2, "East", 20.0, 1, "00418", 0, None])
        self.assertEqual(table.rows[2][6], "\\x00ff")

        view = load_database(self.connection, {"mode": "table", "table": "paid_orders"}, str(self.tmp))
        self.assertEqual(view.rows, [[1, "West", 10.5], [3, "West", 5.25]])

        summary = load_database(
            self.connection,
            {
                "mode": "query",
                "query": "WITH paid AS (SELECT * FROM orders WHERE paid = 1) "
                "SELECT region, sum(amount) AS total, count(*) AS n FROM paid GROUP BY region ORDER BY total DESC",
            },
            str(self.tmp),
        )
        self.assertEqual(summary.columns, ["region", "total", "n"])
        self.assertEqual(summary.rows, [["West", 15.75, 2]])

        duplicates = load_database(
            self.connection, {"mode": "query", "query": "SELECT 1 AS x, 2 AS x, 3 AS ''"}, str(self.tmp)
        )
        self.assertEqual(duplicates.columns, ["x", "x_2", "Column 3"])
        self.assertEqual(duplicates.rows, [[1, 2, 3]])

    def test_database_step_runs_as_source_and_refreshes(self):
        project = {
            "version": 1,
            "name": "SQLite flow",
            "description": "",
            "connections": [self.connection],
            "steps": [
                {
                    "id": "db_orders",
                    "type": "database",
                    "name": "Load paid orders",
                    "config": {"connection": "conn_sales", "mode": "query", "query": "SELECT region, amount FROM orders WHERE paid = 1 ORDER BY id"},
                },
                {
                    "id": "total",
                    "type": "aggregate",
                    "name": "Total by region",
                    "config": {"group_by": ["region"], "aggregations": [{"column": "amount", "op": "sum", "as": "amount"}]},
                },
                {"id": "out", "type": "export", "name": "Export", "config": {"path": "out/sqlite_summary.csv", "format": "csv"}},
            ],
        }
        preview = run_project(project, str(self.tmp), execute_exports=False)
        self.assertTrue(preview["ok"], [item["error"] for item in preview["results"]])
        self.assertEqual(preview["results"][0]["row_count"], 2)
        self.assertEqual(preview["results"][1]["rows"], [["West", 15.75]])
        self.assertFalse((self.tmp / "out" / "sqlite_summary.csv").exists())

        # Change the database outside PyMorph. The next run must see the new rows.
        db = sqlite3.connect(self.db_path)
        db.execute("INSERT INTO orders VALUES (4, 'East', 7.5, 1, '00420', 1, NULL)")
        db.commit()
        db.close()

        preview = run_project(project, str(self.tmp), execute_exports=False)
        self.assertTrue(preview["ok"], [item["error"] for item in preview["results"]])
        self.assertEqual(preview["results"][0]["row_count"], 3)
        self.assertEqual(preview["results"][1]["rows"], [["West", 15.75], ["East", 7.5]])

        run = run_project(project, str(self.tmp), execute_exports=True)
        self.assertTrue(run["ok"], [item["error"] for item in run["results"]])
        exported = (self.tmp / "out" / "sqlite_summary.csv").read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(exported[0], "region,amount")
        self.assertIn("East,7.5", exported)

    def test_database_step_errors_are_clear(self):
        # A database step is a source, so other step types still need a previous step.
        result = run_project(
            {"name": "Bad", "connections": [self.connection], "steps": [{"id": "f", "type": "filter", "name": "Filter", "config": {}}]},
            str(self.tmp),
        )
        self.assertIn("needs a previous step", result["results"][0]["error"])

        project = {
            "name": "Missing connection",
            "connections": [self.connection],
            "steps": [{"id": "db", "type": "database", "name": "DB", "config": {"connection": "", "mode": "table", "table": "orders"}}],
        }
        result = run_project(project, str(self.tmp))
        self.assertIn("Choose a saved database connection", result["results"][0]["error"])

        project["steps"][0]["config"]["connection"] = "gone"
        result = run_project(project, str(self.tmp))
        self.assertIn("was not found", result["results"][0]["error"])

    def test_read_only_queries_cannot_change_sqlite(self):
        statements = [
            "INSERT INTO orders (region, amount) VALUES ('North', 99)",
            "UPDATE orders SET amount = 0",
            "DELETE FROM orders",
            "DROP TABLE orders",
            "CREATE TABLE hacked (x INTEGER)",
            "SELECT 1; DELETE FROM orders",
        ]
        for sql in statements:
            with self.subTest(sql=sql):
                with self.assertRaises(StepError):
                    load_database(self.connection, {"mode": "query", "query": sql}, str(self.tmp))
        # ATTACH and VACUUM INTO must not create files either.
        attached = self.tmp / "attached.db"
        vacuumed = self.tmp / "vacuumed.db"
        for sql in (
            f"ATTACH DATABASE '{attached}' AS other",
            f"VACUUM INTO '{vacuumed}'",
            "CREATE TEMP TABLE scratch (x INTEGER)",
        ):
            with self.subTest(sql=sql):
                with self.assertRaises(StepError):
                    load_database(self.connection, {"mode": "query", "query": sql}, str(self.tmp))
        self.assertFalse(attached.exists())
        self.assertFalse(vacuumed.exists())
        # Read-only queries that use window functions and DISTINCT still work.
        window = load_database(
            self.connection,
            {"mode": "query", "query": "SELECT id, row_number() OVER (ORDER BY id) AS rn FROM orders ORDER BY id"},
            str(self.tmp),
        )
        self.assertEqual(window.rows[0], [1, 1])
        verify = sqlite3.connect(self.db_path)
        try:
            self.assertEqual(verify.execute("SELECT count(*) FROM orders").fetchone()[0], 3)
            self.assertEqual(verify.execute("SELECT sum(amount) FROM orders").fetchone()[0], 35.75)
            self.assertIsNone(verify.execute("SELECT name FROM sqlite_master WHERE name = 'hacked'").fetchone())
        finally:
            verify.close()

    def test_write_database_table_replace_append_and_errors(self):
        table = Table(
            ["region", "orders", "paid", "note"],
            [["North", 2, True, "ok"], ["South", 0, False, None], ["East", None, True, "7"]],
        )
        target, count = write_database_table(table, self.connection, {"table": "summary report", "mode": "replace"}, str(self.tmp))
        self.assertEqual((target, count), ("summary report", 3))
        db = sqlite3.connect(self.db_path)
        try:
            columns = [(row[1], row[2]) for row in db.execute('PRAGMA table_info("summary report")')]
            self.assertEqual(columns, [("region", "TEXT"), ("orders", "INTEGER"), ("paid", "INTEGER"), ("note", "TEXT")])
            rows = db.execute('SELECT region, orders, paid, note FROM "summary report" ORDER BY region').fetchall()
            self.assertEqual(rows, [("East", None, 1, "7"), ("North", 2, 1, "ok"), ("South", 0, 0, None)])
        finally:
            db.close()

        target, count = write_database_table(table, self.connection, {"table": "summary report", "mode": "append"}, str(self.tmp))
        self.assertEqual((target, count), ("summary report", 3))
        db = sqlite3.connect(self.db_path)
        try:
            self.assertEqual(db.execute('SELECT count(*) FROM "summary report"').fetchone()[0], 6)
        finally:
            db.close()

        with self.assertRaisesRegex(StepError, "was not found in the SQLite database"):
            write_database_table(table, self.connection, {"table": "missing", "mode": "append"}, str(self.tmp))
        with self.assertRaisesRegex(StepError, "does not have these columns: other"):
            write_database_table(Table(["region", "other"], [["West", 1]]), self.connection, {"table": "summary report", "mode": "append"}, str(self.tmp))

        # An append error rolls back every earlier insert in the same run.
        db = sqlite3.connect(self.db_path)
        db.execute("CREATE TABLE checked (amount REAL CHECK (amount > 0))")
        db.commit()
        db.close()
        with self.assertRaisesRegex(StepError, "Could not write SQLite table 'checked'"):
            write_database_table(Table(["amount"], [[5.0], [-1.0]]), self.connection, {"table": "checked", "mode": "append"}, str(self.tmp))
        db = sqlite3.connect(self.db_path)
        try:
            self.assertEqual(db.execute("SELECT count(*) FROM checked").fetchone()[0], 0)
        finally:
            db.close()

        # A replace with no rows creates the table with text columns.
        target, count = write_database_table(Table(["a", "b"], []), self.connection, {"table": "empty_out", "mode": "replace"}, str(self.tmp))
        self.assertEqual((target, count), ("empty_out", 0))
        db = sqlite3.connect(self.db_path)
        try:
            columns = [(row[1], row[2]) for row in db.execute('PRAGMA table_info("empty_out")')]
            self.assertEqual(columns, [("a", "TEXT"), ("b", "TEXT")])
            self.assertEqual(db.execute("SELECT count(*) FROM empty_out").fetchone()[0], 0)
        finally:
            db.close()

        cases = [
            (table, self.connection, {"table": " ", "mode": "replace"}, "Enter a table name"),
            (table, self.connection, {"table": "x", "mode": "bogus"}, "Choose Replace table or Append rows"),
            (Table(["a", ""], [[1, 2]]), self.connection, {"table": "x", "mode": "replace"}, "Column 2 has no name"),
            (Table(["a", "a"], [[1, 2]]), self.connection, {"table": "x", "mode": "replace"}, "Two columns are named 'a'"),
            (table, {"kind": "sqlite", "path": "missing_export.db"}, {"table": "x", "mode": "replace"}, "not found"),
            (table, {"kind": "oracle", "id": "x", "name": "Oracle"}, {"table": "x", "mode": "replace"}, "Unsupported database type"),
        ]
        for data, connection, config, message in cases:
            with self.subTest(message=message):
                with self.assertRaisesRegex(StepError, message):
                    write_database_table(data, connection, config, str(self.tmp))
        self.assertFalse((self.tmp / "missing_export.db").exists())

    def test_database_export_step_previews_without_writing_and_writes_on_run(self):
        project = {
            "version": 1,
            "name": "SQLite export flow",
            "description": "",
            "connections": [self.connection],
            "steps": [
                {
                    "id": "db", "type": "database", "name": "Paid by region",
                    "config": {"connection": "conn_sales", "mode": "query", "query": "SELECT region, count(*) AS orders, sum(amount) AS total FROM orders WHERE paid = 1 GROUP BY region ORDER BY region"},
                },
                {
                    "id": "out", "type": "db_export", "name": "Write paid by region",
                    "config": {"connection": "conn_sales", "mode": "replace", "schema": "", "table": "paid_by_region"},
                },
            ],
        }

        def table_exists() -> bool:
            db = sqlite3.connect(self.db_path)
            try:
                return db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'paid_by_region'").fetchone() is not None
            finally:
                db.close()

        preview = run_project(project, str(self.tmp), execute_exports=False)
        self.assertTrue(preview["ok"], [item["error"] for item in preview["results"]])
        self.assertEqual(preview["exported"], [])
        preview_out = preview["results"][1]
        self.assertEqual(preview_out["rows"], [["West", 2, 15.75]])
        self.assertFalse(preview_out["exported"])
        self.assertTrue(preview_out["will_export"])
        self.assertEqual(preview_out["export_kind"], "database")
        self.assertEqual(preview_out["export_target"], "paid_by_region")
        self.assertEqual(preview_out["warnings"][0], "Preview does not change the database. Press Run to replace table paid_by_region.")
        self.assertFalse(table_exists())

        run = run_project(project, str(self.tmp), execute_exports=True)
        self.assertTrue(run["ok"], [item["error"] for item in run["results"]])
        run_out = run["results"][1]
        self.assertTrue(run_out["exported"])
        self.assertEqual(run_out["export_kind"], "database")
        self.assertEqual(run_out["export_target"], "paid_by_region")
        self.assertEqual(run_out["export_rows"], 1)
        self.assertEqual(run["exported"], [{"step_id": "out", "kind": "database", "target": "paid_by_region", "rows": 1}])
        self.assertTrue(table_exists())

        # A preview after the table exists must not replace its rows.
        db = sqlite3.connect(self.db_path)
        db.execute("INSERT INTO paid_by_region VALUES ('North', 99, 1.0)")
        db.commit()
        db.close()
        preview_again = run_project(project, str(self.tmp), execute_exports=False)
        self.assertTrue(preview_again["ok"], [item["error"] for item in preview_again["results"]])
        db = sqlite3.connect(self.db_path)
        try:
            self.assertEqual(db.execute("SELECT count(*) FROM paid_by_region").fetchone()[0], 2)
        finally:
            db.close()

        run_again = run_project(project, str(self.tmp), execute_exports=True)
        self.assertTrue(run_again["ok"], [item["error"] for item in run_again["results"]])
        db = sqlite3.connect(self.db_path)
        try:
            self.assertEqual(db.execute("SELECT region, orders, total FROM paid_by_region").fetchall(), [("West", 2, 15.75)])
        finally:
            db.close()

        # Append mode previews without writing and names the table in its warning.
        append_project = {**project, "steps": [project["steps"][0], {**project["steps"][1], "config": {"connection": "conn_sales", "mode": "append", "schema": "", "table": "paid_by_region"}}]}
        append_preview = run_project(append_project, str(self.tmp), execute_exports=False)
        self.assertTrue(append_preview["ok"], [item["error"] for item in append_preview["results"]])
        self.assertEqual(append_preview["results"][1]["warnings"][0], "Preview does not change the database. Press Run to add rows to table paid_by_region.")

        # Preview validates the table name without connecting.
        project["steps"][1]["config"]["table"] = " "
        bad = run_project(project, str(self.tmp), execute_exports=False)
        self.assertIn("Enter a table name", bad["results"][1]["error"])

    def test_query_and_connection_errors(self):
        cases = [
            ({"kind": "sqlite", "path": ""}, {"mode": "table", "table": "orders"}, "Choose a SQLite database file"),
            ({"kind": "sqlite", "path": "missing.db"}, {"mode": "table", "table": "orders"}, "not found"),
            (self.connection, {"mode": "table", "table": ""}, "Choose a table or view"),
            (self.connection, {"mode": "table", "table": "missing_table"}, "no such table"),
            (self.connection, {"mode": "query", "query": "   "}, "Enter a SQL query"),
            (self.connection, {"mode": "query", "query": "SELECT * FROM missing_table"}, "no such table"),
            (self.connection, {"mode": "query", "query": "SELECT FROM WHERE"}, "SQLite query failed"),
            (self.connection, {"mode": "query", "query": "PRAGMA query_only = ON"}, "did not return rows"),
            (self.connection, {"mode": "bogus"}, "Choose whether to pick a table or run a SQL query"),
            ({"kind": "oracle", "id": "x", "name": "Oracle"}, {"mode": "query", "query": "SELECT 1"}, "Unsupported database type"),
        ]
        for connection, config, message in cases:
            with self.subTest(config=config, message=message):
                with self.assertRaisesRegex(StepError, message):
                    load_database(connection, config, str(self.tmp))

        with self.assertRaisesRegex(StepError, "not found"):
            test_connection({"kind": "sqlite", "path": "missing.db"}, str(self.tmp))
        not_db = self.tmp / "notes.db"
        not_db.write_text("this is not a database", encoding="utf-8")
        with self.assertRaisesRegex(StepError, "not a database|Could not read SQLite"):
            list_connection_tables({"kind": "sqlite", "path": "notes.db"}, str(self.tmp))
        with self.assertRaisesRegex(StepError, "not a database|Could not read SQLite"):
            test_connection({"kind": "sqlite", "path": "notes.db"}, str(self.tmp))

    def test_project_file_saves_connections(self):
        project = new_project("With connections")
        project["connections"] = [
            self.connection,
            {"id": "conn_sales", "name": "Duplicate id", "kind": "postgres", "host": "", "port": "bad", "database": "db", "user": "u", "password": "p", "ssl_mode": "weird"},
            {"name": "Another", "kind": "sqlite", "path": "other.db"},
        ]
        project["steps"] = [
            {"id": "db", "type": "database", "name": "Load orders", "config": {"connection": "conn_sales", "mode": "table", "table": "orders"}}
        ]
        saved, path = save_project_file(project, str(self.tmp / "connections"))
        loaded = load_project_file(path)
        self.assertEqual(loaded, saved)
        self.assertEqual(len(loaded["connections"]), 3)
        ids = [item["id"] for item in loaded["connections"]]
        self.assertEqual(len(set(ids)), 3)
        self.assertEqual(ids[0], "conn_sales")
        postgres = loaded["connections"][1]
        self.assertEqual(postgres["kind"], "postgres")
        self.assertEqual(postgres["host"], "localhost")
        self.assertEqual(postgres["port"], 5432)
        self.assertEqual(postgres["ssl_mode"], "prefer")
        self.assertEqual(postgres["password"], "p")
        self.assertEqual(loaded["connections"][2]["path"], "other.db")
        self.assertEqual(loaded["steps"][0]["type"], "database")

        self.assertEqual(new_project()["connections"], [])
        self.assertEqual(normalize_project({"name": "Old", "steps": []})["connections"], [])
        with self.assertRaisesRegex(ProjectError, "connections"):
            normalize_project({"connections": "nope", "steps": []})
        with self.assertRaisesRegex(ProjectError, "Connection 1"):
            normalize_project({"connections": ["nope"], "steps": []})


@unittest.skipUnless(HAVE_POSTGRES_TEST_SERVER, "psycopg and pgserver are needed for PostgreSQL integration tests")
class PostgresDatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._pg_tmp = tempfile.TemporaryDirectory(prefix="pymorph-pg-")
        # Let pgserver create the data folder: Python 3.12+ temp folders have an owner-only
        # ACL on Windows that the bundled initdb cannot use.
        cls.pgdir = str(Path(cls._pg_tmp.name) / "pgdata")
        cls.server = pgserver.get_server(cls.pgdir, cleanup_mode="delete")
        uri = cls.server.get_uri()
        cls.pg_info = conninfo_to_dict(uri)
        with psycopg.connect(uri, autocommit=True) as db:
            db.execute("DROP TABLE IF EXISTS refresh_orders, readonly_orders, orders CASCADE")
            db.execute("CREATE TABLE orders (id integer PRIMARY KEY, region text, amount numeric(10, 2), qty integer, paid boolean, created_at timestamptz, meta jsonb)")
            db.execute(
                "INSERT INTO orders VALUES "
                "(1, 'West', 10.50, 2, true, '2026-01-02 03:04:05+00', '{\"a\":1}'), "
                "(2, 'East', 20.00, 1, false, '2026-01-03 00:00:00+00', NULL)"
            )
            db.execute("CREATE VIEW v_orders AS SELECT region, amount FROM orders")
            db.execute("CREATE MATERIALIZED VIEW mv_orders AS SELECT region, sum(amount) AS total FROM orders GROUP BY region")
            db.execute("CREATE TABLE refresh_orders (id integer PRIMARY KEY, amount integer)")
            db.execute("INSERT INTO refresh_orders VALUES (1, 10)")
            db.execute("CREATE TABLE readonly_orders (id integer PRIMARY KEY, name text)")
            db.execute("INSERT INTO readonly_orders VALUES (1, 'a'), (2, 'b')")

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            cls.server.cleanup()
        finally:
            cls._pg_tmp.cleanup()

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        info = self.pg_info
        self.connection = {
            "id": "conn_pg",
            "name": "Postgres test",
            "kind": "postgres",
            # pgserver uses a Unix socket folder on POSIX and TCP on Windows.
            "host": str(info.get("host") or self.pgdir),
            "port": int(info.get("port") or 5432),
            "database": str(info.get("dbname") or "postgres"),
            "user": str(info.get("user") or "postgres"),
            "password": str(info.get("password") or ""),
            "ssl_mode": "disable",
        }

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_test_connection_and_list_tables(self):
        info = test_connection(self.connection, str(self.tmp))
        self.assertTrue(info["ok"])
        self.assertIn("PostgreSQL", info["message"])
        self.assertIn("database 'postgres'", info["message"])
        tables = list_connection_tables(self.connection, str(self.tmp))
        names = {(item["schema"], item["name"]): item["type"] for item in tables}
        self.assertEqual(names[("public", "orders")], "table")
        self.assertEqual(names[("public", "v_orders")], "view")
        self.assertEqual(names[("public", "mv_orders")], "materialized view")
        self.assertEqual(tables[0]["schema"], "public")

    def test_load_table_and_queries(self):
        table = load_database(self.connection, {"mode": "table", "schema": "public", "table": "orders"}, str(self.tmp))
        self.assertEqual(table.columns, ["id", "region", "amount", "qty", "paid", "created_at", "meta"])
        self.assertEqual(table.rows[0][:5], [1, "West", 10.5, 2, True])
        self.assertEqual(table.rows[0][5], "2026-01-02 03:04:05+00:00")
        self.assertEqual(table.rows[0][6], '{"a":1}')
        self.assertEqual(table.rows[1][:5], [2, "East", 20, 1, False])

        summary = load_database(
            self.connection,
            {
                "mode": "query",
                "query": "WITH paid AS (SELECT * FROM public.orders WHERE paid) "
                "SELECT region, sum(amount) AS total, count(*) AS n FROM paid GROUP BY region ORDER BY total DESC",
            },
            str(self.tmp),
        )
        self.assertEqual(summary.columns, ["region", "total", "n"])
        self.assertEqual(summary.rows, [["West", 10.5, 1]])

        percent = load_database(
            self.connection,
            {"mode": "query", "query": "SELECT region FROM public.orders WHERE region LIKE '%est'"},
            str(self.tmp),
        )
        self.assertEqual(percent.rows, [["West"]])

        duplicate = load_database(
            self.connection, {"mode": "query", "query": "SELECT 1 AS x, 2 AS x"}, str(self.tmp)
        )
        self.assertEqual(duplicate.columns, ["x", "x_2"])
        self.assertEqual(duplicate.rows, [[1, 2]])

    def test_read_only_queries_cannot_change_postgres(self):
        statements = [
            "INSERT INTO public.readonly_orders VALUES (3, 'c')",
            "UPDATE public.readonly_orders SET name = 'z'",
            "DELETE FROM public.readonly_orders",
            "CREATE TABLE public.hacked (x integer)",
            "SET default_transaction_read_only = off; COMMIT; INSERT INTO public.readonly_orders VALUES (4, 'd')",
            "COMMIT; INSERT INTO public.readonly_orders VALUES (5, 'e')",
            "SELECT 1; DELETE FROM public.readonly_orders",
            "SET default_transaction_read_only = off",
        ]
        for sql in statements:
            with self.subTest(sql=sql):
                with self.assertRaises(StepError) as caught:
                    load_database(self.connection, {"mode": "query", "query": sql}, str(self.tmp))
                if sql != "SET default_transaction_read_only = off":
                    self.assertRegex(str(caught.exception), "read-only|one SQL statement|one SELECT statement|did not return rows")
        with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM public.readonly_orders").fetchone()[0], 2)
            self.assertEqual(
                db.execute("SELECT count(*) FROM information_schema.tables WHERE table_name = 'hacked'").fetchone()[0], 0
            )

    def test_database_step_refreshes_with_workflow(self):
        project = {
            "version": 1,
            "name": "Postgres flow",
            "description": "",
            "connections": [self.connection],
            "steps": [
                {"id": "db", "type": "database", "name": "Refresh orders", "config": {"connection": "conn_pg", "mode": "table", "schema": "public", "table": "refresh_orders"}},
                {"id": "total", "type": "aggregate", "name": "Total", "config": {"group_by": [], "aggregations": [{"column": "amount", "op": "sum", "as": "amount"}]}},
            ],
        }
        first = run_project(project, str(self.tmp))
        self.assertTrue(first["ok"], [item["error"] for item in first["results"]])
        self.assertEqual(first["results"][1]["rows"], [[10]])
        with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
            db.execute("INSERT INTO public.refresh_orders VALUES (2, 5)")
        try:
            second = run_project(project, str(self.tmp))
            self.assertTrue(second["ok"], [item["error"] for item in second["results"]])
            self.assertEqual(second["results"][0]["row_count"], 2)
            self.assertEqual(second["results"][1]["rows"], [[15]])
        finally:
            with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
                db.execute("DELETE FROM public.refresh_orders WHERE id = 2")

    def test_write_database_table_replace_append_and_errors(self):
        table = Table(
            ["region", "orders", "paid", "note"],
            [["North", 2, True, "ok"], ["South", 0, False, None], ["East", None, True, "7"]],
        )
        try:
            target, count = write_database_table(table, self.connection, {"schema": "public", "table": "export summary", "mode": "replace"}, str(self.tmp))
            self.assertEqual((target, count), ("public.export summary", 3))
            with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
                columns = db.execute(
                    "SELECT column_name, data_type FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND table_name = 'export summary' ORDER BY ordinal_position"
                ).fetchall()
                self.assertEqual(columns, [("region", "text"), ("orders", "bigint"), ("paid", "boolean"), ("note", "text")])
                rows = db.execute(
                    'SELECT region, orders, paid, note FROM public."export summary" ORDER BY region'
                ).fetchall()
                self.assertEqual(rows, [("East", None, True, "7"), ("North", 2, True, "ok"), ("South", 0, False, None)])

            target, count = write_database_table(table, self.connection, {"schema": "public", "table": "export summary", "mode": "append"}, str(self.tmp))
            self.assertEqual((target, count), ("public.export summary", 3))
            with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM public."export summary"').fetchone()[0], 6)

            with self.assertRaisesRegex(StepError, "was not found in schema 'public'"):
                write_database_table(table, self.connection, {"schema": "public", "table": "export_missing", "mode": "append"}, str(self.tmp))
            with self.assertRaisesRegex(StepError, "does not have these columns: other"):
                write_database_table(
                    Table(["region", "other"], [["X", 1]]), self.connection,
                    {"schema": "public", "table": "export summary", "mode": "append"}, str(self.tmp),
                )

            target, count = write_database_table(
                Table(["id", "flag", "ratio"], [[1, True, 1.5], [2, False, None]]), self.connection,
                {"schema": "", "table": "export_plain", "mode": "replace"}, str(self.tmp),
            )
            self.assertEqual((target, count), ("export_plain", 2))
            with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
                columns = db.execute(
                    "SELECT column_name, data_type FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND table_name = 'export_plain' ORDER BY ordinal_position"
                ).fetchall()
                self.assertEqual(columns, [("id", "bigint"), ("flag", "boolean"), ("ratio", "double precision")])
        finally:
            with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
                db.execute('DROP TABLE IF EXISTS public."export summary", public.export_plain CASCADE')

    def test_write_database_table_append_is_atomic(self):
        with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
            db.execute("DROP TABLE IF EXISTS public.export_checked CASCADE")
            db.execute("CREATE TABLE public.export_checked (amount double precision CHECK (amount > 0))")
        try:
            with self.assertRaisesRegex(StepError, "Could not write PostgreSQL table 'public.export_checked'"):
                write_database_table(
                    Table(["amount"], [[5.0], [-1.0]]), self.connection,
                    {"schema": "public", "table": "export_checked", "mode": "append"}, str(self.tmp),
                )
            with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM public.export_checked").fetchone()[0], 0)
        finally:
            with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
                db.execute("DROP TABLE IF EXISTS public.export_checked CASCADE")

    def test_database_export_step_previews_without_writing_and_writes_on_run(self):
        project = {
            "version": 1,
            "name": "Postgres export flow",
            "description": "",
            "connections": [self.connection],
            "steps": [
                {
                    "id": "db", "type": "database", "name": "Paid by region",
                    "config": {"connection": "conn_pg", "mode": "query", "query": "SELECT region, count(*) AS orders, sum(amount) AS total FROM public.orders WHERE paid GROUP BY region ORDER BY region"},
                },
                {
                    "id": "out", "type": "db_export", "name": "Write paid by region",
                    "config": {"connection": "conn_pg", "mode": "replace", "schema": "public", "table": "export_flow"},
                },
            ],
        }
        try:
            preview = run_project(project, str(self.tmp), execute_exports=False)
            self.assertTrue(preview["ok"], [item["error"] for item in preview["results"]])
            self.assertEqual(preview["exported"], [])
            preview_out = preview["results"][1]
            self.assertEqual(preview_out["rows"], [["West", 1, 10.5]])
            self.assertFalse(preview_out["exported"])
            self.assertTrue(preview_out["will_export"])
            self.assertEqual(preview_out["export_kind"], "database")
            self.assertEqual(preview_out["export_target"], "public.export_flow")
            self.assertEqual(preview_out["warnings"][0], "Preview does not change the database. Press Run to replace table public.export_flow.")
            with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
                self.assertIsNone(db.execute("SELECT to_regclass('public.export_flow')").fetchone()[0])

            run = run_project(project, str(self.tmp), execute_exports=True)
            self.assertTrue(run["ok"], [item["error"] for item in run["results"]])
            run_out = run["results"][1]
            self.assertTrue(run_out["exported"])
            self.assertEqual(run_out["export_kind"], "database")
            self.assertEqual(run_out["export_target"], "public.export_flow")
            self.assertEqual(run_out["export_rows"], 1)
            self.assertEqual(run["exported"], [{"step_id": "out", "kind": "database", "target": "public.export_flow", "rows": 1}])
            with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
                rows = db.execute("SELECT region, orders, total FROM public.export_flow").fetchall()
                self.assertEqual(rows, [("West", 1, 10.5)])
        finally:
            with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
                db.execute("DROP TABLE IF EXISTS public.export_flow CASCADE")

    def test_password_environment_reference_and_errors(self):
        connection = {**self.connection, "password": "${PYMORPH_TEST_PASSWORD}"}
        previous = os.environ.pop("PYMORPH_TEST_PASSWORD", None)
        try:
            with self.assertRaisesRegex(StepError, "PYMORPH_TEST_PASSWORD is not set"):
                test_connection(connection, str(self.tmp))
            os.environ["PYMORPH_TEST_PASSWORD"] = "not-used-with-trust-auth"
            self.assertTrue(test_connection(connection, str(self.tmp))["ok"])
        finally:
            if previous is None:
                os.environ.pop("PYMORPH_TEST_PASSWORD", None)
            else:
                os.environ["PYMORPH_TEST_PASSWORD"] = previous

        bad_cases = [
            ({**self.connection, "database": ""}, {}, "database name"),
            ({**self.connection, "user": ""}, {}, "user name"),
            ({**self.connection, "port": "abc"}, {}, "Port must be"),
            ({**self.connection, "port": 70000}, {}, "Port must be"),
            ({**self.connection, "ssl_mode": "bogus"}, {}, "SSL mode"),
            ({**self.connection, "host": "127.0.0.1", "port": 1}, {}, "Could not connect to PostgreSQL"),
        ]
        for connection_item, config, message in bad_cases:
            with self.subTest(message=message):
                with self.assertRaisesRegex(StepError, message):
                    load_database(connection_item, {"mode": "query", "query": "SELECT 1", **config}, str(self.tmp))

        with self.assertRaisesRegex(StepError, "Choose a table or view"):
            load_database(self.connection, {"mode": "table", "schema": "public", "table": ""}, str(self.tmp))
        with self.assertRaisesRegex(StepError, "Enter a SQL query"):
            load_database(self.connection, {"mode": "query", "query": " "}, str(self.tmp))
        with self.assertRaisesRegex(StepError, "does not exist"):
            load_database(self.connection, {"mode": "table", "schema": "public", "table": "missing_table"}, str(self.tmp))
        with self.assertRaisesRegex(StepError, "more than one SQL statement"):
            load_database(self.connection, {"mode": "query", "query": "SELECT 1; SELECT 2"}, str(self.tmp))
        with self.assertRaisesRegex(StepError, "read-only|did not return rows"):
            load_database(self.connection, {"mode": "query", "query": "DELETE FROM public.readonly_orders"}, str(self.tmp))


if __name__ == "__main__":
    unittest.main()
