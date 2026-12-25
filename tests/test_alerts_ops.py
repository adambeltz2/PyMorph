"""Tests for webhook alerts, run history extras, and extended schedule behavior."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from pymorph.alerts import send_webhook, validate_webhook_url
from pymorph.history import load_runs, make_entry, record_run
from pymorph.locks import acquire_project_lock
from pymorph.projects import normalize_project, save_project_file
from pymorph.scheduler import get_schedule, run_due, send_test_alert, set_schedule
from pymorph.table import ProjectError

try:
    from tests.support import env_overrides, free_port
except ImportError:  # unittest discovery with tests/ as the top-level folder
    from support import env_overrides, free_port

UTC = timezone.utc
NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
SALES_CSV = "region,amount\nWest,10\nEast,20\nWest,5\n"


def sample_result(ok: bool = True) -> dict:
    result = {
        "ok": ok,
        "step_count": 2,
        "ok_count": 2 if ok else 1,
        "error_count": 0 if ok else 1,
        "duration_ms": 5.0,
        "exported": [],
        "results": [
            {"id": "s1", "name": "Load", "status": "ok"},
            {"id": "s2", "name": "Export", "status": "ok" if ok else "error", "error": None if ok else "Boom"},
        ],
    }
    return result


class WebhookServer:
    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.status = 200
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length).decode("utf-8")
                try:
                    parsed = json.loads(body)
                except ValueError:
                    parsed = None
                owner.requests.append(
                    {
                        "path": self.path,
                        "headers": {key.lower(): value for key, value in self.headers.items()},
                        "body": parsed,
                    }
                )
                self.send_response(owner.status)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"ok")

            def log_message(self, format, *args):  # noqa: A002
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/hook"

    def close(self) -> None:
        self.server.shutdown()
        self.thread.join(timeout=5)
        self.server.server_close()


class AlertTests(unittest.TestCase):
    def setUp(self):
        self.webhook = WebhookServer()

    def tearDown(self):
        self.webhook.close()

    def test_validate_webhook_url(self):
        self.assertEqual(validate_webhook_url(""), "")
        self.assertEqual(validate_webhook_url(" https://example.test/hook "), "https://example.test/hook")
        for bad in ("ftp://example.test", "example.test/hook", "https://", "not a url"):
            with self.assertRaises(ProjectError):
                validate_webhook_url(bad)

    def test_send_webhook_success_and_failures(self):
        result = send_webhook(self.webhook.url, {"event": "run-failed", "error": "Boom"})
        self.assertEqual(result, {"ok": True, "status": 200, "error": None})
        self.assertEqual(len(self.webhook.requests), 1)
        request = self.webhook.requests[0]
        self.assertEqual(request["body"]["error"], "Boom")
        self.assertEqual(request["headers"].get("x-pymorph-event"), "run-failed")
        self.assertIn("application/json", request["headers"].get("content-type", ""))

        self.webhook.status = 500
        failed = send_webhook(self.webhook.url, {"event": "run-failed"})
        self.assertFalse(failed["ok"])
        self.assertEqual(failed["status"], 500)
        self.assertIn("HTTP 500", failed["error"])

        self.assertEqual(send_webhook("", {})["error"], "No webhook URL is set.")
        # An unused local port gives a connection error, not an exception.
        port = free_port()
        unreachable = send_webhook(f"http://127.0.0.1:{port}/hook", {}, timeout=2)
        self.assertFalse(unreachable["ok"])
        self.assertIsNone(unreachable["status"])
        self.assertTrue(unreachable["error"])


class HistoryExtraTests(unittest.TestCase):
    def test_extra_fields(self):
        data = {"ok": True, "step_count": 0, "results": []}
        entry = make_entry(data, extra={"alert": {"ok": False, "error": "down"}})
        self.assertEqual(entry["alert"], {"ok": False, "error": "down"})
        self.assertNotIn("alert", make_entry(data))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "flow.pymorph"
            saved = record_run(str(path), data, extra={"alert": {"ok": True, "status": 200}}, folder=folder)
            self.assertEqual(saved["alert"]["status"], 200)
            self.assertEqual(load_runs(str(path), folder=folder)["entries"][0]["alert"]["status"], 200)


class ExtendedScheduleTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self._env = env_overrides(PYMORPH_DATA_DIR=str(self.tmp / "runtime"))
        self._env.__enter__()
        self.folder = self.tmp / "sched"
        (self.tmp / "sales.csv").write_text(SALES_CSV, encoding="utf-8")
        self.webhook = WebhookServer()
        self.project = self._save_project("flow.pymorph", "out/${region}.csv")

    def tearDown(self):
        self.webhook.close()
        self._env.__exit__(None, None, None)
        self._tmp.cleanup()

    def _save_project(self, name: str, export_path: str = "out/summary.csv") -> str:
        project = normalize_project(
            {
                "name": "Scheduled flow",
                "params": [{"name": "region", "default": "West", "description": "Region"}],
                "steps": [
                    {"id": "src", "type": "source", "name": "Load sales", "config": {"path": "sales.csv", "format": "csv"}},
                    {"id": "exp", "type": "export", "name": "Export", "config": {"path": export_path, "format": "csv"}},
                ],
            }
        )
        _saved, path = save_project_file(project, str(self.tmp / name))
        return path

    def test_schedule_fields_and_validation(self):
        default = get_schedule(self.project, folder=self.folder)
        self.assertEqual(default["params"], {})
        self.assertEqual(default["alert_webhook"], "")
        self.assertEqual(default["missed_policy"], "run_once")

        entry = set_schedule(
            self.project,
            True,
            15,
            params={"region": "East"},
            alert_webhook=self.webhook.url,
            missed_policy="skip",
            folder=self.folder,
            now=NOW,
        )
        self.assertEqual(entry["params"], {"region": "East"})
        self.assertEqual(entry["alert_webhook"], self.webhook.url)
        self.assertEqual(entry["missed_policy"], "skip")
        loaded = get_schedule(self.project, folder=self.folder)
        self.assertEqual(loaded["params"], {"region": "East"})
        self.assertEqual(loaded["missed_policy"], "skip")

        with self.assertRaisesRegex(ProjectError, "Unknown project parameter 'nope'"):
            set_schedule(self.project, True, 5, params={"nope": "x"}, folder=self.folder)
        with self.assertRaisesRegex(ProjectError, "Missed-run policy"):
            set_schedule(self.project, True, 5, missed_policy="later", folder=self.folder)
        with self.assertRaisesRegex(ProjectError, "webhook URL"):
            set_schedule(self.project, True, 5, alert_webhook="ftp://bad", folder=self.folder)
        with self.assertRaisesRegex(ProjectError, "Schedule parameters"):
            set_schedule(self.project, True, 5, params=["region=East"], folder=self.folder)

    def test_old_schedule_file_gets_defaults(self):
        key = str(Path(self.project).resolve())
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / "schedules.json").write_text(
            json.dumps(
                {
                    key: {
                        "project_path": key,
                        "enabled": False,
                        "every_minutes": 10,
                        "last_run_at": None,
                        "next_run_at": None,
                    }
                }
            ),
            encoding="utf-8",
        )
        entry = get_schedule(self.project, folder=self.folder)
        self.assertEqual(entry["params"], {})
        self.assertEqual(entry["alert_webhook"], "")
        self.assertEqual(entry["missed_policy"], "run_once")

    def test_scheduled_run_uses_params_and_success_sends_no_alert(self):
        set_schedule(
            self.project,
            True,
            5,
            params={"region": "East"},
            alert_webhook=self.webhook.url,
            folder=self.folder,
            now=NOW,
        )
        reports = run_due(now=NOW + timedelta(minutes=5), folder=self.folder)
        self.assertEqual(reports, [{"project_path": self.project, "ok": True, "error": None}])
        self.assertTrue((self.tmp / "out" / "East.csv").is_file())
        history = load_runs(self.project)
        self.assertEqual(history["total"], 1)
        entry = history["entries"][0]
        self.assertEqual(entry["trigger"], "schedule")
        self.assertTrue(entry["ok"])
        self.assertEqual(entry["params"], {"region": "East"})
        self.assertNotIn("alert", entry)
        self.assertEqual(self.webhook.requests, [])

    def test_failed_run_sends_webhook_alert(self):
        broken = self._save_project("broken.pymorph", "out/summary.csv")
        project = json.loads(Path(broken).read_text(encoding="utf-8"))
        project["steps"][0]["config"]["path"] = "missing.csv"
        Path(broken).write_text(json.dumps(project), encoding="utf-8")
        set_schedule(
            broken,
            True,
            5,
            params={"region": "West"},
            alert_webhook=self.webhook.url,
            folder=self.folder,
            now=NOW,
        )
        reports = run_due(now=NOW + timedelta(minutes=5), folder=self.folder)
        self.assertEqual(len(reports), 1)
        self.assertFalse(reports[0]["ok"])
        self.assertEqual(len(self.webhook.requests), 1)
        payload = self.webhook.requests[0]["body"]
        self.assertEqual(payload["event"], "run-failed")
        self.assertEqual(payload["trigger"], "schedule")
        self.assertEqual(payload["project"], broken)
        self.assertEqual(payload["project_name"], "Scheduled flow")
        self.assertEqual(payload["params"], {"region": "West"})
        self.assertTrue(payload["error"])
        self.assertTrue(payload["errors"])
        self.assertTrue(payload["finished_at"].endswith("Z"))
        entry = load_runs(broken)["entries"][0]
        self.assertFalse(entry["ok"])
        self.assertEqual(entry["alert"], {"ok": True, "status": 200, "error": None})

    def test_alert_endpoint_failure_is_recorded(self):
        self.webhook.status = 503
        broken = self._save_project("broken2.pymorph", "out/summary.csv")
        project = json.loads(Path(broken).read_text(encoding="utf-8"))
        project["steps"][0]["config"]["path"] = "missing.csv"
        Path(broken).write_text(json.dumps(project), encoding="utf-8")
        set_schedule(broken, True, 5, alert_webhook=self.webhook.url, folder=self.folder, now=NOW)
        reports = run_due(now=NOW + timedelta(minutes=5), folder=self.folder)
        self.assertEqual(len(reports), 1)
        self.assertFalse(reports[0]["ok"])
        alert = load_runs(broken)["entries"][0]["alert"]
        self.assertFalse(alert["ok"])
        self.assertEqual(alert["status"], 503)
        self.assertIn("HTTP 503", alert["error"])

    def test_missed_slot_skip_and_run_once(self):
        calls: list[tuple[str, dict]] = []

        def runner(project_path: str, params: dict) -> dict:
            calls.append((project_path, params))
            return sample_result()

        set_schedule(self.project, True, 10, params={"region": "East"}, missed_policy="skip", folder=self.folder, now=NOW)
        # A normal small delay still runs.
        reports = run_due(now=NOW + timedelta(minutes=10, seconds=5), folder=self.folder, execute=runner)
        self.assertEqual(len(reports), 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], {"region": "East"})
        self.assertEqual(get_schedule(self.project, folder=self.folder)["next_run_at"], "2026-01-01T12:20:05Z")

        # Missed by more than one full interval: skipped, no run, no history.
        before_history = load_runs(self.project)["total"]
        reports = run_due(now=NOW + timedelta(minutes=45), folder=self.folder, execute=runner)
        self.assertEqual(reports, [])
        self.assertEqual(len(calls), 1)
        self.assertEqual(load_runs(self.project)["total"], before_history)
        skipped = get_schedule(self.project, folder=self.folder)
        self.assertEqual(skipped["next_run_at"], "2026-01-01T12:55:00Z")
        self.assertEqual(skipped["last_run_at"], "2026-01-01T12:10:05Z")

        # run_once catches up with exactly one run (a different interval gives a due slot).
        set_schedule(self.project, True, 20, params={"region": "West"}, missed_policy="run_once", folder=self.folder, now=NOW)
        reports = run_due(now=NOW + timedelta(minutes=45), folder=self.folder, execute=runner)
        self.assertEqual(len(reports), 1)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[-1][1], {"region": "West"})
        self.assertEqual(load_runs(self.project)["total"], before_history + 1)
        caught = get_schedule(self.project, folder=self.folder)
        self.assertEqual(caught["next_run_at"], "2026-01-01T13:05:00Z")

    def test_scheduled_run_lock_blocks_overlap(self):
        set_schedule(self.project, True, 5, folder=self.folder, now=NOW)
        calls: list[str] = []

        def runner(project_path: str) -> dict:
            calls.append(project_path)
            return sample_result()

        held = acquire_project_lock(self.project, owner="manual")
        try:
            reports = run_due(now=NOW + timedelta(minutes=5), folder=self.folder, execute=runner)
        finally:
            held.release()
        self.assertEqual(calls, [])
        self.assertEqual(len(reports), 1)
        self.assertFalse(reports[0]["ok"])
        self.assertIn("Another run is already active", reports[0]["error"])
        entry = load_runs(self.project)["entries"][0]
        self.assertFalse(entry["ok"])
        self.assertIn("Another run is already active", entry["error"])
        # After the lock is released the next slot runs normally.
        reports = run_due(now=NOW + timedelta(minutes=10), folder=self.folder, execute=runner)
        self.assertEqual(len(reports), 1)
        self.assertTrue(reports[0]["ok"])
        self.assertEqual(len(calls), 1)

    def test_test_alert_sends_webhook_with_selected_format(self):
        result = send_test_alert(
            self.project,
            alert_webhook=self.webhook.url,
            alert_format="json",
            alert_retries=0,
        )
        self.assertEqual(
            result,
            {"ok": True, "format": "json", "error": None, "status": 200, "attempts": 1},
        )
        request = self.webhook.requests[-1]
        self.assertEqual(request["headers"]["x-pymorph-event"], "test")
        body = request["body"]
        self.assertEqual(body["event"], "test")
        self.assertEqual(body["trigger"], "test")
        self.assertEqual(body["project"], str(Path(self.project).resolve()))
        self.assertEqual(body["project_name"], "Scheduled flow")
        self.assertTrue(body["finished_at"].endswith("Z"))

        self.webhook.requests.clear()
        slack = send_test_alert(self.project, alert_webhook=self.webhook.url, alert_format="slack", alert_retries=0)
        self.assertEqual((slack["ok"], slack["format"], slack["status"]), (True, "slack", 200))
        self.assertEqual(
            self.webhook.requests[-1]["body"],
            {"text": "PyMorph Studio test alert: Scheduled flow. Your alert target works."},
        )

        self.webhook.requests.clear()
        teams = send_test_alert(self.project, alert_webhook=self.webhook.url, alert_format="teams", alert_retries=2)
        self.assertTrue(teams["ok"])
        self.assertEqual(teams["attempts"], 1)
        self.assertEqual(self.webhook.requests[-1]["body"]["@type"], "MessageCard")
        # A test alert does not run the project or change history.
        self.assertEqual(load_runs(self.project)["total"], 0)
        self.assertFalse((self.tmp / "out").exists())

    def test_test_alert_validation_and_delivery_failure(self):
        with self.assertRaisesRegex(ProjectError, "webhook URL"):
            send_test_alert(self.project, alert_webhook="", alert_format="json")
        with self.assertRaisesRegex(ProjectError, "webhook URL"):
            send_test_alert(self.project, alert_webhook="ftp://bad", alert_format="slack")
        with self.assertRaisesRegex(ProjectError, "email address"):
            send_test_alert(self.project, alert_format="email", alert_email="")
        with self.assertRaisesRegex(ProjectError, "valid email"):
            send_test_alert(self.project, alert_format="email", alert_email="nope")
        with self.assertRaisesRegex(ProjectError, "Alert format"):
            send_test_alert(self.project, alert_webhook=self.webhook.url, alert_format="pager")
        with self.assertRaisesRegex(ProjectError, "Alert retries"):
            send_test_alert(self.project, alert_webhook=self.webhook.url, alert_retries=6)
        self.webhook.status = 503
        failed = send_test_alert(self.project, alert_webhook=self.webhook.url, alert_format="teams", alert_retries=0)
        self.assertEqual(
            failed,
            {"ok": False, "format": "teams", "error": "Webhook returned HTTP 503.", "status": 503, "attempts": 1},
        )
        self.assertEqual(load_runs(self.project)["total"], 0)

    def test_test_alert_email_uses_target_and_summary(self):
        with mock.patch("pymorph.scheduler.send_email_alert", return_value={"ok": True, "error": None}) as sent:
            result = send_test_alert(
                self.project,
                alert_format="email",
                alert_email="ops@example.test",
                alert_retries=4,
            )
        self.assertEqual(result, {"ok": True, "format": "email", "error": None})
        sent.assert_called_once()
        to, subject, text = sent.call_args.args
        self.assertEqual(to, "ops@example.test")
        self.assertEqual(subject, "PyMorph Studio alert: test - Scheduled flow")
        self.assertEqual(text, "PyMorph Studio test alert: Scheduled flow. Your alert target works.")
        self.assertEqual(sent.call_args.kwargs, {"timeout": 8.0})

        with mock.patch(
            "pymorph.scheduler.send_email_alert",
            return_value={"ok": False, "error": "Email alerts need PYMORPH_SMTP_HOST."},
        ):
            failed = send_test_alert(self.project, alert_format="email", alert_email="ops@example.test")
        self.assertEqual(failed, {"ok": False, "format": "email", "error": "Email alerts need PYMORPH_SMTP_HOST."})


if __name__ == "__main__":
    unittest.main()
