"""Saved API connection and HTTP step tests (local test server only)."""

from __future__ import annotations

import base64
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pymorph.apis import (
    clean_api_connection,
    fetch_api_table,
    plan_api_request,
    sample_request_config,
    test_api_connection,
)
from pymorph.projects import load_project_file, new_project, normalize_project, save_project_file
from pymorph.runner import run_project
from pymorph.table import ProjectError, StepError
from tests.support import env_overrides


class FakeApiHandler(BaseHTTPRequestHandler):
    requests: list[dict] = []

    def log_message(self, *args):  # noqa: D102 - silence test server output
        pass

    def _record(self, method: str) -> None:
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

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _handle(self, method: str) -> None:
        self._record(method)
        path = self.path.split("?", 1)[0]
        if method == "GET" and path.startswith("/json"):
            payload = {
                "data": {
                    "items": [
                        {"id": 1, "name": "Ann", "meta": {"tier": "gold"}, "tags": ["a", "b"]},
                        {"id": 2, "name": "Bob", "meta": {"tier": "silver"}},
                    ]
                }
            }
            self._send(200, json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8")
            return
        if method == "GET" and path == "/xml":
            body = (
                b'<orders xmlns="urn:shop"><order id="1"><customer><name>Ann</name></customer></order>'
                b'<order id="2"><customer><name>Bob</name></customer></order></orders>'
            )
            self._send(200, body, "application/xml")
            return
        if method == "GET" and path == "/csv":
            self._send(200, b"id,name,amount,code\n1,Ann,10.5,00417\n2,Bob,20,00418\n", "text/csv; charset=utf-8")
            return
        if method == "GET" and path == "/unauthorized":
            self._send(401, b'{"error":"bad key"}', "application/json")
            return
        if method == "GET" and path == "/badjson":
            self._send(200, b'{"broken":', "application/json")
            return
        if method == "GET" and path == "/plain":
            self._send(200, b"just text", "text/plain")
            return
        if method == "GET" and path == "/csvplain":
            self._send(200, b"a,b\n1,2\n", "text/plain")
            return
        if method == "GET" and path == "/empty":
            self._send(200, b"", "application/json")
            return
        if path == "/post" and method == "POST":
            raw = self.requests[-1]["body"]
            content_type = self.requests[-1]["headers"].get("content-type", "")
            received = json.loads(raw or "{}") if "application/json" in content_type else raw
            self._send(201, json.dumps({"method": method, "received": received}).encode("utf-8"), "application/json")
            return
        if path in ("/put", "/patch", "/delete") and method == path[1:].upper():
            body = json.dumps({"method": method, "ok": True}).encode("utf-8")
            self._send(200, body, "application/json")
            return
        if path == "/" and method == "GET":
            self._send(200, b"<html>root</html>", "text/html")
            return
        if path == "/missing" and method == "GET":
            self._send(404, b"no such page", "text/plain")
            return
        self._send(404, b'{"error":"not found"}', "application/json")

    def do_GET(self):  # noqa: N802
        self._handle("GET")

    def do_POST(self):  # noqa: N802
        self._handle("POST")

    def do_PUT(self):  # noqa: N802
        self._handle("PUT")

    def do_PATCH(self):  # noqa: N802
        self._handle("PATCH")

    def do_DELETE(self):  # noqa: N802
        self._handle("DELETE")


class ApiTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeApiHandler)
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def setUp(self):
        FakeApiHandler.requests.clear()
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()

    def tearDown(self):
        self._tmp.cleanup()

    def connection(self, **overrides):
        raw = {"id": "api_test", "name": "Test API", "base_url": self.base_url, "auth_type": "none"}
        raw.update(overrides)
        return clean_api_connection(raw)

    def last_request(self):
        self.assertTrue(FakeApiHandler.requests, "the test API received no request")
        return FakeApiHandler.requests[-1]

    # -- connection settings -------------------------------------------------

    def test_clean_api_connection_defaults_and_headers(self):
        clean = clean_api_connection(
            {
                "name": " ",
                "auth_type": "unknown",
                "headers": [{"name": " X-One ", "value": 5}, {"name": "", "value": "skip"}, "bad", ["X-Two", "v"]],
                "timeout_seconds": "999",
                "verify_tls": "false",
            }
        )
        self.assertEqual(clean["name"], "API connection")
        self.assertEqual(clean["auth_type"], "none")
        self.assertEqual(clean["headers"], [{"name": "X-One", "value": "5"}, {"name": "X-Two", "value": "v"}])
        self.assertEqual(clean["timeout_seconds"], 30)
        self.assertIs(clean["verify_tls"], False)
        self.assertEqual(clean["token"], "")
        self.assertEqual(clean["shared_id"], "")
        self.assertEqual(clean_api_connection({"shared_id": " shared_1 "})["shared_id"], "shared_1")
        self.assertIs(clean_api_connection({"timeout_seconds": 45, "verify_tls": True})["verify_tls"], True)

    def test_base_url_rejects_embedded_credentials(self):
        with self.assertRaisesRegex(ProjectError, "Remove the user name and password"):
            clean_api_connection({"base_url": "https://alice:secret@example.com/v1"})
        with self.assertRaisesRegex(ProjectError, "Remove the user name and password"):
            normalize_project(
                {**new_project("Creds"), "api_connections": [{"id": "a", "base_url": "https://alice@example.com"}]}
            )
        with self.assertRaisesRegex(StepError, "must not include a user name or password"):
            plan_api_request({"base_url": "https://alice:secret@example.com"}, {"method": "GET"})

    def test_plan_validates_without_network(self):
        conn = self.connection()
        method, safe = plan_api_request(conn, {"method": "POST", "path": "/post", "body_type": "json", "body": '{"a": 1}', "params": [{"name": "x", "value": "1"}]})
        self.assertEqual(method, "POST")
        self.assertEqual(safe, self.base_url + "/post")
        self.assertEqual(FakeApiHandler.requests, [])

        with self.assertRaisesRegex(StepError, "not valid JSON"):
            plan_api_request(conn, {"method": "POST", "path": "/post", "body_type": "json", "body": "{bad"})
        with self.assertRaisesRegex(StepError, "Choose an API method"):
            plan_api_request(conn, {"method": "TRACE"})
        with self.assertRaisesRegex(StepError, "base URL"):
            plan_api_request(clean_api_connection({"base_url": "ftp://example.com"}), {"method": "GET"})
        with self.assertRaisesRegex(StepError, "must start with http"):
            plan_api_request(conn, {"method": "GET", "path": "ftp://example.com/x"})
        with self.assertRaisesRegex(StepError, "sign-in details"):
            plan_api_request(conn, {"method": "GET", "path": "http://user:pass@example.com/x"})
        with self.assertRaisesRegex(StepError, "bearer token"):
            plan_api_request(self.connection(auth_type="bearer"), {"method": "GET"})
        with self.assertRaisesRegex(StepError, "line break"):
            plan_api_request(self.connection(headers=[{"name": "X-Test", "value": "bad\r\nvalue"}]), {"method": "GET"})
        with self.assertRaisesRegex(StepError, "not allowed"):
            plan_api_request(self.connection(headers=[{"name": "Bad Header", "value": "x"}]), {"method": "GET"})

    def test_test_connection_success_missing_page_and_auth_error(self):
        result = test_api_connection(self.connection())
        self.assertTrue(result["ok"])
        self.assertIn("HTTP 200", result["message"])
        self.assertEqual(self.last_request()["path"], "/")

        missing = test_api_connection(self.connection(base_url=self.base_url + "/missing"))
        self.assertTrue(missing["ok"])
        self.assertIn("HTTP 404", missing["message"])
        self.assertIn("base URL works", missing["message"])

        with self.assertRaisesRegex(StepError, "HTTP 401"):
            test_api_connection(self.connection(base_url=self.base_url + "/unauthorized"))
        with self.assertRaisesRegex(StepError, "base URL"):
            test_api_connection(clean_api_connection({"base_url": ""}))

    # -- requests, auth, and response parsing --------------------------------

    def test_sample_request_config_keeps_first_page_params_and_stops(self):
        paged = sample_request_config(
            {
                "method": "GET",
                "path": "/json",
                "params": [{"name": "limit", "value": "5"}, {"name": "page", "value": "9"}, {"name": "q", "value": "ann"}],
                "pagination": "page",
                "page_param": "page",
                "page_start": 2,
                "page_size_param": "limit",
                "page_size": 3,
                "resume": True,
            }
        )
        self.assertEqual(paged["pagination"], "none")
        self.assertIs(paged["resume"], False)
        self.assertEqual(
            paged["params"],
            [{"name": "q", "value": "ann"}, {"name": "page", "value": "2"}, {"name": "limit", "value": "3"}],
        )
        offset = sample_request_config(
            {"method": "GET", "pagination": "offset", "offset_param": "skip", "page_size_param": "take", "page_size": 10}
        )
        self.assertEqual(offset["pagination"], "none")
        self.assertEqual(offset["params"], [{"name": "skip", "value": "0"}, {"name": "take", "value": "10"}])
        plain = {"method": "GET", "path": "/json", "params": [{"name": "a", "value": "1"}]}
        sample = sample_request_config(plain)
        self.assertEqual(sample["pagination"], "none")
        self.assertEqual(sample["params"], [{"name": "a", "value": "1"}])
        self.assertNotIn("pagination", plain)

    def test_get_json_with_params_auth_headers_and_env_refs(self):
        with env_overrides(PYMORPH_TEST_API_KEY="s3cret", PYMORPH_TEST_PARAM="hello world"):
            conn = self.connection(
                auth_type="header",
                header_name="X-API-Key",
                header_value="${PYMORPH_TEST_API_KEY}",
                headers=[{"name": "X-Extra", "value": "yes"}, {"name": "X-Token", "value": "${PYMORPH_TEST_API_KEY}"}],
            )
            table = fetch_api_table(
                conn,
                {
                    "method": "GET",
                    "path": "/json",
                    "params": [{"name": "page", "value": "2"}, {"name": "q", "value": "${PYMORPH_TEST_PARAM}"}],
                    "response_format": "auto",
                    "record_path": "data.items",
                    "flatten": True,
                },
            )
        self.assertEqual(table.columns, ["id", "name", "meta.tier", "tags"])
        self.assertEqual(table.rows, [[1, "Ann", "gold", '["a","b"]'], [2, "Bob", "silver", None]])
        req = self.last_request()
        self.assertEqual(req["path"], "/json?page=2&q=hello+world")
        self.assertEqual(req["headers"]["x-api-key"], "s3cret")
        self.assertEqual(req["headers"]["x-extra"], "yes")
        self.assertEqual(req["headers"]["x-token"], "s3cret")

    def test_bearer_and_basic_auth(self):
        fetch_api_table(self.connection(auth_type="bearer", token="tok"), {"method": "GET", "path": "/plain", "response_format": "csv"})
        self.assertEqual(self.last_request()["headers"]["authorization"], "Bearer tok")

        fetch_api_table(self.connection(auth_type="basic", username="ada", password="pw"), {"method": "GET", "path": "/csv"})
        expected = "Basic " + base64.b64encode(b"ada:pw").decode("ascii")
        self.assertEqual(self.last_request()["headers"]["authorization"], expected)

    def test_missing_environment_variable_names_the_setting(self):
        with env_overrides(PYMORPH_MISSING_API_TOKEN=None):
            conn = self.connection(auth_type="bearer", token="${PYMORPH_MISSING_API_TOKEN}")
            with self.assertRaisesRegex(StepError, r"Bearer token: Environment variable PYMORPH_MISSING_API_TOKEN is not set"):
                fetch_api_table(conn, {"method": "GET", "path": "/plain", "response_format": "csv"})
            with self.assertRaisesRegex(StepError, r"Query parameter 'key': Environment variable PYMORPH_MISSING_PARAM is not set"):
                fetch_api_table(self.connection(), {"method": "GET", "path": "/plain", "response_format": "csv", "params": [{"name": "key", "value": "${PYMORPH_MISSING_PARAM}"}]})
        self.assertEqual(FakeApiHandler.requests, [])

    def test_xml_and_csv_responses_with_auto_detection(self):
        xml_table = fetch_api_table(self.connection(), {"method": "GET", "path": "/xml", "response_format": "auto"})
        self.assertEqual(xml_table.columns, ["@id", "customer.name"])
        self.assertEqual(xml_table.rows, [["1", "Ann"], ["2", "Bob"]])

        xml_path = fetch_api_table(self.connection(), {"method": "GET", "path": "/xml", "response_format": "xml", "record_path": "orders/order"})
        self.assertEqual(xml_path.rows, [["1", "Ann"], ["2", "Bob"]])

        csv_table = fetch_api_table(self.connection(), {"method": "GET", "path": "/csv", "response_format": "auto"})
        self.assertEqual(csv_table.columns, ["id", "name", "amount", "code"])
        self.assertEqual(csv_table.rows, [[1, "Ann", 10.5, "00417"], [2, "Bob", 20, "00418"]])

        csv_forced = fetch_api_table(self.connection(), {"method": "GET", "path": "/csvplain", "response_format": "csv"})
        self.assertEqual(csv_forced.columns, ["a", "b"])
        self.assertEqual(csv_forced.rows, [[1, 2]])

    def test_non_get_methods_send_expected_body_and_headers(self):
        for method, path in (("POST", "/post"), ("PUT", "/put"), ("PATCH", "/patch"), ("DELETE", "/delete")):
            config = {"method": method, "path": path, "response_format": "json", "flatten": True}
            if method in ("POST", "PUT", "PATCH"):
                config.update({"body_type": "json", "body": '{"name": "Ada", "n": 2}'})
            table = fetch_api_table(self.connection(), config)
            req = self.last_request()
            self.assertEqual(req["method"], method)
            self.assertEqual(req["path"], path)
            if method in ("POST", "PUT", "PATCH"):
                self.assertEqual(req["body"], '{"name":"Ada","n":2}')
                self.assertEqual(req["headers"]["content-type"], "application/json")
            else:
                self.assertEqual(req["body"], "")
            if method == "POST":
                self.assertEqual(table.columns, ["method", "received.name", "received.n"])
                self.assertEqual(table.rows, [["POST", "Ada", 2]])
            else:
                self.assertEqual(table.rows, [[method, True]])

        text_table = fetch_api_table(
            self.connection(),
            {"method": "POST", "path": "/post", "body_type": "text", "body": "plain body", "response_format": "json"},
        )
        req = self.last_request()
        self.assertEqual(req["headers"]["content-type"], "text/plain; charset=utf-8")
        self.assertEqual(req["body"], "plain body")
        self.assertEqual(text_table.columns, ["method", "received"])
        self.assertEqual(text_table.rows[0][0], "POST")

        fetch_api_table(self.connection(), {"method": "POST", "path": "/post", "body": "", "response_format": "json"})
        req = self.last_request()
        self.assertEqual(req["body"], "")
        self.assertNotIn("content-type", req["headers"])

    def test_http_and_parsing_errors(self):
        with self.assertRaisesRegex(StepError, r"HTTP 401 Unauthorized.*Details:.*bad key"):
            fetch_api_table(self.connection(), {"method": "GET", "path": "/unauthorized"})
        with self.assertRaisesRegex(StepError, "Could not detect the API response format"):
            fetch_api_table(self.connection(), {"method": "GET", "path": "/plain", "response_format": "auto"})
        with self.assertRaisesRegex(StepError, "not valid JSON"):
            fetch_api_table(self.connection(), {"method": "GET", "path": "/badjson"})
        with self.assertRaisesRegex(StepError, "Could not reach the API"):
            fetch_api_table(clean_api_connection({"base_url": "http://127.0.0.1:1"}), {"method": "GET", "path": "/x"})
        with self.assertRaisesRegex(StepError, "The API returned an empty response"):
            fetch_api_table(self.connection(), {"method": "GET", "path": "/empty", "response_format": "json"})

    # -- runner preview safety and project storage ---------------------------

    def test_preview_blocks_post_put_patch_delete_while_get_runs(self):
        project = normalize_project(
            {
                "name": "API flow",
                "api_connections": [{"name": "Test API", "base_url": self.base_url, "auth_type": "none"}],
                "steps": [
                    {"type": "api", "name": "Read", "config": {"connection": "api_conn_1", "method": "GET", "path": "/json", "record_path": "data.items", "flatten": True}},
                    {"id": "after", "type": "select", "name": "Pick", "config": {"columns": ["id", "name"]}},
                    {"id": "write", "type": "api", "name": "Create", "config": {"connection": "api_conn_1", "method": "POST", "path": "/post", "body": '{"name": "Ada"}'}},
                    {"id": "put", "type": "api", "name": "Replace", "config": {"connection": "api_conn_1", "method": "PUT", "path": "/put", "body": '{"a": 1}'}},
                    {"id": "patch", "type": "api", "name": "Update", "config": {"connection": "api_conn_1", "method": "PATCH", "path": "/patch", "body": '{"a": 1}'}},
                    {"id": "delete", "type": "api", "name": "Remove", "config": {"connection": "api_conn_1", "method": "DELETE", "path": "/delete"}},
                ],
            }
        )
        preview = run_project(project, str(self.tmp), execute_exports=False)
        self.assertTrue(preview["ok"], [item["error"] for item in preview["results"]])
        self.assertEqual(preview["results"][0]["rows"], [[1, "Ann", "gold", '["a","b"]'], [2, "Bob", "silver", None]])
        self.assertEqual(preview["results"][1]["rows"], [[1, "Ann"], [2, "Bob"]])
        for index, method in ((2, "POST"), (3, "PUT"), (4, "PATCH"), (5, "DELETE")):
            result = preview["results"][index]
            self.assertEqual(result["status"], "ok")
            self.assertEqual(result["row_count"], 0)
            self.assertEqual(result["columns"], [])
            self.assertIn(f"Preview does not send {method} API requests. Press Run to send this request to", result["warnings"][0])
        self.assertEqual([req["method"] for req in FakeApiHandler.requests], ["GET"])

        FakeApiHandler.requests.clear()
        run = run_project(project, str(self.tmp), execute_exports=True)
        self.assertTrue(run["ok"], [item["error"] for item in run["results"]])
        self.assertEqual([req["method"] for req in FakeApiHandler.requests], ["GET", "POST", "PUT", "PATCH", "DELETE"])
        self.assertEqual(run["results"][2]["rows"], [["POST", "Ada"]])
        self.assertEqual(run["results"][5]["rows"], [["DELETE", True]])

    def test_api_source_step_runs_after_an_earlier_error_and_at_index_zero(self):
        project = normalize_project(
            {
                "name": "Independent API",
                "api_connections": [{"name": "Test API", "base_url": self.base_url}],
                "steps": [
                    {"id": "bad", "type": "source", "name": "Missing file", "config": {"path": "absent.csv"}},
                    {"id": "api", "type": "api", "name": "Read", "config": {"connection": "api_conn_1", "method": "GET", "path": "/xml"}},
                ],
            }
        )
        result = run_project(project, str(self.tmp), execute_exports=False)
        self.assertEqual(result["results"][0]["status"], "error")
        self.assertEqual(result["results"][1]["status"], "ok")
        self.assertEqual(result["results"][1]["rows"], [["1", "Ann"], ["2", "Bob"]])

    def test_api_step_errors_in_runner(self):
        project = normalize_project(
            {
                "name": "Bad API",
                "api_connections": [{"name": "Test API", "base_url": self.base_url}],
                "steps": [
                    {"id": "step1", "type": "api", "config": {"method": "GET", "path": "/json"}},
                    {"id": "step2", "type": "api", "config": {"connection": "missing", "method": "GET"}},
                    {"id": "step3", "type": "api", "config": {"connection": "api_conn_1", "method": "GET", "path": "/missing"}},
                    {"id": "step4", "type": "api", "config": {"connection": "api_conn_1", "method": "POST", "path": "/post", "body": "{bad"}},
                ],
            }
        )
        result = run_project(project, str(self.tmp), execute_exports=False)
        errors = [item["error"] for item in result["results"]]
        self.assertIn("Choose a saved API connection", errors[0])
        self.assertIn("was not found", errors[1])
        self.assertIn("HTTP 404", errors[2])
        self.assertIn("not valid JSON", errors[3])

    def test_project_api_connections_roundtrip_and_validation(self):
        project = new_project("API saved")
        self.assertEqual(project["api_connections"], [])
        old = normalize_project({"name": "Old", "steps": []})
        self.assertEqual(old["api_connections"], [])
        project["api_connections"] = [
            {"name": "Orders API", "base_url": "https://api.example.com/v1", "auth_type": "bearer", "token": "${API_TOKEN}", "headers": [{"name": "X-A", "value": "1"}], "timeout_seconds": 15},
            {"name": "No auth API", "base_url": "https://api.example.com", "auth_type": "none"},
        ]
        project["steps"] = [{"id": "s1", "type": "api", "name": "Orders", "config": {"connection": "api_conn_1", "method": "GET"}}]
        path = self.tmp / "apis"
        saved, saved_path = save_project_file(project, str(path))
        self.assertEqual([item["id"] for item in saved["api_connections"]], ["api_conn_1", "api_conn_2"])
        self.assertEqual(saved["api_connections"][0]["token"], "${API_TOKEN}")
        self.assertEqual(saved["steps"][0]["config"]["connection"], "api_conn_1")
        loaded = load_project_file(saved_path)
        self.assertEqual(loaded, saved)

        duplicate_ids = normalize_project(
            {
                "api_connections": [{"id": "same", "name": "A"}, {"id": "same", "name": "B"}, {"name": "C"}],
                "steps": [{"type": "api"}],
            }
        )
        self.assertEqual([item["id"] for item in duplicate_ids["api_connections"]], ["same", "api_conn_2", "api_conn_3"])
        self.assertEqual(duplicate_ids["steps"][0]["name"], "Load from API")

        with self.assertRaisesRegex(ProjectError, "api_connections"):
            normalize_project({"api_connections": "nope"})
        with self.assertRaisesRegex(ProjectError, "API connection 1"):
            normalize_project({"api_connections": ["nope"]})


class ApiSampleDocsTests(unittest.TestCase):
    def test_docs_cover_rest_sample_request_and_followup_5(self):
        root = Path(__file__).resolve().parent.parent
        readme = (root / "README.md").read_text(encoding="utf-8")
        tutorial = (root / "tutorial" / "PyMorph-Studio-Tutorial.md").read_text(encoding="utf-8")
        guide = (root / "tutorial" / "Tutorial-Projects.md").read_text(encoding="utf-8")
        changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
        roadmap = (root / "ROADMAP.md").read_text(encoding="utf-8")
        for phrase in ("Sample request", "Test sample request", "Test with sample read"):
            self.assertIn(phrase, readme)
            self.assertIn(phrase, tutorial)
            self.assertIn(phrase, guide)
            self.assertIn(phrase, changelog)
        self.assertNotIn("| 5 | Sample read and test for REST connections | 2 to 3 days | Test connection", roadmap)
        self.assertIn("follow-up 5", roadmap.lower())


if __name__ == "__main__":
    unittest.main()
