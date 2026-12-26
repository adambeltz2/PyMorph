"""Tests for alert targets on command-line runs (pymorph run)."""

from __future__ import annotations

import contextlib
import io
import json
import smtplib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pymorph.alerts import send_alert as real_send_alert
from pymorph.cli import _build_parser
from pymorph.cli import main as cli_main
from pymorph.history import load_runs
from pymorph.locks import acquire_project_lock
from pymorph.projects import normalize_project, save_project_file

try:
    from tests.support import ROOT, env_overrides, free_port
    from tests.test_schedule_recurrence import FakeSMTP, WebhookServer
except ImportError:  # unittest discovery with tests/ as the top-level folder
    from support import ROOT, env_overrides, free_port
    from test_schedule_recurrence import FakeSMTP, WebhookServer

SALES_CSV = "region,amount\nWest,10\nEast,20\nWest,5\n"


def run_cli(args: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli_main(["run", *args])
    return code, out.getvalue(), err.getvalue()


class CliAlertTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.data_dir = self.tmp / "data"
        self._env = env_overrides(
            PYMORPH_DATA_DIR=str(self.data_dir),
            PYMORPH_SMTP_HOST=None,
            PYMORPH_SMTP_PORT=None,
            PYMORPH_SMTP_USER=None,
            PYMORPH_SMTP_PASSWORD=None,
            PYMORPH_SMTP_FROM=None,
            PYMORPH_SMTP_TLS=None,
        )
        self._env.__enter__()
        (self.tmp / "sales.csv").write_text(SALES_CSV, encoding="utf-8")
        self.webhook = WebhookServer()
        self.project = self.make_project("flow.pymorph", source="sales.csv")
        self.failing = self.make_project("broken.pymorph", source="missing.csv")

    def tearDown(self):
        self.webhook.close()
        self._env.__exit__(None, None, None)
        self._tmp.cleanup()

    def make_project(self, name: str, source: str = "sales.csv") -> str:
        project = normalize_project(
            {
                "name": "CLI alert flow",
                "params": [{"name": "region", "default": "West", "description": "Region"}],
                "steps": [
                    {
                        "id": "src",
                        "type": "source",
                        "name": "Load sales",
                        "config": {"path": source, "format": "csv"},
                    },
                    {
                        "id": "exp",
                        "type": "export",
                        "name": "Export",
                        "config": {"path": "out/summary.csv", "format": "csv"},
                    },
                ],
            }
        )
        _saved, path = save_project_file(project, str(self.tmp / name))
        return path

    def history_file_text(self) -> str:
        return (self.data_dir / "runs.json").read_text(encoding="utf-8")

    def test_failed_run_sends_json_alert_and_good_run_sends_none(self):
        code, out, err = run_cli(
            [str(self.failing), "--alert-webhook", self.webhook.url, "--alert-retries", "0", "--json"]
        )
        self.assertEqual(code, 1, err)
        self.assertEqual(len(self.webhook.requests), 1)
        request = self.webhook.requests[0]
        body = request["body"]
        self.assertEqual(body["event"], "run-failed")
        self.assertEqual(body["trigger"], "cli")
        self.assertEqual(body["project"], str(Path(self.failing).resolve()))
        self.assertEqual(body["project_name"], "CLI alert flow")
        self.assertTrue(body["error"])
        self.assertTrue(body["errors"])
        self.assertEqual(body["params"], {})
        self.assertTrue(body["finished_at"].endswith("Z"))
        self.assertEqual(request["headers"]["x-pymorph-event"], "run-failed")

        self.webhook.reset()
        code, out, err = run_cli([str(self.project), "--alert-webhook", self.webhook.url, "--json"])
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(out)["ok"])
        self.assertEqual(self.webhook.requests, [])

    def test_alert_on_success_sends_succeeded_alert(self):
        code, out, err = run_cli(
            [
                str(self.project),
                "--param",
                "region=East",
                "--alert-webhook",
                self.webhook.url,
                "--alert-on-success",
                "--alert-retries",
                "0",
                "--json",
            ]
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(len(self.webhook.requests), 1)
        body = self.webhook.requests[0]["body"]
        self.assertEqual(body["event"], "run-succeeded")
        self.assertEqual(body["trigger"], "cli")
        self.assertEqual(body["project_name"], "CLI alert flow")
        self.assertEqual(body["params"], {"region": "East"})
        self.assertNotIn("error", body)
        self.assertEqual(self.webhook.requests[0]["headers"]["x-pymorph-event"], "run-succeeded")

    def test_slack_and_teams_formats_and_bad_format(self):
        code, out, err = run_cli(
            [
                str(self.failing),
                "--alert-webhook",
                self.webhook.url,
                "--alert-format",
                "slack",
                "--alert-retries",
                "0",
            ]
        )
        self.assertEqual(code, 1, err)
        body = self.webhook.requests[-1]["body"]
        self.assertEqual(set(body), {"text"})
        self.assertIn("CLI alert flow", body["text"])
        self.assertIn("failed", body["text"])

        self.webhook.reset()
        code, out, err = run_cli(
            [
                str(self.failing),
                "--alert-webhook",
                self.webhook.url,
                "--alert-format",
                "teams",
                "--alert-retries",
                "0",
            ]
        )
        self.assertEqual(code, 1, err)
        body = self.webhook.requests[-1]["body"]
        self.assertEqual(body["@type"], "MessageCard")
        self.assertEqual(body["sections"], [{"text": body["summary"]}])
        self.assertIn("CLI alert flow", body["summary"])

        self.webhook.reset()
        code, out, err = run_cli(
            [str(self.project), "--alert-webhook", self.webhook.url, "--alert-format", "pager"]
        )
        self.assertEqual(code, 2)
        self.assertIn("Alert format", err)
        self.assertEqual(self.webhook.requests, [])
        self.assertFalse((self.tmp / "out").exists())

    def test_bad_options_exit_2_before_the_project_runs(self):
        cases = [
            (["--alert-webhook", "ftp://bad"], "webhook URL"),
            (["--alert-email", "not-an-email"], "valid email"),
            (["--alert-format", "email", "--alert-webhook", self.webhook.url], "--alert-email"),
            (["--alert-format", "slack"], "--alert-webhook"),
            (["--alert-webhook", self.webhook.url, "--alert-retries", "-1"], "Alert retries"),
            (["--alert-webhook", self.webhook.url, "--alert-retries", "6"], "Alert retries"),
            (["--alert-webhook", self.webhook.url, "--alert-retries", "two"], "Alert retries"),
            (["--alert-webhook", self.webhook.url, "--alert-format", "email"], "--alert-email"),
        ]
        for extra, message in cases:
            with self.subTest(extra=extra):
                code, out, err = run_cli([str(self.project), *extra])
                self.assertEqual(code, 2, err)
                self.assertIn("Error:", err)
                self.assertIn(message, err)
                self.assertEqual(out, "")
                self.assertEqual(self.webhook.requests, [])
                self.assertFalse((self.tmp / "out").exists())
                self.assertEqual(load_runs(self.project)["total"], 0)

    def test_email_alert_uses_smtp_settings_and_missing_host_is_reported(self):
        FakeSMTP.instances.clear()
        smtp = env_overrides(
            PYMORPH_SMTP_HOST="smtp.test",
            PYMORPH_SMTP_PORT="2525",
            PYMORPH_SMTP_USER="user@test",
            PYMORPH_SMTP_PASSWORD="smtp-secret-pw",
            PYMORPH_SMTP_FROM="alerts@test",
            PYMORPH_SMTP_TLS="starttls",
        )
        with smtp, mock.patch.object(smtplib, "SMTP", FakeSMTP):
            code, out, err = run_cli(
                [
                    str(self.failing),
                    "--alert-format",
                    "email",
                    "--alert-email",
                    "ops@example.test",
                    "--alert-retries",
                    "0",
                ]
            )
        self.assertEqual(code, 1, err)
        self.assertEqual(len(FakeSMTP.instances), 1)
        client = FakeSMTP.instances[0]
        self.assertEqual((client.host, client.port), ("smtp.test", 2525))
        self.assertEqual(
            [call[0] for call in client.calls],
            ["ehlo", "starttls", "ehlo", "login", "send_message"],
        )
        message = client.calls[-1][1]
        self.assertEqual(message["To"], "ops@example.test")
        self.assertEqual(message["From"], "alerts@test")
        self.assertIn("run-failed", message["Subject"])
        self.assertIn("CLI alert flow", message["Subject"])
        self.assertIn("failed", message.get_content())
        self.assertIn("CLI alert flow", message.get_content())
        self.assertNotIn("smtp-secret-pw", out + err)

        # A missing SMTP host gives one clear alert line, and the run still exits 1.
        with env_overrides(PYMORPH_SMTP_HOST=None):
            code, out, err = run_cli(
                [str(self.failing), "--alert-email", "ops@example.test", "--alert-retries", "0"]
            )
        self.assertEqual(code, 1, err)
        self.assertIn("Failed:", out)
        self.assertIn("Alert failed:", err)
        self.assertIn("PYMORPH_SMTP_HOST", err)
        self.assertNotIn("ops@example.test", out + err)

    def test_retries_are_passed_to_the_alert_sender(self):
        delays: list[float] = []

        def wrapped_send(url, payload, **kwargs):
            kwargs["sleep"] = delays.append
            return real_send_alert(url, payload, **kwargs)

        def run_failing(extra: list[str]) -> tuple[int, str, str]:
            with mock.patch("pymorph.cli.send_alert", side_effect=wrapped_send):
                return run_cli([str(self.failing), *extra])

        # HTTP 500 and HTTP 429 are retried with backoff.
        self.webhook.statuses = [500, 200]
        code, out, err = run_failing(
            ["--alert-webhook", self.webhook.url, "--alert-retries", "1"]
        )
        self.assertEqual(code, 1, err)
        self.assertEqual(len(self.webhook.requests), 2)
        self.assertEqual(delays, [0.5])
        self.assertNotIn("Alert failed:", err)

        delays.clear()
        self.webhook.reset()
        self.webhook.statuses = [429, 200]
        code, out, err = run_failing(
            ["--alert-webhook", self.webhook.url, "--alert-retries", "1"]
        )
        self.assertEqual(code, 1, err)
        self.assertEqual(len(self.webhook.requests), 2)
        self.assertEqual(delays, [0.5])

        # --alert-retries 0 makes one attempt; HTTP 400 is not retried.
        delays.clear()
        self.webhook.reset()
        self.webhook.statuses = [500]
        code, out, err = run_failing(
            ["--alert-webhook", self.webhook.url, "--alert-retries", "0"]
        )
        self.assertEqual(code, 1, err)
        self.assertEqual(len(self.webhook.requests), 1)
        self.assertEqual(delays, [])
        self.assertIn("Alert failed:", err)

        delays.clear()
        self.webhook.reset()
        self.webhook.statuses = [400]
        code, out, err = run_failing(
            ["--alert-webhook", self.webhook.url, "--alert-retries", "3"]
        )
        self.assertEqual(code, 1, err)
        self.assertEqual(len(self.webhook.requests), 1)
        self.assertEqual(delays, [])
        self.assertIn("HTTP 400", err)

        # Network errors are retried with backoff and print the error without the URL.
        delays.clear()
        port = free_port()
        unreachable = f"http://127.0.0.1:{port}/hook"
        code, out, err = run_failing(
            ["--alert-webhook", unreachable, "--alert-format", "slack", "--alert-retries", "1"]
        )
        self.assertEqual(code, 1, err)
        self.assertEqual(delays, [0.5])
        self.assertIn("Alert failed:", err)
        self.assertNotIn(unreachable, err)
        self.assertNotIn(f"127.0.0.1:{port}", err)

    def test_delivery_failure_keeps_result_and_records_history_once(self):
        self.webhook.status = 500
        code, out, err = run_cli(
            [str(self.failing), "--alert-webhook", self.webhook.url, "--alert-retries", "0", "--json"]
        )
        self.assertEqual(code, 1, err)
        self.assertFalse(json.loads(out)["ok"])
        self.assertIn("Alert failed:", err)
        self.assertIn("HTTP 500", err)
        self.assertNotIn(self.webhook.url, out + err)
        self.assertEqual(len(self.webhook.requests), 1)
        history = load_runs(self.failing)
        self.assertEqual(history["total"], 1)
        entry = history["entries"][0]
        self.assertFalse(entry["ok"])
        self.assertEqual(entry["trigger"], "cli")
        self.assertNotIn("alert", entry)

        self.webhook.reset()
        self.webhook.status = 500
        code, out, err = run_cli(
            [
                str(self.project),
                "--alert-webhook",
                self.webhook.url,
                "--alert-retries",
                "0",
                "--alert-on-success",
                "--json",
            ]
        )
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(out)["ok"])
        self.assertIn("Alert failed:", err)
        self.assertEqual(load_runs(self.project)["total"], 1)
        self.assertTrue(load_runs(self.project)["entries"][0]["ok"])

    def test_secrets_stay_out_of_output_json_and_history(self):
        code, out, err = run_cli(
            [
                str(self.failing),
                "--param",
                "region=East",
                "--alert-webhook",
                self.webhook.url,
                "--alert-retries",
                "0",
                "--json",
            ]
        )
        self.assertEqual(code, 1, err)
        self.assertNotIn(self.webhook.url, out + err)
        self.assertNotIn("http://127.0.0.1", out + err)
        stored = self.history_file_text()
        self.assertNotIn(self.webhook.url, stored)
        entry = load_runs(self.failing)["entries"][0]
        self.assertEqual(entry["params"], {"region": "East"})
        self.assertNotIn(self.webhook.url, json.dumps(entry))

        FakeSMTP.instances.clear()
        smtp = env_overrides(
            PYMORPH_SMTP_HOST="smtp.test",
            PYMORPH_SMTP_USER="user@test",
            PYMORPH_SMTP_PASSWORD="smtp-secret-pw",
            PYMORPH_SMTP_FROM="alerts@test",
        )
        with smtp, mock.patch.object(smtplib, "SMTP", FakeSMTP):
            code, out, err = run_cli(
                [
                    str(self.project),
                    "--alert-format",
                    "email",
                    "--alert-email",
                    "ops@example.test",
                    "--alert-on-success",
                    "--alert-retries",
                    "0",
                ]
            )
        self.assertEqual(code, 0, err)
        self.assertNotIn("ops@example.test", out + err)
        self.assertNotIn("smtp-secret-pw", out + err)
        stored = self.history_file_text()
        self.assertNotIn("ops@example.test", stored)
        self.assertNotIn("smtp-secret-pw", stored)
        entry = load_runs(self.project)["entries"][0]
        self.assertNotIn("ops@example.test", json.dumps(entry))
        self.assertNotIn("smtp-secret-pw", json.dumps(entry))

    def test_no_alert_cases(self):
        # No alert options: no alert.
        code, out, err = run_cli([str(self.failing)])
        self.assertEqual(code, 1, err)
        self.assertEqual(self.webhook.requests, [])

        # A missing or invalid project file: exit 2 and no alert.
        missing = self.tmp / "missing.pymorph"
        code, out, err = run_cli([str(missing), "--alert-webhook", self.webhook.url])
        self.assertEqual(code, 2)
        self.assertIn("project file not found", err)
        self.assertEqual(self.webhook.requests, [])

        bad_project = self.tmp / "bad.pymorph"
        bad_project.write_text("{not json", encoding="utf-8")
        code, out, err = run_cli([str(bad_project), "--alert-webhook", self.webhook.url])
        self.assertEqual(code, 2)
        self.assertTrue(err)
        self.assertEqual(self.webhook.requests, [])

        # A bad --param value or an unknown parameter: exit 2 and no alert.
        code, out, err = run_cli([str(self.project), "--param", "broken", "--alert-webhook", self.webhook.url])
        self.assertEqual(code, 2)
        self.assertIn("NAME=VALUE", err)
        self.assertEqual(self.webhook.requests, [])

        code, out, err = run_cli(
            [str(self.project), "--param", "nope=1", "--alert-webhook", self.webhook.url]
        )
        self.assertEqual(code, 2)
        self.assertIn("Unknown parameter", err)
        self.assertEqual(self.webhook.requests, [])

        # A busy run lock: exit 1 and no alert.
        lock = acquire_project_lock(str(Path(self.project).resolve()), owner="other")
        try:
            code, out, err = run_cli([str(self.project), "--alert-webhook", self.webhook.url])
        finally:
            lock.release()
        self.assertEqual(code, 1)
        self.assertIn("already active", err)
        self.assertEqual(self.webhook.requests, [])

        # --no-history still sends the alert and adds no history entry.
        before = load_runs(self.failing)["total"]
        self.assertEqual(before, 1)  # the first run above (no alert options) is recorded
        code, out, err = run_cli(
            [str(self.failing), "--alert-webhook", self.webhook.url, "--alert-retries", "0", "--no-history"]
        )
        self.assertEqual(code, 1, err)
        self.assertEqual(len(self.webhook.requests), 1)
        self.assertEqual(load_runs(self.failing)["total"], before)

    def test_history_trigger_and_fields_stay_the_same(self):
        code, out, err = run_cli([str(self.project), "--json"])
        self.assertEqual(code, 0, err)
        plain_good = set(load_runs(self.project)["entries"][0])

        code, out, err = run_cli(
            [str(self.project), "--alert-webhook", self.webhook.url, "--alert-on-success", "--alert-retries", "0", "--json"]
        )
        self.assertEqual(code, 0, err)
        with_alert_good = load_runs(self.project)["entries"][0]
        self.assertEqual(set(with_alert_good), plain_good)
        self.assertEqual(with_alert_good["trigger"], "cli")
        self.assertNotIn("alert", with_alert_good)

        code, out, err = run_cli([str(self.failing), "--json"])
        self.assertEqual(code, 1, err)
        plain_bad = set(load_runs(self.failing)["entries"][0])

        code, out, err = run_cli(
            [str(self.failing), "--alert-webhook", self.webhook.url, "--alert-retries", "0", "--json"]
        )
        self.assertEqual(code, 1, err)
        with_alert_bad = load_runs(self.failing)["entries"][0]
        self.assertEqual(set(with_alert_bad), plain_bad)
        self.assertEqual(with_alert_bad["trigger"], "cli")
        self.assertNotIn("alert", with_alert_bad)
        self.assertEqual(load_runs(self.failing)["total"], 2)

    def test_docs_and_help_cover_alert_flags(self):
        help_text = _build_parser().format_help()
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        deploy = (ROOT / "deploy" / "README.md").read_text(encoding="utf-8")
        tutorial = (ROOT / "tutorial" / "PyMorph-Studio-Tutorial.md").read_text(encoding="utf-8")
        roadmap = (ROOT / "ROADMAP.md").read_text(encoding="utf-8")
        for token in (
            "--alert-webhook",
            "--alert-email",
            "--alert-format",
            "--alert-retries",
            "--alert-on-success",
        ):
            self.assertIn(token, help_text, f"pymorph run --help is missing {token}")
            self.assertIn(token, readme, f"README.md is missing {token}")
            self.assertIn(token, deploy, f"deploy/README.md is missing {token}")
            self.assertIn(token, tutorial, f"Tutorial is missing {token}")
        self.assertIn("Backlog", roadmap)
        for item in (
            "Run dashboard across projects",
            "Signed release bundles",
            "More connectors",
            "Alert targets on command-line runs",
        ):
            self.assertIn(item, roadmap, f"ROADMAP.md backlog is missing {item}")


if __name__ == "__main__":
    unittest.main()
