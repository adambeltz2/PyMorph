"""Tests for the optional MySQL and SQL Server database drivers using fake DB-API modules."""

from __future__ import annotations

import sys
import types
import unittest
from unittest import mock

from pymorph.databases import (
    clean_connection,
    list_connection_tables,
    load_database,
    test_connection,
    write_database_table,
)
from pymorph.table import StepError, Table


class FakeCursor:
    def __init__(self, db):
        self.db = db
        self.description = None
        self._rows: list[tuple] = []

    def execute(self, sql, params=None):
        self.db.log.append(("execute", sql, params))
        self.description = None
        self._rows = []
        upper = " ".join(sql.split()).upper()
        if upper == "SELECT VERSION()":
            self.description = (("VERSION()",),)
            self._rows = [("8.0.36",)]
        elif "@@VERSION" in upper:
            self.description = (("version",),)
            self._rows = [("Microsoft SQL Server 2022\nsecond line",)]
        elif "SELECT 1" == upper:
            self.description = (("1",),)
            self._rows = [(1,)]
        elif "INFORMATION_SCHEMA.TABLES" in upper or "INFORMATION_SCHEMA.TABLES" in sql.upper():
            if self.db.kind == "mysql":
                self.description = (("TABLE_SCHEMA",), ("TABLE_NAME",), ("TABLE_TYPE",))
                self._rows = [("shop", "orders", "BASE TABLE"), ("shop", "paid_orders", "VIEW")]
            else:
                self.description = (("TABLE_SCHEMA",), ("TABLE_NAME",), ("TABLE_TYPE",))
                self._rows = [("sales", "invoice", "BASE TABLE"), ("dbo", "orders", "BASE TABLE")]
        elif "INFORMATION_SCHEMA.COLUMNS" in upper or "INFORMATION_SCHEMA.COLUMNS" in sql:
            self.description = (("COLUMN_NAME",),)
            self._rows = [("id",), ("name",)]
        elif upper.startswith("SELECT DISTINCT"):
            self.description = (("id",),)
            self._rows = [(1,)]
        elif upper.startswith("SELECT * FROM"):
            self.description = (("id",), ("name",))
            self._rows = [(1, "Ann"), (2, "Bob")]
        elif upper.startswith("SELECT 1"):
            self.description = (("1",),)
            self._rows = [(1,)]
        elif "information_schema.columns" in sql.lower():
            self.description = (("COLUMN_NAME",),)
            self._rows = [("id",), ("name",)]
        return self

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

    def executemany(self, sql, rows):
        self.db.log.append(("executemany", sql, [list(row) for row in rows]))

    def close(self):
        self.db.log.append(("cursor.close",))


class FakeConnection:
    def __init__(self, log, kind):
        self.log = log
        self.kind = kind

    def cursor(self):
        self.log.append(("cursor",))
        return FakeCursor(self)

    def commit(self):
        self.log.append(("commit",))

    def rollback(self):
        self.log.append(("rollback",))

    def close(self):
        self.log.append(("close",))


def fake_mysql_module(log: list, fail_connect: bool = False):
    module = types.ModuleType("pymysql")

    def connect(**kwargs):
        log.append(("connect", kwargs))
        if fail_connect:
            raise RuntimeError("connection refused")
        return FakeConnection(log, "mysql")

    module.connect = connect
    return module


def fake_pyodbc_module(log: list, fail_connect: bool = False):
    module = types.ModuleType("pyodbc")
    module.drivers = lambda: ["ODBC Driver 18 for SQL Server", "SQLite3"]

    def connect(conn_str, timeout=None):
        log.append(("connect", conn_str, timeout))
        if fail_connect:
            raise RuntimeError("login failed")
        return FakeConnection(log, "sqlserver")

    module.connect = connect
    return module


class FakeDriverDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.mysql = {
            "id": "my",
            "name": "Shop",
            "kind": "mysql",
            "host": "db.local",
            "port": 3307,
            "database": "shop",
            "user": "reader",
            "password": "secret",
        }
        self.sqlserver = {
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
        self.table = Table(["id", "name"], [[1, "Ann"], [2, "Bob"]])

    def test_clean_connection_defaults(self):
        mysql = clean_connection({"kind": "mysql", "name": "M", "port": "bad", "database": "d", "user": "u"})
        self.assertEqual(mysql["host"], "localhost")
        self.assertEqual(mysql["port"], 3306)
        self.assertEqual(mysql["kind"], "mysql")
        sqlserver = clean_connection({"kind": "sqlserver", "database": "d", "user": "u", "port": 0})
        self.assertEqual(sqlserver["port"], 1433)
        self.assertEqual(sqlserver["schema"], "dbo")
        self.assertEqual(sqlserver["driver"], "")

    def test_mysql_test_list_load_and_errors(self):
        log: list = []
        with mock.patch.dict(sys.modules, {"pymysql": fake_mysql_module(log)}):
            result = test_connection(self.mysql, None)
            self.assertIn("Connected to MySQL 8.0.36", result["message"])
            self.assertEqual(result["tables"], 2)
            connect = [entry for entry in log if entry[0] == "connect"][0][1]
            self.assertEqual(connect["host"], "db.local")
            self.assertEqual(connect["port"], 3307)
            self.assertEqual(connect["database"], "shop")
            self.assertEqual(connect["password"], "secret")

            tables = list_connection_tables(self.mysql, None)
            self.assertEqual(
                tables,
                [
                    {"schema": "shop", "name": "orders", "type": "table"},
                    {"schema": "shop", "name": "paid_orders", "type": "view"},
                ],
            )

            log.clear()
            loaded = load_database(self.mysql, {"mode": "table", "table": "orders"}, None)
            self.assertEqual(loaded.columns, ["id", "name"])
            self.assertEqual(loaded.rows, [[1, "Ann"], [2, "Bob"]])
            executes = [entry[1] for entry in log if entry[0] == "execute"]
            self.assertIn("START TRANSACTION READ ONLY", executes)
            self.assertIn("SELECT * FROM `shop`.`orders`", executes)
            self.assertIn(("rollback",), log)
            self.assertIn(("close",), log)

        with mock.patch.dict(sys.modules, {"pymysql": fake_mysql_module([], fail_connect=True)}):
            with self.assertRaisesRegex(StepError, "Could not connect to MySQL at db.local:3307"):
                load_database(self.mysql, {"mode": "query", "query": "SELECT 1"}, None)

        with mock.patch.dict(sys.modules, {"pymysql": None}):
            with self.assertRaisesRegex(StepError, "pymysql"):
                load_database(self.mysql, {"mode": "query", "query": "SELECT 1"}, None)

        with mock.patch.dict(sys.modules, {"pymysql": fake_mysql_module([])}):
            with self.assertRaisesRegex(StepError, "Enter a MySQL database name"):
                load_database({**self.mysql, "database": ""}, {"mode": "query", "query": "SELECT 1"}, None)

    def test_mysql_export_replace_and_append_skip(self):
        log: list = []
        with mock.patch.dict(sys.modules, {"pymysql": fake_mysql_module(log)}):
            target, count = write_database_table(
                self.table, self.mysql, {"table": "orders_out", "schema": "shop", "mode": "replace"}, None
            )
            self.assertEqual((target, count), ("shop.orders_out", 2))
            executes = [entry for entry in log if entry[0] == "execute"]
            self.assertIn(executes[0][1], ("DROP TABLE IF EXISTS `shop`.`orders_out`",))
            create = [entry[1] for entry in executes if entry[1].startswith("CREATE TABLE")][0]
            self.assertIn("`id` BIGINT", create)
            self.assertIn("`name` LONGTEXT", create)
            insert = [entry for entry in log if entry[0] == "executemany"][0]
            self.assertIn("INSERT INTO `shop`.`orders_out` (`id`, `name`) VALUES (%s, %s)", insert[1])
            self.assertEqual(insert[2], [[1, "Ann"], [2, "Bob"]])
            self.assertIn(("commit",), log)
            self.assertIn(("close",), log)

            log.clear()
            target, count = write_database_table(
                self.table,
                self.mysql,
                {"table": "orders_out", "mode": "append", "skip_existing": True, "key_columns": ["id"]},
                None,
            )
            insert = [entry for entry in log if entry[0] == "executemany"][0]
            self.assertEqual(insert[2], [[2, "Bob"]])
            self.assertEqual((target, count), ("orders_out", 1))

    def test_sqlserver_test_list_load_and_errors(self):
        log: list = []
        with mock.patch.dict(sys.modules, {"pyodbc": fake_pyodbc_module(log)}):
            result = test_connection(self.sqlserver, None)
            self.assertIn("Connected to SQL Server", result["message"])
            self.assertEqual(result["tables"], 2)
            connect = [entry for entry in log if entry[0] == "connect"][0]
            self.assertIn("DRIVER={ODBC Driver 18 for SQL Server}", connect[1])
            self.assertIn("SERVER=sql.local,1433", connect[1])
            self.assertIn("DATABASE=shop", connect[1])
            self.assertIn("UID=sa", connect[1])

            tables = list_connection_tables(self.sqlserver, None)
            self.assertEqual(
                tables,
                [
                    {"schema": "dbo", "name": "orders", "type": "table"},
                    {"schema": "sales", "name": "invoice", "type": "table"},
                ],
            )

            log.clear()
            loaded = load_database(self.sqlserver, {"mode": "table", "table": "orders"}, None)
            self.assertEqual(loaded.rows, [[1, "Ann"], [2, "Bob"]])
            executes = [entry[1] for entry in log if entry[0] == "execute"]
            self.assertIn("SELECT * FROM [dbo].[orders]", executes)
            self.assertIn(("close",), log)

        with mock.patch.dict(sys.modules, {"pyodbc": fake_pyodbc_module([], fail_connect=True)}):
            with self.assertRaisesRegex(StepError, "Could not connect to SQL Server at sql.local:1433"):
                load_database(self.sqlserver, {"mode": "query", "query": "SELECT 1"}, None)

        with mock.patch.dict(sys.modules, {"pyodbc": None}):
            with self.assertRaisesRegex(StepError, "pyodbc"):
                test_connection(self.sqlserver, None)

    def test_sqlserver_export_replace_and_append(self):
        log: list = []
        with mock.patch.dict(sys.modules, {"pyodbc": fake_pyodbc_module(log)}):
            target, count = write_database_table(
                self.table, self.sqlserver, {"table": "orders_out", "mode": "replace"}, None
            )
            self.assertEqual((target, count), ("dbo.orders_out", 2))
            executes = [entry for entry in log if entry[0] == "execute"]
            self.assertIn("DROP TABLE IF EXISTS [dbo].[orders_out]", [entry[1] for entry in executes])
            create = [entry[1] for entry in executes if entry[1].startswith("CREATE TABLE")][0]
            self.assertIn("[id] BIGINT", create)
            self.assertIn("[name] NVARCHAR(MAX)", create)
            insert = [entry for entry in log if entry[0] == "executemany"][0]
            self.assertIn("INSERT INTO [dbo].[orders_out] ([id], [name]) VALUES (?, ?)", insert[1])

            log.clear()
            target, count = write_database_table(
                self.table,
                self.sqlserver,
                {"table": "orders_out", "mode": "append", "skip_existing": True, "key_columns": ["id"]},
                None,
            )
            insert = [entry for entry in log if entry[0] == "executemany"][0]
            self.assertEqual(insert[2], [[2, "Bob"]])
            self.assertEqual((target, count), ("dbo.orders_out", 1))

    def test_sqlserver_plan_export_uses_schema(self):
        from pymorph.databases import plan_database_export

        self.assertEqual(
            plan_database_export(self.sqlserver, {"table": "orders_out", "mode": "replace", "schema": "sales"}),
            ("replace", "sales.orders_out"),
        )
        self.assertEqual(
            plan_database_export(self.mysql, {"table": "orders_out", "mode": "append", "schema": "shop"}),
            ("append", "shop.orders_out"),
        )


if __name__ == "__main__":
    unittest.main()
