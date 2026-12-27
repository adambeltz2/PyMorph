"""Airtable read connector tests (local mock Airtable server only)."""

from __future__ import annotations

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from pymorph.airtable import airtable_to_table
from pymorph.apis import clean_api_connection, fetch_api_table, plan_api_request, test_api_connection
from pymorph.table import StepError, Table
from tests.support import env_overrides

TOKEN = "test-pat-token"


class FakeAirtableHandler(BaseHTTPRequestHandler):
    hits: list[dict] = []

    def log_message(self, *args):  # noqa: D102 - keep test output quiet
        return

    def _send(self, status: int, payload: object) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        parsed = urlsplit(self.path)
        query = parse_qs(parsed.query)
        entry = {
            "method": "GET",
            "path": self.path,
            "headers": {name.lower(): value for name, value in self.headers.items()},
        }
        self.__class__.hits.append(entry)
        if entry["headers"].get("authorization") != f"Bearer {TOKEN}":
            self._send(401, {"error": {"type": "AUTHENTICATION_REQUIRED", "message": "Invalid token"}})
            return
        if parsed.path == "/v0/meta/whoami":
            self._send(200, {"id": "usrTest", "scopes": ["data.records:read"]})
            return
        parts = parsed.path.split("/")
        if len(parts) == 4 and parts[1] == "v0":
            base_id = parts[2]
            table = parts[3]
            if base_id == "appDenied":
                self._send(403, {"error": {"type": "INSUFFICIENT_SCOPE", "message": "Missing scope"}})
                return
            if table == "Missing":
                self._send(404, {"error": "NOT_FOUND"})
                return
            if table == "Broken":
                self._send(500, {"error": {"type": "SERVER_ERROR", "message": "Server error"}})
                return
            offset = query.get("offset", [""])[0]
            if table == "Orders" and not offset:
                self._send(
                    200,
                    {
                        "records": [
                            {"id": "rec1", "createdTime": "2026-12-01T10:00:00.000Z", "fields": {"Name": "Ann", "Tags": ["a", "b"], "Score": 10}},
                            {"id": "rec2", "createdTime": "2026-12-02T10:00:00.000Z", "fields": {"Name": "Bob", "Score": 20}},
                        ],
                        "offset": "p2",
                    },
                )
                return
            self._send(
                200,
                {
                    "records": [
                        {"id": "rec3", "createdTime": "2026-12-03T10:00:00.000Z", "fields": {"Name": "Cara", "Note": "hello"}},
                    ]
                },
            )
            return
        self._send(404, {"error": "NOT_FOUND"})


class AirtableConnectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeAirtableHandler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def setUp(self):
        FakeAirtableHandler.hits.clear()
        self.sleeps: list[float] = []

    def connection(self, **overrides):
        raw = {"id": "api_at", "name": "Airtable test", "provider": "airtable", "base_url": self.base, "token": TOKEN}
        raw.update(overrides)
        return clean_api_connection(raw)

    def last_query(self) -> dict[str, list[str]]:
        return parse_qs(urlsplit(FakeAirtableHandler.hits[-1]["path"]).query)

    def test_clean_connection_keeps_only_the_token(self):
        conn = clean_api_connection(
            {
                "name": "AT",
                "provider": "airtable",
                "auth_type": "basic",
                "token": "${AIRTABLE_TOKEN}",
                "username": "user",
                "password": "pw",
                "header_name": "X-Key",
                "header_value": "secret",
                "credentials": "key",
                "headers": [{"name": "X-A", "value": "1"}],
                "allow_writes": True,
            }
        )
        self.assertEqual(conn["provider"], "airtable")
        self.assertEqual(conn["auth_type"], "bearer")
        self.assertEqual(conn["token"], "${AIRTABLE_TOKEN}")
        self.assertEqual(conn["username"], "")
        self.assertEqual(conn["password"], "")
        self.assertEqual(conn["header_name"], "")
        self.assertEqual(conn["header_value"], "")
        self.assertEqual(conn["credentials"], "")
        self.assertEqual(conn["headers"], [])
        self.assertIs(conn["allow_writes"], False)

    def test_plan_validates_without_network(self):
        conn = self.connection()
        method, safe = plan_api_request(conn, {"base_id": "appBase", "table": "Orders"})
        self.assertEqual(method, "GET")
        self.assertEqual(safe, f"{self.base}/v0/appBase/Orders")
        self.assertEqual(FakeAirtableHandler.hits, [])

        method, safe = plan_api_request(
            conn, {"base_id": "https://airtable.com/appBase/tblTable123/viwView123", "table": "", "view": "viwView123"}
        )
        self.assertEqual(method, "GET")
        self.assertEqual(safe, f"{self.base}/v0/appBase/tblTable123")

        cases = [
            ({}, "Enter the Airtable base ID"),
            ({"base_id": "https://example.test/nope", "table": "Orders"}, "Could not find a base ID"),
            ({"base_id": "appBase"}, "Enter the Airtable table name"),
            ({"base_id": "appBase", "table": "Orders", "view": "bad\nview"}, "view name has characters"),
            ({"base_id": "appBase", "table": "Orders", "max_rows": 0}, "Airtable max rows"),
            ({"base_id": "appBase", "table": "Orders", "retries": 9}, "Request retries"),
        ]
        for config, message in cases:
            with self.subTest(config=config):
                with self.assertRaisesRegex(StepError, message):
                    fetch_api_table(conn, config)
        missing = self.connection(token="")
        with self.assertRaisesRegex(StepError, "Enter the Airtable personal access token"):
            plan_api_request(missing, {"base_id": "appBase", "table": "Orders"})
        bad_base = clean_api_connection({"provider": "airtable", "base_url": "ftp://example.test", "token": TOKEN})
        with self.assertRaisesRegex(StepError, "base URL must start with http"):
            plan_api_request(bad_base, {"base_id": "appBase", "table": "Orders"})
        self.assertEqual(FakeAirtableHandler.hits, [])

    def test_token_env_reference_and_missing_error(self):
        with env_overrides(AIRTABLE_TEST_TOKEN=TOKEN):
            conn = self.connection(token="${AIRTABLE_TEST_TOKEN}")
            result = test_api_connection(conn)
            self.assertTrue(result["ok"])
            self.assertIn("usrTest", result["message"])
        with env_overrides(PYMORPH_MISSING_AIRTABLE_TOKEN=None):
            conn = self.connection(token="${PYMORPH_MISSING_AIRTABLE_TOKEN}")
            with self.assertRaisesRegex(StepError, "PYMORPH_MISSING_AIRTABLE_TOKEN is not set"):
                test_api_connection(conn)

    def test_test_connection_success_and_auth_error(self):
        result = test_api_connection(self.connection())
        self.assertTrue(result["ok"])
        self.assertIn("Connected to Airtable as usrTest", result["message"])
        with self.assertRaisesRegex(StepError, r"Airtable request failed \(HTTP 401\): Invalid token"):
            test_api_connection(self.connection(token="wrong-token"))

    def test_fetch_orders_pages_merges_fields_and_uses_limits(self):
        conn = self.connection()
        table = fetch_api_table(conn, {"base_id": "appBase", "table": "Orders", "view": "viwMain"})
        self.assertEqual(table.columns, ["id", "createdTime", "Name", "Tags", "Score", "Note"])
        self.assertEqual(
            table.rows,
            [
                ["rec1", "2026-12-01T10:00:00.000Z", "Ann", '["a","b"]', 10, None],
                ["rec2", "2026-12-02T10:00:00.000Z", "Bob", None, 20, None],
                ["rec3", "2026-12-03T10:00:00.000Z", "Cara", None, None, "hello"],
            ],
        )
        self.assertEqual(FakeAirtableHandler.hits[0]["headers"]["authorization"], f"Bearer {TOKEN}")
        self.assertEqual(self.last_query()["pageSize"], ["100"])
        self.assertEqual(self.last_query()["view"], ["viwMain"])
        self.assertEqual(self.last_query()["offset"], ["p2"])
        self.assertEqual(len(FakeAirtableHandler.hits), 2)

        FakeAirtableHandler.hits.clear()
        warnings: list[str] = []
        limited = fetch_api_table(conn, {"base_id": "appBase", "table": "Orders", "max_rows": 2}, warnings=warnings)
        self.assertEqual(len(limited.rows), 2)
        self.assertEqual(
            warnings,
            ["Airtable returned more than 2 rows. Read the first 2 rows; increase Max rows to read more."],
        )
        self.assertEqual(self.last_query()["pageSize"], ["2"])

        FakeAirtableHandler.hits.clear()
        warnings = []
        small = fetch_api_table(conn, {"base_id": "appBase", "table": "Orders", "max_rows": 3}, warnings=warnings)
        self.assertEqual(len(small.rows), 3)
        self.assertEqual(warnings, [])
        self.assertEqual(len(FakeAirtableHandler.hits), 2)

    def test_fetch_errors_and_parser_edge_cases(self):
        conn = self.connection()
        with self.assertRaisesRegex(StepError, r"Airtable request failed \(HTTP 403\): Missing scope"):
            fetch_api_table(conn, {"base_id": "appDenied", "table": "Orders"})
        with self.assertRaisesRegex(StepError, r"Airtable request failed \(HTTP 404\): NOT_FOUND"):
            fetch_api_table(conn, {"base_id": "appBase", "table": "Missing"})
        with self.assertRaisesRegex(StepError, r"Airtable request failed \(HTTP 500\): Server error"):
            fetch_api_table(conn, {"base_id": "appBase", "table": "Broken"})

        empty = airtable_to_table({"records": []})
        self.assertEqual(empty.columns, ["id", "createdTime"])
        self.assertEqual(empty.rows, [])
        nested = airtable_to_table(
            {"records": [{"id": "r1", "createdTime": "t", "fields": {"Meta": {"a": 1}, "Name": "A"}}]}
        )
        self.assertEqual(nested.columns, ["id", "createdTime", "Meta", "Name"])
        self.assertEqual(nested.rows, [["r1", "t", '{"a":1}', "A"]])
        self.assertEqual(airtable_to_table({"records": [{"id": "r"}]}).rows, [["r", None]])
        with self.assertRaisesRegex(StepError, "not a JSON object"):
            airtable_to_table([])
        with self.assertRaisesRegex(StepError, "no records list"):
            airtable_to_table({"records": "nope"})
        self.assertEqual(airtable_to_table({"records": [{"fields": {"A": 1}}]}), Table(["id", "createdTime", "A"], [[None, None, 1]]))


if __name__ == "__main__":
    unittest.main()
