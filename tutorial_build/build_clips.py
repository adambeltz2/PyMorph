#!/usr/bin/env python3
"""Record the six short feature clips in tutorial/clips/.

Requirements:
    python -m pip install -r requirements-dev.txt
    python -m playwright install chromium
    ffmpeg on the PATH (or set FFMPEG to the ffmpeg program)

Usage:
    .venv/bin/python tutorial_build/build_clips.py

The script starts a temporary copy of PyMorph Studio and local fake Google and
Airtable servers, records each scene with Playwright, and converts the WebM
recordings to MP4 with ffmpeg. The last two scenes use the fake servers, so no
Google, Airtable, or webhook account is needed.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
OUT = ROOT / "tutorial" / "clips"

TITLE_JS = """(text) => {
  let el = document.getElementById('clip-title');
  if (!el) {
    el = document.createElement('div');
    el.id = 'clip-title';
    el.style.cssText = 'position:fixed;top:14px;left:50%;transform:translateX(-50%);z-index:99999;pointer-events:none;background:#0f172a;color:#fff;padding:10px 20px;border-radius:999px;font:600 15px/1.3 Segoe UI,Arial,sans-serif;box-shadow:0 8px 24px rgba(15,23,42,.28);white-space:nowrap;';
    document.body.appendChild(el);
  }
  el.textContent = text;
}
"""

HIDE_TITLE_JS = """() => { const el = document.getElementById('clip-title'); if (el) el.remove(); }"""


def free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def start_server(home: Path, data_dir: Path, port: int) -> subprocess.Popen:
    env = dict(os.environ)
    env.update(
        {
            "PYMORPH_HOME": str(home),
            "PYMORPH_DATA_DIR": str(data_dir),
            "PYMORPH_SCHEDULER_INTERVAL": "3600",
            "PYMORPH_NO_BROWSER": "1",
            "PYMORPH_MEMORY_LIMIT_MB": "4096",
        }
    )
    log_path = data_dir / "clip-server.log"
    log_file = open(log_path, "w", encoding="utf-8")
    process = subprocess.Popen(
        [sys.executable, str(ROOT / "app.py"), "--host", "127.0.0.1", "--port", str(port), "--no-browser"],
        cwd=str(ROOT),
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    process.clip_log = log_file  # type: ignore[attr-defined]
    base = f"http://127.0.0.1:{port}"
    deadline = time.time() + 25
    while time.time() < deadline:
        if process.poll() is not None:
            break
        try:
            with urllib.request.urlopen(base + "/api/health", timeout=2) as response:
                if response.status == 200:
                    return process
        except Exception:
            time.sleep(0.2)
    log_file.close()
    raise RuntimeError("Server did not start: " + log_path.read_text(encoding="utf-8", errors="replace")[-800:])


def run_scene(browser, base: str, name: str, title: str, duration_hint: str, actions) -> Path:
    with tempfile.TemporaryDirectory() as tmp:
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            record_video_dir=tmp,
            record_video_size={"width": 1440, "height": 900},
        )
        page = context.new_page()
        page.set_default_timeout(12000)
        page.goto(base + "/", wait_until="load")
        page.wait_for_selector(".step-link")
        page.wait_for_selector("#previewBody .data-table, #previewBody .preview-banner, #previewBody .state-pane")
        page.wait_for_timeout(900)
        page.evaluate(TITLE_JS, title)
        actions(page)
        page.evaluate(HIDE_TITLE_JS)
        page.wait_for_timeout(700)
        video = page.video
        context.close()
        webm = Path(video.path())
        OUT.mkdir(parents=True, exist_ok=True)
        target = OUT / f"{name}.mp4"
        ffmpeg = os.environ.get("FFMPEG") or shutil.which("ffmpeg") or "/opt/freebuff/ffmpeg/bin/ffmpeg"
        command = [
            ffmpeg, "-y", "-i", str(webm), "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(target),
        ]
        completed = subprocess.run(command, capture_output=True, text=True, timeout=120)
        if completed.returncode != 0:
            raise RuntimeError(f"ffmpeg failed for {name}: {completed.stderr[-500:]}")
        print(f"Wrote {target.relative_to(ROOT)} ({duration_hint})")
        return target


def select_step(page, text: str) -> None:
    page.locator(".step-link", has_text=text).first.click()
    page.wait_for_timeout(700)


def scene_preview_diff(page) -> None:
    select_step(page, "Keep paid orders")
    header = page.locator("#previewBody th.sortable").filter(has_text="order_id").first
    header.click()
    page.wait_for_timeout(900)
    page.click("#previewBody td[data-action='select-cell'][data-row='1'][data-col='0']")
    page.click("#previewBody td[data-action='select-cell'][data-row='2'][data-col='1']", modifiers=["Shift"])
    page.wait_for_timeout(700)
    page.click("#copyCellsBtn")
    page.wait_for_timeout(900)
    page.click("#compareStepBtn")
    page.wait_for_selector("#diffResult .diff-summary")
    page.wait_for_timeout(2600)
    page.locator("#modalRoot [data-action='modal-close']").first.click()
    page.wait_for_timeout(500)
    page.locator("#previewBody").scroll_into_view_if_needed()
    page.wait_for_timeout(400)


def scene_new_transforms(page) -> None:
    page.evaluate(
        """async () => {
            const data = await postJson('/api/project/open', { path: 'examples/tutorials/08_text_dates_ranking.pymorph' });
            adoptState(data, { selectDefault: true });
        }"""
    )
    page.wait_for_selector(".step-link")
    page.wait_for_timeout(900)
    select_step(page, "Clean region")
    page.wait_for_timeout(1400)
    select_step(page, "Extract the order number")
    page.wait_for_timeout(1400)
    select_step(page, "Rank orders by revenue")
    page.wait_for_timeout(1500)
    select_step(page, "Running revenue")
    page.wait_for_timeout(1200)


def scene_help_and_backups(page) -> None:
    page.click("#helpBtn")
    page.wait_for_selector("#helpContent")
    page.wait_for_timeout(1500)
    page.click("#helpTabChanges")
    page.wait_for_timeout(2100)
    page.locator("#modalRoot [data-action='modal-close']").first.click()
    page.wait_for_timeout(500)
    page.evaluate(
        """async () => {
            const initial = await api('/api/state');
            const saved = await postJson('/api/project/save', { project: initial.project, path: 'projects/clip_demo.pymorph' });
            const opened = await postJson('/api/project/open', { path: saved.path });
            adoptState(opened, { selectDefault: false });
        }"""
    )
    page.wait_for_timeout(700)
    page.fill("#projectNameInput", "Backup A")
    page.click("#saveBtn")
    page.wait_for_timeout(900)
    page.fill("#projectNameInput", "Backup B")
    page.click("#saveBtn")
    page.wait_for_timeout(900)
    page.click("#projectOverviewBtn")
    page.wait_for_selector("#backupsSection .restore-backup-btn")
    page.wait_for_timeout(1400)
    page.locator("#backupsSection .restore-backup-btn").first.click()
    page.wait_for_selector("#confirmOk")
    page.wait_for_timeout(700)
    page.click("#confirmOk")
    page.wait_for_timeout(1500)
    page.fill("#projectNameInput", "Draft edit")
    page.wait_for_timeout(1100)
    page.reload(wait_until="load")
    page.wait_for_selector(".step-link")
    page.wait_for_selector("#draftBanner:not([hidden])")
    page.wait_for_timeout(1300)
    page.click("#restoreDraftBtn")
    page.wait_for_timeout(1500)


def scene_schedule_alerts(page) -> None:
    page.evaluate(
        """async () => {
            const data = await postJson('/api/project/open', { path: 'examples/tutorials/03_parameters_and_pivot.pymorph' });
            adoptState(data, { selectDefault: true });
        }"""
    )
    page.wait_for_selector(".step-link")
    page.wait_for_timeout(900)
    page.click("#historyBtn")
    page.wait_for_selector("#histScheduleSave")
    page.wait_for_selector("input[data-schedule-param='region']")
    page.wait_for_timeout(1200)
    page.fill("input[data-schedule-param='region']", "East")
    page.locator("#scheduleWebhook").scroll_into_view_if_needed()
    page.fill("#scheduleWebhook", "https://example.test/hook")
    page.select_option("#scheduleMissedPolicy", "skip")
    page.wait_for_timeout(1800)
    page.locator("#modalRoot [data-action='modal-close']").first.click()
    page.wait_for_timeout(500)
    page.locator(".step-link").nth(1).click()
    page.wait_for_timeout(800)
    page.click("#stepEnabledToggle")
    page.wait_for_timeout(1500)
    page.click("#stepEnabledToggle")
    page.wait_for_timeout(1000)


def scene_new_screens(page, webhook_url: str) -> None:
    page.evaluate(
        """async () => {
            const initial = await api('/api/state');
            const saved = await postJson('/api/project/save', { project: initial.project, path: 'projects/clip_demo.pymorph' });
            const opened = await postJson('/api/project/open', { path: saved.path });
            adoptState(opened, { selectDefault: false });
        }"""
    )
    page.wait_for_timeout(700)
    page.click("#secretsBtn")
    page.wait_for_selector("#secretName")
    page.wait_for_timeout(1400)
    page.fill("#envText", "API_TOKEN=demo-token\nSALES_DB_PASSWORD=example\n")
    page.wait_for_timeout(600)
    page.click("#envSave")
    page.wait_for_function(
        "() => { const el = document.querySelector('#envNamesCount'); return !!el && el.textContent.includes('2'); }",
        timeout=12000,
    )
    page.wait_for_timeout(1300)
    page.locator("#modalRoot [data-action='modal-close']").first.click()
    page.wait_for_timeout(500)
    page.click("#projectOverviewBtn")
    page.wait_for_selector("#exportBundleBtn")
    page.locator("#exportBundleBtn").scroll_into_view_if_needed()
    page.wait_for_timeout(1500)
    page.click("#historyBtn")
    page.wait_for_selector("#scheduleWebhook")
    page.locator("#scheduleWebhook").scroll_into_view_if_needed()
    page.fill("#scheduleWebhook", webhook_url)
    page.wait_for_timeout(600)
    page.click("#scheduleTestAlert")
    page.wait_for_function(
        "() => { const el = document.querySelector('#scheduleAlertTestResult'); return !!el && el.textContent.includes('Test alert sent.'); }",
        timeout=15000,
    )
    page.wait_for_timeout(1500)
    page.locator("#scheduleSchedulerState").scroll_into_view_if_needed()
    page.wait_for_timeout(1600)


def scene_api_connections(page) -> None:
    page.evaluate(
        """async () => {
            const data = await postJson('/api/project/open', { path: 'projects/api_demo.pymorph' });
            adoptState(data, { selectDefault: true });
        }"""
    )
    page.wait_for_selector(".step-link")
    page.wait_for_timeout(800)
    page.click("#apisBtn")
    page.wait_for_selector("#modalRoot [data-action='api-shared-add']")
    page.wait_for_timeout(1700)
    page.click("#modalRoot [data-action='api-add']")
    page.wait_for_selector("#apiProvider")
    page.fill("#apiConnName", "Team Sheet")
    page.select_option("#apiProvider", "google_sheets")
    page.wait_for_selector("#apiCredentials")
    page.fill("#apiCredentials", "${GOOGLE_SERVICE_ACCOUNT_JSON}")
    page.check("#apiGoogleAllowWrites")
    page.wait_for_timeout(1200)
    page.click("#apiSharedSaveBtn")
    page.wait_for_selector("#modalRoot .conn-test.ok")
    page.wait_for_timeout(1400)
    page.locator("#modalRoot [data-action='modal-close']").first.click()
    page.wait_for_timeout(400)
    page.click("#apisBtn")
    page.wait_for_selector("#modalRoot [data-action='api-add']")
    page.locator("#modalRoot .conn-row", has_text="Orders Airtable").locator("[data-action='api-edit']").click()
    page.wait_for_selector("#apiToken")
    page.wait_for_timeout(1400)
    page.locator("#modalRoot [data-action='modal-close']").first.click()
    page.wait_for_timeout(400)

    select_step(page, "Load from Sales Sheet")
    page.wait_for_selector("#apiLoadTabsBtn")
    page.click("#apiLoadTabsBtn")
    page.wait_for_selector("[data-api-tab]")
    page.wait_for_timeout(500)
    page.locator("[data-api-tab]", has_text="Orders").first.click()
    page.wait_for_timeout(700)
    page.click("#apiSampleBtn")
    page.wait_for_selector("#inspectorScroll .conn-test.show.ok")
    page.evaluate("() => { const box = document.querySelector('#inspectorScroll'); if (box) box.scrollTop = box.scrollHeight; }")
    page.wait_for_timeout(1500)

    select_step(page, "Load from Sales Warehouse")
    page.wait_for_selector("#apiLoadDatasetsBtn")
    page.click("#apiLoadDatasetsBtn")
    page.wait_for_selector("[data-api-dataset]")
    page.wait_for_timeout(450)
    page.locator("[data-api-dataset]", has_text="sales").first.click()
    page.wait_for_selector("[data-api-table]")
    page.wait_for_timeout(450)
    page.locator("[data-api-table]", has_text="orders").first.click()
    page.wait_for_timeout(650)
    page.click("#apiSampleBtn")
    page.wait_for_selector("#inspectorScroll .conn-test.show.ok")
    page.evaluate("() => { const box = document.querySelector('#inspectorScroll'); if (box) box.scrollTop = box.scrollHeight; }")
    page.wait_for_timeout(1400)

    select_step(page, "Load from Orders Airtable")
    page.wait_for_selector("#apiAirtableBase")
    page.click("#apiSampleBtn")
    page.wait_for_selector("#inspectorScroll .conn-test.show.ok")
    page.evaluate("() => { const box = document.querySelector('#inspectorScroll'); if (box) box.scrollTop = box.scrollHeight; }")
    page.wait_for_timeout(1400)

    select_step(page, "Send summary to Sheet")
    page.wait_for_selector("#apiExportSpreadsheetId")
    page.wait_for_timeout(700)
    page.select_option("#apiExportWriteMode", "update")
    page.wait_for_timeout(900)
    page.select_option("#apiExportWriteMode", "append")
    page.wait_for_timeout(900)

    select_step(page, "Send summary to BigQuery")
    page.wait_for_selector("#apiExportBigTable")
    page.wait_for_timeout(1700)


def start_mock_services() -> dict:
    """Start the local fake Google, Airtable, and webhook servers used by the demos."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    from tests.test_airtable import FakeAirtableHandler
    from tests.test_google_connectors import FakeGoogleHandler, TEST_PRIVATE_KEY

    google = ThreadingHTTPServer(("127.0.0.1", 0), FakeGoogleHandler)
    airtable = ThreadingHTTPServer(("127.0.0.1", 0), FakeAirtableHandler)

    class HookHandler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # noqa: D102 - keep output quiet
            return

        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            if length:
                self.rfile.read(length)
            body = b'{"ok": true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    hook = ThreadingHTTPServer(("127.0.0.1", 0), HookHandler)
    for server in (google, airtable, hook):
        threading.Thread(target=server.serve_forever, daemon=True).start()

    google_base = f"http://127.0.0.1:{google.server_port}"
    airtable_base = f"http://127.0.0.1:{airtable.server_port}"
    service_account = json.dumps(
        {
            "type": "service_account",
            "project_id": "key-proj",
            "private_key_id": "kid-1",
            "private_key": TEST_PRIVATE_KEY,
            "client_email": "pymorph-demo@example.iam.gserviceaccount.com",
            "token_uri": google_base + "/token",
        }
    )
    return {
        "servers": (google, airtable, hook),
        "google_base": google_base,
        "airtable_base": airtable_base,
        "webhook_url": f"http://127.0.0.1:{hook.server_port}/hook",
        "env": {
            "GOOGLE_SERVICE_ACCOUNT_JSON": service_account,
            "AIRTABLE_TOKEN": "test-pat-token",
            "API_TOKEN": "demo-token",
        },
    }


def stop_mock_services(services: dict) -> None:
    for server in services["servers"]:
        server.shutdown()
        server.server_close()


def _post_json(url: str, payload: dict) -> dict:
    request = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read().decode("utf-8") or "{}")


def api_demo_project(services: dict) -> dict:
    """Project with Google, BigQuery, Airtable, and shared connections for the demos."""

    def google(conn_id: str, name: str, writes: bool, base_url: str = "") -> dict:
        return {
            "id": conn_id, "name": name, "provider": "google_sheets", "auth_type": "service_account",
            "base_url": base_url, "credentials": "${GOOGLE_SERVICE_ACCOUNT_JSON}", "token": "",
            "username": "", "password": "", "header_name": "", "header_value": "", "headers": [],
            "allow_writes": writes, "verify_tls": True, "timeout_seconds": 30,
        }

    def bigquery(conn_id: str, name: str, writes: bool, base_url: str = "") -> dict:
        conn = google(conn_id, name, writes, base_url)
        conn["provider"] = "bigquery"
        return conn

    return {
        "version": 1,
        "name": "API Demo",
        "description": "",
        "params": [],
        "connections": [],
        "api_connections": [
            google("api_company_sheet", "Company Sheet", True),
            google("api_sales_sheet", "Sales Sheet", False, services["google_base"]),
            bigquery("api_sales_warehouse", "Sales Warehouse", False, services["google_base"]),
            bigquery("api_team_warehouse", "Team Warehouse", True),
            {
                "id": "api_airtable", "name": "Orders Airtable", "provider": "airtable", "auth_type": "bearer",
                "base_url": services["airtable_base"], "credentials": "", "token": "${AIRTABLE_TOKEN}",
                "username": "", "password": "", "header_name": "", "header_value": "", "headers": [],
                "allow_writes": False, "verify_tls": True, "timeout_seconds": 30,
            },
        ],
        "steps": [
            {"id": "step_src", "type": "source", "name": "Load orders.csv", "config": {"path": "../examples/data/orders.csv", "format": "auto"}},
            {"id": "step_filter", "type": "filter", "name": "Keep paid orders", "config": {"match": "all", "conditions": [{"column": "status", "op": "eq", "value": "Paid"}]}},
            {"id": "step_agg", "type": "aggregate", "name": "Summarize by region", "config": {"group_by": ["region"], "aggregations": [{"column": "units", "op": "sum", "as": "units_sold"}]}},
            {"id": "step_send_sheet", "type": "api_export", "name": "Send summary to Sheet", "config": {"connection": "api_company_sheet", "spreadsheet_id": "1AbC_salesSheet", "range": "Orders!A:D", "write_mode": "append", "value_input": "raw", "timeout": "", "retries": 0, "retry_backoff": 0.5}},
            {"id": "step_send_bq", "type": "api_export", "name": "Send summary to BigQuery", "config": {"connection": "api_team_warehouse", "project": "key-proj", "table": "sales.orders_summary", "timeout": "", "retries": 0, "retry_backoff": 0.5}},
            {"id": "step_sheet", "type": "api", "name": "Load from Sales Sheet", "config": {"connection": "api_sales_sheet", "spreadsheet_id": "1AbC_salesSheet", "range": "Orders!A1:E", "value_render": "unformatted", "timeout": "", "retries": 0, "retry_backoff": 0.5}},
            {"id": "step_bq", "type": "api", "name": "Load from Sales Warehouse", "config": {"connection": "api_sales_warehouse", "project": "key-proj", "dataset": "sales", "sql": "SELECT * FROM `key-proj.sales.orders` LIMIT 100", "location": "US", "max_rows": 10000, "timeout": "", "retries": 0, "retry_backoff": 0.5}},
            {"id": "step_air", "type": "api", "name": "Load from Orders Airtable", "config": {"connection": "api_airtable", "base_id": "appAbC123", "table": "Orders", "view": "", "max_rows": 1000, "timeout": "", "retries": 0, "retry_backoff": 0.5}},
        ],
        "groups": [],
        "notes": [],
    }


def seed_connection_demo(base: str, services: dict) -> None:
    _post_json(base + "/api/project/save", {"project": api_demo_project(services), "path": "projects/api_demo.pymorph"})
    shared = [
        {"name": "Team Sheet", "provider": "google_sheets", "auth_type": "service_account", "base_url": "", "credentials": "${GOOGLE_SERVICE_ACCOUNT_JSON}", "allow_writes": False},
        {"name": "Team Airtable", "provider": "airtable", "auth_type": "bearer", "base_url": "", "token": "${AIRTABLE_TOKEN}", "allow_writes": False},
    ]
    for connection in shared:
        _post_json(base + "/api/apis/shared/save", {"connection": connection})


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        print("Playwright is not installed. Run: python -m pip install playwright && python -m playwright install chromium", file=sys.stderr)
        return 2
    services = start_mock_services()
    os.environ.update(services["env"])
    temp_root = Path(tempfile.mkdtemp(prefix="pymorph-clips-"))
    try:
        home = temp_root / "home"
        home.mkdir()
        for name in ("static", "examples", "tutorial"):
            shutil.copytree(ROOT / name, home / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pymorph_state.json", "exports", "clips"))
        shutil.copy2(ROOT / "CHANGELOG.md", home / "CHANGELOG.md")
        data_dir = temp_root / "data"
        data_dir.mkdir()
        port = free_port()
        server = start_server(home, data_dir, port)
        base = f"http://127.0.0.1:{port}"
        try:
            seed_connection_demo(base, services)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                try:
                    scenes = [
                        ("01_preview_diff", "Compare steps and preview tools", "about 8 seconds", scene_preview_diff),
                        ("02_new_transforms", "Clean text, regex, dates, fill, rank, and running total", "about 8 seconds", scene_new_transforms),
                        ("03_help_and_backups", "Help, What's new, backups, and draft restore", "about 13 seconds", scene_help_and_backups),
                        ("04_schedule_alerts", "Schedule parameters, webhook, missed-run policy, and off steps", "about 9 seconds", scene_schedule_alerts),
                        ("05_new_screens", "Secrets, project .env, bundles, test alerts, and scheduler state", "about 14 seconds", lambda page: scene_new_screens(page, services["webhook_url"])),
                        ("06_api_connections", "Google writes, Airtable, sample reads, pickers, and shared connections", "about 28 seconds", scene_api_connections),
                    ]
                    for name, title, duration, actions in scenes:
                        run_scene(browser, base, name, title, duration, actions)
                finally:
                    browser.close()
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except Exception:
                server.kill()
            try:
                server.clip_log.close()  # type: ignore[attr-defined]
            except Exception:
                pass
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)
        stop_mock_services(services)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
