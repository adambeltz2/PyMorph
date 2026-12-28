"""HTTP API tests for the local PyMorph Studio server."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from pymorph.server import create_server
from pymorph.sources import write_table
from pymorph.table import Table


class ServerTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = create_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()

    def tearDown(self):
        self._tmp.cleanup()

    def request(self, method: str, path: str, body=None, raw: bytes | None = None, headers: dict | None = None):
        data = raw
        request_headers = dict(headers or {})
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            request_headers["Content-Type"] = "application/json"
        request = urllib.request.Request(self.base + path, data=data, headers=request_headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                text = response.read().decode("utf-8")
                try:
                    return response.status, json.loads(text)
                except json.JSONDecodeError:
                    return response.status, text
        except urllib.error.HTTPError as error:
            text = error.read().decode("utf-8")
            try:
                return error.code, json.loads(text)
            except json.JSONDecodeError:
                return error.code, text

    def test_state_preview_and_static_files(self):
        status, payload = self.request("GET", "/api/state")
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["project"]["steps"]), 8)
        self.assertTrue(payload["results"]["ok"])
        self.assertEqual(payload["path"], "examples/regional_sales.pymorph")

        status, preview = self.request("POST", "/api/preview", {"project": payload["project"], "project_dir": payload["project_dir"], "preview_limit": 3})
        self.assertEqual(status, 200)
        self.assertTrue(preview["ok"])
        self.assertEqual(len(preview["results"][0]["rows"]), 3)

        status, health = self.request("GET", "/api/health")
        self.assertEqual((status, health["ok"]), (200, True))

        request = urllib.request.Request(self.base + "/")
        with urllib.request.urlopen(request, timeout=10) as response:
            self.assertEqual(response.status, 200)
            self.assertIn("PyMorph", response.read().decode("utf-8"))
        with urllib.request.urlopen(self.base + "/static/app.js", timeout=10) as response:
            self.assertEqual(response.headers["Content-Type"], "text/javascript; charset=utf-8")

    def test_preview_limit_2000_and_column_stats_in_response(self):
        status, payload = self.request("GET", "/api/state")
        self.assertEqual(status, 200)
        status, preview = self.request(
            "POST",
            "/api/preview",
            {"project": payload["project"], "project_dir": payload["project_dir"], "preview_limit": 2000},
        )
        self.assertEqual(status, 200)
        self.assertTrue(preview["ok"])
        self.assertEqual(preview["preview_limit"], 2000)
        stats = preview["results"][0]["column_stats"]
        self.assertEqual([item["name"] for item in stats], preview["results"][0]["columns"])
        self.assertEqual(set(stats[0]), {"name", "type", "empty", "distinct", "min", "max"})

        status, capped = self.request(
            "POST",
            "/api/preview",
            {"project": payload["project"], "project_dir": payload["project_dir"], "preview_limit": 99999},
        )
        self.assertEqual(status, 200)
        self.assertEqual(capped["preview_limit"], 2000)

        status, sanitized = self.request(
            "POST",
            "/api/preview",
            {"project": payload["project"], "project_dir": payload["project_dir"], "preview_limit": "abc"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(sanitized["ok"])
        self.assertGreaterEqual(sanitized["preview_limit"], 1)

    def test_project_new_save_open_and_run_in_temp_folder(self):
        csv_path = self.tmp / "items.csv"
        csv_path.write_text("name,price\na,2\nb,3\n", encoding="utf-8")
        export_path = self.tmp / "out" / "items_export.csv"
        project = {
            "version": 1,
            "name": "Temp flow",
            "description": "",
            "steps": [
                {"id": "src", "type": "source", "name": "Items", "config": {"path": "items.csv"}},
                {"id": "calc", "type": "derive", "name": "Double", "config": {"column": "total", "expression": "[price] * 2"}},
                {"id": "exp", "type": "export", "name": "Out", "config": {"path": "out/items_export.csv", "format": "csv"}},
            ],
        }
        project_file = self.tmp / "flow.pymorph"
        status, saved = self.request("POST", "/api/project/save", {"project": project, "path": str(project_file)})
        self.assertEqual(status, 200)
        self.assertTrue(project_file.exists())
        self.assertEqual(saved["path"], project_file.as_posix())
        self.assertEqual(saved["project_dir"], str(self.tmp))

        status, preview = self.request("POST", "/api/preview", {"project": project, "project_dir": str(self.tmp)})
        self.assertEqual(status, 200)
        self.assertTrue(preview["ok"])
        self.assertFalse(export_path.exists())

        status, run = self.request("POST", "/api/run", {"project": project, "project_dir": str(self.tmp)})
        self.assertEqual(status, 200)
        self.assertTrue(run["ok"])
        self.assertEqual(run["exported"], [{"step_id": "exp", "path": "out/items_export.csv", "rows": 2}])
        self.assertEqual(export_path.read_text(encoding="utf-8-sig").splitlines(), ["name,price,total", "a,2,4", "b,3,6"])

        status, opened = self.request("POST", "/api/project/open", {"path": str(project_file)})
        self.assertEqual(status, 200)
        self.assertEqual(opened["project"]["name"], "Temp flow")
        self.assertTrue(opened["results"]["ok"])

        status, new = self.request("POST", "/api/project/new", {"name": "Fresh"})
        self.assertEqual(status, 200)
        self.assertEqual(new["project"]["name"], "Fresh")
        self.assertEqual(new["results"]["results"], [])
        self.assertEqual(new["path"], "")

    def test_files_and_upload_endpoints(self):
        (self.tmp / "data").mkdir()
        (self.tmp / "data" / "one.csv").write_text("a\n1\n", encoding="utf-8")
        (self.tmp / "data" / "ignore.txt").write_text("x", encoding="utf-8")
        (self.tmp / "data" / "notes.json").write_text("[]", encoding="utf-8")

        query = urllib.parse.urlencode({"dir": str(self.tmp / "data"), "base_dir": str(self.tmp), "exts": ".csv,.json"})
        status, listing = self.request("GET", f"/api/files?{query}")
        self.assertEqual(status, 200)
        self.assertEqual([entry["name"] for entry in listing["entries"]], ["notes.json", "one.csv"])
        self.assertEqual([entry.get("rel") for entry in listing["entries"]], ["data/notes.json", "data/one.csv"])
        self.assertIn("Project folder", [item["label"] for item in listing["shortcuts"]])

        query = urllib.parse.urlencode({"filename": "uploaded.csv", "base_dir": str(self.tmp)})
        status, upload = self.request("POST", f"/api/upload?{query}", raw=b"a,b\n1,2\n", headers={"Content-Type": "application/octet-stream"})
        self.assertEqual(status, 200)
        self.assertEqual(upload["rel"], "uploads/uploaded.csv")
        self.assertEqual((self.tmp / "uploads" / "uploaded.csv").read_text(encoding="utf-8"), "a,b\n1,2\n")

        query = urllib.parse.urlencode({"filename": "uploaded.csv", "base_dir": str(self.tmp)})
        status, second = self.request("POST", f"/api/upload?{query}", raw=b"a\n3\n", headers={"Content-Type": "application/octet-stream"})
        self.assertEqual((status, second["name"]), (200, "uploaded-2.csv"))

        query = urllib.parse.urlencode({"filename": "orders.xml", "base_dir": str(self.tmp)})
        status, upload = self.request("POST", f"/api/upload?{query}", raw=b"<rows><row><id>1</id></row></rows>", headers={"Content-Type": "application/octet-stream"})
        self.assertEqual((status, upload["rel"]), (200, "uploads/orders.xml"))

        parquet_path = self.tmp / "make.parquet"
        write_table(Table(["id"], [[1]]), str(parquet_path), {"format": "parquet"}, str(self.tmp))
        query = urllib.parse.urlencode({"filename": "orders.parquet", "base_dir": str(self.tmp)})
        status, upload = self.request("POST", f"/api/upload?{query}", raw=parquet_path.read_bytes(), headers={"Content-Type": "application/octet-stream"})
        self.assertEqual((status, upload["rel"]), (200, "uploads/orders.parquet"))

        query = urllib.parse.urlencode({"filename": "evil.exe", "base_dir": str(self.tmp)})
        status, rejected = self.request("POST", f"/api/upload?{query}", raw=b"MZ", headers={"Content-Type": "application/octet-stream"})
        self.assertEqual(status, 400)
        self.assertIn("not supported", rejected["error"])

        query = urllib.parse.urlencode({"dir": str(self.tmp / "missing")})
        status, missing = self.request("GET", f"/api/files?{query}")
        self.assertEqual(status, 404)
        self.assertIn("Folder not found", missing["error"])

    def test_database_endpoints_and_project_run(self):
        db_path = self.tmp / "sales.db"
        db = sqlite3.connect(db_path)
        db.executescript(
            "CREATE TABLE orders (id INTEGER PRIMARY KEY, region TEXT, amount REAL);"
            "INSERT INTO orders VALUES (1, 'West', 10.5), (2, 'East', 20), (3, 'West', 5.25);"
            "CREATE VIEW west_orders AS SELECT * FROM orders WHERE region = 'West';"
        )
        db.commit()
        db.close()
        connection = {"id": "conn_local", "name": "Local sales", "kind": "sqlite", "path": "sales.db"}

        status, tested = self.request("POST", "/api/db/test", {"connection": connection, "project_dir": str(self.tmp)})
        self.assertEqual(status, 200)
        self.assertTrue(tested["ok"])
        self.assertIn("SQLite", tested["message"])

        status, listed = self.request("POST", "/api/db/tables", {"connection": connection, "project_dir": str(self.tmp)})
        self.assertEqual(status, 200)
        self.assertEqual([item["name"] for item in listed["tables"]], ["orders", "west_orders"])

        project = {
            "version": 1,
            "name": "Database flow",
            "description": "",
            "connections": [connection],
            "steps": [
                {"id": "db", "type": "database", "name": "Load west orders", "config": {"connection": "conn_local", "mode": "table", "schema": "", "table": "west_orders"}},
                {"id": "sum", "type": "aggregate", "name": "Total", "config": {"group_by": ["region"], "aggregations": [{"column": "amount", "op": "sum", "as": "amount"}]}},
                {"id": "out", "type": "export", "name": "Export", "config": {"path": "out/db_total.csv", "format": "csv"}},
            ],
        }
        status, preview = self.request("POST", "/api/preview", {"project": project, "project_dir": str(self.tmp)})
        self.assertEqual(status, 200)
        self.assertTrue(preview["ok"], [item["error"] for item in preview["results"]])
        self.assertEqual(preview["results"][0]["row_count"], 2)
        self.assertEqual(preview["results"][1]["rows"], [["West", 15.75]])
        self.assertFalse((self.tmp / "out" / "db_total.csv").exists())

        project_file = self.tmp / "db_flow.pymorph"
        status, saved = self.request("POST", "/api/project/save", {"project": project, "path": str(project_file)})
        self.assertEqual(status, 200)
        self.assertEqual(saved["project"]["connections"][0]["name"], "Local sales")

        status, opened = self.request("POST", "/api/project/open", {"path": str(project_file)})
        self.assertEqual(status, 200)
        self.assertEqual(opened["project"]["connections"][0]["path"], "sales.db")
        self.assertTrue(opened["results"]["ok"])
        self.assertEqual(opened["results"]["results"][0]["row_count"], 2)

        status, run = self.request("POST", "/api/run", {"project": project, "project_dir": str(self.tmp)})
        self.assertEqual(status, 200)
        self.assertTrue(run["ok"])
        self.assertEqual((self.tmp / "out" / "db_total.csv").read_text(encoding="utf-8-sig").splitlines(), ["region,amount", "West,15.75"])

        export_project = {
            "version": 1,
            "name": "Database export flow",
            "description": "",
            "connections": [connection],
            "steps": [
                {"id": "db", "type": "database", "name": "Load west orders", "config": {"connection": "conn_local", "mode": "table", "schema": "", "table": "west_orders"}},
                {"id": "sum", "type": "aggregate", "name": "Total", "config": {"group_by": ["region"], "aggregations": [{"column": "amount", "op": "sum", "as": "amount"}]}},
                {"id": "dbout", "type": "db_export", "name": "Write total", "config": {"connection": "conn_local", "mode": "replace", "schema": "", "table": "region_totals"}},
            ],
        }
        status, preview = self.request("POST", "/api/preview", {"project": export_project, "project_dir": str(self.tmp)})
        self.assertEqual(status, 200)
        self.assertTrue(preview["ok"], [item["error"] for item in preview["results"]])
        self.assertEqual(preview["exported"], [])
        self.assertFalse(preview["results"][2]["exported"])
        self.assertTrue(preview["results"][2]["will_export"])
        self.assertEqual(preview["results"][2]["export_kind"], "database")
        self.assertEqual(preview["results"][2]["export_target"], "region_totals")
        self.assertEqual(preview["results"][2]["warnings"][0], "Preview does not change the database. Press Run to replace table region_totals.")
        db = sqlite3.connect(db_path)
        self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'region_totals'").fetchone())
        db.close()

        status, run = self.request("POST", "/api/run", {"project": export_project, "project_dir": str(self.tmp)})
        self.assertEqual(status, 200)
        self.assertTrue(run["ok"], [item["error"] for item in run["results"]])
        self.assertEqual(run["exported"], [{"step_id": "dbout", "kind": "database", "target": "region_totals", "rows": 1}])
        db = sqlite3.connect(db_path)
        self.assertEqual(db.execute("SELECT region, amount FROM region_totals").fetchall(), [("West", 15.75)])
        db.close()

    def test_database_endpoint_errors(self):
        status, error = self.request("POST", "/api/db/test", {"connection": {"kind": "sqlite", "path": "missing.db"}, "project_dir": str(self.tmp)})
        self.assertEqual(status, 400)
        self.assertIn("not found", error["error"])

        status, error = self.request("POST", "/api/db/tables", {"connection": "nope"})
        self.assertEqual(status, 400)
        self.assertIn("connection object", error["error"])

        status, error = self.request("POST", "/api/db/tables", {"connection": {"kind": "postgres", "host": "127.0.0.1", "port": 1, "database": "postgres", "user": "postgres", "ssl_mode": "disable"}, "project_dir": str(self.tmp)})
        self.assertEqual(status, 400)
        self.assertIn("Could not connect to PostgreSQL", error["error"])

    def test_api_endpoints_and_project_run(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        seen: list[tuple[str, str]] = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _reply(self, status: int, body: bytes, content_type: str) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _handle(self, method: str) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                seen.append((method, self.path))
                if method == "GET" and self.path.split("?", 1)[0] == "/orders":
                    body = b'{"data":{"items":[{"id":1,"name":"Ann"},{"id":2,"name":"Bob"}]}}'
                    self._reply(200, body, "application/json")
                elif method == "POST" and self.path == "/orders":
                    received = json.loads(raw.decode("utf-8") or "{}")
                    self._reply(201, json.dumps({"created": received}).encode("utf-8"), "application/json")
                else:
                    self._reply(200, b"<html>api</html>", "text/html")

            def do_GET(self):  # noqa: N802
                self._handle("GET")

            def do_POST(self):  # noqa: N802
                self._handle("POST")

        api_server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        api_thread = threading.Thread(target=api_server.serve_forever, daemon=True)
        api_thread.start()
        try:
            base_url = f"http://127.0.0.1:{api_server.server_port}"
            connection = {"id": "api_local", "name": "Orders API", "base_url": base_url, "auth_type": "none"}

            status, tested = self.request("POST", "/api/apis/test", {"connection": connection})
            self.assertEqual(status, 200)
            self.assertTrue(tested["ok"])
            self.assertIn("HTTP 200", tested["message"])

            status, error = self.request("POST", "/api/apis/test", {"connection": "nope"})
            self.assertEqual(status, 400)
            self.assertIn("connection object", error["error"])

            status, sample = self.request(
                "POST",
                "/api/apis/sample",
                {
                    "connection": connection,
                    "config": {
                        "connection": "api_local",
                        "method": "GET",
                        "path": "/orders",
                        "record_path": "data.items",
                        "pagination": "page",
                        "page_param": "page",
                        "page_size_param": "limit",
                        "page_size": 1,
                    },
                },
            )
            self.assertEqual(status, 200)
            self.assertTrue(sample["ok"])
            self.assertEqual(sample["columns"], ["id", "name"])
            self.assertEqual(sample["rows"], [[1, "Ann"], [2, "Bob"]])
            self.assertEqual(sample["row_count"], 2)
            self.assertIn("page=1", seen[-1][1])
            self.assertIn("limit=1", seen[-1][1])

            status, error = self.request(
                "POST",
                "/api/apis/sample",
                {"connection": connection, "config": {"connection": "api_local", "method": "POST", "path": "/orders"}},
            )
            self.assertEqual(status, 400)
            self.assertIn("GET requests only", error["error"])

            project = {
                "version": 1,
                "name": "API flow",
                "description": "",
                "connections": [],
                "api_connections": [connection],
                "steps": [
                    {"id": "get", "type": "api", "name": "Read orders", "config": {"connection": "api_local", "method": "GET", "path": "/orders", "record_path": "data.items", "flatten": True}},
                    {"id": "post", "type": "api", "name": "Create order", "config": {"connection": "api_local", "method": "POST", "path": "/orders", "body": '{"name": "Ada"}'}},
                ],
            }
            seen.clear()
            status, preview = self.request("POST", "/api/preview", {"project": project, "project_dir": str(self.tmp)})
            self.assertEqual(status, 200)
            self.assertTrue(preview["ok"], [item["error"] for item in preview["results"]])
            self.assertEqual(preview["results"][0]["rows"], [[1, "Ann"], [2, "Bob"]])
            self.assertEqual(preview["results"][1]["row_count"], 0)
            self.assertIn("Preview does not send POST API requests", preview["results"][1]["warnings"][0])
            self.assertEqual(seen, [("GET", "/orders")])

            project_file = self.tmp / "api_flow.pymorph"
            status, saved = self.request("POST", "/api/project/save", {"project": project, "path": str(project_file)})
            self.assertEqual(status, 200)
            self.assertEqual(saved["project"]["api_connections"][0]["id"], "api_local")
            status, opened = self.request("POST", "/api/project/open", {"path": str(project_file)})
            self.assertEqual(status, 200)
            self.assertEqual(opened["project"]["api_connections"][0]["name"], "Orders API")

            seen.clear()
            status, run = self.request("POST", "/api/run", {"project": project, "project_dir": str(self.tmp)})
            self.assertEqual(status, 200)
            self.assertTrue(run["ok"], [item["error"] for item in run["results"]])
            self.assertEqual(seen, [("GET", "/orders"), ("POST", "/orders")])
            self.assertEqual(run["results"][1]["rows"], [["Ada"]])
        finally:
            api_server.shutdown()
            api_server.server_close()
            api_thread.join(timeout=5)

    def test_error_responses(self):
        status, error = self.request("POST", "/api/preview", raw=b"{bad json", headers={"Content-Type": "application/json"})
        self.assertEqual(status, 400)
        self.assertIn("not valid JSON", error["error"])

        status, error = self.request("POST", "/api/preview", {"project": "nope"})
        self.assertEqual(status, 400)
        self.assertIn("project object", error["error"])

        status, error = self.request("POST", "/api/project/open", {"path": "does-not-exist.pymorph"})
        self.assertEqual(status, 400)
        self.assertIn("not found", error["error"])

        status, error = self.request("POST", "/api/project/save", {"project": {"name": "x", "steps": []}, "path": ""})
        self.assertEqual(status, 400)
        self.assertIn("file name", error["error"])

        status, error = self.request("GET", "/api/unknown")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
