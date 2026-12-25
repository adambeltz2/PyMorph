"""Tests for daily/weekly schedules, next-run times, and alert delivery options."""

from __future__ import annotations

import json
import os
import smtplib
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from pymorph.alerts import (
    alert_summary,
    send_alert,
    send_email_alert,
    send_webhook,
    validate_email,
)
from pymorph.history import load_runs
from pymorph.projects import normalize_project, save_project_file
from pymorph.scheduler import get_schedule, next_run_times, run_due, set_schedule
from pymorph.table import ProjectError, StepError
from tests.support import free_port

UTC = timezone.utc
NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)  # Thursday
SALES_CSV = "region,amount\nWest,10\nEast,20\nWest,5\n"


def sample_result(ok: bool = True) -> dict:
    return {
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


class WebhookServer:
    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.statuses: list[int] = []
        self.headers: dict[str, str] = {}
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
                status = owner.statuses.pop(0) if owner.statuses else owner.status
                self.send_response(status)
                for key, value in owner.headers.items():
                    self.send_header(key, value)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"ok")

            def log_message(self, format, *args):  # noqa: A002
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/hook"

    def reset(self) -> None:
        self.requests.clear()
        self.statuses.clear()
        self.headers.clear()
        self.status = 200

    def close(self) -> None:
        self.server.shutdown()
        self.thread.join(timeout=5)
        self.server.server_close()


class FakeSMTP:
    instances: list["FakeSMTP"] = []

    def __init__(self, host, port, timeout=None):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.calls: list[tuple] = []
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def ehlo(self):
        self.calls.append(("ehlo",))

    def starttls(self):
        self.calls.append(("starttls",))

    def login(self, user, password):
        self.calls.append(("login", user, password))

    def send_message(self, message):
        self.calls.append(("send_message", message))


class ScheduleBaseTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self._old_data = os.environ.get("PYMORPH_DATA_DIR")
        os.environ["PYMORPH_DATA_DIR"] = str(self.tmp / "runtime")
        self.folder = self.tmp / "sched"
        (self.tmp / "sales.csv").write_text(SALES_CSV, encoding="utf-8")
        project = normalize_project(
            {
                "name": "Scheduled flow",
                "params": [{"name": "region", "default": "West", "description": "Region"}],
                "steps": [
                    {"id": "src", "type": "source", "name": "Load sales", "config": {"path": "sales.csv", "format": "csv"}},
                    {"id": "exp", "type": "export", "name": "Export", "config": {"path": "out/summary.csv", "format": "csv"}},
                ],
            }
        )
        _saved, self.project = save_project_file(project, str(self.tmp / "flow.pymorph"))

    def tearDown(self):
        if self._old_data is None:
            os.environ.pop("PYMORPH_DATA_DIR", None)
        else:
            os.environ["PYMORPH_DATA_DIR"] = self._old_data
        self._tmp.cleanup()


class RecurrenceTests(ScheduleBaseTests):
    def test_daily_next_run_in_utc_and_exact_time(self):
        before = set_schedule(
            self.project, True, 60, schedule_mode="daily", time_of_day="09:00", timezone="UTC",
            folder=self.folder, now=datetime(2026, 1, 1, 8, 0, tzinfo=UTC),
        )
        self.assertEqual(before["next_run_at"], "2026-01-01T09:00:00Z")
        self.assertEqual(before["schedule_mode"], "daily")
        self.assertEqual(before["time_of_day"], "09:00")
        self.assertEqual(before["timezone"], "UTC")
        self.assertEqual(before["upcoming"][0], "2026-01-01T09:00:00Z")

        # At the exact run time, the next daily run is the next day.
        exact = set_schedule(
            self.project, True, 60, schedule_mode="daily", time_of_day="09:00", timezone="UTC",
            folder=self.folder, now=datetime(2026, 1, 1, 9, 0, tzinfo=UTC),
        )
        self.assertEqual(exact["next_run_at"], "2026-01-02T09:00:00Z")

        past = set_schedule(
            self.project, True, 60, schedule_mode="daily", time_of_day="09:00", timezone="UTC",
            folder=self.folder, now=datetime(2026, 1, 1, 12, 0, tzinfo=UTC),
        )
        self.assertEqual(past["next_run_at"], "2026-01-02T09:00:00Z")

    def test_daily_next_run_uses_the_time_zone(self):
        new_york = set_schedule(
            self.project, True, 60, schedule_mode="daily", time_of_day="09:00",
            timezone="America/New_York", folder=self.folder,
            now=datetime(2026, 1, 15, 12, 0, tzinfo=UTC),  # 07:00 in New York
        )
        self.assertEqual(new_york["next_run_at"], "2026-01-15T14:00:00Z")
        self.assertEqual(new_york["timezone"], "America/New_York")

        tokyo = set_schedule(
            self.project, True, 60, schedule_mode="daily", time_of_day="09:00",
            timezone="Asia/Tokyo", folder=self.folder,
            now=datetime(2026, 1, 15, 23, 30, tzinfo=UTC),  # Jan 16 08:30 in Tokyo
        )
        self.assertEqual(tokyo["next_run_at"], "2026-01-16T00:00:00Z")

        london_summer = set_schedule(
            self.project, True, 60, schedule_mode="daily", time_of_day="09:00",
            timezone="Europe/London", folder=self.folder,
            now=datetime(2026, 7, 1, 7, 0, tzinfo=UTC),  # 08:00 BST
        )
        self.assertEqual(london_summer["next_run_at"], "2026-07-01T08:00:00Z")

    def test_daily_next_run_across_dst_spring_forward_and_fall_back(self):
        spring = set_schedule(
            self.project, True, 60, schedule_mode="daily", time_of_day="02:30",
            timezone="America/New_York", folder=self.folder,
            now=datetime(2026, 3, 8, 5, 0, tzinfo=UTC),  # 00:00 EST on the DST day
        )
        # 02:30 does not exist on 2026-03-08 in New York; it moves to 03:30 EDT.
        self.assertEqual(spring["next_run_at"], "2026-03-08T07:30:00Z")
        times = next_run_times(spring, count=2, now=datetime(2026, 3, 8, 5, 0, tzinfo=UTC))
        self.assertEqual(times, ["2026-03-08T07:30:00Z", "2026-03-09T06:30:00Z"])

        fall = set_schedule(
            self.project, True, 60, schedule_mode="daily", time_of_day="01:30",
            timezone="America/New_York", folder=self.folder,
            now=datetime(2026, 11, 1, 4, 0, tzinfo=UTC),  # 00:00 EDT on the DST day
        )
        # 01:30 happens twice; the first one (EDT, UTC-4) is used.
        self.assertEqual(fall["next_run_at"], "2026-11-01T05:30:00Z")
        times = next_run_times(fall, count=2, now=datetime(2026, 11, 1, 4, 0, tzinfo=UTC))
        self.assertEqual(times, ["2026-11-01T05:30:00Z", "2026-11-02T06:30:00Z"])

    def test_weekly_next_run_uses_selected_weekdays(self):
        monday = set_schedule(
            self.project, True, 60, schedule_mode="weekly", time_of_day="09:00",
            weekdays=[0], timezone="UTC", folder=self.folder,
            now=datetime(2026, 1, 1, 12, 0, tzinfo=UTC),  # Thursday
        )
        self.assertEqual(monday["next_run_at"], "2026-01-05T09:00:00Z")
        self.assertEqual(monday["weekdays"], [0])

        same_day = set_schedule(
            self.project, True, 60, schedule_mode="weekly", time_of_day="13:00",
            weekdays="3", timezone="UTC", folder=self.folder,
            now=datetime(2026, 1, 1, 12, 0, tzinfo=UTC),  # Thursday at 12:00
        )
        self.assertEqual(same_day["next_run_at"], "2026-01-01T13:00:00Z")
        self.assertEqual(same_day["weekdays"], [3])

        later = set_schedule(
            self.project, True, 60, schedule_mode="weekly", time_of_day="11:00",
            weekdays=[3], timezone="UTC", folder=self.folder,
            now=datetime(2026, 1, 1, 12, 0, tzinfo=UTC),
        )
        self.assertEqual(later["next_run_at"], "2026-01-08T11:00:00Z")

        multiple = set_schedule(
            self.project, True, 60, schedule_mode="weekly", time_of_day="09:00",
            weekdays=[4, 0, 4], timezone="UTC", folder=self.folder,
            now=datetime(2026, 1, 1, 12, 0, tzinfo=UTC),
        )
        self.assertEqual(multiple["weekdays"], [0, 4])
        self.assertEqual(multiple["next_run_at"], "2026-01-02T09:00:00Z")  # Friday

    def test_next_run_times_counts_and_stored_entry(self):
        future_now = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
        entry = set_schedule(
            self.project, True, 15, folder=self.folder, now=NOW,
        )
        self.assertEqual(
            next_run_times(entry, now=NOW),
            [
                "2026-01-01T12:15:00Z",
                "2026-01-01T12:30:00Z",
                "2026-01-01T12:45:00Z",
                "2026-01-01T13:00:00Z",
                "2026-01-01T13:15:00Z",
            ],
        )
        self.assertEqual(next_run_times(entry, count=0, now=NOW), [])
        self.assertEqual(next_run_times({**entry, "enabled": False}, now=NOW), [])

        daily_entry = {
            "enabled": True,
            "schedule_mode": "daily",
            "time_of_day": "09:00",
            "timezone": "UTC",
            "next_run_at": None,
        }
        self.assertEqual(
            next_run_times(daily_entry, count=2, now=NOW),
            ["2026-01-02T09:00:00Z", "2026-01-03T09:00:00Z"],
        )
        weekly_entry = {
            "enabled": True,
            "schedule_mode": "weekly",
            "time_of_day": "09:00",
            "weekdays": [0],
            "timezone": "UTC",
            "next_run_at": None,
        }
        self.assertEqual(
            next_run_times(weekly_entry, count=3, now=NOW),
            ["2026-01-05T09:00:00Z", "2026-01-12T09:00:00Z", "2026-01-19T09:00:00Z"],
        )

        # get_schedule adds upcoming, but schedules.json does not store it.
        set_schedule(
            self.project, True, 60, schedule_mode="daily", time_of_day="09:00", timezone="UTC",
            folder=self.folder, now=future_now,
        )
        loaded = get_schedule(self.project, folder=self.folder)
        self.assertEqual(
            loaded["upcoming"],
            [
                "2030-01-02T09:00:00Z",
                "2030-01-03T09:00:00Z",
                "2030-01-04T09:00:00Z",
                "2030-01-05T09:00:00Z",
                "2030-01-06T09:00:00Z",
            ],
        )
        stored = json.loads((self.folder / "schedules.json").read_text(encoding="utf-8"))
        key = str(Path(self.project).resolve())
        self.assertNotIn("upcoming", stored[key])
        self.assertEqual(stored[key]["schedule_mode"], "daily")

        disabled = set_schedule(self.project, False, 60, folder=self.folder, now=future_now)
        self.assertIsNone(disabled["next_run_at"])
        self.assertEqual(disabled["upcoming"], [])
        self.assertEqual(get_schedule(self.project, folder=self.folder)["upcoming"], [])

    def test_validation_errors(self):
        cases = [
            ({"schedule_mode": "hourly"}, "Schedule type"),
            ({"time_of_day": "9am"}, "HH:MM"),
            ({"time_of_day": "24:00"}, "HH:MM"),
            ({"time_of_day": "12:60"}, "HH:MM"),
            ({"weekdays": [7]}, "Weekday values"),
            ({"weekdays": [-1]}, "Weekday values"),
            ({"weekdays": ["Mon"]}, "Weekday values"),
            ({"weekdays": True}, "Weekday values"),
            ({"schedule_mode": "weekly", "weekdays": []}, "at least one weekday"),
            ({"timezone": "Mars/Olympus"}, "Unknown time zone"),
            ({"alert_format": "sms"}, "Alert format"),
            ({"alert_email": "not-an-email"}, "valid email"),
            ({"alert_retries": -1}, "Alert retries"),
            ({"alert_retries": 6}, "Alert retries"),
            ({"alert_retries": "two"}, "Alert retries"),
            ({"alert_retries": True}, "Alert retries"),
        ]
        for extra, message in cases:
            with self.subTest(extra=extra):
                with self.assertRaisesRegex(ProjectError, message):
                    set_schedule(self.project, True, 5, folder=self.folder, now=NOW, **extra)

    def test_normalized_fields_and_legacy_entries(self):
        entry = set_schedule(
            self.project, True, 5, schedule_mode="DAILY", time_of_day="9:05",
            weekdays="1, 3, 3", timezone="UTC", alert_on_success="yes",
            alert_retries="3", folder=self.folder, now=NOW,
        )
        self.assertEqual(entry["schedule_mode"], "daily")
        self.assertEqual(entry["time_of_day"], "09:05")
        self.assertEqual(entry["weekdays"], [1, 3])
        self.assertTrue(entry["alert_on_success"])
        self.assertEqual(entry["alert_retries"], 3)
        self.assertEqual(entry["alert_format"], "json")
        self.assertEqual(entry["alert_email"], "")

        legacy_key = str(Path(self.project).resolve())
        legacy_folder = self.tmp / "legacy"
        legacy_folder.mkdir()
        (legacy_folder / "schedules.json").write_text(
            json.dumps(
                {
                    legacy_key: {
                        "project_path": legacy_key,
                        "enabled": True,
                        "every_minutes": 10,
                        "last_run_at": None,
                        "next_run_at": "2030-01-01T12:10:00Z",
                    }
                }
            ),
            encoding="utf-8",
        )
        legacy = get_schedule(self.project, folder=legacy_folder)
        self.assertEqual(legacy["schedule_mode"], "interval")
        self.assertEqual(legacy["time_of_day"], "09:00")
        self.assertEqual(legacy["weekdays"], [])
        self.assertEqual(legacy["timezone"], "UTC")
        self.assertEqual(legacy["alert_format"], "json")
        self.assertEqual(legacy["alert_email"], "")
        self.assertFalse(legacy["alert_on_success"])
        self.assertEqual(legacy["alert_retries"], 2)
        self.assertEqual(legacy["upcoming"][0], "2030-01-01T12:10:00Z")
        self.assertEqual(legacy["upcoming"][1], "2030-01-01T12:20:00Z")

    def test_run_due_advances_daily_schedule(self):
        date = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)
        set_schedule(
            self.project, True, 60, schedule_mode="daily", time_of_day="09:00", timezone="UTC",
            folder=self.folder, now=date,
        )
        calls: list[str] = []

        def runner(path: str) -> dict:
            calls.append(path)
            return sample_result()

        self.assertEqual(run_due(now=datetime(2026, 1, 1, 8, 59, tzinfo=UTC), folder=self.folder, execute=runner), [])
        reports = run_due(now=datetime(2026, 1, 1, 9, 0, 10, tzinfo=UTC), folder=self.folder, execute=runner)
        self.assertEqual(reports, [{"project_path": self.project, "ok": True, "error": None}])
        self.assertEqual(len(calls), 1)
        loaded = get_schedule(self.project, folder=self.folder)
        self.assertEqual(loaded["last_run_at"], "2026-01-01T09:00:10Z")
        self.assertEqual(loaded["next_run_at"], "2026-01-02T09:00:00Z")

    def test_run_due_daily_missed_skip_and_run_once(self):
        date = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)
        set_schedule(
            self.project, True, 60, schedule_mode="daily", time_of_day="09:00", timezone="UTC",
            missed_policy="skip", folder=self.folder, now=date,
        )
        late = datetime(2026, 1, 4, 10, 0, tzinfo=UTC)  # more than one day late
        reports = run_due(now=late, folder=self.folder, execute=lambda path: sample_result())
        self.assertEqual(reports, [])
        skipped = get_schedule(self.project, folder=self.folder)
        self.assertIsNone(skipped["last_run_at"])
        self.assertEqual(skipped["next_run_at"], "2026-01-05T09:00:00Z")

        set_schedule(self.project, False, 60, folder=self.folder, now=date)
        set_schedule(
            self.project, True, 60, schedule_mode="daily", time_of_day="09:00", timezone="UTC",
            missed_policy="run_once", folder=self.folder, now=date,
        )
        calls: list[str] = []

        def runner(path: str) -> dict:
            calls.append(path)
            return sample_result()

        reports = run_due(now=late, folder=self.folder, execute=runner)
        self.assertEqual(len(reports), 1)
        self.assertEqual(len(calls), 1)
        caught = get_schedule(self.project, folder=self.folder)
        self.assertEqual(caught["next_run_at"], "2026-01-05T09:00:00Z")
        self.assertEqual(caught["last_run_at"], "2026-01-04T10:00:00Z")

    def test_run_due_weekly_skip_and_run_once(self):
        date = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
        set_schedule(
            self.project, True, 60, schedule_mode="weekly", time_of_day="09:00", weekdays=[0],
            timezone="UTC", missed_policy="skip", folder=self.folder, now=date,
        )
        # Next slot is Monday 2026-01-05 09:00Z. Two weeks later is missed.
        late = datetime(2026, 1, 13, 10, 0, tzinfo=UTC)
        self.assertEqual(run_due(now=late, folder=self.folder, execute=lambda path: sample_result()), [])
        self.assertEqual(get_schedule(self.project, folder=self.folder)["next_run_at"], "2026-01-19T09:00:00Z")
        self.assertIsNone(get_schedule(self.project, folder=self.folder)["last_run_at"])

        set_schedule(self.project, False, 60, folder=self.folder, now=date)
        set_schedule(
            self.project, True, 60, schedule_mode="weekly", time_of_day="09:00", weekdays=[0],
            timezone="UTC", missed_policy="run_once", folder=self.folder, now=date,
        )
        reports = run_due(now=late, folder=self.folder, execute=lambda path: sample_result())
        self.assertEqual(len(reports), 1)
        self.assertTrue(reports[0]["ok"])
        loaded = get_schedule(self.project, folder=self.folder)
        self.assertEqual(loaded["next_run_at"], "2026-01-19T09:00:00Z")
        self.assertEqual(loaded["last_run_at"], "2026-01-13T10:00:00Z")

        # A small delay still runs and advances to the next Monday.
        set_schedule(self.project, False, 60, folder=self.folder, now=date)
        set_schedule(
            self.project, True, 60, schedule_mode="weekly", time_of_day="09:00", weekdays=[0],
            timezone="UTC", folder=self.folder, now=date,
        )
        reports = run_due(now=datetime(2026, 1, 5, 9, 0, 30, tzinfo=UTC), folder=self.folder, execute=lambda path: sample_result())
        self.assertEqual(len(reports), 1)
        self.assertEqual(get_schedule(self.project, folder=self.folder)["next_run_at"], "2026-01-12T09:00:00Z")


class AlertDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.webhook = WebhookServer()

    def tearDown(self):
        self.webhook.close()

    def test_summary_and_validate_email(self):
        failed = alert_summary(
            {"event": "run-failed", "project_name": "Sales", "error": "Boom", "finished_at": "2026-01-01T12:00:00Z"}
        )
        self.assertIn("failed", failed)
        self.assertIn("Sales", failed)
        self.assertIn("Boom", failed)
        self.assertIn("2026-01-01T12:00:00Z", failed)
        ok = alert_summary({"event": "run-succeeded", "project_name": "Sales"})
        self.assertIn("succeeded", ok)
        self.assertNotIn("Error", ok)
        test_message = alert_summary({"event": "test", "project_name": "Sales"})
        self.assertEqual(test_message, "PyMorph Studio test alert: Sales. Your alert target works.")
        self.assertEqual(validate_email(""), "")
        self.assertEqual(validate_email(" ops@example.test "), "ops@example.test")
        for bad in ("ops", "ops@", "a b@example.test", "ops@example"):
            with self.assertRaises(ProjectError):
                validate_email(bad)

    def test_send_alert_formats(self):
        payload = {
            "event": "run-failed",
            "project": "/tmp/flow.pymorph",
            "project_name": "Sales flow",
            "trigger": "schedule",
            "error": "Boom",
            "finished_at": "2026-01-01T12:00:00Z",
        }
        json_result = send_alert(self.webhook.url, payload, format="json", retries=0, sleep=lambda _: None)
        self.assertEqual(json_result, {"ok": True, "status": 200, "error": None, "attempts": 1})
        self.assertEqual(self.webhook.requests[-1]["body"], payload)
        self.assertEqual(self.webhook.requests[-1]["headers"]["x-pymorph-event"], "run-failed")

        self.webhook.reset()
        slack_result = send_alert(self.webhook.url, payload, format="slack", retries=0, sleep=lambda _: None)
        self.assertTrue(slack_result["ok"])
        self.assertEqual(set(self.webhook.requests[-1]["body"]), {"text"})
        self.assertEqual(self.webhook.requests[-1]["body"]["text"], alert_summary(payload))
        self.assertEqual(self.webhook.requests[-1]["headers"]["x-pymorph-event"], "run-failed")

        self.webhook.reset()
        teams_result = send_alert(self.webhook.url, payload, format="teams", retries=0, sleep=lambda _: None)
        self.assertTrue(teams_result["ok"])
        body = self.webhook.requests[-1]["body"]
        self.assertEqual(body["@type"], "MessageCard")
        self.assertEqual(body["summary"], alert_summary(payload))
        self.assertEqual(body["sections"], [{"text": alert_summary(payload)}])

        self.assertEqual(send_alert("", payload)["error"], "No webhook URL is set.")
        unknown = send_alert(self.webhook.url, payload, format="pager", sleep=lambda _: None)
        self.assertFalse(unknown["ok"])
        self.assertEqual(unknown["attempts"], 0)
        self.assertIn("Unknown alert format", unknown["error"])

    def test_send_alert_retries_transient_errors_with_backoff(self):
        delays: list[float] = []
        self.webhook.statuses = [503, 502, 200]
        result = send_alert(self.webhook.url, {"event": "run-failed"}, retries=2, sleep=delays.append)
        self.assertEqual(result, {"ok": True, "status": 200, "error": None, "attempts": 3})
        self.assertEqual(delays, [0.5, 1.0])
        self.assertEqual(len(self.webhook.requests), 3)

        delays.clear()
        self.webhook.reset()
        self.webhook.statuses = [500, 500, 500, 500]
        failed = send_alert(self.webhook.url, {"event": "run-failed"}, retries=2, sleep=delays.append)
        self.assertFalse(failed["ok"])
        self.assertEqual(failed["status"], 500)
        self.assertEqual(failed["attempts"], 3)
        self.assertIn("HTTP 500", failed["error"])
        self.assertEqual(delays, [0.5, 1.0])
        self.assertEqual(len(self.webhook.requests), 3)

        delays.clear()
        self.webhook.reset()
        self.webhook.statuses = [500, 500]
        failed_once = send_alert(self.webhook.url, {"event": "run-failed"}, retries=1, sleep=delays.append)
        self.assertFalse(failed_once["ok"])
        self.assertEqual(failed_once["attempts"], 2)
        self.assertEqual(delays, [0.5])

    def test_send_alert_retry_after_and_non_retryable_status(self):
        delays: list[float] = []
        self.webhook.statuses = [429, 200]
        self.webhook.headers = {"Retry-After": "2"}
        result = send_alert(self.webhook.url, {"event": "run-failed"}, retries=2, sleep=delays.append)
        self.assertTrue(result["ok"])
        self.assertEqual(result["attempts"], 2)
        self.assertEqual(delays, [2.0])

        delays.clear()
        self.webhook.reset()
        self.webhook.statuses = [503, 200]
        self.webhook.headers = {"Retry-After": "99"}
        result = send_alert(self.webhook.url, {"event": "run-failed"}, retries=1, sleep=delays.append)
        self.assertTrue(result["ok"])
        self.assertEqual(delays, [30.0])

        delays.clear()
        self.webhook.reset()
        self.webhook.statuses = [400]
        result = send_alert(self.webhook.url, {"event": "run-failed"}, retries=3, sleep=delays.append)
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 400)
        self.assertEqual(result["attempts"], 1)
        self.assertEqual(delays, [])
        self.assertEqual(len(self.webhook.requests), 1)

    def test_send_alert_retries_network_errors(self):
        port = free_port()
        delays: list[float] = []
        result = send_alert(
            f"http://127.0.0.1:{port}/hook", {"event": "run-failed"}, retries=2, timeout=0.5, sleep=delays.append
        )
        self.assertFalse(result["ok"])
        self.assertIsNone(result["status"])
        self.assertEqual(result["attempts"], 3)
        self.assertEqual(delays, [0.5, 1.0])
        self.assertTrue(result["error"])

    def test_send_webhook_keeps_single_shot_result_shape(self):
        result = send_webhook(self.webhook.url, {"event": "run-succeeded"})
        self.assertEqual(result, {"ok": True, "status": 200, "error": None})
        self.assertEqual(self.webhook.requests[0]["headers"]["x-pymorph-event"], "run-succeeded")
        self.assertEqual(len(self.webhook.requests), 1)
        self.webhook.statuses = [500]
        self.assertFalse(send_webhook(self.webhook.url, {"event": "run-failed"})["ok"])
        self.assertEqual(len(self.webhook.requests), 2)


class EmailAlertTests(unittest.TestCase):
    def setUp(self):
        FakeSMTP.instances.clear()
        self.env = {
            "PYMORPH_SMTP_HOST": "smtp.test",
            "PYMORPH_SMTP_PORT": "2525",
            "PYMORPH_SMTP_USER": "user@test",
            "PYMORPH_SMTP_PASSWORD": "pw",
            "PYMORPH_SMTP_FROM": "alerts@test",
            "PYMORPH_SMTP_TLS": "starttls",
        }

    def test_starttls_email_is_sent(self):
        with mock.patch.object(smtplib, "SMTP", FakeSMTP):
            result = send_email_alert("ops@example.test", "Subject line", "Body text", env=self.env)
        self.assertEqual(result, {"ok": True, "error": None})
        self.assertEqual(len(FakeSMTP.instances), 1)
        client = FakeSMTP.instances[0]
        self.assertEqual((client.host, client.port), ("smtp.test", 2525))
        self.assertEqual(client.timeout, 8.0)
        self.assertEqual(
            [call[0] for call in client.calls],
            ["ehlo", "starttls", "ehlo", "login", "send_message"],
        )
        self.assertEqual(client.calls[3], ("login", "user@test", "pw"))
        message = client.calls[4][1]
        self.assertEqual(message["To"], "ops@example.test")
        self.assertEqual(message["From"], "alerts@test")
        self.assertEqual(message["Subject"], "Subject line")
        self.assertIn("Body text", message.get_content())

    def test_ssl_and_plain_email_paths(self):
        class FakeSSL(FakeSMTP):
            pass

        with mock.patch.object(smtplib, "SMTP_SSL", FakeSSL):
            result = send_email_alert(
                "ops@example.test", "S", "B", env={**self.env, "PYMORPH_SMTP_TLS": "ssl", "PYMORPH_SMTP_USER": "", "PYMORPH_SMTP_PASSWORD": ""}
            )
        self.assertTrue(result["ok"])
        ssl_client = FakeSSL.instances[0]
        self.assertEqual([call[0] for call in ssl_client.calls], ["send_message"])
        self.assertEqual(ssl_client.calls[0][1]["From"], "alerts@test")

        FakeSMTP.instances.clear()
        with mock.patch.object(smtplib, "SMTP", FakeSMTP):
            result = send_email_alert("ops@example.test", "S", "B", env={**self.env, "PYMORPH_SMTP_TLS": "none"})
        self.assertTrue(result["ok"])
        self.assertEqual([call[0] for call in FakeSMTP.instances[0].calls], ["login", "send_message"])

    def test_email_configuration_and_errors(self):
        self.assertIn("valid email", send_email_alert("bad", "S", "B", env=self.env)["error"])
        self.assertIn("PYMORPH_SMTP_HOST", send_email_alert("ops@example.test", "S", "B", env={})["error"])
        self.assertIn("PYMORPH_SMTP_PORT", send_email_alert("ops@example.test", "S", "B", env={**self.env, "PYMORPH_SMTP_PORT": "x"})["error"])
        self.assertIn("PYMORPH_SMTP_FROM", send_email_alert("ops@example.test", "S", "B", env={**self.env, "PYMORPH_SMTP_FROM": "", "PYMORPH_SMTP_USER": ""})["error"])
        self.assertIn("PYMORPH_SMTP_TLS", send_email_alert("ops@example.test", "S", "B", env={**self.env, "PYMORPH_SMTP_TLS": "weird"})["error"])

        class BrokenSMTP(FakeSMTP):
            def send_message(self, message):
                raise RuntimeError("smtp down")

        with mock.patch.object(smtplib, "SMTP", BrokenSMTP):
            failed = send_email_alert("ops@example.test", "S", "B", env=self.env)
        self.assertFalse(failed["ok"])
        self.assertIn("Could not send the email", failed["error"])
        self.assertIn("smtp down", failed["error"])


class ScheduleAlertTests(ScheduleBaseTests):
    def setUp(self):
        super().setUp()
        self.webhook = WebhookServer()

    def tearDown(self):
        self.webhook.close()
        super().tearDown()

    def test_slack_failure_alert_and_daily_advance(self):
        set_schedule(
            self.project, True, 60, schedule_mode="daily", time_of_day="09:00", timezone="UTC",
            alert_webhook=self.webhook.url, alert_format="slack", folder=self.folder,
            now=datetime(2026, 1, 1, 8, 0, tzinfo=UTC),
        )

        def failing(path: str) -> dict:
            raise StepError("Boom from the project")

        reports = run_due(now=datetime(2026, 1, 1, 9, 0, 5, tzinfo=UTC), folder=self.folder, execute=failing)
        self.assertEqual(len(reports), 1)
        self.assertFalse(reports[0]["ok"])
        self.assertEqual(len(self.webhook.requests), 1)
        body = self.webhook.requests[0]["body"]
        self.assertEqual(set(body), {"text"})
        self.assertIn("Scheduled flow", body["text"])
        self.assertIn("Boom from the project", body["text"])
        entry = load_runs(self.project)["entries"][0]
        self.assertEqual(entry["alert"], {"ok": True, "status": 200, "error": None})
        schedule = get_schedule(self.project, folder=self.folder)
        self.assertEqual(schedule["next_run_at"], "2026-01-02T09:00:00Z")

    def test_success_alert_only_when_enabled(self):
        set_schedule(
            self.project, True, 15, params={"region": "East"}, alert_webhook=self.webhook.url,
            folder=self.folder, now=NOW,
        )
        reports = run_due(now=NOW + timedelta(minutes=15), folder=self.folder, execute=lambda path: sample_result())
        self.assertTrue(reports[0]["ok"])
        self.assertEqual(self.webhook.requests, [])
        self.assertNotIn("alert", load_runs(self.project)["entries"][0])

        set_schedule(
            self.project, True, 15, params={"region": "East"}, alert_webhook=self.webhook.url,
            alert_on_success=True, alert_format="json", folder=self.folder,
            now=NOW + timedelta(minutes=15),
        )
        reports = run_due(now=NOW + timedelta(minutes=30), folder=self.folder, execute=lambda path: sample_result())
        self.assertTrue(reports[0]["ok"])
        self.assertEqual(len(self.webhook.requests), 1)
        payload = self.webhook.requests[0]["body"]
        self.assertEqual(payload["event"], "run-succeeded")
        self.assertEqual(payload["project_name"], "Scheduled flow")
        self.assertEqual(payload["params"], {"region": "East"})
        self.assertNotIn("error", payload)
        self.assertTrue(payload["finished_at"].endswith("Z"))
        entry = load_runs(self.project)["entries"][0]
        self.assertEqual(entry["alert"], {"ok": True, "status": 200, "error": None})

    def test_email_alerts_use_smtp_helper_for_failure_and_success(self):
        set_schedule(
            self.project, True, 5, alert_format="email", alert_email="ops@example.test",
            alert_on_success=True, folder=self.folder, now=NOW,
        )
        sent: list[tuple] = []

        def fake_email(to, subject, text, **kwargs):
            sent.append((to, subject, text, kwargs))
            return {"ok": True, "error": None}

        with mock.patch("pymorph.scheduler.send_email_alert", side_effect=fake_email):
            run_due(now=NOW + timedelta(minutes=5), folder=self.folder, execute=lambda path: sample_result())
            self.assertEqual(len(sent), 1)
            to, subject, text, _kwargs = sent[0]
            self.assertEqual(to, "ops@example.test")
            self.assertIn("run-succeeded", subject)
            self.assertIn("Scheduled flow", subject)
            self.assertIn("succeeded", text)
            self.assertEqual(load_runs(self.project)["entries"][0]["alert"], {"ok": True, "error": None})

            def failing(path: str) -> dict:
                raise StepError("Boom from the project")

            run_due(now=NOW + timedelta(minutes=10), folder=self.folder, execute=failing)
            self.assertEqual(len(sent), 2)
            to, subject, text, _kwargs = sent[1]
            self.assertEqual(to, "ops@example.test")
            self.assertIn("run-failed", subject)
            self.assertIn("Boom from the project", text)
            self.assertEqual(load_runs(self.project)["entries"][0]["alert"], {"ok": True, "error": None})

    def test_alert_retries_setting_hits_the_webhook_again(self):
        self.webhook.statuses = [500, 200]
        set_schedule(
            self.project, True, 5, alert_webhook=self.webhook.url, alert_retries=1,
            folder=self.folder, now=NOW,
        )
        run_due(now=NOW + timedelta(minutes=5), folder=self.folder, execute=lambda path: sample_result())
        self.assertEqual(self.webhook.requests, [])  # success, no failure alert
        self.assertNotIn("alert", load_runs(self.project)["entries"][0])

        self.webhook.statuses = [500, 200]
        run_due(
            now=NOW + timedelta(minutes=10),
            folder=self.folder,
            execute=lambda path: (_ for _ in ()).throw(StepError("Boom")),
        )
        self.assertEqual(len(self.webhook.requests), 2)
        entry = load_runs(self.project)["entries"][0]
        self.assertTrue(entry["alert"]["ok"])
        self.assertEqual(entry["alert"]["attempts"], 2)
        self.assertEqual(entry["alert"]["status"], 200)

    def test_no_alert_when_destination_is_missing(self):
        set_schedule(
            self.project, True, 5, alert_format="slack", alert_on_success=True,
            folder=self.folder, now=NOW,
        )
        run_due(now=NOW + timedelta(minutes=5), folder=self.folder, execute=lambda path: sample_result())
        self.assertEqual(self.webhook.requests, [])
        self.assertNotIn("alert", load_runs(self.project)["entries"][0])

        set_schedule(
            self.project, True, 5, alert_format="email", alert_on_success=True,
            folder=self.folder, now=NOW + timedelta(minutes=10),
        )
        with mock.patch("pymorph.scheduler.send_email_alert") as email_mock:
            run_due(
                now=NOW + timedelta(minutes=15),
                folder=self.folder,
                execute=lambda path: (_ for _ in ()).throw(StepError("Boom")),
            )
        email_mock.assert_not_called()
        self.assertNotIn("alert", load_runs(self.project)["entries"][0])


if __name__ == "__main__":
    unittest.main()
