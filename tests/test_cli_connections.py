"""Tests for ``pymorph connections test``."""

from __future__ import annotations

import io
import json
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pymorph import launcher
from pymorph.cli import connections_main
from pymorph.projects import new_project, save_project_file
from pymorph.shared import save_shared_connection
from tests.support import env_overrides


class FakeConnectionHandler(BaseHTTPRequestHandler):
    hits: list[str] = []

    def log_message(self, *args):  # noqa: D102 - keep test output quiet
        return

    def _send(self, status: int, payload: object) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        self.__class__.hits.append(self.path)
        if self.path == "/ok":
            self._send(200, {"ok": True})
            return
        if self.path == "/denied":
            self._send(401, {"error": "Unauthorized"})
            return
        self._send(404, {"error": "Not found"})


class ConnectionsCliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeConnectionHandler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def setUp(self):
        FakeConnectionHandler.hits.clear()
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def make_project(self, connections: list[dict], name: str = "checks.pymorph") -> Path:
        project = new_project("Connection checks")
        project["api_connections"] = connections
        _saved, path = save_project_file(project, str(self.tmp / name))
        return Path(path)

    def run_connections(self, argv: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = connections_main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_all_ok_text_and_json(self):
        project = self.make_project(
            [{"name": "Good API", "base_url": self.base + "/ok", "auth_type": "none"}]
        )
        code, out, err = self.run_connections(["test", str(project)])
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn(f"PyMorph Studio - API connections: {project}", out)
        self.assertIn("[OK] Good API:", out)
        self.assertIn("1 OK, 0 failed.", out)

        code, out, err = self.run_connections(["test", str(project), "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["project"], str(project))
        self.assertIs(payload["ok"], True)
        self.assertEqual(payload["results"][0]["name"], "Good API")
        self.assertEqual(payload["results"][0]["provider"], "rest")
        self.assertIs(payload["results"][0]["ok"], True)

    def test_failed_connection_exits_one(self):
        project = self.make_project(
            [
                {"name": "Good API", "base_url": self.base + "/ok", "auth_type": "none"},
                {"name": "Bad API", "base_url": self.base + "/denied", "auth_type": "none"},
            ]
        )
        code, out, err = self.run_connections(["test", str(project)])
        self.assertEqual(code, 1)
        self.assertEqual(err, "")
        self.assertIn("[OK] Good API:", out)
        self.assertIn("[FAIL] Bad API:", out)
        self.assertIn("HTTP 401", out)
        self.assertIn("1 OK, 1 failed.", out)

        code, out, _err = self.run_connections(["test", str(project), "--json"])
        self.assertEqual(code, 1)
        payload = json.loads(out)
        self.assertIs(payload["ok"], False)
        self.assertEqual([item["ok"] for item in payload["results"]], [True, False])

    def test_name_filter_and_input_errors(self):
        project = self.make_project(
            [
                {"name": "Good API", "base_url": self.base + "/ok", "auth_type": "none"},
                {"name": "Bad API", "base_url": self.base + "/denied", "auth_type": "none"},
            ]
        )
        code, out, _err = self.run_connections(["test", str(project), "--name", "bad api"])
        self.assertEqual(code, 1)
        self.assertIn("[FAIL] Bad API:", out)
        self.assertNotIn("Good API", out)

        code, _out, err = self.run_connections(["test", str(project), "--name", "Nope"])
        self.assertEqual(code, 2)
        self.assertIn("no API connection named 'Nope'", err)

        empty = self.make_project([], "empty.pymorph")
        code, _out, err = self.run_connections(["test", str(empty)])
        self.assertEqual(code, 2)
        self.assertIn("has no API connections", err)

        code, _out, err = self.run_connections(["test", str(self.tmp / "missing.pymorph")])
        self.assertEqual(code, 2)
        self.assertIn("project file not found", err)

        bad = self.tmp / "bad.pymorph"
        bad.write_text("{bad json", encoding="utf-8")
        code, _out, err = self.run_connections(["test", str(bad)])
        self.assertEqual(code, 2)
        self.assertIn("Error:", err)

        code, _out, err = self.run_connections(["test", str(project), "--base-dir", str(self.tmp / "nope")])
        self.assertEqual(code, 2)
        self.assertIn("base folder not found", err)

        code, out, _err = self.run_connections([])
        self.assertEqual(code, 2)
        self.assertIn("usage:", out.lower())

    def test_shared_connections_flag(self):
        with env_overrides(PYMORPH_DATA_DIR=str(self.tmp / "data")):
            code, _out, err = self.run_connections(["test", "--shared"])
            self.assertEqual(code, 2)
            self.assertIn("no shared API connections", err)

            save_shared_connection({"name": "Shared Good", "base_url": self.base + "/ok", "auth_type": "none"})
            save_shared_connection({"name": "Shared Bad", "base_url": self.base + "/denied", "auth_type": "none"})

            code, out, err = self.run_connections(["test", "--shared"])
            self.assertEqual(code, 1)
            self.assertEqual(err, "")
            self.assertIn("PyMorph Studio - shared API connections", out)
            self.assertIn("[OK] Shared Good:", out)
            self.assertIn("[FAIL] Shared Bad:", out)
            self.assertIn("1 OK, 1 failed.", out)

            code, out, _err = self.run_connections(["test", "--shared", "--json"])
            self.assertEqual(code, 1)
            payload = json.loads(out)
            self.assertIs(payload["shared"], True)
            self.assertNotIn("project", payload)
            self.assertIs(payload["ok"], False)
            self.assertEqual([(item["name"], item["ok"]) for item in payload["results"]], [("Shared Good", True), ("Shared Bad", False)])

            code, out, _err = self.run_connections(["test", "--shared", "--name", "shared good"])
            self.assertEqual(code, 0)
            self.assertIn("[OK] Shared Good:", out)
            self.assertNotIn("Shared Bad", out)

            # A project path only sets the base folder with --shared.
            project = self.make_project([{"name": "Project Only", "base_url": self.base + "/ok", "auth_type": "none"}])
            code, out, _err = self.run_connections(["test", str(project), "--shared", "--json", "--name", "Shared Good"])
            self.assertEqual(code, 0)
            payload = json.loads(out)
            self.assertIs(payload["shared"], True)
            self.assertEqual(payload["project"], str(project))
            self.assertEqual([item["name"] for item in payload["results"]], ["Shared Good"])

            code, _out, err = self.run_connections(["test"])
            self.assertEqual(code, 2)
            self.assertIn("enter a project file path, or use --shared", err)

    def test_launcher_dispatch_and_usage(self):
        project = self.make_project(
            [{"name": "Good API", "base_url": self.base + "/ok", "auth_type": "none"}]
        )
        out = io.StringIO()
        with redirect_stdout(out):
            code = launcher.main(["connections", "test", str(project)])
        self.assertEqual(code, 0)
        self.assertIn("[OK] Good API:", out.getvalue())

        out = io.StringIO()
        with redirect_stdout(out):
            code = launcher.main(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("pymorph connections test", out.getvalue())
        self.assertIn("pymorph connections test --shared", out.getvalue())

        out = io.StringIO()
        with redirect_stdout(out):
            code = launcher.main(["connections", "test", "--help"])
        self.assertEqual(code, 0)
        self.assertIn("--name", out.getvalue())
        self.assertIn("--shared", out.getvalue())


if __name__ == "__main__":
    unittest.main()
