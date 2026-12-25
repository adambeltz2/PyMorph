"""Tests for safe append, API export steps, and .env secrets."""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from pymorph.apis import (
    _build_request_url,
    clean_api_connection,
    plan_api_export,
    send_api_table,
    test_api_connection,
)
from pymorph.databases import append_skip_settings, write_database_table
from pymorph.env_refs import lookup_env, parse_dotenv, resolve_env_refs
from pymorph.runner import run_project
from pymorph.sources import write_table
from pymorph.table import StepError, Table

try:
    import duckdb  # type: ignore

    HAVE_DUCKDB = True
except ImportError:  # pragma: no cover - depends on optional packages
    HAVE_DUCKDB = False


class SafeAppendSqliteTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.db_path = self.tmp / "sales.db"
        self.connection = {"id": "conn_sales", "name": "Sales data", "kind": "sqlite", "path": "sales.db"}
        sqlite3.connect(self.db_path).close()
        write_database_table(
            Table(["id", "region", "amount"], [[1, "West", 10.0], [2, "East", 5.0]]),
            self.connection,
            {"mode": "replace", "table": "orders"},
            str(self.tmp),
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def rows(self):
        db = sqlite3.connect(self.db_path)
        try:
            return db.execute("SELECT id, region, amount FROM orders ORDER BY id").fetchall()
        finally:
            db.close()

    def test_append_skip_by_key_and_within_batch(self):
        incoming = Table(
            ["id", "region", "amount"],
            [[2, "East", 99.0], [3, "North", 7.0], [3, "North", 8.0], [4, "South", 1.0]],
        )
        target, count = write_database_table(
            incoming,
            self.connection,
            {"mode": "append", "table": "orders", "skip_existing": True, "key_columns": ["id"]},
            str(self.tmp),
        )
        self.assertEqual((target, count), ("orders", 2))
        self.assertEqual(self.rows(), [(1, "West", 10.0), (2, "East", 5.0), (3, "North", 7.0), (4, "South", 1.0)])

        # Without skip, all rows are added again.
        target, count = write_database_table(incoming, self.connection, {"mode": "append", "table": "orders"}, str(self.tmp))
        self.assertEqual((target, count), ("orders", 4))
        self.assertEqual(len(self.rows()), 8)

    def test_append_skip_composite_keys_and_string_keys(self):
        incoming = Table(
            ["id", "region", "amount"],
            [[1, "West", 99.0], [1, "North", 7.0], [2, "East", 8.0], [3, "North", 1.0]],
        )
        _target, count = write_database_table(
            incoming,
            self.connection,
            {"mode": "append", "table": "orders", "skip_existing": True, "key_columns": ["id", "region"]},
            str(self.tmp),
        )
        self.assertEqual(count, 2)
        self.assertEqual(
            self.rows(),
            [(1, "West", 10.0), (1, "North", 7.0), (2, "East", 5.0), (3, "North", 1.0)],
        )

        _target, count = write_database_table(
            Table(["id", "region", "amount"], [[3, "North", 50.0]]),
            self.connection,
            {"mode": "append", "table": "orders", "skip_existing": True, "key_columns": "id"},
            str(self.tmp),
        )
        self.assertEqual(count, 0)

    def test_append_skip_validation_errors(self):
        table = Table(["id", "region", "amount"], [[1, "West", 1.0]])
        with self.assertRaisesRegex(StepError, "only with Append rows"):
            write_database_table(
                table, self.connection, {"mode": "replace", "table": "orders", "skip_existing": True, "key_columns": ["id"]}, str(self.tmp)
            )
        with self.assertRaisesRegex(StepError, "Choose at least one key column"):
            write_database_table(table, self.connection, {"mode": "append", "table": "orders", "skip_existing": True}, str(self.tmp))
        with self.assertRaisesRegex(
            StepError, r"Key column 'nope' was not found in the current data\. Available columns: 'id', 'region', 'amount'\."
        ):
            write_database_table(
                table, self.connection, {"mode": "append", "table": "orders", "skip_existing": True, "key_columns": ["nope"]}, str(self.tmp)
            )
        with self.assertRaisesRegex(StepError, "only with Append rows"):
            append_skip_settings(table, {"mode": "replace", "skip_existing": "yes", "key_columns": ["id"]})
        self.assertEqual(append_skip_settings(table, {"mode": "append", "skip_existing": True, "key_columns": "id, region"}), (True, ["id", "region"]))
        self.assertEqual(append_skip_settings(table, {"mode": "append"}), (False, []))
        self.assertEqual(self.rows(), [(1, "West", 10.0), (2, "East", 5.0)])

    def test_preview_warning_and_run_counts_in_project(self):
        source = Table(
            ["id", "region", "amount"],
            [[2, "East", 99.0], [3, "North", 7.0], [3, "North", 8.0], [4, "South", 1.0]],
        )
        write_table(source, "source.parquet", {"format": "parquet"}, str(self.tmp))
        project = {
            "name": "Safe append",
            "connections": [self.connection],
            "steps": [
                {"id": "src", "type": "source", "name": "Source", "config": {"path": "source.parquet"}},
                {
                    "id": "out",
                    "type": "db_export",
                    "name": "Append new",
                    "config": {
                        "connection": "conn_sales",
                        "mode": "append",
                        "schema": "",
                        "table": "orders",
                        "skip_existing": True,
                        "key_columns": ["id"],
                    },
                },
            ],
        }
        preview = run_project(project, str(self.tmp), execute_exports=False)
        self.assertTrue(preview["ok"], [item["error"] for item in preview["results"]])
        self.assertFalse(preview["results"][1]["exported"])
        self.assertTrue(preview["results"][1]["will_export"])
        self.assertEqual(
            preview["results"][1]["warnings"],
            ["Preview does not change the database. Press Run to add rows to table orders and skip rows whose keys already exist."],
        )
        self.assertEqual(self.rows(), [(1, "West", 10.0), (2, "East", 5.0)])

        run = run_project(project, str(self.tmp), execute_exports=True)
        self.assertTrue(run["ok"], [item["error"] for item in run["results"]])
        self.assertEqual(run["exported"], [{"step_id": "out", "kind": "database", "target": "orders", "rows": 2}])
        self.assertEqual(self.rows(), [(1, "West", 10.0), (2, "East", 5.0), (3, "North", 7.0), (4, "South", 1.0)])


@unittest.skipUnless(HAVE_DUCKDB, "duckdb is not installed")
class SafeAppendDuckDbTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.db_path = self.tmp / "warehouse.duckdb"
        self.connection = {"id": "conn_wh", "name": "Warehouse", "kind": "duckdb", "path": "warehouse.duckdb"}
        duckdb.connect(str(self.db_path)).close()
        write_database_table(
            Table(["id", "region", "amount"], [[1, "West", 10.0], [2, "East", 5.0]]),
            self.connection,
            {"mode": "replace", "schema": "main", "table": "orders"},
            str(self.tmp),
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def rows(self):
        db = duckdb.connect(str(self.db_path), read_only=True)
        try:
            return db.execute("SELECT id, region, amount FROM orders ORDER BY id").fetchall()
        finally:
            db.close()

    def test_duckdb_append_skip_existing_and_batch(self):
        incoming = Table(
            ["id", "region", "amount"],
            [[2, "East", 99.0], [3, "North", 7.0], [3, "North", 8.0], [4, "South", 1.0]],
        )
        target, count = write_database_table(
            incoming,
            self.connection,
            {"mode": "append", "schema": "main", "table": "orders", "skip_existing": True, "key_columns": ["id"]},
            str(self.tmp),
        )
        self.assertEqual((target, count), ("main.orders", 2))
        self.assertEqual(self.rows(), [(1, "West", 10.0), (2, "East", 5.0), (3, "North", 7.0), (4, "South", 1.0)])

        # Running the same step again adds nothing.
        _target, count = write_database_table(
            incoming,
            self.connection,
            {"mode": "append", "schema": "main", "table": "orders", "skip_existing": True, "key_columns": ["id"]},
            str(self.tmp),
        )
        self.assertEqual(count, 0)
        self.assertEqual(len(self.rows()), 4)

        # Composite key with a matching id but a new region is inserted.
        _target, count = write_database_table(
            Table(["id", "region", "amount"], [[4, "West", 2.5], [1, "North", 3.5]]),
            self.connection,
            {"mode": "append", "schema": "main", "table": "orders", "skip_existing": True, "key_columns": ["id", "region"]},
            str(self.tmp),
        )
        self.assertEqual(count, 2)
        self.assertEqual(len(self.rows()), 6)

        with self.assertRaisesRegex(StepError, "Key column 'nope' was not found"):
            write_database_table(
                incoming,
                self.connection,
                {"mode": "append", "schema": "main", "table": "orders", "skip_existing": True, "key_columns": ["nope"]},
                str(self.tmp),
            )


class FakeCollectHandler(BaseHTTPRequestHandler):
    requests: list[dict] = []

    def log_message(self, *args):  # noqa: D102 - silence test server output
        pass

    def _handle(self, method: str) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        self.__class__.requests.append(
            {
                "method": method,
                "path": self.path,
                "body": body.decode("utf-8"),
                "headers": {name.lower(): value for name, value in self.headers.items()},
            }
        )
        path = self.path.split("?", 1)[0]
        if path == "/fail":
            status, payload, content_type = 500, b'{"error":"server exploded"}', "application/json"
        elif path == "/bad":
            status, payload, content_type = 422, b"no good", "text/plain"
        else:
            status, payload, content_type = 200, json.dumps({"ok": True}).encode("utf-8"), "application/json"
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):  # noqa: N802
        self._handle("GET")

    def do_POST(self):  # noqa: N802
        self._handle("POST")

    def do_PUT(self):  # noqa: N802
        self._handle("PUT")

    def do_PATCH(self):  # noqa: N802
        self._handle("PATCH")


class ApiExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeCollectHandler)
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def setUp(self) -> None:
        FakeCollectHandler.requests.clear()
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.table = Table(["id", "name", "amount"], [[1, "Ann", 10.5], [2, "Bob", None]])
        self.connection = clean_api_connection(
            {"id": "api_collect", "name": "Collector", "base_url": self.base_url, "auth_type": "bearer", "token": "secret-token"}
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_plan_api_export_validates_without_network(self):
        method, safe = plan_api_export(self.connection, {"method": "put", "path": "/collect", "params": [{"name": "batch", "value": "7"}]})
        self.assertEqual(method, "PUT")
        self.assertTrue(safe.startswith(self.base_url + "/collect"))
        self.assertEqual(FakeCollectHandler.requests, [])

        with self.assertRaisesRegex(StepError, "Choose an API method: POST, PUT, or PATCH"):
            plan_api_export(self.connection, {"method": "GET", "path": "/collect"})
        with self.assertRaisesRegex(StepError, "Choose an API method: POST, PUT, or PATCH"):
            plan_api_export(self.connection, {"method": "DELETE"})
        with self.assertRaisesRegex(StepError, "100 characters or fewer"):
            plan_api_export(self.connection, {"method": "POST", "body_key": "x" * 101})
        with self.assertRaisesRegex(StepError, "not found"):
            plan_api_export(None, {"method": "POST"})

    def test_send_api_table_methods_payload_auth_and_params(self):
        method, safe, count = send_api_table(
            self.connection,
            {"method": "POST", "path": "/collect", "params": [{"name": "batch", "value": "7"}]},
            self.table,
        )
        self.assertEqual((method, count), ("POST", 2))
        self.assertTrue(safe.startswith(self.base_url + "/collect"))
        sent = FakeCollectHandler.requests[-1]
        self.assertEqual(sent["method"], "POST")
        self.assertIn("/collect?batch=7", sent["path"])
        self.assertEqual(sent["headers"]["authorization"], "Bearer secret-token")
        self.assertEqual(sent["headers"]["content-type"], "application/json")
        self.assertEqual(json.loads(sent["body"]), [{"id": 1, "name": "Ann", "amount": 10.5}, {"id": 2, "name": "Bob", "amount": None}])

        method, _safe, count = send_api_table(self.connection, {"method": "PATCH", "path": "/collect", "body_key": "rows"}, self.table)
        self.assertEqual((method, count), ("PATCH", 2))
        sent = FakeCollectHandler.requests[-1]
        self.assertEqual(sent["method"], "PATCH")
        self.assertEqual(json.loads(sent["body"]), {"rows": [{"id": 1, "name": "Ann", "amount": 10.5}, {"id": 2, "name": "Bob", "amount": None}]})

    def test_send_api_table_errors(self):
        with self.assertRaisesRegex(StepError, "API request failed: HTTP 500"):
            send_api_table(self.connection, {"method": "POST", "path": "/fail"}, self.table)
        with self.assertRaisesRegex(StepError, "server exploded"):
            send_api_table(self.connection, {"method": "POST", "path": "/fail"}, self.table)
        with self.assertRaisesRegex(StepError, "HTTP 422"):
            send_api_table(self.connection, {"method": "PUT", "path": "/bad"}, self.table)
        with self.assertRaisesRegex(StepError, "Choose an API method"):
            send_api_table(self.connection, {"method": "GET", "path": "/collect"}, self.table)

    def test_api_export_step_preview_and_run(self):
        write_table(self.table, "source.parquet", {"format": "parquet"}, str(self.tmp))
        project = {
            "name": "Send to API",
            "api_connections": [
                {"id": "api_collect", "name": "Collector", "base_url": self.base_url, "auth_type": "bearer", "token": "secret-token"}
            ],
            "steps": [
                {"id": "src", "type": "source", "name": "Source", "config": {"path": "source.parquet"}},
                {
                    "id": "out",
                    "type": "api_export",
                    "name": "Send rows",
                    "config": {"connection": "api_collect", "method": "POST", "path": "/collect", "params": [], "body_key": "rows"},
                },
            ],
        }
        preview = run_project(project, str(self.tmp), execute_exports=False)
        self.assertTrue(preview["ok"], [item["error"] for item in preview["results"]])
        self.assertEqual(FakeCollectHandler.requests, [])
        self.assertEqual(preview["exported"], [])
        self.assertFalse(preview["results"][1]["exported"])
        self.assertTrue(preview["results"][1]["will_export"])
        self.assertEqual(preview["results"][1]["export_kind"], "api")
        self.assertEqual(preview["results"][1]["row_count"], 2)
        self.assertEqual(
            preview["results"][1]["warnings"],
            [f"Preview does not send the table. Press Run to send 2 rows to {self.base_url}/collect."],
        )

        run = run_project(project, str(self.tmp), execute_exports=True)
        self.assertTrue(run["ok"], [item["error"] for item in run["results"]])
        self.assertEqual(run["exported"], [{"step_id": "out", "kind": "api", "target": f"{self.base_url}/collect", "rows": 2}])
        self.assertTrue(run["results"][1]["exported"])
        self.assertEqual(run["results"][1]["export_kind"], "api")
        self.assertEqual(run["results"][1]["export_target"], f"{self.base_url}/collect")
        self.assertEqual(run["results"][1]["export_rows"], 2)
        self.assertEqual(len(FakeCollectHandler.requests), 1)
        self.assertEqual(json.loads(FakeCollectHandler.requests[0]["body"]), {"rows": [{"id": 1, "name": "Ann", "amount": 10.5}, {"id": 2, "name": "Bob", "amount": None}]})

        # Preview never sends, even when the endpoint would fail.
        fail_project = {**project, "steps": [project["steps"][0], {**project["steps"][1], "config": {"connection": "api_collect", "method": "POST", "path": "/fail"}}]}
        fail_preview = run_project(fail_project, str(self.tmp), execute_exports=False)
        self.assertTrue(fail_preview["ok"], [item["error"] for item in fail_preview["results"]])
        self.assertEqual(len(FakeCollectHandler.requests), 1)
        failed = run_project(fail_project, str(self.tmp), execute_exports=True)
        self.assertIn("API request failed: HTTP 500", failed["results"][1]["error"])
        self.assertEqual(len(FakeCollectHandler.requests), 2)
        self.assertEqual(failed["exported"], [])
        missing = {**project, "steps": [project["steps"][0], {**project["steps"][1], "config": {"connection": "gone", "method": "POST"}}]}
        gone = run_project(missing, str(self.tmp), execute_exports=False)
        self.assertIn("API connection was not found", gone["results"][1]["error"])

    def test_api_export_uses_env_refs_from_project_dotenv(self):
        (self.tmp / ".env").write_text('COLLECT_TOKEN="from-dotenv"\nCOLLECT_BATCH=42\n', encoding="utf-8")
        connection = clean_api_connection(
            {"id": "api_env", "name": "Env API", "base_url": self.base_url, "auth_type": "bearer", "token": "${COLLECT_TOKEN}"}
        )
        with mock.patch.dict(os.environ, {}, clear=True):
            method, safe, count = send_api_table(
                connection,
                {"method": "PUT", "path": "/collect", "params": [{"name": "batch", "value": "${COLLECT_BATCH}"}]},
                self.table,
                str(self.tmp),
            )
        self.assertEqual((method, count), ("PUT", 2))
        self.assertEqual(safe, f"{self.base_url}/collect")
        sent = FakeCollectHandler.requests[-1]
        self.assertEqual(sent["headers"]["authorization"], "Bearer from-dotenv")
        self.assertIn("/collect?batch=42", sent["path"])

        write_table(self.table, "source.parquet", {"format": "parquet"}, str(self.tmp))
        project = {
            "name": "Env API flow",
            "api_connections": [
                {"id": "api_env", "name": "Env API", "base_url": self.base_url, "auth_type": "bearer", "token": "${COLLECT_TOKEN}"}
            ],
            "steps": [
                {"id": "src", "type": "source", "name": "Source", "config": {"path": "source.parquet"}},
                {"id": "out", "type": "api_export", "name": "Send", "config": {"connection": "api_env", "method": "POST", "path": "/collect"}},
            ],
        }
        preview = run_project(project, str(self.tmp), execute_exports=False)
        self.assertTrue(preview["ok"], [item["error"] for item in preview["results"]])
        with mock.patch.dict(os.environ, {}, clear=True):
            run = run_project(project, str(self.tmp), execute_exports=True)
        self.assertTrue(run["ok"], [item["error"] for item in run["results"]])

        # Remove the variable: the error names the variable and the .env file.
        (self.tmp / ".env").write_text("OTHER=1\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(
                StepError,
                "Environment variable COLLECT_TOKEN is not set\\. Set it in your environment or in a \\.env file in the project folder",
            ):
                send_api_table(connection, {"method": "POST", "path": "/collect"}, self.table, str(self.tmp))


class DotEnvTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_parse_dotenv(self):
        parsed = parse_dotenv(
            "\n".join(
                [
                    "# comment",
                    "",
                    "PLAIN=value",
                    "export EXPORTED=second",
                    'QUOTED="hello world"',
                    "SINGLE='keep # hash'",
                    "TRAILING=text # note",
                    "SPACED = value ",
                    "NO_EQUALS",
                    "1BAD=nope",
                    'EMPTY=""',
                    'MULTILINE="a\\nb"',
                ]
            )
        )
        self.assertEqual(
            parsed,
            {
                "PLAIN": "value",
                "EXPORTED": "second",
                "QUOTED": "hello world",
                "SINGLE": "keep # hash",
                "TRAILING": "text",
                "SPACED": "value",
                "EMPTY": "",
                "MULTILINE": "a\nb",
            },
        )
        self.assertEqual(parse_dotenv(None), {})

    def test_resolve_env_refs_precedence_and_errors(self):
        (self.tmp / ".env").write_text("DOTENV_TEST_KEY=from-file\nDOTENV_OTHER=other\n", encoding="utf-8")
        key = "DOTENV_TEST_KEY"
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(resolve_env_refs("Value ${DOTENV_TEST_KEY}", base_dir=str(self.tmp)), "Value from-file")
            self.assertEqual(lookup_env("DOTENV_OTHER", str(self.tmp)), "other")
            with self.assertRaisesRegex(
                ValueError,
                "Environment variable DOTENV_MISSING_KEY is not set\\. Set it in your environment or in a \\.env file in the project folder before this step runs\\.",
            ):
                resolve_env_refs("${DOTENV_MISSING_KEY}", what="token", base_dir=str(self.tmp))
            self.assertEqual(resolve_env_refs("no refs", base_dir=str(self.tmp)), "no refs")
        with mock.patch.dict(os.environ, {key: "from-process"}, clear=False):
            self.assertEqual(resolve_env_refs("${DOTENV_TEST_KEY}", base_dir=str(self.tmp)), "from-process")
            self.assertEqual(lookup_env(key, str(self.tmp)), "from-process")

    def test_dotenv_cache_refreshes_when_file_changes(self):
        path = self.tmp / ".env"
        path.write_text("CACHE_KEY=one\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(lookup_env("CACHE_KEY", str(self.tmp)), "one")
            path.write_text("CACHE_KEY=two-longer\n", encoding="utf-8")
            stat = path.stat()
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000_000))
            self.assertEqual(lookup_env("CACHE_KEY", str(self.tmp)), "two-longer")
            path.unlink()
            self.assertIsNone(lookup_env("CACHE_KEY", str(self.tmp)))

    def test_env_refs_flow_through_api_connection_and_request_url(self):
        (self.tmp / ".env").write_text("DOTENV_API_TOKEN=dotenv-token\nDOTENV_PARAM=abc\n", encoding="utf-8")
        conn = clean_api_connection(
            {"id": "api_env", "name": "Env API", "base_url": "https://example.test", "auth_type": "bearer", "token": "${DOTENV_API_TOKEN}"}
        )
        with mock.patch.dict(os.environ, {}, clear=True):
            url, safe = _build_request_url(conn, {"path": "/x", "params": [{"name": "key", "value": "${DOTENV_PARAM}"}]}, str(self.tmp))
        self.assertEqual(url, "https://example.test/x?key=abc")
        self.assertEqual(safe, "https://example.test/x")

        server = ThreadingHTTPServer(("127.0.0.1", 0), FakeCollectHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        FakeCollectHandler.requests.clear()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            conn = clean_api_connection(
                {"id": "api_env", "name": "Env API", "base_url": base, "auth_type": "bearer", "token": "${DOTENV_API_TOKEN}"}
            )
            with mock.patch.dict(os.environ, {}, clear=True):
                info = test_api_connection(conn, str(self.tmp))
            self.assertTrue(info["ok"])
            self.assertEqual(FakeCollectHandler.requests[-1]["headers"]["authorization"], "Bearer dotenv-token")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
