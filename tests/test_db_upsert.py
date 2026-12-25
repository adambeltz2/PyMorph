"""Tests for the Update or insert rows (upsert) database export mode."""

from __future__ import annotations

import sqlite3
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from pymorph.databases import load_database, plan_database_export, upsert_settings, write_database_table
from pymorph.table import StepError, Table

try:
    import duckdb  # noqa: F401

    HAVE_DUCKDB = True
except ImportError:
    HAVE_DUCKDB = False

try:
    import pgserver  # type: ignore
    import psycopg  # type: ignore
    from psycopg.conninfo import conninfo_to_dict

    HAVE_POSTGRES_TEST_SERVER = True
except ImportError:
    HAVE_POSTGRES_TEST_SERVER = False


def sqlite_rows(path: Path, sql: str) -> list[tuple]:
    db = sqlite3.connect(str(path))
    try:
        return db.execute(sql).fetchall()
    finally:
        db.close()


class SqliteUpsertTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.db_path = self.tmp / "upsert.db"
        sqlite3.connect(str(self.db_path)).close()
        self.connection = {"kind": "sqlite", "path": "upsert.db"}

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _create_items(self) -> None:
        target, count = write_database_table(
            Table(["id", "name", "status"], [[1, "Ann", "new"], [2, "Bob", "new"], [3, "Cy", "new"]]),
            self.connection,
            {"table": "items", "mode": "replace"},
            str(self.tmp),
        )
        self.assertEqual((target, count), ("items", 3))

    def test_upsert_updates_existing_rows_and_inserts_new_rows(self) -> None:
        self._create_items()
        target, count = write_database_table(
            Table(
                ["id", "name", "status"],
                [[2, "Bobby", "old"], [3, "Cy", "ok"], [4, "Dee", "new"]],
            ),
            self.connection,
            {"table": "items", "mode": "upsert", "key_columns": ["id"]},
            str(self.tmp),
        )
        self.assertEqual((target, count), ("items", 3))
        self.assertEqual(
            sqlite_rows(self.db_path, "SELECT id, name, status FROM items ORDER BY id"),
            [(1, "Ann", "new"), (2, "Bobby", "old"), (3, "Cy", "ok"), (4, "Dee", "new")],
        )

    def test_upsert_composite_keys_and_custom_update_columns(self) -> None:
        write_database_table(
            Table(
                ["region", "order_id", "amount", "note"],
                [["West", 10, 1.5, "keep"], ["East", 11, 2.0, "old"]],
            ),
            self.connection,
            {"table": "orders", "mode": "replace"},
            str(self.tmp),
        )
        target, count = write_database_table(
            Table(
                ["region", "order_id", "amount", "note"],
                [["West", 10, 9.9, "changed"], ["East", 12, 3.0, "new row"]],
            ),
            self.connection,
            {
                "table": "orders",
                "mode": "upsert",
                "key_columns": "region, order_id",
                "update_columns": "amount",
            },
            str(self.tmp),
        )
        self.assertEqual((target, count), ("orders", 2))
        self.assertEqual(
            sqlite_rows(self.db_path, "SELECT region, order_id, amount, note FROM orders ORDER BY region, order_id"),
            [("East", 11, 2.0, "old"), ("East", 12, 3.0, "new row"), ("West", 10, 9.9, "keep")],
        )

    def test_upsert_creates_the_table_when_it_is_missing(self) -> None:
        target, count = write_database_table(
            Table(
                ["id", "name", "active", "ratio"],
                [[1, "Ann", True, 1.5], [2, "Bob", False, None]],
            ),
            self.connection,
            {"table": "created", "mode": "upsert", "key_columns": ["id"]},
            str(self.tmp),
        )
        self.assertEqual((target, count), ("created", 2))
        columns = [(row[1], row[2]) for row in sqlite_rows(self.db_path, "PRAGMA table_info(created)")]
        self.assertEqual(columns, [("id", "INTEGER"), ("name", "TEXT"), ("active", "INTEGER"), ("ratio", "REAL")])
        self.assertEqual(
            sqlite_rows(self.db_path, "SELECT id, name, active, ratio FROM created ORDER BY id"),
            [(1, "Ann", 1, 1.5), (2, "Bob", 0, None)],
        )

    def test_upsert_empty_incoming_table_and_all_key_table(self) -> None:
        target, count = write_database_table(
            Table(["id", "name"], []),
            self.connection,
            {"table": "empty_new", "mode": "upsert", "key_columns": ["id"]},
            str(self.tmp),
        )
        self.assertEqual((target, count), ("empty_new", 0))
        columns = [row[1] for row in sqlite_rows(self.db_path, "PRAGMA table_info(empty_new)")]
        self.assertEqual(columns, ["id", "name"])

        self._create_items()
        target, count = write_database_table(
            Table(["id", "name", "status"], []),
            self.connection,
            {"table": "items", "mode": "upsert", "key_columns": ["id"]},
            str(self.tmp),
        )
        self.assertEqual((target, count), ("items", 0))
        self.assertEqual(sqlite_rows(self.db_path, "SELECT count(*) FROM items"), [(3,)])

        target, count = write_database_table(
            Table(["id"], [[1], [9]]),
            self.connection,
            {"table": "ids", "mode": "replace"},
            str(self.tmp),
        )
        self.assertEqual((target, count), ("ids", 2))
        # All columns are key columns: the matched row has nothing to update and counts as 0.
        target, count = write_database_table(
            Table(["id"], [[1], [2]]),
            self.connection,
            {"table": "ids", "mode": "upsert", "key_columns": ["id"]},
            str(self.tmp),
        )
        self.assertEqual((target, count), ("ids", 1))
        self.assertEqual(sqlite_rows(self.db_path, "SELECT id FROM ids ORDER BY id"), [(1,), (2,), (9,)])

    def test_upsert_duplicate_keys_in_one_batch_apply_in_order(self) -> None:
        self._create_items()
        target, count = write_database_table(
            Table(
                ["id", "name", "status"],
                [[1, "First", "a"], [1, "Second", "b"], [5, "New", "c"]],
            ),
            self.connection,
            {"table": "items", "mode": "upsert", "key_columns": ["id"]},
            str(self.tmp),
        )
        self.assertEqual((target, count), ("items", 3))
        self.assertEqual(
            sqlite_rows(self.db_path, "SELECT name, status FROM items WHERE id = 1"),
            [("Second", "b")],
        )
        self.assertEqual(sqlite_rows(self.db_path, "SELECT count(*) FROM items"), [(4,)])

    def test_upsert_validation_errors(self) -> None:
        self._create_items()
        table = Table(["id", "name", "status"], [[1, "Ann", "new"]])
        cases = [
            ({"table": "items", "mode": "upsert"}, "Choose at least one key column"),
            ({"table": "items", "mode": "upsert", "key_columns": []}, "Choose at least one key column"),
            ({"table": "items", "mode": "upsert", "key_columns": ["nope"]}, "Key column 'nope' was not found"),
            (
                {"table": "items", "mode": "upsert", "key_columns": ["id"], "update_columns": ["nope"]},
                "Update column 'nope' was not found",
            ),
            (
                {"table": "items", "mode": "upsert", "key_columns": ["id"], "update_columns": ["id"]},
                "Key column 'id' cannot be an update column",
            ),
            (
                {"table": "items", "mode": "upsert", "key_columns": ["id"], "skip_existing": True},
                "Skip rows that already exist can be used only with Append rows",
            ),
            ({"table": " ", "mode": "upsert", "key_columns": ["id"]}, "Enter a table name"),
            ({"table": "items", "mode": "bogus"}, "Choose Replace table or Append rows"),
        ]
        for config, message in cases:
            with self.subTest(config=config):
                with self.assertRaisesRegex(StepError, message):
                    write_database_table(table, self.connection, config, str(self.tmp))
        with self.assertRaisesRegex(StepError, "Update or insert rows"):
            write_database_table(table, self.connection, {"table": "items", "mode": "bogus"}, str(self.tmp))

    def test_upsert_target_table_missing_key_or_columns(self) -> None:
        write_database_table(
            Table(["name"], [["Ann"]]),
            self.connection,
            {"table": "no_id", "mode": "replace"},
            str(self.tmp),
        )
        with self.assertRaisesRegex(StepError, "Table 'no_id' is missing key column: id"):
            write_database_table(
                Table(["id", "name"], [[1, "Ann"]]),
                self.connection,
                {"table": "no_id", "mode": "upsert", "key_columns": ["id"]},
                str(self.tmp),
            )
        write_database_table(
            Table(["id"], [[1]]),
            self.connection,
            {"table": "id_only", "mode": "replace"},
            str(self.tmp),
        )
        with self.assertRaisesRegex(StepError, "Table 'id_only' does not have these columns: name"):
            write_database_table(
                Table(["id", "name"], [[1, "Ann"]]),
                self.connection,
                {"table": "id_only", "mode": "upsert", "key_columns": ["id"]},
                str(self.tmp),
            )

    def test_upsert_is_atomic_on_error(self) -> None:
        db = sqlite3.connect(str(self.db_path))
        try:
            db.execute("CREATE TABLE checked (id INTEGER PRIMARY KEY, amount REAL CHECK (amount > 0))")
            db.commit()
        finally:
            db.close()
        with self.assertRaisesRegex(StepError, "Could not write SQLite table 'checked'"):
            write_database_table(
                Table(["id", "amount"], [[1, 5.0], [2, -1.0]]),
                self.connection,
                {"table": "checked", "mode": "upsert", "key_columns": ["id"]},
                str(self.tmp),
            )
        self.assertEqual(sqlite_rows(self.db_path, "SELECT count(*) FROM checked"), [(0,)])

    def test_upsert_settings_and_plan_database_export(self) -> None:
        table = Table(["id", "name", "status"], [[1, "Ann", "new"]])
        keys, updates = upsert_settings(table, {"mode": "upsert", "key_columns": ["id"]})
        self.assertEqual((keys, updates), (["id"], ["name", "status"]))
        keys, updates = upsert_settings(table, {"mode": "upsert", "key_columns": "id, id", "update_columns": ["name"]})
        self.assertEqual((keys, updates), (["id"], ["name"]))
        with self.assertRaisesRegex(StepError, "only with Update or insert rows"):
            upsert_settings(table, {"mode": "replace", "key_columns": ["id"]})
        self.assertEqual(
            plan_database_export({"kind": "sqlite", "path": "x.db"}, {"table": "t", "mode": "upsert"}),
            ("upsert", "t"),
        )
        self.assertEqual(
            plan_database_export(
                {"kind": "mysql", "host": "h", "database": "d", "user": "u"},
                {"table": "t", "mode": "upsert", "schema": "shop"},
            ),
            ("upsert", "shop.t"),
        )


@unittest.skipUnless(HAVE_DUCKDB, "duckdb is needed for DuckDB upsert tests")
class DuckDbUpsertTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        duckdb.connect(str(self.tmp / "upsert.duckdb")).close()
        self.connection = {"kind": "duckdb", "path": "upsert.duckdb"}

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_duckdb_upsert_updates_inserts_and_creates(self) -> None:
        target, count = write_database_table(
            Table(["id", "name", "status"], [[1, "Ann", "new"], [2, "Bob", "new"]]),
            self.connection,
            {"mode": "replace", "table": "items"},
            str(self.tmp),
        )
        self.assertEqual((target, count), ("items", 2))

        target, count = write_database_table(
            Table(["id", "name", "status"], [[2, "Bobby", "old"], [3, "Cy", "new"]]),
            self.connection,
            {"mode": "upsert", "table": "items", "key_columns": ["id"]},
            str(self.tmp),
        )
        self.assertEqual((target, count), ("items", 2))
        loaded = load_database(self.connection, {"mode": "table", "table": "items"}, str(self.tmp))
        rows = sorted(loaded.rows, key=lambda row: row[0])
        self.assertEqual(rows, [[1, "Ann", "new"], [2, "Bobby", "old"], [3, "Cy", "new"]])

        # Partial update with a composite key.
        write_database_table(
            Table(["region", "order_id", "amount", "note"], [["West", 10, 1.5, "keep"]]),
            self.connection,
            {"mode": "replace", "table": "orders"},
            str(self.tmp),
        )
        target, count = write_database_table(
            Table(
                ["region", "order_id", "amount", "note"],
                [["West", 10, 9.9, "changed"], ["East", 12, 3.0, "new"]],
            ),
            self.connection,
            {
                "mode": "upsert",
                "table": "orders",
                "key_columns": ["region", "order_id"],
                "update_columns": ["amount"],
            },
            str(self.tmp),
        )
        self.assertEqual((target, count), ("orders", 2))
        orders = sorted(
            load_database(self.connection, {"mode": "table", "table": "orders"}, str(self.tmp)).rows,
            key=lambda row: (row[0], row[1]),
        )
        self.assertEqual(orders, [["East", 12, 3.0, "new"], ["West", 10, 9.9, "keep"]])

        # Missing target table: create it and insert all rows.
        target, count = write_database_table(
            Table(["id", "name"], [[5, "Eve"]]),
            self.connection,
            {"mode": "upsert", "table": "created", "key_columns": ["id"]},
            str(self.tmp),
        )
        self.assertEqual((target, count), ("created", 1))

        # Missing key column in an existing table.
        write_database_table(
            Table(["name"], [["Ann"]]),
            self.connection,
            {"mode": "replace", "table": "no_id"},
            str(self.tmp),
        )
        with self.assertRaisesRegex(StepError, "Table 'no_id' is missing key column: id"):
            write_database_table(
                Table(["id", "name"], [[1, "Ann"]]),
                self.connection,
                {"mode": "upsert", "table": "no_id", "key_columns": ["id"]},
                str(self.tmp),
            )


@unittest.skipUnless(HAVE_POSTGRES_TEST_SERVER, "psycopg and pgserver are needed for PostgreSQL upsert tests")
class PostgresUpsertTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._pg_tmp = tempfile.TemporaryDirectory(prefix="pymorph-pg-upsert-")
        # Let pgserver create the data folder: Python 3.12+ temp folders have an owner-only
        # ACL on Windows that the bundled initdb cannot use.
        cls.pgdir = str(Path(cls._pg_tmp.name) / "pgdata")
        cls.server = pgserver.get_server(cls.pgdir, cleanup_mode="delete")
        cls.pg_info = conninfo_to_dict(cls.server.get_uri())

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
        with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
            db.execute(
                "DROP TABLE IF EXISTS public.pg_items, public.pg_orders, public.pg_created, public.pg_no_id CASCADE"
            )

    def tearDown(self) -> None:
        with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
            db.execute(
                "DROP TABLE IF EXISTS public.pg_items, public.pg_orders, public.pg_created, public.pg_no_id CASCADE"
            )
        self._tmp.cleanup()

    def test_postgres_upsert_updates_inserts_and_creates(self) -> None:
        target, count = write_database_table(
            Table(["id", "name", "status"], [[1, "Ann", "new"], [2, "Bob", "new"]]),
            self.connection,
            {"schema": "public", "table": "pg_items", "mode": "replace"},
            str(self.tmp),
        )
        self.assertEqual((target, count), ("public.pg_items", 2))

        target, count = write_database_table(
            Table(["id", "name", "status"], [[2, "Bobby", "old"], [3, "Cy", "new"]]),
            self.connection,
            {"schema": "public", "table": "pg_items", "mode": "upsert", "key_columns": ["id"]},
            str(self.tmp),
        )
        self.assertEqual((target, count), ("public.pg_items", 2))
        with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
            rows = db.execute("SELECT id, name, status FROM public.pg_items ORDER BY id").fetchall()
        self.assertEqual(rows, [(1, "Ann", "new"), (2, "Bobby", "old"), (3, "Cy", "new")])

        write_database_table(
            Table(["region", "order_id", "amount", "note"], [["West", 10, 1.5, "keep"]]),
            self.connection,
            {"schema": "public", "table": "pg_orders", "mode": "replace"},
            str(self.tmp),
        )
        target, count = write_database_table(
            Table(
                ["region", "order_id", "amount", "note"],
                [["West", 10, 9.9, "changed"], ["East", 12, 3.0, "new"]],
            ),
            self.connection,
            {
                "schema": "public",
                "table": "pg_orders",
                "mode": "upsert",
                "key_columns": ["region", "order_id"],
                "update_columns": ["amount"],
            },
            str(self.tmp),
        )
        self.assertEqual((target, count), ("public.pg_orders", 2))
        with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
            orders = db.execute(
                "SELECT region, order_id, amount, note FROM public.pg_orders ORDER BY region, order_id"
            ).fetchall()
        self.assertEqual(orders, [("East", 12, 3.0, "new"), ("West", 10, 9.9, "keep")])

        target, count = write_database_table(
            Table(["id", "name"], [[5, "Eve"]]),
            self.connection,
            {"schema": "public", "table": "pg_created", "mode": "upsert", "key_columns": ["id"]},
            str(self.tmp),
        )
        self.assertEqual((target, count), ("public.pg_created", 1))
        with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
            self.assertEqual(db.execute("SELECT id, name FROM public.pg_created").fetchall(), [(5, "Eve")])

        write_database_table(
            Table(["name"], [["Ann"]]),
            self.connection,
            {"schema": "public", "table": "pg_no_id", "mode": "replace"},
            str(self.tmp),
        )
        with self.assertRaisesRegex(StepError, "Table 'pg_no_id' is missing key column: id"):
            write_database_table(
                Table(["id", "name"], [[1, "Ann"]]),
                self.connection,
                {"schema": "public", "table": "pg_no_id", "mode": "upsert", "key_columns": ["id"]},
                str(self.tmp),
            )

    def test_postgres_upsert_rolls_back_on_error(self) -> None:
        with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
            db.execute(
                "CREATE TABLE public.pg_orders (id bigint PRIMARY KEY, amount double precision CHECK (amount > 0))"
            )
        try:
            with self.assertRaisesRegex(StepError, "Could not write PostgreSQL table"):
                write_database_table(
                    Table(["id", "amount"], [[1, 5.0], [2, -1.0]]),
                    self.connection,
                    {"schema": "public", "table": "pg_orders", "mode": "upsert", "key_columns": ["id"]},
                    str(self.tmp),
                )
            with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM public.pg_orders").fetchone()[0], 0)
        finally:
            with psycopg.connect(self.server.get_uri(), autocommit=True) as db:
                db.execute("DROP TABLE IF EXISTS public.pg_orders CASCADE")


class FakeUpsertDb:
    """Small stateful fake for MySQL and SQL Server upsert SQL checks."""

    def __init__(self, columns: list[str], keys: set[tuple], key_indexes: list[int], track_rows: bool = True):
        self.columns = columns
        self.keys = set(keys)
        self.key_indexes = key_indexes
        self.track_rows = track_rows
        self.log: list[tuple] = []


class FakeUpsertCursor:
    def __init__(self, db: FakeUpsertDb):
        self.db = db
        self._rows: list[tuple] = []
        self._found = False

    def execute(self, sql, params=None):
        self.db.log.append(("execute", sql, params))
        upper = " ".join(str(sql).split()).upper()
        self._rows = []
        self._found = False
        if "INFORMATION_SCHEMA.COLUMNS" in upper:
            self._rows = [(name,) for name in self.db.columns]
        elif upper.startswith("SELECT 1 FROM"):
            self._found = tuple(params or ()) in self.db.keys
        elif upper.startswith("INSERT INTO") and self.db.track_rows and params is not None:
            self.db.keys.add(tuple(params[index] for index in self.db.key_indexes))
        return self

    def fetchone(self):
        return (1,) if self._found else None

    def fetchall(self):
        return list(self._rows)

    def executemany(self, sql, rows):
        self.db.log.append(("executemany", sql, [list(row) for row in rows]))
        if self.db.track_rows:
            for row in rows:
                self.db.keys.add(tuple(row[index] for index in self.db.key_indexes))

    def close(self):
        self.db.log.append(("cursor.close",))


class FakeUpsertConnection:
    def __init__(self, db: FakeUpsertDb):
        self.db = db

    def cursor(self):
        return FakeUpsertCursor(self.db)

    def commit(self):
        self.db.log.append(("commit",))

    def rollback(self):
        self.db.log.append(("rollback",))

    def close(self):
        self.db.log.append(("close",))


def fake_mysql(db: FakeUpsertDb):
    module = types.ModuleType("pymysql")

    def connect(**kwargs):
        db.log.append(("connect", kwargs))
        return FakeUpsertConnection(db)

    module.connect = connect
    return module


def fake_pyodbc(db: FakeUpsertDb):
    module = types.ModuleType("pyodbc")
    module.drivers = lambda: ["ODBC Driver 18 for SQL Server"]

    def connect(conn_str, timeout=None):
        db.log.append(("connect", conn_str, timeout))
        return FakeUpsertConnection(db)

    module.connect = connect
    return module


class FakeDriverUpsertTests(unittest.TestCase):
    mysql_connection = {
        "id": "my",
        "name": "Shop",
        "kind": "mysql",
        "host": "db.local",
        "port": 3307,
        "database": "shop",
        "user": "reader",
        "password": "secret",
    }
    sqlserver_connection = {
        "id": "ms",
        "name": "Warehouse",
        "kind": "sqlserver",
        "host": "sql.local",
        "port": 1433,
        "database": "shop",
        "user": "sa",
        "password": "s3cret",
        "schema": "dbo",
    }

    def test_mysql_upsert_sql_update_insert_and_create(self) -> None:
        db = FakeUpsertDb(["id", "name", "status"], keys={(2,)}, key_indexes=[0])
        with mock.patch.dict(sys.modules, {"pymysql": fake_mysql(db)}):
            target, count = write_database_table(
                Table(["id", "name", "status"], [[2, "Bobby", "old"], [4, "Dee", "new"]]),
                self.mysql_connection,
                {"table": "items", "mode": "upsert", "key_columns": ["id"]},
                None,
            )
        self.assertEqual((target, count), ("items", 2))
        executes = [(entry[1], entry[2]) for entry in db.log if entry[0] == "execute"]
        sql = [item[0] for item in executes]
        self.assertIn(
            "SELECT COLUMN_NAME FROM information_schema.columns WHERE table_schema = %s AND table_name = %s",
            sql,
        )
        self.assertIn("SELECT 1 FROM `shop`.`items` WHERE `id` = %s", sql)
        self.assertIn(
            "UPDATE `shop`.`items` SET `name` = %s, `status` = %s WHERE `id` = %s",
            sql,
        )
        self.assertIn(
            "INSERT INTO `shop`.`items` (`id`, `name`, `status`) VALUES (%s, %s, %s)",
            sql,
        )
        self.assertIn(("Bobby", "old", 2), [item[1] for item in executes if item[0].startswith("UPDATE")])
        self.assertIn((4, "Dee", "new"), [item[1] for item in executes if item[0].startswith("INSERT")])
        self.assertIn(("commit",), db.log)
        self.assertIn(("close",), db.log)

        db = FakeUpsertDb([], keys=set(), key_indexes=[0])
        with mock.patch.dict(sys.modules, {"pymysql": fake_mysql(db)}):
            target, count = write_database_table(
                Table(["id", "name"], [[1, "Ann"]]),
                self.mysql_connection,
                {"table": "items", "mode": "upsert", "key_columns": ["id"], "schema": "shop"},
                None,
            )
        self.assertEqual((target, count), ("shop.items", 1))
        executes = [entry for entry in db.log if entry[0] == "execute"]
        self.assertTrue(any(sql.startswith("CREATE TABLE `shop`.`items` (") for _kind, sql, _params in executes))
        inserts = [entry for entry in db.log if entry[0] == "executemany"]
        self.assertEqual(
            inserts[0][1],
            "INSERT INTO `shop`.`items` (`id`, `name`) VALUES (%s, %s)",
        )
        self.assertEqual(inserts[0][2], [[1, "Ann"]])
        self.assertIn(("commit",), db.log)

    def test_mysql_upsert_missing_key_column_rolls_back(self) -> None:
        db = FakeUpsertDb(["name"], keys=set(), key_indexes=[0])
        with mock.patch.dict(sys.modules, {"pymysql": fake_mysql(db)}):
            with self.assertRaisesRegex(StepError, "Table 'items' is missing key column: id"):
                write_database_table(
                    Table(["id", "name"], [[1, "Ann"]]),
                    self.mysql_connection,
                    {"table": "items", "mode": "upsert", "key_columns": ["id"]},
                    None,
                )
        self.assertIn(("rollback",), db.log)
        self.assertIn(("close",), db.log)

    def test_sqlserver_upsert_sql_and_custom_update_columns(self) -> None:
        db = FakeUpsertDb(["id", "name"], keys={(1,)}, key_indexes=[0])
        with mock.patch.dict(sys.modules, {"pyodbc": fake_pyodbc(db)}):
            target, count = write_database_table(
                Table(["id", "name"], [[1, "A2"], [2, "B"]]),
                self.sqlserver_connection,
                {"table": "items", "mode": "upsert", "key_columns": "id"},
                None,
            )
        self.assertEqual((target, count), ("dbo.items", 2))
        executes = [(entry[1], entry[2]) for entry in db.log if entry[0] == "execute"]
        sql = [item[0] for item in executes]
        self.assertIn(
            "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = ? AND TABLE_NAME = ?",
            sql,
        )
        self.assertIn("SELECT 1 FROM [dbo].[items] WHERE [id] = ?", sql)
        self.assertIn("UPDATE [dbo].[items] SET [name] = ? WHERE [id] = ?", sql)
        self.assertIn("INSERT INTO [dbo].[items] ([id], [name]) VALUES (?, ?)", sql)
        self.assertIn(("A2", 1), [item[1] for item in executes if item[0].startswith("UPDATE")])
        self.assertIn((2, "B"), [item[1] for item in executes if item[0].startswith("INSERT")])
        self.assertIn(("commit",), db.log)
        self.assertIn(("close",), db.log)

        db = FakeUpsertDb([], keys=set(), key_indexes=[0])
        with mock.patch.dict(sys.modules, {"pyodbc": fake_pyodbc(db)}):
            target, count = write_database_table(
                Table(["id", "name"], [[1, "Ann"], [2, "Bob"]]),
                self.sqlserver_connection,
                {"table": "items", "mode": "upsert", "key_columns": ["id"]},
                None,
            )
        self.assertEqual((target, count), ("dbo.items", 2))
        executes = [entry for entry in db.log if entry[0] == "execute"]
        self.assertTrue(any(sql.startswith("CREATE TABLE [dbo].[items] (") for _kind, sql, _params in executes))
        inserts = [entry for entry in db.log if entry[0] == "executemany"]
        self.assertEqual(
            inserts[0][1],
            "INSERT INTO [dbo].[items] ([id], [name]) VALUES (?, ?)",
        )
        self.assertIn(("commit",), db.log)


if __name__ == "__main__":
    unittest.main()
