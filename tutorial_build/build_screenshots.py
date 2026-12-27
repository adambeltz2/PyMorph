#!/usr/bin/env python3
"""Capture the tutorial screenshots in tutorial/images/.

Requirements:
    python -m pip install -r requirements-dev.txt
    python -m playwright install chromium

Usage:
    .venv/bin/python tutorial_build/build_screenshots.py
    .venv/bin/python tutorial_build/build_screenshots.py --only 18-send-to-google-sheets.jpg

The script starts a temporary copy of PyMorph Studio and local fake Google and
Airtable servers. It captures the 11 walkthrough screenshots and the 0.6.0
connection screenshots, then saves them as 1600 x 800 JPEG files.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent
for entry in (str(ROOT), str(HERE)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

import build_clips as bc  # noqa: E402

OUT = ROOT / "tutorial" / "images"
ONLY: set[str] = set()


def snap(page, name: str, *, flow: bool = True) -> None:
    if ONLY and name not in ONLY:
        return
    if flow:
        page.evaluate(
            "() => { const card = document.querySelector('.flow-card.is-selected'); "
            "if (card) card.scrollIntoView({ block: 'nearest', inline: 'center' }); }"
        )
    page.evaluate("() => { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); }")
    page.wait_for_timeout(240)
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "shot.png"
        page.screenshot(path=str(raw))
        image = Image.open(raw).convert("RGB").resize((1600, 800), Image.Resampling.LANCZOS)
        OUT.mkdir(parents=True, exist_ok=True)
        target = OUT / name
        image.save(target, "JPEG", quality=90, optimize=True)
    print(f"Saved {target.relative_to(ROOT)}")


def select_step(page, text: str, wait: int = 700) -> None:
    page.locator(".step-link", has_text=text).first.click()
    page.wait_for_timeout(wait)


def scroll_inspector_to(page, selector: str) -> None:
    page.evaluate(
        """(sel) => {
            const box = document.querySelector('#inspectorScroll');
            const el = document.querySelector(sel);
            if (!box || !el) return;
            const target = el.closest('.form-block') || el;
            const b = box.getBoundingClientRect();
            const r = target.getBoundingClientRect();
            box.scrollTop += (r.top - b.top) - 12;
        }""",
        selector,
    )
    page.wait_for_timeout(220)


def capture_walkthrough(page) -> None:
    page.set_viewport_size({"width": 2160, "height": 1080})
    page.wait_for_selector(".step-link")
    page.wait_for_selector("#previewBody .data-table, #previewBody .preview-banner, #previewBody .state-pane")
    page.wait_for_timeout(1100)
    snap(page, "01-overview.jpg")

    select_step(page, "Load orders.csv")
    snap(page, "02-load-a-file.jpg")

    page.click("#srcBrowse")
    page.wait_for_selector(".file-browser .fb-row")
    page.wait_for_timeout(700)
    snap(page, "03-add-a-file.jpg", flow=False)
    page.locator("#modalRoot [data-action='fb-cancel']").first.click()
    page.wait_for_timeout(350)

    select_step(page, "Join orders with regions")
    snap(page, "04-join-tables.jpg")

    select_step(page, "Keep paid orders")
    snap(page, "05-filter-rows.jpg")

    select_step(page, "Calculate revenue")
    snap(page, "06-calculate-column.jpg")

    select_step(page, "Summarize by region")
    snap(page, "07-summarize-rows.jpg")

    select_step(page, "Sort by revenue")
    snap(page, "08-sort-rows.jpg")

    select_step(page, "Export summary.csv")
    page.click("#runBtn")
    page.wait_for_function(
        "() => { const body = document.querySelector('#previewBody'); return !!body && /Wrote 4 rows/.test(body.innerText); }",
        timeout=20000,
    )
    page.wait_for_timeout(650)
    snap(page, "09-run-and-export.jpg")

    page.click("#sidebarAddBtn")
    page.wait_for_selector("#modalRoot .modal")
    page.wait_for_timeout(550)
    snap(page, "10-more-prep-steps.jpg", flow=False)
    page.locator("#modalRoot [data-action='modal-close']").first.click()
    page.wait_for_timeout(350)

    page.click("#saveBtn")
    page.wait_for_selector(".file-browser #fbFilename")
    page.wait_for_timeout(700)
    snap(page, "11-save-project.jpg", flow=False)
    page.locator("#modalRoot [data-action='fb-cancel']").first.click()
    page.wait_for_timeout(350)


def capture_connections(page) -> None:
    page.set_viewport_size({"width": 1920, "height": 960})
    page.evaluate(
        """async () => {
            const data = await postJson('/api/project/open', { path: 'projects/api_demo.pymorph' });
            adoptState(data, { selectDefault: true });
        }"""
    )
    page.wait_for_selector(".step-link")
    page.wait_for_timeout(1500)

    page.click("#apisBtn")
    page.wait_for_selector("#modalRoot .conn-row [data-action='api-shared-add']")
    page.wait_for_timeout(650)
    snap(page, "12-api-connections.jpg", flow=False)

    page.locator("#modalRoot .conn-row", has_text="Company Sheet").locator("[data-action='api-edit']").click()
    page.wait_for_selector("#apiGoogleAllowWrites")
    page.evaluate("() => { const body = document.querySelector('#modalRoot .modal-body'); if (body) body.scrollTop = 0; }")
    page.wait_for_timeout(350)
    snap(page, "13-google-connection.jpg", flow=False)

    page.evaluate("() => { const body = document.querySelector('#modalRoot .modal-body'); if (body) body.scrollTop = body.scrollHeight; }")
    page.wait_for_timeout(300)
    snap(page, "14-google-allow-writes.jpg", flow=False)
    page.locator("#modalRoot [data-action='modal-close']").first.click()
    page.wait_for_timeout(350)
    page.set_viewport_size({"width": 2160, "height": 1080})

    select_step(page, "Load from Sales Sheet")
    page.wait_for_selector("#apiSpreadsheetId")
    page.click("#apiLoadTabsBtn")
    page.wait_for_selector("[data-api-tab]")
    page.wait_for_timeout(350)
    page.locator("[data-api-tab]", has_text="Orders").first.click()
    page.wait_for_timeout(650)
    page.click("#apiSampleBtn")
    page.wait_for_selector("#inspectorScroll .conn-test.show.ok", timeout=15000)
    page.wait_for_timeout(500)
    scroll_inspector_to(page, "#apiSpreadsheetId")
    snap(page, "15-google-sheets-step.jpg")

    select_step(page, "Load from Sales Warehouse")
    page.wait_for_selector("#apiLoadDatasetsBtn")
    page.click("#apiLoadDatasetsBtn")
    page.wait_for_selector("[data-api-dataset]", timeout=15000)
    page.wait_for_timeout(350)
    page.locator("[data-api-dataset]", has_text="sales").first.click()
    page.wait_for_selector("[data-api-table]", timeout=15000)
    page.wait_for_timeout(400)
    page.locator("[data-api-table]", has_text="orders").first.click()
    page.wait_for_timeout(650)
    page.click("#apiSampleBtn")
    page.wait_for_selector("#inspectorScroll .conn-test.show.ok", timeout=15000)
    page.wait_for_timeout(500)
    scroll_inspector_to(page, "#apiBigDataset")
    snap(page, "16-bigquery-step.jpg")

    select_step(page, "Load from Orders Airtable")
    page.wait_for_selector("#apiAirtableBase")
    page.click("#apiSampleBtn")
    page.wait_for_selector("#inspectorScroll .conn-test.show.ok", timeout=15000)
    page.wait_for_timeout(500)
    scroll_inspector_to(page, "#apiAirtableBase")
    snap(page, "17-airtable-step.jpg")

    select_step(page, "Send summary to Sheet")
    page.wait_for_selector("#apiExportSpreadsheetId")
    page.wait_for_timeout(500)
    snap(page, "18-send-to-google-sheets.jpg")

    select_step(page, "Send summary to BigQuery")
    page.wait_for_selector("#apiExportBigTable")
    page.wait_for_timeout(500)
    snap(page, "19-send-to-bigquery.jpg")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Capture the tutorial screenshots.")
    parser.add_argument(
        "--only",
        action="append",
        default=[],
        metavar="NAME",
        help="Save only this screenshot file name. Repeat the flag for more names.",
    )
    args = parser.parse_args(argv)
    ONLY.update(args.only)
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        print(
            "Playwright is not installed. Run: python -m pip install -r requirements-dev.txt "
            "&& python -m playwright install chromium",
            file=sys.stderr,
        )
        return 2
    services = bc.start_mock_services()
    os.environ.update(services["env"])
    temp_root = Path("/tmp/pymorph-studio")
    shutil.rmtree(temp_root, ignore_errors=True)
    try:
        home = temp_root / "home"
        home.mkdir(parents=True)
        for name in ("static", "examples", "tutorial"):
            shutil.copytree(
                ROOT / name,
                home / name,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pymorph_state.json", "exports", "clips"),
            )
        shutil.copy2(ROOT / "CHANGELOG.md", home / "CHANGELOG.md")
        data_dir = temp_root / "data"
        data_dir.mkdir()
        port = bc.free_port()
        server = bc.start_server(home, data_dir, port)
        base = f"http://127.0.0.1:{port}"
        try:
            bc.seed_connection_demo(base, services)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                try:
                    context = browser.new_context(viewport={"width": 1920, "height": 960})
                    page = context.new_page()
                    page.set_default_timeout(12000)
                    page.goto(base + "/", wait_until="load")
                    capture_walkthrough(page)
                    capture_connections(page)
                    context.close()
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
        bc.stop_mock_services(services)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
