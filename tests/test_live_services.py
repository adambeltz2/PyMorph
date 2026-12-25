"""Live protocol tests for remote files and optional database servers.

These tests use real client libraries, not fakes:

- S3: real ``boto3`` against a local ``moto`` server.
- SFTP: real ``paramiko`` against a local Paramiko SFTP server.
- MySQL and SQL Server: opt-in live database tests. Set
  ``PYMORPH_TEST_MYSQL_HOST`` (and optional ``_PORT``, ``_DATABASE``, ``_USER``,
  ``_PASSWORD``) or ``PYMORPH_TEST_SQLSERVER_HOST`` plus the same fields (and
  optional ``_DRIVER``) to run them. Each test creates and drops its own table.
"""

from __future__ import annotations

import logging
import os
import tempfile
import unittest

from pymorph.databases import load_database, list_connection_tables, test_connection, write_database_table
from pymorph.sources import load_table, load_table_info
from pymorph.table import StepError, Table
from tests.support import SftpHarness, has_module

CSV = b"id,name,amount\n1,Ann,10.5\n2,Bob,20\n3,Cy,7\n"


def _db_settings(prefix: str) -> dict:
    return {
        "host": os.environ.get(f"PYMORPH_TEST_{prefix}_HOST", "").strip(),
        "port": os.environ.get(f"PYMORPH_TEST_{prefix}_PORT", "").strip(),
        "database": os.environ.get(f"PYMORPH_TEST_{prefix}_DATABASE", "").strip(),
        "user": os.environ.get(f"PYMORPH_TEST_{prefix}_USER", "").strip(),
        "password": os.environ.get(f"PYMORPH_TEST_{prefix}_PASSWORD", ""),
        "driver": os.environ.get(f"PYMORPH_TEST_{prefix}_DRIVER", "").strip(),
    }


@unittest.skipUnless(has_module("boto3") and has_module("moto"), "live S3 test needs the boto3 and moto packages")
class LiveS3Tests(unittest.TestCase):
    def test_boto3_loads_objects_from_a_local_s3_server(self):
        from moto.server import ThreadedMotoServer

        server = ThreadedMotoServer(ip_address="127.0.0.1", port=0, verbose=False)
        server.start()
        try:
            host, port = server.get_host_and_port()
            endpoint = f"http://{host}:{port}"
            env = {
                "AWS_ACCESS_KEY_ID": "testing",
                "AWS_SECRET_ACCESS_KEY": "testing",
                "AWS_SESSION_TOKEN": "testing",
                "AWS_DEFAULT_REGION": "us-east-1",
                "AWS_ENDPOINT_URL": endpoint,
                "AWS_ENDPOINT_URL_S3": endpoint,
            }
            old = {key: os.environ.get(key) for key in env}
            os.environ.update(env)
            try:
                import boto3

                client = boto3.client("s3")
                client.create_bucket(Bucket="pymorph-live-bucket")
                client.put_object(Bucket="pymorph-live-bucket", Key="exports/orders.csv", Body=CSV)

                table, warnings = load_table_info(
                    "s3://pymorph-live-bucket/exports/orders.csv",
                    {"format": "auto"},
                    None,
                    preview_rows=2,
                )
                self.assertEqual(table.columns, ["id", "name", "amount"])
                self.assertEqual(table.rows, [[1, "Ann", 10.5], [2, "Bob", 20]])
                self.assertEqual(len(warnings), 1)
                self.assertIn("Preview read the first 2 rows", warnings[0])

                full = load_table("s3://pymorph-live-bucket/exports/orders.csv", {"format": "auto"}, None)
                self.assertEqual(len(full.rows), 3)

                with self.assertRaisesRegex(StepError, "Could not read S3 file"):
                    load_table("s3://pymorph-live-bucket/exports/missing.csv", {"format": "auto"}, None)
            finally:
                for key, value in old.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value
        finally:
            server.stop()


@unittest.skipUnless(has_module("paramiko"), "live SFTP test needs the paramiko package")
class LiveSFTPTests(unittest.TestCase):
    def test_paramiko_loads_files_from_a_local_sftp_server(self):
        transport_logger = logging.getLogger("paramiko.transport")
        old_level = transport_logger.level
        transport_logger.setLevel(logging.CRITICAL)
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "sftp")
            os.makedirs(os.path.join(root, "exports"))
            with open(os.path.join(root, "exports", "orders.csv"), "wb") as handle:
                handle.write(CSV)
            server = SftpHarness(root).start()
            old_password = os.environ.get("PYMORPH_SFTP_PASSWORD")
            old_key = os.environ.get("PYMORPH_SFTP_KEY")
            try:
                os.environ["PYMORPH_SFTP_PASSWORD"] = server.password
                os.environ.pop("PYMORPH_SFTP_KEY", None)
                url = f"sftp://{server.username}@127.0.0.1:{server.port}/exports/orders.csv"

                table, warnings = load_table_info(url, {"format": "auto"}, None, preview_rows=2)
                self.assertEqual(table.columns, ["id", "name", "amount"])
                self.assertEqual(table.rows, [[1, "Ann", 10.5], [2, "Bob", 20]])
                self.assertEqual(len(warnings), 1)
                self.assertIn("Preview read the first 2 rows", warnings[0])

                full = load_table(url, {"format": "auto"}, None)
                self.assertEqual(len(full.rows), 3)

                os.environ["PYMORPH_SFTP_PASSWORD"] = "wrong-password"
                with self.assertRaisesRegex(StepError, "Could not connect to SFTP server '127.0.0.1'"):
                    load_table(url, {"format": "auto"}, None)

                os.environ["PYMORPH_SFTP_PASSWORD"] = server.password
                with self.assertRaisesRegex(StepError, "Could not read SFTP file"):
                    load_table(
                        f"sftp://{server.username}@127.0.0.1:{server.port}/exports/missing.csv",
                        {"format": "auto"},
                        None,
                    )
            finally:
                transport_logger.setLevel(old_level)
                if old_password is None:
                    os.environ.pop("PYMORPH_SFTP_PASSWORD", None)
                else:
                    os.environ["PYMORPH_SFTP_PASSWORD"] = old_password
                if old_key is None:
                    os.environ.pop("PYMORPH_SFTP_KEY", None)
                else:
                    os.environ["PYMORPH_SFTP_KEY"] = old_key
                server.stop()


_MYSQL = _db_settings("MYSQL")
_SQLSERVER = _db_settings("SQLSERVER")


@unittest.skipUnless(
    _MYSQL["host"] and _MYSQL["database"] and _MYSQL["user"],
    "set PYMORPH_TEST_MYSQL_HOST, _DATABASE, and _USER to run the live MySQL test",
)
class LiveMySQLTests(unittest.TestCase):
    def test_pymysql_test_list_load_query_and_export(self):
        settings = _MYSQL
        conn = {
            "id": "live_mysql",
            "name": "Live MySQL",
            "kind": "mysql",
            "host": settings["host"],
            "port": int(settings["port"] or 3306),
            "database": settings["database"],
            "user": settings["user"],
            "password": settings["password"],
        }
        import pymysql

        def cleanup():
            db = pymysql.connect(
                host=conn["host"],
                port=conn["port"],
                user=conn["user"],
                password=conn["password"],
                database=conn["database"],
                connect_timeout=10,
            )
            try:
                with db.cursor() as cursor:
                    cursor.execute("DROP TABLE IF EXISTS `pymorph_live_orders`")
                db.commit()
            finally:
                db.close()

        cleanup()
        try:
            info = test_connection(conn, None)
            self.assertRegex(info["message"], r"^Connected to MySQL \d")
            self.assertEqual(info["tables"], 0)

            source = Table(["id", "name", "active"], [[1, "Ann", True], [2, "Bob", False], [3, "Cy", True]])
            target, count = write_database_table(
                source, conn, {"table": "pymorph_live_orders", "mode": "replace"}, None
            )
            self.assertEqual((target, count), ("pymorph_live_orders", 3))
            self.assertIn("pymorph_live_orders", [item["name"] for item in list_connection_tables(conn, None)])
            target, count = write_database_table(
                Table(["id", "name", "active"], [[2, "Bobby", True], [4, "Dee", False]]),
                conn,
                {
                    "table": "pymorph_live_orders",
                    "mode": "append",
                    "skip_existing": True,
                    "key_columns": ["id"],
                },
                None,
            )
            self.assertEqual((target, count), ("pymorph_live_orders", 1))

            loaded = load_database(conn, {"mode": "table", "table": "pymorph_live_orders"}, None)
            self.assertEqual(loaded.columns, ["id", "name", "active"])
            self.assertEqual(loaded.rows, [[1, "Ann", 1], [2, "Bob", 0], [3, "Cy", 1], [4, "Dee", 0]])

            queried = load_database(
                conn,
                {"mode": "query", "query": "SELECT name, amount FROM (SELECT 'Ann' AS name, 10.5 AS amount) t"},
                None,
            )
            self.assertEqual(queried.columns, ["name", "amount"])
            self.assertEqual(queried.rows, [["Ann", 10.5]])
        finally:
            cleanup()


@unittest.skipUnless(
    _SQLSERVER["host"] and _SQLSERVER["database"] and _SQLSERVER["user"],
    "set PYMORPH_TEST_SQLSERVER_HOST, _DATABASE, and _USER to run the live SQL Server test",
)
class LiveSQLServerTests(unittest.TestCase):
    def test_pyodbc_test_list_load_query_and_export(self):
        settings = _SQLSERVER
        conn = {
            "id": "live_sqlserver",
            "name": "Live SQL Server",
            "kind": "sqlserver",
            "host": settings["host"],
            "port": int(settings["port"] or 1433),
            "database": settings["database"],
            "user": settings["user"],
            "password": settings["password"],
            "schema": "dbo",
            "driver": settings["driver"],
        }
        import pyodbc

        def cleanup():
            db = pyodbc.connect(
                f"DRIVER={{{settings['driver'] or 'ODBC Driver 18 for SQL Server'}}};"
                f"SERVER={conn['host']},{conn['port']};DATABASE={conn['database']};"
                f"UID={conn['user']};PWD={conn['password']};TrustServerCertificate=yes;",
                timeout=10,
            )
            try:
                db.cursor().execute("DROP TABLE IF EXISTS [dbo].[pymorph_live_orders]")
                db.commit()
            finally:
                db.close()

        cleanup()
        try:
            info = test_connection(conn, None)
            self.assertIn("Connected to SQL Server", info["message"])

            target, count = write_database_table(
                Table(["id", "name"], [[1, "Ann"], [2, "Bob"]]),
                conn,
                {"table": "pymorph_live_orders", "mode": "replace"},
                None,
            )
            self.assertEqual((target, count), ("dbo.pymorph_live_orders", 2))
            self.assertIn("pymorph_live_orders", [item["name"] for item in list_connection_tables(conn, None)])
            loaded = load_database(conn, {"mode": "table", "table": "pymorph_live_orders"}, None)
            self.assertEqual(loaded.rows, [[1, "Ann"], [2, "Bob"]])
            queried = load_database(conn, {"mode": "query", "query": "SELECT 1 AS one"}, None)
            self.assertEqual(queried.rows, [[1]])
        finally:
            cleanup()


if __name__ == "__main__":
    unittest.main()
