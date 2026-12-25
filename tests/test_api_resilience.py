"""Tests for API request controls: timeout, retries, backoff, Retry-After, and pagination resume."""

from __future__ import annotations

import json
import socket
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from pymorph.apis import (
    clean_api_connection,
    fetch_api_table,
    pagination_settings,
    plan_api_request,
    request_settings,
    resume_signature,
    send_api_table,
)
from pymorph.table import StepError, Table


class _ResilienceHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # noqa: D102 - keep test output quiet
        pass

    def _send(self, status: int, payload: object, headers: dict[str, str] | None = None) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _next(self, route: str) -> int:
        srv = self.server
        srv.hits.append(self.path)
        count = srv.counts.get(route, 0) + 1
        srv.counts[route] = count
        return count

    def _pages(self, query: dict[str, list[str]]) -> dict:
        ids = list(range(1, 8))
        size = int(query.get("page_size", ["2"])[0])
        if "offset" in query:
            start = int(query.get("offset", ["0"])[0])
        else:
            page = int(query.get("page", ["1"])[0])
            start = (page - 1) * size
        return {"items": [{"id": i} for i in ids[start : start + size]]}

    def do_GET(self):  # noqa: N802
        parsed = urlsplit(self.path)
        route = parsed.path
        query = parse_qs(parsed.query)
        count = self._next(route)
        if route == "/flaky":
            if count <= 2:
                self._send(500, {"error": "not yet"})
                return
            self._send(200, {"items": [{"id": 1, "name": "Ann"}]})
            return
        if route == "/ratelimit":
            if count == 1:
                self._send(429, {"error": "slow down"}, {"Retry-After": "2"})
                return
            self._send(200, {"items": [{"id": 1}]})
            return
        if route == "/retryafter-big":
            if count == 1:
                self._send(503, {"error": "busy"}, {"Retry-After": "999"})
                return
            self._send(200, {"items": [{"id": 1}]})
            return
        if route == "/retryafter-text":
            if count == 1:
                self._send(503, {"error": "busy"}, {"Retry-After": "soon"})
                return
            self._send(200, {"items": [{"id": 1}]})
            return
        if route == "/always500":
            self._send(500, {"error": "down"})
            return
        if route == "/notfound":
            self._send(404, {"error": "missing"})
            return
        if route == "/bad":
            self._send(400, {"error": "bad request"})
            return
        if route in ("/paged", "/offset"):
            self._send(200, self._pages(query))
            return
        self._send(404, {"error": "unknown route"})

    def do_POST(self):  # noqa: N802
        parsed = urlsplit(self.path)
        route = parsed.path
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        count = self._next(route)
        if route == "/collect":
            self._send(200, {"ok": True})
            return
        if route == "/collect-flaky":
            if count == 1:
                self._send(502, {"error": "bad gateway"})
                return
            self._send(200, {"ok": True})
            return
        if route == "/collect-down":
            self._send(503, {"error": "busy"})
            return
        self._send(404, {"error": "unknown route"})


class _ResilienceServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address):
        super().__init__(address, _ResilienceHandler)
        self.hits: list[str] = []
        self.counts: dict[str, int] = {}


class ApiResilienceTests(unittest.TestCase):
    def setUp(self):
        self.server = _ResilienceServer(("127.0.0.1", 0))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.connection = clean_api_connection({"base_url": self.base_url, "timeout_seconds": 25})
        self.sleeps: list[float] = []

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)

    # -- request controls ----------------------------------------------------

    def test_request_settings_defaults_and_values(self):
        self.assertEqual(
            request_settings(self.connection, {}),
            {"timeout": 25, "retries": 0, "retry_backoff": 0.5},
        )
        self.assertEqual(
            request_settings(self.connection, {"timeout": "9", "retries": "3", "retry_backoff": "0"}),
            {"timeout": 9, "retries": 3, "retry_backoff": 0.0},
        )
        self.assertEqual(
            request_settings(self.connection, {"timeout": 120, "retries": 5, "retry_backoff": 10}),
            {"timeout": 120, "retries": 5, "retry_backoff": 10.0},
        )
        self.assertEqual(
            request_settings(self.connection, {"timeout": "  ", "retries": None, "retry_backoff": ""}),
            {"timeout": 25, "retries": 0, "retry_backoff": 0.5},
        )

    def test_request_settings_reject_bad_values(self):
        timeout_message = "Request timeout must be a whole number between 1 and 120 seconds"
        for raw in (0, 121, -5, "abc", "1.5", "2e1", True, False):
            with self.subTest(timeout=raw):
                with self.assertRaisesRegex(StepError, timeout_message):
                    request_settings(self.connection, {"timeout": raw})
        retries_message = "Request retries must be a whole number between 0 and 5"
        for raw in (-1, 6, "two", "1.5", True, False):
            with self.subTest(retries=raw):
                with self.assertRaisesRegex(StepError, retries_message):
                    request_settings(self.connection, {"retries": raw})
        backoff_message = "Retry backoff must be a number between 0 and 10 seconds"
        for raw in (-0.1, 10.5, "fast", "nan", "inf", True, False):
            with self.subTest(retry_backoff=raw):
                with self.assertRaisesRegex(StepError, backoff_message):
                    request_settings(self.connection, {"retry_backoff": raw})

    def test_invalid_request_controls_fail_before_any_network_call(self):
        with self.assertRaisesRegex(StepError, "Request retries"):
            fetch_api_table(self.connection, {"path": "/notfound", "retries": 9}, sleep=self.sleep)
        with self.assertRaisesRegex(StepError, "Request timeout"):
            plan_api_request(self.connection, {"path": "/notfound", "timeout": 0})
        with self.assertRaisesRegex(StepError, "Retry backoff"):
            plan_api_request(self.connection, {"path": "/collect", "method": "POST", "retry_backoff": 11})
        self.assertEqual(self.server.hits, [])
        self.assertEqual(self.sleeps, [])

    def test_retries_5xx_with_exponential_backoff(self):
        config = {"path": "/flaky", "record_path": "items", "retries": 2, "retry_backoff": 0.5}
        table = fetch_api_table(self.connection, config, sleep=self.sleep)
        self.assertEqual(table.columns, ["id", "name"])
        self.assertEqual(table.rows, [[1, "Ann"]])
        self.assertEqual(len(self.server.hits), 3)
        self.assertEqual(self.sleeps, [0.5, 1.0])

    def test_retries_cap_backoff_at_ten_seconds(self):
        config = {"path": "/always500", "retries": 2, "retry_backoff": 6}
        with self.assertRaisesRegex(StepError, r"HTTP 500"):
            fetch_api_table(self.connection, config, sleep=self.sleep)
        self.assertEqual(len(self.server.hits), 3)
        self.assertEqual(self.sleeps, [6.0, 10.0])

    def test_retry_after_numeric_header_is_honored_and_capped(self):
        table = fetch_api_table(
            self.connection,
            {"path": "/ratelimit", "record_path": "items", "retries": 1, "retry_backoff": 0.1},
            sleep=self.sleep,
        )
        self.assertEqual(table.rows, [[1]])
        self.assertEqual(len(self.server.hits), 2)
        self.assertEqual(self.sleeps, [2.0])

        self.server.hits.clear()
        self.sleeps.clear()
        table = fetch_api_table(
            self.connection,
            {"path": "/retryafter-big", "record_path": "items", "retries": 1, "retry_backoff": 0.1},
            sleep=self.sleep,
        )
        self.assertEqual(table.rows, [[1]])
        self.assertEqual(self.sleeps, [30.0])

    def test_non_numeric_retry_after_falls_back_to_backoff(self):
        table = fetch_api_table(
            self.connection,
            {"path": "/retryafter-text", "record_path": "items", "retries": 1, "retry_backoff": 0.25},
            sleep=self.sleep,
        )
        self.assertEqual(table.rows, [[1]])
        self.assertEqual(self.sleeps, [0.25])

    def test_client_errors_are_not_retried(self):
        for route, status in (("/notfound", 404), ("/bad", 400)):
            with self.subTest(route=route):
                self.server.hits.clear()
                self.sleeps.clear()
                with self.assertRaisesRegex(StepError, f"HTTP {status}"):
                    fetch_api_table(self.connection, {"path": route, "retries": 3, "retry_backoff": 1}, sleep=self.sleep)
                self.assertEqual(len(self.server.hits), 1)
                self.assertEqual(self.sleeps, [])

    def test_retry_after_is_ignored_when_retries_are_zero(self):
        with self.assertRaisesRegex(StepError, r"HTTP 429"):
            fetch_api_table(self.connection, {"path": "/ratelimit"}, sleep=self.sleep)
        self.assertEqual(len(self.server.hits), 1)
        self.assertEqual(self.sleeps, [])

    def test_timeout_and_connection_errors_are_retried_then_fail(self):
        class FakeResponse:
            headers = {"Content-Type": "application/json"}

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self, size=-1):
                return b'{"items": [{"id": 7}]}'

        with mock.patch("pymorph.apis.urllib.request.urlopen") as urlopen:
            urlopen.side_effect = [socket.timeout("slow"), ConnectionResetError("reset"), FakeResponse()]
            table = fetch_api_table(
                self.connection,
                {"path": "/x", "record_path": "items", "timeout": 7, "retries": 2, "retry_backoff": 0.5},
                sleep=self.sleep,
            )
        self.assertEqual(table.rows, [[7]])
        self.assertEqual(urlopen.call_count, 3)
        for call in urlopen.call_args_list:
            self.assertEqual(call.kwargs["timeout"], 7)
        self.assertEqual(self.sleeps, [0.5, 1.0])

        self.sleeps.clear()
        with mock.patch("pymorph.apis.urllib.request.urlopen") as urlopen:
            urlopen.side_effect = socket.timeout("slow")
            with self.assertRaisesRegex(StepError, "timed out after 7 seconds"):
                fetch_api_table(self.connection, {"path": "/x", "timeout": 7, "retries": 1, "retry_backoff": 0}, sleep=self.sleep)
        self.assertEqual(urlopen.call_count, 2)
        self.assertEqual(self.sleeps, [])

    def test_api_export_retries_on_5xx_and_validates_controls(self):
        table = Table(["id", "name"], [[1, "Ann"], [2, "Bob"]])
        method, safe_url, count = send_api_table(
            self.connection,
            {"method": "POST", "path": "/collect-flaky", "body_key": "rows", "retries": 1, "retry_backoff": 0.1},
            table,
            sleep=self.sleep,
        )
        self.assertEqual(method, "POST")
        self.assertTrue(safe_url.endswith("/collect-flaky"))
        self.assertEqual(count, 2)
        self.assertEqual(len(self.server.hits), 2)
        self.assertEqual(self.sleeps, [0.1])

        with self.assertRaisesRegex(StepError, r"HTTP 503"):
            send_api_table(
                self.connection,
                {"method": "POST", "path": "/collect-down", "retries": 1, "retry_backoff": 0},
                table,
                sleep=self.sleep,
            )
        self.assertEqual(len(self.server.hits), 4)

        with self.assertRaisesRegex(StepError, "Request retries"):
            send_api_table(self.connection, {"method": "POST", "path": "/collect", "retries": 9}, table)

    def test_preview_never_sends_a_post(self):
        method, safe_url = plan_api_request(
            self.connection, {"method": "POST", "path": "/collect", "retries": 2}
        )
        self.assertEqual(method, "POST")
        self.assertTrue(safe_url.endswith("/collect"))
        self.assertEqual(self.server.hits, [])

    # -- pagination resume ---------------------------------------------------

    def _paged_config(self, **extra):
        base = {
            "path": "/paged",
            "record_path": "items",
            "pagination": "page",
            "page_size": 2,
            "max_pages": 2,
            "resume": True,
        }
        base.update(extra)
        return base

    def test_resume_page_mode_continues_and_clears_state(self):
        config = self._paged_config()
        signature = resume_signature(self.connection, config)
        state: dict = {}
        warnings: list[str] = []
        first = fetch_api_table(self.connection, config, warnings=warnings, resume_state=state, sleep=self.sleep)
        self.assertEqual(first.rows, [[1], [2], [3], [4]])
        self.assertEqual(state, {"signature": signature, "next_page": 3})
        self.assertEqual(len(warnings), 1)
        self.assertIn("max_pages", warnings[0])
        self.assertIn("page=1&page_size=2", self.server.hits[0])
        self.assertIn("page=2&page_size=2", self.server.hits[1])

        warnings.clear()
        second = fetch_api_table(self.connection, config, warnings=warnings, resume_state=state, sleep=self.sleep)
        self.assertEqual(second.rows, [[5], [6], [7]])
        self.assertEqual(state, {})
        self.assertEqual(warnings, [])
        self.assertIn("page=3&page_size=2", self.server.hits[2])
        self.assertIn("page=4&page_size=2", self.server.hits[3])
        self.assertEqual(len(self.server.hits), 4)

    def test_resume_offset_mode_continues_from_next_offset(self):
        config = {
            "path": "/offset",
            "record_path": "items",
            "pagination": "offset",
            "page_size": 3,
            "max_pages": 1,
            "resume": True,
        }
        signature = resume_signature(self.connection, config)
        state: dict = {}
        first = fetch_api_table(self.connection, config, resume_state=state, sleep=self.sleep)
        self.assertEqual(first.rows, [[1], [2], [3]])
        self.assertEqual(state, {"signature": signature, "next_offset": 3})

        second = fetch_api_table(
            self.connection, {**config, "max_pages": 5}, resume_state=state, sleep=self.sleep
        )
        self.assertEqual(second.rows, [[4], [5], [6], [7]])
        self.assertEqual(state, {})
        self.assertIn("offset=3&page_size=3", self.server.hits[1])
        self.assertIn("offset=6&page_size=3", self.server.hits[2])

    def test_resume_signature_mismatch_starts_fresh(self):
        old_config = self._paged_config(page_size=2)
        old_signature = resume_signature(self.connection, old_config)
        state = {"signature": old_signature, "next_page": 3}
        new_config = self._paged_config(page_size=3)
        new_signature = resume_signature(self.connection, new_config)
        self.assertNotEqual(old_signature, new_signature)

        table = fetch_api_table(self.connection, new_config, resume_state=state, sleep=self.sleep)
        self.assertEqual(table.rows, [[1], [2], [3], [4], [5], [6]])
        self.assertIn("page=1&page_size=3", self.server.hits[0])
        self.assertEqual(state, {"signature": new_signature, "next_page": 3})

        for bad_cursor in (
            {"signature": new_signature, "next_page": "abc"},
            {"signature": new_signature, "next_page": True},
            {"signature": new_signature, "next_page": -1},
        ):
            with self.subTest(cursor=bad_cursor):
                self.server.hits.clear()
                fresh_state = dict(bad_cursor)
                table = fetch_api_table(self.connection, new_config, resume_state=fresh_state, sleep=self.sleep)
                self.assertEqual(table.rows, [[1], [2], [3], [4], [5], [6]])
                self.assertIn("page=1&page_size=3", self.server.hits[0])

    def test_resume_state_is_untouched_when_resume_is_off(self):
        config = {key: value for key, value in self._paged_config().items() if key != "resume"}
        state = {"signature": "saved", "next_page": 3, "keep": "yes"}
        fetch_api_table(self.connection, config, resume_state=state, sleep=self.sleep)
        self.assertEqual(state, {"signature": "saved", "next_page": 3, "keep": "yes"})
        self.assertIn("page=1&page_size=2", self.server.hits[0])

    def test_resume_requires_pagination_and_a_valid_flag(self):
        with self.assertRaisesRegex(StepError, "Turn on pagination"):
            pagination_settings({"resume": True})
        with self.assertRaisesRegex(StepError, "Turn on pagination"):
            fetch_api_table(self.connection, {"path": "/paged", "record_path": "items", "resume": "true"})
        with self.assertRaisesRegex(StepError, "Pagination setting 'resume' must be true or false"):
            pagination_settings({"pagination": "page", "resume": "maybe"})
        self.assertEqual(self.server.hits, [])

    def test_resume_invalidates_when_url_or_pagination_settings_change(self):
        config = self._paged_config()
        signature = resume_signature(self.connection, config)
        self.assertNotEqual(signature, resume_signature(self.connection, {**config, "path": "/paged?x=1"}))
        self.assertNotEqual(signature, resume_signature(self.connection, {**config, "page_param": "p"}))
        self.assertNotEqual(signature, resume_signature(self.connection, {**config, "page_size": 5}))
        self.assertNotEqual(
            signature,
            resume_signature(self.connection, {**config, "pagination": "offset", "path": "/offset"}),
        )
        self.assertEqual(signature, resume_signature(self.connection, dict(config)))


if __name__ == "__main__":
    unittest.main()
