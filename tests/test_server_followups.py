"""HTTP and runner tests for the follow-up wiring: schedules, secrets, bundles, docs, backups, and API resume."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from pymorph.projects import new_project, save_project_file
from pymorph.runner import run_project
from pymorph.server import create_server


def _project(name: str, steps: list[dict]) -> dict:
    project = new_project(name)
    project["steps"] = steps
    return project


class FollowupServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._data = tempfile.TemporaryDirectory()
        cls._env = mock.patch.dict(
            os.environ,
            {
                "PYMORPH_DATA_DIR": cls._data.name,
                "PYMORPH_SCHEDULER_INTERVAL": "3600",
                "PYMORPH_SECRET_BACKEND": "local",
            },
        )
        cls._env.start()
        cls.server = create_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)
        cls._env.stop()
        cls._data.cleanup()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()

    def tearDown(self):
        self._tmp.cleanup()

    def request(self, method: str, path: str, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        request = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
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

    def _saved_project(self, *, name="Follow-up project", step_name="Load orders") -> tuple[Path, dict]:
        project = _project(
            name,
            [
                {
                    "id": "load",
                    "type": "source",
                    "name": step_name,
                    "config": {"path": "orders.csv", "format": "auto"},
                }
            ],
        )
        target = self.tmp / "project.pymorph"
        saved, saved_path = save_project_file(project, str(target))
        return Path(saved_path), saved

    def test_schedule_post_get_with_recurrence_and_alert_fields(self):
        project_path, _project_data = self._saved_project()
        body = {
            "project_path": str(project_path),
            "enabled": True,
            "every_minutes": 60,
            "schedule_mode": "daily",
            "time_of_day": "07:30",
            "weekdays": [],
            "timezone": "Europe/Berlin",
            "alert_webhook": "https://hooks.example.test/run",
            "alert_format": "slack",
            "alert_email": "ops@example.com",
            "alert_on_success": True,
            "alert_retries": 3,
            "missed_policy": "skip",
        }
        status, payload = self.request("POST", "/api/schedule", body)
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["schedule_mode"], "daily")
        self.assertEqual(payload["time_of_day"], "07:30")
        self.assertEqual(payload["timezone"], "Europe/Berlin")
        self.assertEqual(payload["alert_format"], "slack")
        self.assertEqual(payload["alert_email"], "ops@example.com")
        self.assertTrue(payload["alert_on_success"])
        self.assertEqual(payload["alert_retries"], 3)
        self.assertEqual(len(payload["upcoming"]), 5)
        self.assertTrue(all(item.endswith("Z") for item in payload["upcoming"]))

        quoted = urllib.parse.quote(str(project_path))
        status, fetched = self.request("GET", f"/api/schedule?project_path={quoted}&path={quoted}")
        self.assertEqual(status, 200, fetched)
        self.assertEqual(fetched["schedule_mode"], "daily")
        self.assertEqual(len(fetched["upcoming"]), 5)

        bad = {**body, "time_of_day": "25:99"}
        status, error = self.request("POST", "/api/schedule", bad)
        self.assertEqual(status, 400)
        self.assertIn("time", str(error).lower())

    def test_schedule_test_alert_endpoint(self):
        project_path, _project_data = self._saved_project()
        received: list[dict] = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                received.append(json.loads(self.rfile.read(length).decode("utf-8")))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")

            def log_message(self, format, *args):  # noqa: A002
                return

        webhook = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=webhook.serve_forever, daemon=True)
        thread.start()
        url = f"http://127.0.0.1:{webhook.server_address[1]}/hook"
        try:
            status, result = self.request(
                "POST",
                "/api/schedule/test",
                {
                    "project_path": str(project_path),
                    "alert_webhook": url,
                    "alert_format": "slack",
                    "alert_retries": 0,
                },
            )
        finally:
            webhook.shutdown()
            webhook.server_close()
            thread.join(timeout=5)
        self.assertEqual(status, 200, result)
        self.assertEqual(result, {"ok": True, "format": "slack", "error": None, "status": 200, "attempts": 1})
        self.assertEqual(len(received), 1)
        self.assertEqual(received[0]["text"], "PyMorph Studio test alert: Follow-up project. Your alert target works.")

        status, error = self.request(
            "POST",
            "/api/schedule/test",
            {"project_path": str(project_path), "alert_format": "json", "alert_webhook": ""},
        )
        self.assertEqual(status, 400)
        self.assertIn("webhook URL", str(error))
        status, error = self.request(
            "POST",
            "/api/schedule/test",
            {"project_path": str(project_path), "alert_format": "email", "alert_email": "not-an-email"},
        )
        self.assertEqual(status, 400)
        self.assertIn("email", str(error).lower())

    def test_secrets_endpoints_never_return_values(self):
        status, payload = self.request("GET", "/api/secrets")
        self.assertEqual(status, 200)
        self.assertEqual(payload["backend"], "local")
        self.assertIsInstance(payload["secrets"], list)

        secret_value = "super-secret-value-12345"
        status, payload = self.request("POST", "/api/secrets/set", {"name": "API_TOKEN", "value": secret_value})
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["secret"]["name"], "API_TOKEN")
        self.assertTrue(payload["secret"]["set"])
        self.assertNotIn(secret_value, json.dumps(payload))
        self.assertIn("API_TOKEN", [item["name"] for item in payload["secrets"]])

        status, payload = self.request("GET", "/api/secrets")
        self.assertEqual(status, 200)
        self.assertNotIn(secret_value, json.dumps(payload))
        self.assertIn("API_TOKEN", [item["name"] for item in payload["secrets"]])
        self.assertNotIn("value", payload["secrets"][0])

        status, error = self.request("POST", "/api/secrets/set", {"name": "bad name!", "value": "x"})
        self.assertEqual(status, 400)
        self.assertIn("name", str(error).lower())

        status, payload = self.request("POST", "/api/secrets/delete", {"name": "API_TOKEN"})
        self.assertEqual(status, 200, payload)
        self.assertTrue(payload["deleted"])
        self.assertNotIn("API_TOKEN", [item["name"] for item in payload["secrets"]])
        status, payload = self.request("POST", "/api/secrets/delete", {"name": "API_TOKEN"})
        self.assertEqual(status, 200)
        self.assertFalse(payload["deleted"])

    def test_bundle_export_then_import_over_http(self):
        (self.tmp / "orders.csv").write_text("id,name\n1,Ann\n2,Bob\n", encoding="utf-8")
        project_path, _project_data = self._saved_project()
        status, payload = self.request("POST", "/api/bundle/export", {"path": str(project_path)})
        self.assertEqual(status, 200, payload)
        zip_path = Path(payload["path"])
        if not zip_path.is_absolute():
            zip_path = Path.cwd() / zip_path
        self.assertTrue(zip_path.is_file())
        self.assertGreater(payload["size"], 0)
        self.assertEqual(payload["manifest"]["format"], "pymorph-bundle")
        self.assertEqual(payload["manifest"]["project_file"], "project.pymorph")
        self.assertIn("orders.csv", [item["path"] for item in payload["manifest"]["files"]])

        dest = self.tmp / "imported"
        status, imported = self.request(
            "POST", "/api/bundle/import", {"bundle_path": str(zip_path), "dest_folder": str(dest)}
        )
        self.assertEqual(status, 200, imported)
        imported_project = Path(imported["project_path"])
        if not imported_project.is_absolute():
            imported_project = Path.cwd() / imported_project
        self.assertTrue(imported_project.is_file())
        self.assertTrue((imported_project.parent / "orders.csv").is_file())
        data = json.loads(imported_project.read_text(encoding="utf-8"))
        result = run_project(data, str(imported_project.parent), execute_exports=False)
        self.assertTrue(result["ok"], result["results"])
        self.assertEqual(result["results"][0]["row_count"], 2)

    def test_workflow_docs_endpoint_writes_markdown(self):
        project_path, project_data = self._saved_project(step_name="Load the orders")
        out = self.tmp / "docs" / "workflow.md"
        status, payload = self.request(
            "POST",
            "/api/workflow-docs",
            {"project": project_data, "project_dir": str(self.tmp), "path": str(out)},
        )
        self.assertEqual(status, 200, payload)
        written = Path(payload["path"])
        if not written.is_absolute():
            written = Path.cwd() / written
        self.assertTrue(written.is_file())
        text = written.read_text(encoding="utf-8")
        self.assertIn("Load the orders", text)
        self.assertIn("Follow-up project", text)

        status, error = self.request("POST", "/api/workflow-docs", {"project": [], "project_dir": str(self.tmp)})
        self.assertEqual(status, 400)
        self.assertTrue(error)

    def test_backup_compare_endpoint_shows_step_change(self):
        project_path, project_data = self._saved_project(step_name="Load orders")
        changed = json.loads(json.dumps(project_data))
        changed["steps"][0]["name"] = "Load orders renamed"
        save_project_file(changed, str(project_path))
        status, backups = self.request(
            "GET", f"/api/backups?project_path={urllib.parse.quote(str(project_path))}"
        )
        self.assertEqual(status, 200, backups)
        self.assertTrue(backups["backups"], backups)
        name = backups["backups"][0]["name"]
        status, payload = self.request("POST", "/api/backups/compare", {"path": str(project_path), "name": name})
        self.assertEqual(status, 200, payload)
        self.assertFalse(payload["identical"])
        self.assertIn("Load orders", json.dumps(payload["diff"]))
        self.assertIn("Load orders renamed", json.dumps(payload["diff"]))
        self.assertNotIn(str(self.tmp), payload["backup"].get("name", ""))

        status, error = self.request("POST", "/api/backups/compare", {"path": str(project_path), "name": "../evil"})
        self.assertEqual(status, 400)

    def test_api_resume_saves_progress_and_clears_after_completion(self):
        rows = [{"id": index} for index in range(1, 6)]

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                from urllib.parse import parse_qs, urlsplit

                query = parse_qs(urlsplit(self.path).query)
                page = int((query.get("page") or ["1"])[0])
                size = int((query.get("page_size") or ["2"])[0])
                start = (page - 1) * size
                payload = json.dumps({"items": rows[start:start + size], "total": len(rows)}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                return

        api = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=api.serve_forever, daemon=True)
        thread.start()
        try:
            base_url = f"http://127.0.0.1:{api.server_port}"
            project_dir = self.tmp
            project_path = project_dir / "paged.pymorph"

            def make_project(max_pages: int) -> dict:
                return {
                    "version": 1,
                    "name": "Paged API",
                    "description": "",
                    "connections": [],
                    "api_connections": [{"id": "api1", "name": "Local", "base_url": base_url, "auth_type": "none"}],
                    "params": [],
                    "steps": [
                        {
                            "id": "page_step",
                            "type": "api",
                            "name": "Load pages",
                            "config": {
                                "connection": "api1",
                                "method": "GET",
                                "path": "/items",
                                "pagination": "page",
                                "page_size": 2,
                                "max_pages": max_pages,
                                "resume": True,
                            },
                        }
                    ],
                }

            key = f"api-resume::{project_path.resolve()}::page_step"

            def state_file_values() -> dict:
                path = project_dir / ".pymorph_state.json"
                if not path.is_file():
                    return {}
                return json.loads(path.read_text(encoding="utf-8"))

            first = run_project(make_project(1), str(project_dir), execute_exports=True, project_path=str(project_path))
            self.assertTrue(first["ok"], first["results"])
            self.assertEqual(first["results"][0]["rows"], [[1], [2]])
            state = state_file_values()
            self.assertIn(key, state)
            self.assertEqual(state[key].get("next_page"), 2)
            self.assertIn("signature", state[key])

            # Preview must not change the saved progress.
            before = json.dumps(state, sort_keys=True)
            preview = run_project(make_project(1), str(project_dir), execute_exports=False, project_path=str(project_path))
            self.assertTrue(preview["ok"], preview["results"])
            self.assertEqual(preview["results"][0]["rows"], [[3], [4]])
            self.assertEqual(json.dumps(state_file_values(), sort_keys=True), before)

            resumed = run_project(make_project(5), str(project_dir), execute_exports=True, project_path=str(project_path))
            self.assertTrue(resumed["ok"], resumed["results"])
            self.assertEqual(resumed["results"][0]["rows"], [[3], [4], [5]])
            state = state_file_values()
            self.assertEqual(state.get(key), {})

            fresh = run_project(make_project(5), str(project_dir), execute_exports=True, project_path=str(project_path))
            self.assertTrue(fresh["ok"], fresh["results"])
            self.assertEqual(fresh["results"][0]["rows"], [[1], [2], [3], [4], [5]])
        finally:
            api.shutdown()
            api.server_close()
            thread.join(timeout=5)
    def test_api_resume_keeps_progress_when_a_page_fails(self):
        rows = [{"id": index} for index in range(1, 6)]
        fail_page_two = {"enabled": True}

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                from urllib.parse import parse_qs, urlsplit

                query = parse_qs(urlsplit(self.path).query)
                page = int((query.get("page") or ["1"])[0])
                size = int((query.get("page_size") or ["2"])[0])
                if page == 2 and fail_page_two["enabled"]:
                    payload = b'{"error": "temporary"}'
                    self.send_response(500)
                else:
                    start = (page - 1) * size
                    payload = json.dumps({"items": rows[start:start + size], "total": len(rows)}).encode("utf-8")
                    self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                return

        api = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=api.serve_forever, daemon=True)
        thread.start()
        try:
            base_url = f"http://127.0.0.1:{api.server_port}"
            project_dir = self.tmp
            project_path = project_dir / "paged-fail.pymorph"
            key = f"api-resume::{project_path.resolve()}::page_step"

            def make_project(max_pages: int) -> dict:
                return {
                    "version": 1,
                    "name": "Paged API with failure",
                    "description": "",
                    "connections": [],
                    "api_connections": [{"id": "api1", "name": "Local", "base_url": base_url, "auth_type": "none"}],
                    "params": [],
                    "steps": [
                        {
                            "id": "page_step",
                            "type": "api",
                            "name": "Load pages",
                            "config": {
                                "connection": "api1",
                                "method": "GET",
                                "path": "/items",
                                "pagination": "page",
                                "page_size": 2,
                                "max_pages": max_pages,
                                "resume": True,
                            },
                        }
                    ],
                }

            def state_file_values() -> dict:
                path = project_dir / ".pymorph_state.json"
                if not path.is_file():
                    return {}
                return json.loads(path.read_text(encoding="utf-8"))

            failed = run_project(make_project(5), str(project_dir), execute_exports=True, project_path=str(project_path))
            self.assertFalse(failed["ok"])
            self.assertEqual(failed["results"][0]["status"], "error")
            state = state_file_values()
            self.assertIn(key, state, "progress after page 1 must be saved when page 2 fails")
            self.assertEqual(state[key].get("next_page"), 2)
            self.assertIn("signature", state[key])

            fail_page_two["enabled"] = False
            resumed = run_project(make_project(5), str(project_dir), execute_exports=True, project_path=str(project_path))
            self.assertTrue(resumed["ok"], resumed["results"])
            self.assertEqual(resumed["results"][0]["rows"], [[3], [4], [5]])
            self.assertEqual(state_file_values().get(key), {})
        finally:
            api.shutdown()
            api.server_close()
            thread.join(timeout=5)

    def test_project_env_endpoints_read_and_write(self):
        project_path, _project_data = self._saved_project()
        quoted = urllib.parse.quote(str(project_path))
        status, payload = self.request("GET", f"/api/env?path={quoted}")
        self.assertEqual(status, 200, payload)
        self.assertFalse(payload["exists"])
        self.assertEqual(payload["text"], "")
        self.assertEqual(payload["names"], [])
        self.assertTrue(payload["path"].endswith("/.env"))

        text = "TUTORIAL_API_TOKEN=demo-token\n# note\n"
        status, saved = self.request("POST", "/api/env", {"path": str(project_path), "text": text})
        self.assertEqual(status, 200, saved)
        self.assertEqual(saved["text"], text)
        self.assertEqual(saved["names"], ["TUTORIAL_API_TOKEN"])
        self.assertTrue(saved["exists"])
        self.assertEqual((Path(project_path).parent / ".env").read_text(encoding="utf-8"), text)

        status, fetched = self.request("GET", f"/api/env?path={quoted}")
        self.assertEqual(status, 200, fetched)
        self.assertEqual(fetched["text"], text)
        self.assertTrue(fetched["path"].endswith(".env"))

        status, error = self.request("POST", "/api/env", {"path": str(project_path), "text": "BAD LINE"})
        self.assertEqual(status, 400)
        self.assertIn("Line 1", str(error))
        self.assertEqual((Path(project_path).parent / ".env").read_text(encoding="utf-8"), text)

        status, error = self.request("GET", "/api/env")
        self.assertEqual(status, 400)
        status, error = self.request("POST", "/api/env", {"text": "A=1"})
        self.assertEqual(status, 400)

    def test_post_requires_json_content_type_and_same_origin(self):
        body = json.dumps({"name": "ORIGIN_CHECK", "value": "origin-secret-value"}).encode("utf-8")

        def send(headers: dict[str, str]) -> tuple[int, dict]:
            request = urllib.request.Request(self.base + "/api/secrets/set", data=body, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(request, timeout=10) as response:
                    return response.status, json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as error:
                return error.code, json.loads(error.read().decode("utf-8"))

        status, payload = send({"Content-Type": "text/plain"})
        self.assertEqual(status, 415)
        self.assertIn("application/json", payload["error"])
        status, payload = send({"Content-Type": "application/json", "Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        self.assertIn("another page", payload["error"])
        status, payload = send(
            {"Content-Type": "application/json", "Origin": "http://evil.example", "Sec-Fetch-Site": "cross-site"}
        )
        self.assertEqual(status, 403)
        status, listed = self.request("GET", "/api/secrets")
        self.assertEqual(status, 200)
        self.assertNotIn("ORIGIN_CHECK", [item["name"] for item in listed["secrets"]])

        # A reverse proxy can rewrite Host, but the browser marks same-origin requests.
        status, payload = send(
            {
                "Content-Type": "application/json",
                "Origin": "https://public-preview.example",
                "Sec-Fetch-Site": "same-origin",
            }
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["secret"]["name"], "ORIGIN_CHECK")
        status, payload = send(
            {"Content-Type": "application/json; charset=utf-8", "Origin": self.base}
        )
        self.assertEqual(status, 200, payload)
        self.assertNotIn("origin-secret-value", json.dumps(payload))
        status, payload = self.request("POST", "/api/secrets/delete", {"name": "ORIGIN_CHECK"})
        self.assertEqual(status, 200)


if __name__ == "__main__":
    unittest.main()
