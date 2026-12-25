"""Tests for REST API pagination (page and offset modes)."""

from __future__ import annotations

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

from pymorph.apis import clean_api_connection, fetch_api_table
from pymorph.table import StepError

try:
    from tests.support import ROOT
except ImportError:  # unittest discovery with tests/ as the top-level folder
    from support import ROOT


class PagingHandler(BaseHTTPRequestHandler):
    requests: list[dict] = []

    def log_message(self, *args):  # noqa: D102 - quiet test output
        return

    def do_GET(self):  # noqa: N802
        parsed = urlsplit(self.path)
        query = parse_qs(parsed.query)
        self.__class__.requests.append({"path": parsed.path, "query": query})
        if parsed.path == "/items":
            size = int(query.get("page_size", ["100"])[0])
            if "offset" in query:
                start = int(query["offset"][0])
            else:
                page = int(query.get("page", ["1"])[0])
                start = (page - 1) * size
            records = [{"id": index, "name": f"Item {index}"} for index in range(1, 13)]
            payload = {"items": records[start:start + size]}
        elif parsed.path == "/union":
            page = int(query.get("page", ["1"])[0])
            if page == 1:
                payload = {"items": [{"id": 1, "name": "Ann"}, {"id": 2, "name": "Bob"}]}
            else:
                payload = {"items": [{"id": 3, "note": "new column"}]}
        else:
            self.send_response(404)
            self.end_headers()
            return
        body = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class PaginationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), PagingHandler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def setUp(self):
        PagingHandler.requests.clear()
        self.connection = clean_api_connection({"id": "api", "name": "Paged", "base_url": self.base})

    def test_page_mode_reads_three_pages_and_stops_at_short_page(self):
        warnings: list[str] = []
        table = fetch_api_table(
            self.connection,
            {"path": "/items", "method": "GET", "pagination": "page", "page_size": 5, "page_start": 1},
            warnings=warnings,
        )
        self.assertEqual(len(table.rows), 12)
        self.assertEqual(table.columns, ["id", "name"])
        self.assertEqual(table.rows[0], [1, "Item 1"])
        self.assertEqual(table.rows[-1], [12, "Item 12"])
        self.assertEqual(warnings, [])
        self.assertEqual(
            [(item["query"].get("page"), item["query"].get("page_size")) for item in PagingHandler.requests],
            [(["1"], ["5"]), (["2"], ["5"]), (["3"], ["5"])],
        )

    def test_offset_mode_and_custom_page_start(self):
        table = fetch_api_table(
            self.connection,
            {"path": "/items", "method": "GET", "pagination": "offset", "page_size": 5},
            warnings=[],
        )
        self.assertEqual(len(table.rows), 12)
        self.assertEqual(
            [item["query"].get("offset") for item in PagingHandler.requests],
            [["0"], ["5"], ["10"]],
        )
        PagingHandler.requests.clear()
        table = fetch_api_table(
            self.connection,
            {"path": "/items", "method": "GET", "pagination": "page", "page_start": 2, "page_size": 5},
            warnings=[],
        )
        self.assertEqual(len(table.rows), 7)
        self.assertEqual(PagingHandler.requests[0]["query"]["page"], ["2"])

    def test_max_pages_stops_early_with_warning(self):
        warnings: list[str] = []
        table = fetch_api_table(
            self.connection,
            {
                "path": "/items",
                "method": "GET",
                "pagination": "page",
                "page_size": 5,
                "max_pages": 1,
                "params": [{"name": "region", "value": "West"}],
            },
            warnings=warnings,
        )
        self.assertEqual(len(table.rows), 5)
        self.assertEqual(len(PagingHandler.requests), 1)
        self.assertEqual(PagingHandler.requests[0]["query"]["region"], ["West"])
        self.assertEqual(
            warnings,
            ["Read the first 1 pages and stopped at the max_pages limit. The result may be incomplete."],
        )

    def test_large_page_size_stops_after_one_page(self):
        warnings: list[str] = []
        table = fetch_api_table(
            self.connection,
            {"path": "/items", "method": "GET", "pagination": "page", "page_size": 20},
            warnings=warnings,
        )
        self.assertEqual(len(table.rows), 12)
        self.assertEqual(len(PagingHandler.requests), 1)
        self.assertEqual(warnings, [])

    def test_column_union_keeps_first_seen_order_and_fills_missing(self):
        table = fetch_api_table(
            self.connection,
            {"path": "/union", "method": "GET", "pagination": "page", "page_size": 2, "max_pages": 2},
            warnings=[],
        )
        self.assertEqual(table.columns, ["id", "name", "note"])
        self.assertEqual(table.rows, [[1, "Ann", None], [2, "Bob", None], [3, None, "new column"]])

    def test_non_get_and_invalid_pagination_settings_are_rejected(self):
        with self.assertRaisesRegex(StepError, "only available for GET"):
            fetch_api_table(
                self.connection,
                {"path": "/items", "method": "POST", "pagination": "page"},
            )
        cases = [
            ({"pagination": "bogus"}, "Choose None, Page number, or Offset"),
            ({"pagination": "page", "page_size": 0}, "between 1 and 10000"),
            ({"pagination": "page", "max_pages": "many"}, "whole number"),
            ({"pagination": "page", "page_param": "  "}, "page_param"),
        ]
        for extra, message in cases:
            config = {"path": "/items", "method": "GET", **extra}
            with self.subTest(extra=extra):
                with self.assertRaisesRegex(StepError, message):
                    fetch_api_table(self.connection, config)

    def test_mock_api_paged_orders_endpoint(self):
        namespace = {"__name__": "mock_api_tutorial"}
        source = ROOT / "examples" / "tutorials" / "mock_api.py"
        exec(compile(source.read_text(encoding="utf-8"), str(source), "exec"), namespace)
        server = namespace["make_server"]("127.0.0.1", 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            connection = clean_api_connection(
                {
                    "id": "tutorial",
                    "name": "Tutorial API",
                    "base_url": base,
                    "auth_type": "bearer",
                    "token": "demo-token",
                }
            )
            warnings: list[str] = []
            table = fetch_api_table(
                connection,
                {"path": "/paged_orders", "method": "GET", "pagination": "page", "page_size": 5},
                warnings=warnings,
            )
            self.assertEqual(len(table.rows), 12)
            self.assertEqual(table.columns[0], "order_id")
            self.assertEqual(warnings, [])
            first = fetch_api_table(
                connection,
                {"path": "/paged_orders", "method": "GET", "pagination": "page", "page_size": 5, "max_pages": 1},
                warnings=warnings,
            )
            self.assertEqual(len(first.rows), 5)
            self.assertEqual(len(warnings), 1)
            request = Request(f"{base}/paged_orders?page=2&page_size=5", headers={"Authorization": "Bearer demo-token"})
            with urlopen(request, timeout=5) as response:
                payload = json.loads(response.read().decode("utf-8"))
            self.assertEqual(payload["orders"][0]["order_id"], "S-1006")
            self.assertEqual(payload["total"], 12)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
