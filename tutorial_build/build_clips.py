#!/usr/bin/env python3
"""Record the four short feature clips in tutorial/clips/.

Requirements:
    python -m pip install playwright
    python -m playwright install chromium
    ffmpeg on the PATH (or set FFMPEG to the ffmpeg program)

Usage:
    .venv/bin/python tutorial_build/build_clips.py

The script starts a temporary copy of PyMorph Studio, records each scene with
Playwright, and converts the WebM recordings to MP4 with ffmpeg.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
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


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        print("Playwright is not installed. Run: python -m pip install playwright && python -m playwright install chromium", file=sys.stderr)
        return 2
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
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                try:
                    scenes = [
                        ("01_preview_diff", "Compare steps and preview tools", "about 8 seconds", scene_preview_diff),
                        ("02_new_transforms", "Clean text, regex, dates, fill, rank, and running total", "about 8 seconds", scene_new_transforms),
                        ("03_help_and_backups", "Help, What's new, backups, and draft restore", "about 13 seconds", scene_help_and_backups),
                        ("04_schedule_alerts", "Schedule parameters, webhook, missed-run policy, and off steps", "about 9 seconds", scene_schedule_alerts),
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
