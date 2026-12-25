"""A tiny local API server for Tutorial 07 (API Load and Send).

Start it from a terminal:

    python examples/tutorials/mock_api.py

It listens on http://127.0.0.1:8765 and needs the bearer token "demo-token".
Routes:
    GET  /          service status (use Test connection in PyMorph Studio)
    GET  /orders    sample orders as {"orders": [...]}
    GET  /paged_orders  orders in pages (query: page/page_size or offset/page_size)
    POST /received  accept a JSON body and report how many rows arrived
    GET  /received  show what was received since the server started

This script uses only the Python standard library. It is for local learning
only. Stop it with Ctrl+C when you are done.
"""

from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

HOST = "127.0.0.1"
PORT = 8765
TOKEN = "demo-token"

ORDERS = [
    {"order_id": "N-1001", "order_date": "2026-03-02", "region": "North", "product": "Atlas Desk Lamp", "status": "Paid", "units": 2, "unit_price": 48},
    {"order_id": "N-1002", "order_date": "2026-03-04", "region": "North", "product": "Cedar Standing Desk", "status": "Paid", "units": 1, "unit_price": 389},
    {"order_id": "N-1003", "order_date": "2026-03-05", "region": "North", "product": "Drift Office Chair", "status": "Pending", "units": 4, "unit_price": 219.5},
    {"order_id": "S-1004", "order_date": "2026-03-03", "region": "South", "product": "Lumen Monitor Arm", "status": "Paid", "units": 2, "unit_price": 74},
    {"order_id": "S-1005", "order_date": "2026-03-06", "region": "South", "product": "Nook Storage Cabinet", "status": "Paid", "units": 2, "unit_price": 156},
    {"order_id": "S-1006", "order_date": "2026-03-07", "region": "South", "product": "Orbit Keyboard", "status": "Cancelled", "units": 5, "unit_price": 89},
    {"order_id": "E-1007", "order_date": "2026-03-08", "region": "East", "product": "Orbit Keyboard", "status": "Paid", "units": 4, "unit_price": 89},
    {"order_id": "E-1008", "order_date": "2026-03-09", "region": "East", "product": "Atlas Desk Lamp", "status": "Paid", "units": 3, "unit_price": 48},
    {"order_id": "E-1009", "order_date": "2026-03-10", "region": "East", "product": "Cedar Standing Desk", "status": "Pending", "units": 2, "unit_price": 389},
    {"order_id": "W-1010", "order_date": "2026-03-11", "region": "West", "product": "Cedar Standing Desk", "status": "Paid", "units": 1, "unit_price": 389},
    {"order_id": "W-1011", "order_date": "2026-03-12", "region": "West", "product": "Drift Office Chair", "status": "Paid", "units": 2, "unit_price": 219.5},
    {"order_id": "W-1012", "order_date": "2026-03-13", "region": "West", "product": "Drift Office Chair", "status": "Refunded", "units": 1, "unit_price": 219.5},
]

RECEIVED: list[dict] = []
LOCK = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    server_version = "PyMorphTutorialAPI/1.0"

    def log_message(self, format: str, *args) -> None:  # noqa: A002 - keep the console quiet
        return

    def _send(self, status: int, payload) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        header = self.headers.get("Authorization", "")
        if header == f"Bearer {TOKEN}":
            return True
        self._send(401, {"error": "Use the bearer token demo-token."})
        return False

    def do_GET(self) -> None:  # noqa: N802 - http.server API
        parsed = urlsplit(self.path)
        path = parsed.path.rstrip("/") or "/"
        if path == "/":
            self._send(
                200,
                {
                    "status": "ok",
                    "service": "PyMorph tutorial API",
                    "routes": ["/orders", "/paged_orders", "/received"],
                },
            )
            return
        if not self._authorized():
            return
        if path == "/orders":
            self._send(200, {"orders": ORDERS})
            return
        if path == "/paged_orders":
            query = parse_qs(parsed.query)
            try:
                page_size = int(query.get("page_size", ["5"])[0])
                if "offset" in query:
                    start = int(query["offset"][0])
                    page_number = None
                else:
                    page_number = int(query.get("page", ["1"])[0])
                    start = (page_number - 1) * page_size
            except ValueError:
                self._send(400, {"error": "page, offset, and page_size must be whole numbers."})
                return
            if page_size < 1 or page_size > 1000 or start < 0:
                self._send(400, {"error": "page_size must be 1 to 1000 and offset 0 or more."})
                return
            rows = ORDERS[start:start + page_size]
            self._send(
                200,
                {"orders": rows, "page": page_number, "page_size": page_size, "total": len(ORDERS)},
            )
            return
        if path == "/received":
            with LOCK:
                rows = list(RECEIVED)
            self._send(200, {"received": rows, "batches": len(rows)})
            return
        self._send(404, {"error": f"Unknown route: {path}"})

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        path = self.path.split("?", 1)[0].rstrip("/") or "/"
        if not self._authorized():
            return
        if path != "/received":
            self._send(404, {"error": f"Unknown route: {path}"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            payload = json.loads(raw.decode("utf-8")) if raw else None
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._send(400, {"error": f"Body is not valid JSON: {exc}"})
            return
        if isinstance(payload, dict) and isinstance(payload.get("rows"), list):
            rows = payload["rows"]
        elif isinstance(payload, list):
            rows = payload
        else:
            rows = [payload]
        with LOCK:
            RECEIVED.append({"count": len(rows), "rows": rows})
        self._send(200, {"received": len(rows), "batches": len(RECEIVED)})


def make_server(host: str = HOST, port: int = PORT) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server


def main() -> int:
    port = PORT
    if len(sys.argv) > 1:
        try:
            port = int(sys.argv[1])
        except ValueError:
            print("Usage: python mock_api.py [port]")
            return 2
    server = make_server(port=port)
    print(f"Tutorial API is running at http://{HOST}:{port} (token: {TOKEN}). Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
