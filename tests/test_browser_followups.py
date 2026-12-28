"""Browser tests for the new UI, accessibility, and workflow tools.

These tests start a temporary copy of PyMorph Studio and drive the real pages
with Playwright. They skip with a clear message when Playwright or Chromium is
not installed.
"""

from __future__ import annotations

import json
import shutil
import sys
import threading
import time
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tests.support import AppServer

# On macOS, Ctrl+click opens the context menu, so multi-select uses Command+click.
MULTI_SELECT_MODIFIER = "Meta" if sys.platform == "darwin" else "Control"

try:
    from playwright.sync_api import sync_playwright
except Exception:  # pragma: no cover - optional dependency
    sync_playwright = None


class BrowserFollowupUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if sync_playwright is None:
            raise unittest.SkipTest(
                "Playwright is not installed. Run: python -m pip install playwright && python -m playwright install chromium"
            )
        try:
            cls.app = AppServer(env={"PYMORPH_SECRET_BACKEND": "local"}).start()
        except RuntimeError as exc:
            raise unittest.SkipTest(str(exc)) from None
        cls.base = cls.app.base
        cls.home = cls.app.home
        cls.data_dir = cls.app.data_dir
        cls.port = cls.app.port
        try:
            cls._pw = sync_playwright().start()
            cls.browser = cls._pw.chromium.launch(headless=True)
        except Exception as exc:
            cls.app.stop()
            raise unittest.SkipTest(f"Chromium is not ready for Playwright: {exc}") from None

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "browser", None) is not None:
                cls.browser.close()
            if getattr(cls, "_pw", None) is not None:
                cls._pw.stop()
        finally:
            app = getattr(cls, "app", None)
            if app is not None:
                app.stop()

    def setUp(self):
        self.context = self.browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
        self.page = self.context.new_page()
        self.page.set_default_timeout(12000)
        self.page_errors: list[str] = []
        self.console_errors: list[str] = []
        self.page.on("pageerror", lambda error: self.page_errors.append(str(error)))
        self.page.on("console", self._collect_console_error)
        self.page.goto(self.base + "/", wait_until="load")
        self.page.wait_for_selector(".step-link")
        self.page.wait_for_selector("#previewBody .data-table, #previewBody .preview-banner")

    def _collect_console_error(self, message):
        if message.type != "error":
            return
        text = message.text or ""
        # Intentional 4xx checks (for example an invalid secret name) log a
        # browser resource error. Other console errors are test failures.
        if "Failed to load resource" in text or "net::ERR" in text:
            return
        self.console_errors.append(text)

    def tearDown(self):
        try:
            self.context.close()
        finally:
            self.assertEqual(self.page_errors, [], f"Uncaught page errors: {self.page_errors}")
            self.assertEqual(self.console_errors, [], f"Console errors: {self.console_errors}")

    # -- helpers ---------------------------------------------------------

    def abs_path(self, display: str) -> Path:
        path = Path(display)
        return path if path.is_absolute() else self.home / path

    def wait_text(self, selector: str, text: str, timeout: int = 12000):
        self.page.wait_for_function(
            "(args) => { const el = document.querySelector(args.selector); return !!el && (el.textContent || '').includes(args.text); }",
            arg={"selector": selector, "text": text},
            timeout=timeout,
        )

    def close_modal(self):
        self.page.locator("#modalRoot [data-action='modal-close']").first.click()
        self.page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")

    def open_via_api(self, relative_path: str):
        self.page.evaluate(
            """async (path) => {
                const data = await postJson('/api/project/open', { path });
                adoptState(data, { selectDefault: true });
            }""",
            relative_path,
        )
        self.page.wait_for_selector(".step-link")
        self.page.wait_for_timeout(250)

    def open_saved_copy(self, path: str, name: str | None = None):
        self.page.evaluate(
            """async ({ path, name }) => {
                const data = await api('/api/state');
                const project = data.project;
                if (name) project.name = name;
                const saved = await postJson('/api/project/save', { project, path });
                const opened = await postJson('/api/project/open', { path: saved.path });
                adoptState(opened, { selectDefault: false });
            }""",
            {"path": path, "name": name},
        )
        self.page.wait_for_selector(".step-link")
        self.wait_text("#projectPathText", path.split("/")[-1])
        self.page.wait_for_timeout(250)

    def select_step(self, name: str):
        self.page.locator(".step-link", has_text=name).first.click()
        self.page.wait_for_timeout(150)

    def wait_for_file(self, path: Path, timeout: float = 5.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if path.is_file():
                return
            time.sleep(0.05)
        self.assertTrue(path.is_file(), f"File was not created: {path}")

    def wait_modal_open(self):
        self.page.wait_for_selector("#modalRoot .modal[role='dialog']")

    # -- tests -----------------------------------------------------------

    def test_secrets_modal_add_hide_value_and_delete(self):
        page = self.page
        name = "UI_FOLLOWUP_SECRET"
        value = "super-secret-browser-value-9x7"
        with page.expect_response(
            lambda r: "/api/secrets" in r.url and r.request.method == "GET"
        ) as initial_info:
            page.click("#secretsBtn")
        self.assertEqual(initial_info.value.status, 200)
        page.wait_for_selector("#secretName")
        self.wait_modal_open()
        self.assertIn("Secrets", page.inner_text("#modalRoot"))
        self.assertIn("Local secret file", page.inner_text("#modalRoot"))

        # An invalid name returns HTTP 400 and shows an error, but keeps the modal usable.
        page.fill("#secretName", "9 bad name")
        page.fill("#secretValue", value)
        with page.expect_response(
            lambda r: "/api/secrets/set" in r.url and r.request.method == "POST"
        ) as bad_info:
            page.click("#secretSave")
        self.assertEqual(bad_info.value.status, 400)
        self.assertNotIn(value, bad_info.value.text())
        page.wait_for_selector("#modalRoot .callout.warn")
        self.assertIn("Secret names", page.inner_text("#modalRoot .callout.warn"))
        self.assertIsNotNone(page.query_selector("#secretSave"))

        page.fill("#secretName", name)
        page.fill("#secretValue", value)
        with page.expect_response(
            lambda r: "/api/secrets/set" in r.url and r.request.method == "POST"
        ) as set_info:
            page.click("#secretSave")
        set_response = set_info.value
        self.assertEqual(set_response.status, 200)
        self.assertNotIn(value, set_response.text())
        payload = json.loads(set_response.request.post_data or "{}")
        self.assertEqual(payload.get("name"), name)
        self.assertEqual(payload.get("value"), value)

        page.wait_for_selector(".secret-row-name")
        self.wait_text(".secret-row-name", name)
        row_text = page.locator(".secret-row").filter(has_text=name).inner_text()
        self.assertIn("Stored", row_text)
        self.assertIn("Local file", row_text)
        modal_html = page.inner_html("#modalRoot")
        self.assertNotIn(value, modal_html)
        self.assertNotIn(value, page.inner_text("body"))
        self.assertEqual(page.input_value("#secretValue"), "")

        # Closing and reopening reloads the list; no response contains the value.
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")
        self.assertEqual(page.evaluate("() => document.activeElement?.id || ''"), "secretsBtn")
        with page.expect_response(
            lambda r: "/api/secrets" in r.url and r.request.method == "GET"
        ) as reopen_info:
            page.click("#secretsBtn")
        self.assertEqual(reopen_info.value.status, 200)
        self.assertNotIn(value, reopen_info.value.text())
        page.wait_for_selector(".secret-row-name")
        self.wait_text(".secret-row-name", name)
        self.assertNotIn(value, page.inner_html("#modalRoot"))

        with page.expect_response(
            lambda r: "/api/secrets/delete" in r.url and r.request.method == "POST"
        ) as delete_info:
            page.locator(f".secret-row [data-action='secret-delete'][data-name='{name}']").click()
        self.assertEqual(delete_info.value.status, 200)
        self.assertNotIn(value, delete_info.value.text())
        page.wait_for_function(
            "(name) => !Array.from(document.querySelectorAll('.secret-row-name')).some((el) => el.textContent === name)",
            arg=name,
        )
        self.wait_text("#toastRoot", "deleted")
        self.close_modal()

    def test_schedule_daily_weekly_alerts_and_upcoming_times(self):
        page = self.page
        self.open_saved_copy("projects/ui_followup_schedule.pymorph", "UI Schedule Test")
        page.click("#historyBtn")
        page.wait_for_selector("#histScheduleSave")
        self.assertEqual(
            page.eval_on_selector_all("#scheduleMissedPolicy option", "els => els.map(el => el.value)"),
            ["skip", "run_once"],
        )
        page.wait_for_selector("#scheduleSchedulerState")
        self.assertIn("Runs without the app: off", page.inner_text("#scheduleSchedulerState"))
        self.assertEqual(page.get_attribute("#scheduleSchedulerState", "data-headless"), "false")
        page.check("#histScheduleEnabled")
        page.select_option("#scheduleMode", "daily")
        page.wait_for_selector("#scheduleTimeBlock:not([hidden])")
        page.fill("#scheduleTimeOfDay", "07:30")
        page.fill("#scheduleTimezone", "Europe/Berlin")
        page.select_option("#scheduleAlertFormat", "slack")
        page.wait_for_selector("#scheduleWebhookBlock:not([hidden])")
        page.fill("#scheduleWebhook", "https://example.test/slack-hook")
        page.fill("#scheduleAlertRetries", "3")
        page.check("#scheduleAlertOnSuccess")

        with page.expect_response(
            lambda r: "/api/schedule" in r.url and r.request.method == "POST"
        ) as daily_info:
            page.click("#histScheduleSave")
        daily_response = daily_info.value
        self.assertEqual(daily_response.status, 200)
        daily_payload = json.loads(daily_response.request.post_data or "{}")
        self.assertEqual(daily_payload.get("schedule_mode"), "daily")
        self.assertEqual(daily_payload.get("time_of_day"), "07:30")
        self.assertEqual(daily_payload.get("timezone"), "Europe/Berlin")
        self.assertEqual(daily_payload.get("alert_format"), "slack")
        self.assertEqual(daily_payload.get("alert_webhook"), "https://example.test/slack-hook")
        self.assertEqual(daily_payload.get("alert_retries"), 3)
        self.assertTrue(daily_payload.get("alert_on_success"))
        self.assertTrue(daily_payload.get("enabled"))
        daily_data = daily_response.json()
        self.assertEqual(daily_data.get("schedule_mode"), "daily")
        self.assertIsInstance(daily_data.get("upcoming"), list)
        self.assertEqual(len(daily_data["upcoming"]), 5)
        for value in daily_data["upcoming"]:
            self.assertRegex(value, r"^\d{4}-\d{2}-\d{2}T")
        page.wait_for_selector("#scheduleUpcoming li")
        self.assertEqual(page.locator("#scheduleUpcoming li").count(), 5)
        self.wait_text("#toastRoot", "Schedule saved")

        # Switch to weekly + email alerts on the same saved schedule.
        page.select_option("#scheduleMode", "weekly")
        page.wait_for_selector("#scheduleWeekdaysBlock:not([hidden])")
        self.assertEqual(page.locator(".schedule-weekday").count(), 7)
        self.assertTrue(page.is_checked("input[data-weekday='4']"))
        page.uncheck("input[data-weekday='4']")
        page.select_option("#scheduleAlertFormat", "email")
        page.wait_for_selector("#scheduleEmailBlock:not([hidden])")
        self.assertTrue(page.locator("#scheduleWebhookBlock").is_hidden())
        page.fill("#scheduleAlertEmail", "ops@example.com")
        with page.expect_response(
            lambda r: "/api/schedule" in r.url and r.request.method == "POST"
        ) as weekly_info:
            page.click("#histScheduleSave")
        weekly_response = weekly_info.value
        self.assertEqual(weekly_response.status, 200)
        weekly_payload = json.loads(weekly_response.request.post_data or "{}")
        self.assertEqual(weekly_payload.get("schedule_mode"), "weekly")
        self.assertEqual(weekly_payload.get("weekdays"), [0, 1, 2, 3])
        self.assertEqual(weekly_payload.get("time_of_day"), "07:30")
        self.assertEqual(weekly_payload.get("timezone"), "Europe/Berlin")
        self.assertEqual(weekly_payload.get("alert_format"), "email")
        self.assertEqual(weekly_payload.get("alert_email"), "ops@example.com")
        weekly_data = weekly_response.json()
        self.assertEqual(weekly_data.get("schedule_mode"), "weekly")
        self.assertEqual(weekly_data.get("weekdays"), [0, 1, 2, 3])
        self.assertEqual(len(weekly_data.get("upcoming") or []), 5)
        page.wait_for_selector("#scheduleUpcoming li")
        self.assertEqual(page.locator("#scheduleUpcoming li").count(), 5)
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")

    def test_project_bundle_workflow_docs_and_backup_compare(self):
        page = self.page
        project_path = "projects/ui_followup_share.pymorph"
        self.open_saved_copy(project_path, "Share Test A")

        # Make a visible change so the next save creates a backup with a diff.
        before = page.locator(".step-link").count()
        self.select_step("Keep paid orders")
        page.click("#duplicateStepBtn")
        page.wait_for_function("(count) => document.querySelectorAll('.step-link').length === count + 1", arg=before)
        page.fill("#projectNameInput", "Share Test B")
        with page.expect_response(
            lambda r: "/api/project/save" in r.url and r.request.method == "POST"
        ) as save_info:
            page.click("#saveBtn")
        self.assertEqual(save_info.value.status, 200)

        page.click("#projectOverviewBtn")
        page.wait_for_selector("#backupsSection .compare-backup-btn")
        self.assertEqual(page.locator("#backupsSection .compare-backup-btn").count() >= 1, True)
        with page.expect_response(
            lambda r: "/api/backups/compare" in r.url and r.request.method == "POST"
        ) as compare_info:
            page.locator("#backupsSection .compare-backup-btn").first.click()
        self.assertEqual(compare_info.value.status, 200)
        compare_data = compare_info.value.json()
        self.assertFalse(compare_data.get("identical"))
        page.wait_for_selector("#modalRoot .backup-diff-section")
        modal_text = page.inner_text("#modalRoot")
        self.assertIn("Compare backup", modal_text)
        self.assertIn("Steps added", modal_text)
        self.assertIn("Keep paid orders copy", modal_text)
        self.assertIn("Project details", modal_text)
        self.assertIn("Share Test B", modal_text)
        self.assertIn("Share Test A", modal_text)
        self.close_modal()

        # Export the project bundle from the Project overview.
        self.wait_text("#projectOverviewBtn", "Project overview")
        page.wait_for_selector("#exportBundleBtn")
        page.click("#exportBundleBtn")
        page.wait_for_selector("#bundleExportConfirm")
        with page.expect_response(
            lambda r: "/api/bundle/export" in r.url and r.request.method == "POST"
        ) as bundle_info:
            page.click("#bundleExportConfirm")
        bundle_response = bundle_info.value
        self.assertEqual(bundle_response.status, 200)
        bundle_data = bundle_response.json()
        bundle_path = self.abs_path(bundle_data["path"])
        self.wait_for_file(bundle_path)
        self.assertEqual(bundle_path.name, "ui_followup_share-bundle.zip")
        with zipfile.ZipFile(bundle_path) as archive:
            names = archive.namelist()
            self.assertIn("manifest.json", names)
            self.assertIn("project.pymorph", names)
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
            self.assertEqual(manifest.get("format"), "pymorph-bundle")
            self.assertEqual(manifest.get("project_name"), "Share Test B")
            self.assertNotIn(".env", " ".join(names))
        self.wait_text("#toastRoot", "Bundle saved")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")

        # Export the workflow guide.
        page.wait_for_selector("#exportWorkflowDocsBtn")
        page.click("#exportWorkflowDocsBtn")
        page.wait_for_selector("#workflowDocsConfirm")
        with page.expect_response(
            lambda r: "/api/workflow-docs" in r.url and r.request.method == "POST"
        ) as docs_info:
            page.click("#workflowDocsConfirm")
        docs_response = docs_info.value
        self.assertEqual(docs_response.status, 200)
        docs_path = self.abs_path(docs_response.json()["path"])
        self.wait_for_file(docs_path)
        self.assertEqual(docs_path.name, "Share-Test-B-workflow.md")
        docs_text = docs_path.read_text(encoding="utf-8")
        self.assertIn("Share Test B", docs_text)
        self.assertIn("Keep paid orders", docs_text)
        self.wait_text("#toastRoot", "Workflow guide saved")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")

        # Import the bundle through the modal; it opens the imported copy.
        page.wait_for_selector("#importBundleBtn")
        page.click("#importBundleBtn")
        page.wait_for_selector("#bundleImportPath")
        self.assertNotEqual(page.input_value("#bundleImportDest").strip(), "")
        page.fill("#bundleImportPath", bundle_data["path"])
        with page.expect_response(
            lambda r: "/api/bundle/import" in r.url and r.request.method == "POST"
        ) as import_info:
            page.click("#bundleImportConfirm")
        import_response = import_info.value
        self.assertEqual(import_response.status, 200)
        import_data = import_response.json()
        self.assertEqual(import_data.get("name"), "Share Test B")
        self.assertTrue(self.abs_path(import_data["project_path"]).is_file())
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")
        self.wait_text("#toastRoot", "Imported")
        page.wait_for_function(
            "() => document.querySelector('#projectNameInput')?.value === 'Share Test B'"
        )

    def test_canvas_zoom_layout_multiselect_and_keyboard(self):
        page = self.page
        self.open_saved_copy("projects/ui_followup_canvas.pymorph", "Canvas Test")
        self.assertEqual(page.inner_text("#flowZoomValue").strip(), "100%")
        page.click("#flowZoomInBtn")
        self.assertEqual(page.inner_text("#flowZoomValue").strip(), "110%")
        self.assertEqual(page.eval_on_selector("#flowTrack", "el => el.style.zoom"), "1.1")
        page.click("#flowZoomOutBtn")
        page.click("#flowZoomOutBtn")
        self.assertEqual(page.inner_text("#flowZoomValue").strip(), "90%")
        page.click("#flowZoomFitBtn")
        fit_text = page.inner_text("#flowZoomValue").strip()
        self.assertRegex(fit_text, r"^\d+%$")
        fit_value = int(fit_text.rstrip("%"))
        self.assertGreaterEqual(fit_value, 50)
        self.assertLessEqual(fit_value, 115)

        page.click("#flowAutoLayoutBtn")
        self.assertEqual(page.get_attribute("#flowAutoLayoutBtn", "aria-pressed"), "true")
        self.assertIsNotNone(page.query_selector("#flowTrack.flow-compact"))
        page.click("#flowAutoLayoutBtn")
        self.assertEqual(page.get_attribute("#flowAutoLayoutBtn", "aria-pressed"), "false")
        self.assertIsNone(page.query_selector("#flowTrack.flow-compact"))

        initial_steps = page.locator(".step-link").count()
        page.locator(".step-link").nth(0).click()
        page.locator(".step-link").nth(1).click(modifiers=[MULTI_SELECT_MODIFIER])
        page.wait_for_selector(".multi-select-panel")
        self.assertIn("2 steps selected", page.inner_text("#inspectorHead"))
        self.assertEqual(page.locator(".step-link.is-multiselected").count(), 2)
        page.wait_for_selector("#flowSelectionCount:not([hidden])")
        self.assertEqual(page.inner_text("#flowSelectionCount").strip(), "2 selected")
        self.assertEqual(page.get_attribute("#flowSelectionCount", "aria-live"), "polite")

        page.click("[data-action='multi-duplicate']")
        page.wait_for_function(
            "(count) => document.querySelectorAll('.step-link').length === count + 2", arg=initial_steps
        )
        self.wait_text("#toastRoot", "Duplicated 2 steps")
        page.click("#undoBtn")
        page.wait_for_function(
            "(count) => document.querySelectorAll('.step-link').length === count", arg=initial_steps
        )

        page.locator(".step-link").nth(0).click()
        page.locator(".step-link").nth(1).click(modifiers=["Shift"])
        page.wait_for_selector(".multi-select-panel")
        page.click("[data-action='multi-toggle']")
        page.wait_for_function("() => document.querySelectorAll('.step-link.is-disabled').length === 2")
        self.wait_text("#toastRoot", "Turned off")
        page.click("#undoBtn")
        page.wait_for_function("() => document.querySelectorAll('.step-link.is-disabled').length === 0")

        page.locator(".step-link").nth(0).click()
        page.locator(".step-link").nth(1).click(modifiers=[MULTI_SELECT_MODIFIER])
        page.wait_for_selector(".multi-select-panel")
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('.multi-select-panel')")
        self.assertTrue(page.locator("#flowSelectionCount").is_hidden())

        # Keyboard selection on a flow card and on a sidebar step.
        card = page.locator(".flow-card").nth(0)
        card.focus()
        page.keyboard.press("Enter")
        page.wait_for_selector(".flow-card.is-selected")
        selected_card = page.locator(".flow-card.is-selected").first
        self.assertEqual(selected_card.get_attribute("aria-pressed"), "true")
        self.assertEqual(page.locator(".flow-card.is-selected").count(), 1)
        link = page.locator(".step-link").nth(2)
        link.focus()
        page.keyboard.press("Enter")
        page.wait_for_function(
            "() => document.querySelectorAll('.step-link.is-selected').length === 1"
        )
        self.assertTrue(page.locator(".step-link").nth(2).evaluate("el => el.classList.contains('is-selected')"))

    def test_new_step_settings_controls(self):
        page = self.page
        self.open_via_api("examples/tutorials/07_api_load_send.pymorph")
        self.select_step("Load orders from API")
        page.wait_for_selector("#apiTimeout")
        self.assertIsNotNone(page.query_selector("#apiRetries"))
        self.assertIsNotNone(page.query_selector("#apiRetryBackoff"))
        page.fill("#apiTimeout", "25")
        page.fill("#apiRetries", "2")
        page.fill("#apiRetryBackoff", "1.5")
        page.select_option("#apiPagination", "page")
        page.wait_for_selector("#apiResume")
        page.check("#apiResume")
        api_config = page.evaluate(
            "() => state.project.steps.find((step) => step.name === 'Load orders from API').config"
        )
        self.assertEqual(api_config.get("timeout"), 25)
        self.assertEqual(api_config.get("retries"), 2)
        self.assertEqual(api_config.get("retry_backoff"), 1.5)
        self.assertTrue(api_config.get("resume"))
        self.assertEqual(api_config.get("pagination"), "page")

        self.select_step("Send summary to API")
        page.wait_for_selector("#apiExportTimeout")
        self.assertIsNotNone(page.query_selector("#apiExportRetries"))
        self.assertIsNotNone(page.query_selector("#apiExportRetryBackoff"))
        page.fill("#apiExportRetries", "1")
        self.assertEqual(
            page.evaluate(
                "() => state.project.steps.find((step) => step.name === 'Send summary to API').config.retries"
            ),
            1,
        )

        self.select_step("Export 07_api_summary.csv")
        page.wait_for_selector("#exportPath")
        inspector_text = page.inner_text("#inspectorScroll")
        self.assertIn("s3://bucket/key.csv", inspector_text)
        self.assertIn("sftp://user@host/path.csv", inspector_text)

        # Add a Remove duplicates step and switch it to fuzzy matching.
        page.click("#sidebarAddBtn")
        page.wait_for_selector("#modalRoot [data-type='dedupe']")
        page.click("#modalRoot [data-type='dedupe']")
        page.wait_for_selector("#dedupeMatch")
        page.select_option("#dedupeMatch", "fuzzy")
        page.wait_for_selector("#dedupeThreshold")
        self.assertIsNotNone(page.query_selector("#dedupeNormalize"))
        self.assertTrue(page.is_checked("#dedupeNormalize"))
        page.fill("#dedupeThreshold", "0.9")
        dedupe_config = page.evaluate(
            "() => state.project.steps.find((step) => step.type === 'dedupe').config"
        )
        self.assertEqual(dedupe_config.get("match"), "fuzzy")
        self.assertEqual(dedupe_config.get("threshold"), 0.9)

        # Add a Check data step and switch to regex and reference rules.
        page.click("#sidebarAddBtn")
        page.wait_for_selector("#modalRoot [data-type='check']")
        page.click("#modalRoot [data-type='check']")
        page.wait_for_selector("#checkRuleType-0")
        page.click("[data-action='add-check-rule']")
        page.wait_for_selector("#checkRuleType-1")
        page.select_option("#checkRuleType-0", "regex")
        page.wait_for_selector("#checkRulePattern-0")
        self.assertIsNotNone(page.query_selector("#checkRuleRegexMode-0"))
        self.assertIsNotNone(page.query_selector("#checkRuleRegexAllowEmpty-0"))
        page.select_option("#checkRuleType-1", "reference")
        page.wait_for_selector("#checkRuleOtherStep-1")
        self.assertIsNotNone(page.query_selector("#checkRuleOtherColumn-1"))
        self.assertIsNotNone(page.query_selector("#checkRuleRefAllowEmpty-1"))
        other_options = page.eval_on_selector_all(
            "#checkRuleOtherStep-1 option", "els => els.map(el => el.value).filter(Boolean)"
        )
        self.assertGreaterEqual(len(other_options), 1)
        check_config = page.evaluate(
            "() => { const steps = state.project.steps.filter((step) => step.type === 'check'); return steps[steps.length - 1].config.checks; }"
        )
        self.assertEqual(check_config[0].get("type"), "regex")
        self.assertEqual(check_config[1].get("type"), "reference")
        self.assertTrue(other_options[0] in page.eval_on_selector_all("#checkRuleOtherStep-1 option", "els => els.map(el => el.value)"))

        # Add a Plugin step, add a parameter, and check the config updates.
        page.click("#sidebarAddBtn")
        page.wait_for_selector("#modalRoot [data-type='plugin']")
        page.click("#modalRoot [data-type='plugin']")
        page.wait_for_selector("#pluginPath")
        page.wait_for_selector("#pluginFunction")
        self.assertEqual(page.input_value("#pluginFunction"), "transform")
        self.assertIn("transform(table, params)", page.inner_text("#inspectorScroll"))
        page.click("[data-action='plugin-add-param']")
        page.wait_for_selector("[data-plugin-param-key]")
        page.fill("[data-plugin-param-key]", "label")
        page.fill("[data-plugin-param-value]", "High")
        plugin_config = page.evaluate(
            "() => state.project.steps.find((step) => step.type === 'plugin').config"
        )
        self.assertEqual(plugin_config.get("params"), {"label": "High"})

        # Database export upsert mode shows key and update column pickers.
        self.open_via_api("examples/tutorials/05_files_formats_sqlite.pymorph")
        self.select_step("Save customer_report table")
        page.wait_for_selector("#dbExportMode")
        page.select_option("#dbExportMode", "upsert")
        page.wait_for_function(
            "() => { const sb = document.querySelector('#inspectorScroll'); return !!sb && sb.innerText.includes('Key columns'); }"
        )
        self.assertGreater(page.locator(".upsert-key-check").count(), 0)
        self.assertEqual(
            page.evaluate(
                "() => state.project.steps.find((step) => step.type === 'db_export').config.mode"
            ),
            "upsert",
        )

    def test_run_dashboard_across_projects(self):
        page = self.page
        projects_dir = self.home / "projects"
        projects_dir.mkdir(parents=True, exist_ok=True)
        (projects_dir / "dashboard_sales.csv").write_text("region,amount\nWest,10\nEast,20\n", encoding="utf-8")
        info = page.evaluate(
            """async () => {
                const makeProject = (name, source) => ({
                    version: 1, name, description: '', params: [], connections: [], api_connections: [],
                    steps: [{ id: 'src', type: 'source', name: 'Load sales', config: { path: source, format: 'csv' } }],
                    groups: [], notes: []
                });
                const save = (name, file, source) => postJson('/api/project/save', {
                    project: makeProject(name, source), path: 'projects/' + file
                });
                const good = await save('Dashboard Good', 'dashboard_good.pymorph', 'dashboard_sales.csv');
                const bad = await save('Dashboard Bad', 'dashboard_bad.pymorph', 'dashboard_missing.csv');
                await save('Dashboard Idle', 'dashboard_idle.pymorph', 'dashboard_sales.csv');
                await postJson('/api/run', { project: good.project, project_dir: good.project_dir, project_path: good.path });
                await postJson('/api/run', { project: bad.project, project_dir: bad.project_dir, project_path: bad.path });
                const schedule = await postJson('/api/schedule', {
                    project_path: good.path, path: good.path, enabled: true, every_minutes: 60, schedule_mode: 'interval'
                });
                return { goodPath: good.path, nextRun: schedule.next_run_at };
            }"""
        )
        self.assertTrue(info["nextRun"])

        with page.expect_response(lambda r: "/api/dashboard" in r.url and r.request.method == "GET") as initial:
            page.click("#dashboardBtn")
        self.assertEqual(initial.value.status, 200)
        page.wait_for_selector("#dashboardList .dashboard-row")
        self.wait_modal_open()
        rows = page.locator("#dashboardList .dashboard-row")
        self.assertGreaterEqual(rows.count(), 3)
        first = rows.first
        self.assertIn("is-failed", first.get_attribute("class") or "")
        first_text = first.inner_text()
        self.assertIn("Dashboard Bad", first_text)
        self.assertIn("Failed", first_text)
        summary = page.inner_text("#dashboardSummary")
        self.assertIn("failed last run", summary)
        self.assertIn("scheduled", summary)
        self.assertIn("Runs without the app:", summary)

        good_text = page.locator("#dashboardList .dashboard-row", has_text="Dashboard Good").inner_text()
        self.assertIn("OK", good_text)
        self.assertIn("next run", good_text.lower())
        self.assertIn("schedule on", good_text)
        idle_text = page.locator("#dashboardList .dashboard-row", has_text="Dashboard Idle").inner_text()
        self.assertIn("Never run", idle_text)
        self.assertIn("Not scheduled", idle_text)

        with page.expect_response(lambda r: "/api/dashboard" in r.url and r.request.method == "GET") as refreshed:
            page.click("#dashboardRefresh")
        self.assertEqual(refreshed.value.status, 200)
        page.wait_for_selector("#dashboardList .dashboard-row")

        with page.expect_response(lambda r: "/api/project/open" in r.url and r.request.method == "POST"):
            page.locator("#dashboardList .dashboard-row", has_text="Dashboard Good").locator("[data-action='dashboard-open']").click()
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")
        self.wait_text("#projectPathText", "dashboard_good.pymorph")
        page.wait_for_function("() => document.querySelector('#projectNameInput')?.value === 'Dashboard Good'")

        page.click("#dashboardBtn")
        page.wait_for_selector("#dashboardList .dashboard-row")
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")
        self.assertEqual(page.evaluate("() => document.activeElement?.id || ''"), "dashboardBtn")

    def test_google_sheets_and_bigquery_connections_in_ui(self):
        page = self.page
        projects_dir = self.home / "projects"
        projects_dir.mkdir(parents=True, exist_ok=True)
        (projects_dir / "google_ui_sales.csv").write_text("id,amount\n1,10\n", encoding="utf-8")
        project_path = "projects/ui_followup_google.pymorph"
        page.evaluate(
            """async () => {
                const project = {
                    version: 1, name: 'Google Test', description: '', params: [], connections: [], api_connections: [],
                    steps: [{ id: 'src', type: 'source', name: 'Load sales', config: { path: 'google_ui_sales.csv', format: 'csv' } }],
                    groups: [], notes: []
                };
                await postJson('/api/project/save', { project, path: 'projects/ui_followup_google.pymorph' });
            }"""
        )
        self.open_via_api(project_path)

        page.click("#apisBtn")
        page.wait_for_selector("#modalRoot [data-action='api-add']")
        page.click("#modalRoot [data-action='api-add']")
        page.wait_for_selector("#apiProvider")
        self.assertIsNotNone(page.query_selector("#apiAuthType"))
        page.fill("#apiConnName", "Team Sheet")
        page.select_option("#apiProvider", "google_sheets")
        page.wait_for_selector("#apiCredentials")
        self.assertIsNone(page.query_selector("#apiAuthType"))
        self.assertIsNotNone(page.query_selector("#apiBaseUrl"))
        # An empty key is blocked before save.
        page.click("#apiSaveBtn")
        self.wait_text("#modalRoot .fb-error", "Enter the Google service account key JSON")
        sheet_key = '{"type":"service_account","client_email":"ui@example.test","project_id":"ui-proj"}'
        page.fill("#apiCredentials", sheet_key)
        page.click("#apiSaveBtn")
        page.locator("#modalRoot .conn-row", has_text="Team Sheet").wait_for()
        self.wait_text("#toastRoot", "Saved API connection")
        conn = page.evaluate("() => state.project.api_connections.find((item) => item.name === 'Team Sheet')")
        self.assertEqual(conn.get("provider"), "google_sheets")
        self.assertEqual(conn.get("auth_type"), "service_account")
        self.assertEqual(conn.get("credentials"), sheet_key)
        self.assertEqual(conn.get("token"), "")

        row = page.locator("#modalRoot .conn-row", has_text="Team Sheet")
        self.assertIn("Google Sheets · Google service account", row.inner_text())
        row.locator("[data-action='api-use']").click()
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")
        self.wait_text("#toastRoot", "Added an API step")
        page.wait_for_selector("#apiSpreadsheetId")
        self.assertIsNotNone(page.query_selector("#apiSheetRange"))
        self.assertIsNotNone(page.query_selector("#apiSheetValueRender"))
        sheet_url = "https://docs.google.com/spreadsheets/d/1AbC_sheet-XYZ/edit#gid=0"
        page.fill("#apiSpreadsheetId", sheet_url)
        page.fill("#apiSheetRange", "Sheet1!A1:E")
        page.select_option("#apiSheetValueRender", "formatted")
        sheet_config = page.evaluate(
            "() => { const step = state.project.steps.find((item) => item.name === 'Load from Team Sheet'); return step && step.config; }"
        )
        self.assertEqual(sheet_config.get("spreadsheet_id"), sheet_url)
        self.assertEqual(sheet_config.get("range"), "Sheet1!A1:E")
        self.assertEqual(sheet_config.get("value_render"), "formatted")

        # Add a BigQuery connection and use it in a step.
        page.click("#apisBtn")
        page.wait_for_selector("#modalRoot [data-action='api-add']")
        page.click("#modalRoot [data-action='api-add']")
        page.wait_for_selector("#apiProvider")
        page.fill("#apiConnName", "Warehouse")
        page.select_option("#apiProvider", "bigquery")
        page.wait_for_selector("#apiCredentials")
        page.fill("#apiCredentials", "${GOOGLE_BQ_KEY}")
        page.click("#apiSaveBtn")
        page.locator("#modalRoot .conn-row", has_text="Warehouse").wait_for()
        self.wait_text("#toastRoot", "Saved API connection")
        bq_conn = page.evaluate("() => state.project.api_connections.find((item) => item.name === 'Warehouse')")
        self.assertEqual(bq_conn.get("provider"), "bigquery")
        self.assertEqual(bq_conn.get("credentials"), "${GOOGLE_BQ_KEY}")
        self.assertEqual(bq_conn.get("auth_type"), "service_account")

        row = page.locator("#modalRoot .conn-row", has_text="Warehouse")
        self.assertIn("Google BigQuery · Google service account", row.inner_text())
        row.locator("[data-action='api-use']").click()
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")
        page.wait_for_selector("#apiBigQuerySql")
        # The connection dialog timeout field must not clash with the step timeout field.
        self.assertIsNotNone(page.query_selector("#inspectorScroll #apiTimeout"))
        self.assertIsNotNone(page.query_selector("#apiBigQueryProject"))
        self.assertIsNotNone(page.query_selector("#apiBigQueryLocation"))
        self.assertIsNotNone(page.query_selector("#apiBigQueryMaxRows"))
        page.fill("#apiBigQueryProject", "other-proj")
        page.locator("#apiBigQuerySql").fill("SELECT 1 AS one")
        page.fill("#apiBigQueryLocation", "EU")
        page.fill("#apiBigQueryMaxRows", "250")
        bq_config = page.evaluate(
            "() => { const step = state.project.steps.find((item) => item.name === 'Load from Warehouse'); return step && step.config; }"
        )
        self.assertEqual(bq_config.get("project"), "other-proj")
        self.assertEqual(bq_config.get("sql"), "SELECT 1 AS one")
        self.assertEqual(bq_config.get("location"), "EU")
        self.assertEqual(bq_config.get("max_rows"), 250)

        # Send to API does not offer Google connections with Allow writes off.
        page.click("#sidebarAddBtn")
        page.wait_for_selector("#modalRoot [data-type='api_export']")
        page.click("#modalRoot [data-type='api_export']")
        page.wait_for_selector(".step-link.is-selected")
        self.assertIn("Send to API needs a REST API connection", page.inner_text("#inspectorScroll"))

        with page.expect_response(lambda r: "/api/project/save" in r.url and r.request.method == "POST") as save_info:
            page.click("#saveBtn")
        self.assertEqual(save_info.value.status, 200)
        saved = json.loads(self.abs_path(project_path).read_text(encoding="utf-8"))
        connections = {item["name"]: item for item in saved["api_connections"]}
        self.assertEqual(connections["Team Sheet"]["provider"], "google_sheets")
        self.assertEqual(connections["Team Sheet"]["credentials"], sheet_key)
        self.assertEqual(connections["Warehouse"]["provider"], "bigquery")
        self.assertEqual(connections["Warehouse"]["credentials"], "${GOOGLE_BQ_KEY}")
        steps = {item["name"]: item for item in saved["steps"]}
        self.assertEqual(steps["Load from Team Sheet"]["config"]["value_render"], "formatted")
        self.assertEqual(steps["Load from Warehouse"]["config"]["sql"], "SELECT 1 AS one")
        self.assertEqual(steps["Load from Warehouse"]["config"]["max_rows"], 250)

    def test_rest_connection_sample_request_and_step_sample_read_ui(self):
        page = self.page

        class OrdersHandler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # noqa: D102 - silence test server output
                pass

            def do_GET(self):  # noqa: N802
                if self.path.split("?", 1)[0] == "/orders":
                    body = json.dumps(
                        {"data": {"items": [{"id": 1, "name": "Ann"}, {"id": 2, "name": "Bob"}]}}
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()

        orders = ThreadingHTTPServer(("127.0.0.1", 0), OrdersHandler)
        thread = threading.Thread(target=orders.serve_forever, daemon=True)
        thread.start()
        try:
            base_url = f"http://127.0.0.1:{orders.server_port}"
            project_path = "projects/ui_rest_sample.pymorph"
            page.evaluate(
                """async (baseUrl) => {
                    const project = {
                        version: 1, name: 'REST Sample Test', description: '', params: [], connections: [],
                        api_connections: [{ id: 'api_local', name: 'Orders API', provider: 'rest', base_url: baseUrl, auth_type: 'none' }],
                        steps: [{
                            id: 'orders', type: 'api', name: 'Load orders',
                            config: { connection: 'api_local', method: 'GET', path: '/orders', record_path: 'data.items', flatten: true }
                        }],
                        groups: [], notes: []
                    };
                    await postJson('/api/project/save', { project, path: 'projects/ui_rest_sample.pymorph' });
                }""",
                base_url,
            )
            self.open_via_api(project_path)

            # The saved REST connection editor lists GET Load from API steps as sample requests.
            page.click("#apisBtn")
            page.wait_for_selector("#modalRoot .conn-row [data-action='api-edit']")
            page.locator("#modalRoot .conn-row", has_text="Orders API").locator("[data-action='api-edit']").click()
            page.wait_for_selector("#apiSampleStep")
            sample_options = page.eval_on_selector_all("#apiSampleStep option", "els => els.map((el) => el.textContent)")
            self.assertTrue(any("Load orders" in text and "GET /orders" in text for text in sample_options), sample_options)
            page.select_option("#apiSampleStep", "orders")
            self.wait_text("#apiTestBtn", "Test sample request")
            page.click("#apiTestBtn")
            self.wait_text("#modalRoot .conn-test.ok", "Sample request “Load orders”: Sample read OK: 2 rows x 2 columns.")
            self.wait_text("#modalRoot .conn-form", "Columns: id, name.")
            page.wait_for_selector("#modalRoot .diff-table tbody tr")
            self.assertEqual(
                page.eval_on_selector_all("#modalRoot .diff-table th", "els => els.map((el) => el.textContent)"),
                ["id", "name"],
            )
            table_text = page.inner_text("#modalRoot .diff-table")
            self.assertIn("Ann", table_text)
            self.assertIn("Bob", table_text)

            # With no sample request, Test connection still sends a GET to the base URL only.
            page.select_option("#apiSampleStep", "")
            self.wait_text("#apiTestBtn", "Test connection")
            page.click("#apiTestBtn")
            self.wait_text("#modalRoot .conn-test.ok", "Reached the API server at")
            self.assertIsNone(page.query_selector("#modalRoot .diff-table"))
            self.close_modal()

            # The REST Load from API step shows sample rows in the editor.
            self.select_step("Load orders")
            page.wait_for_selector("#apiSampleBtn")
            self.assertIsNone(page.query_selector("#inspectorScroll #apiSampleStep"))
            page.click("#apiSampleBtn")
            self.wait_text("#inspectorScroll .conn-test.ok", "Sample read OK: 2 rows x 2 columns.")
            self.wait_text("#inspectorScroll .conn-test.ok", "Columns: id, name.")
            page.wait_for_selector("#inspectorScroll .diff-table tbody tr")
            self.assertEqual(
                page.eval_on_selector_all("#inspectorScroll .diff-table th", "els => els.map((el) => el.textContent)"),
                ["id", "name"],
            )
            self.assertIn("Bob", page.inner_text("#inspectorScroll .diff-table"))

            # A non-GET step explains that sample read is GET only.
            page.select_option("#apiMethod", "POST")
            self.wait_text("#inspectorScroll", "Sample read works with GET requests only.")
            self.assertIsNone(page.query_selector("#apiSampleBtn"))
        finally:
            orders.shutdown()
            orders.server_close()
            thread.join(timeout=5)

    def test_airtable_shared_connections_and_google_send_ui(self):
        page = self.page
        projects_dir = self.home / "projects"
        projects_dir.mkdir(parents=True, exist_ok=True)
        (projects_dir / "airtable_ui_sales.csv").write_text("id,amount\n1,10\n", encoding="utf-8")
        project_path = "projects/ui_followup_shared.pymorph"
        page.evaluate(
            """async () => {
                const google = (id, name, allowWrites) => ({
                    id, name, provider: 'google_sheets', auth_type: 'service_account', base_url: '',
                    credentials: '${GOOGLE_SHEET_KEY}', token: '', username: '', password: '',
                    header_name: '', header_value: '', headers: [], timeout_seconds: 30,
                    verify_tls: true, allow_writes: allowWrites
                });
                const project = {
                    version: 1, name: 'Shared Test', description: '', params: [], connections: [],
                    api_connections: [google('api_sheet_write', 'Sheet writer', true), google('api_sheet_read', 'Sheet reader', false)],
                    steps: [{ id: 'src', type: 'source', name: 'Load sales', config: { path: 'airtable_ui_sales.csv', format: 'csv' } }],
                    groups: [], notes: []
                };
                await postJson('/api/project/save', { project, path: 'projects/ui_followup_shared.pymorph' });
            }"""
        )
        self.open_via_api(project_path)

        # The connection list marks write access.
        page.click("#apisBtn")
        page.wait_for_selector("#modalRoot [data-action='api-add']")
        self.assertIn("writes on", page.locator("#modalRoot .conn-row", has_text="Sheet writer").inner_text())
        self.assertIn("read-only", page.locator("#modalRoot .conn-row", has_text="Sheet reader").inner_text())

        # Create an Airtable connection and save it to the shared list only.
        page.click("#modalRoot [data-action='api-add']")
        page.wait_for_selector("#apiProvider")
        page.fill("#apiConnName", "Team Airtable")
        page.select_option("#apiProvider", "airtable")
        page.wait_for_selector("#apiToken")
        self.assertIsNone(page.query_selector("#apiCredentials"))
        self.assertIsNone(page.query_selector("#apiGoogleAllowWrites"))
        page.fill("#apiToken", "${AIRTABLE_TOKEN}")
        page.click("#apiSharedSaveBtn")
        self.wait_text("#modalRoot .conn-test.ok", "Saved “Team Airtable” to shared connections.")
        self.assertFalse(page.evaluate("() => state.project.api_connections.some((item) => item.name === 'Team Airtable')"))

        # The shared list rejects a plain token.
        page.fill("#apiToken", "patPlainSecret123")
        page.click("#apiSharedSaveBtn")
        self.wait_text("#modalRoot .fb-error", "keep the Bearer token by reference")
        self.assertFalse(page.evaluate("() => state.project.api_connections.some((item) => item.name === 'Team Airtable')"))
        self.close_modal()

        # Add the shared copy to the project and use it in a Load from API step.
        page.click("#apisBtn")
        page.wait_for_selector("#modalRoot .conn-row [data-action='api-shared-add']")
        shared_row = page.locator("#modalRoot .conn-row", has_text="Team Airtable")
        self.assertIn("Airtable", shared_row.inner_text())
        shared_row.locator("[data-action='api-shared-add']").click()
        self.wait_text("#toastRoot", "Added shared connection “Team Airtable” to this project.")
        airtable = page.evaluate("() => state.project.api_connections.find((item) => item.name === 'Team Airtable')")
        self.assertEqual(airtable.get("provider"), "airtable")
        self.assertEqual(airtable.get("auth_type"), "bearer")
        self.assertEqual(airtable.get("token"), "${AIRTABLE_TOKEN}")
        self.assertFalse(airtable.get("allow_writes"))
        self.assertTrue(str(airtable.get("shared_id") or "").startswith("shared_"))
        # The project row says it came from the shared list.
        project_row = page.locator("#modalRoot .conn-row", has_text="Team Airtable").filter(has=page.locator("[data-action='api-edit']"))
        self.assertIn("From shared connection", project_row.inner_text())

        # Update the shared copy from the project copy after a confirm.
        project_row.locator("[data-action='api-edit']").click()
        page.wait_for_selector("#apiToken")
        self.wait_text("#modalRoot .conn-form", "Copied from shared connection")
        self.assertEqual(page.locator("#apiSharedSaveBtn").inner_text().strip(), "Update shared connection")
        page.fill("#apiConnTimeout", "45")
        page.click("#apiSharedSaveBtn")
        self.wait_text("#modalRoot .modal-sm", "Update this shared connection?")
        page.click("#confirmOk")
        page.wait_for_function(
            "async () => { const data = await api('/api/apis/shared'); const item = (data.connections || []).find((entry) => entry.name === 'Team Airtable'); return !!(item && item.timeout_seconds === 45); }"
        )
        page.wait_for_selector("#modalRoot .conn-test.ok")
        self.wait_text("#modalRoot .conn-test.ok", "Updated shared connection “Team Airtable”.")
        updated_copy = page.evaluate("() => state.project.api_connections.find((item) => item.name === 'Team Airtable')")
        self.assertEqual(updated_copy.get("timeout_seconds"), 45)
        self.assertEqual(updated_copy.get("shared_id"), airtable.get("shared_id"))
        page.click("#modalRoot [data-action='api-back']")
        page.wait_for_selector("#modalRoot [data-action='api-shared-edit']")

        # Edit the shared entry directly; the confirm appears and copies stay as they are.
        shared_edit = page.locator("#modalRoot .conn-row", has_text="Team Airtable").filter(has=page.locator("[data-action='api-shared-edit']"))
        shared_edit.locator("[data-action='api-shared-edit']").click()
        page.wait_for_selector("#apiToken")
        self.wait_text("#modalRoot .conn-form", "Shared connection “Team Airtable”")
        self.assertEqual(page.locator("#modalRoot .modal-head h3").inner_text().strip(), "Edit shared connection")
        self.assertIsNone(page.query_selector("#apiSaveBtn"))
        page.fill("#apiConnTimeout", "40")
        page.click("#apiSharedSaveBtn")
        self.wait_text("#modalRoot .modal-sm", "Update this shared connection?")
        page.click("#confirmOk")
        self.wait_text("#toastRoot", "Updated shared connection “Team Airtable”.")
        page.wait_for_function(
            "async () => { const data = await api('/api/apis/shared'); const item = (data.connections || []).find((entry) => entry.name === 'Team Airtable'); return !!(item && item.timeout_seconds === 40); }"
        )
        self.assertEqual(
            page.evaluate("() => state.project.api_connections.find((item) => item.name === 'Team Airtable').timeout_seconds"),
            45,
        )
        page.wait_for_selector(f"#modalRoot [data-action='api-use'][data-id='{airtable['id']}']")

        use_button = f"#modalRoot [data-action='api-use'][data-id='{airtable['id']}']"
        page.wait_for_selector(use_button)
        page.click(use_button)
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")
        page.wait_for_selector("#apiAirtableBase")
        self.assertIsNotNone(page.query_selector("#apiAirtableTable"))
        self.assertIsNotNone(page.query_selector("#apiAirtableView"))
        self.assertIsNotNone(page.query_selector("#apiAirtableMaxRows"))
        self.assertIsNotNone(page.query_selector("#apiSampleBtn"))
        page.fill("#apiAirtableBase", "appAbC123")
        page.fill("#apiAirtableTable", "Orders")
        page.fill("#apiAirtableView", "viwMain")
        page.fill("#apiAirtableMaxRows", "25")
        air_config = page.evaluate(
            "() => { const step = state.project.steps.find((item) => item.name === 'Load from Team Airtable'); return step && step.config; }"
        )
        self.assertEqual(air_config.get("base_id"), "appAbC123")
        self.assertEqual(air_config.get("table"), "Orders")
        self.assertEqual(air_config.get("view"), "viwMain")
        self.assertEqual(air_config.get("max_rows"), 25)

        # Turn Allow writes off: Send to API offers no Google connection.
        page.click("#apisBtn")
        page.wait_for_selector("#modalRoot [data-action='api-add']")
        page.locator("#modalRoot .conn-row", has_text="Sheet writer").locator("[data-action='api-edit']").click()
        page.wait_for_selector("#apiGoogleAllowWrites")
        self.assertTrue(page.is_checked("#apiGoogleAllowWrites"))
        page.uncheck("#apiGoogleAllowWrites")
        page.click("#apiSaveBtn")
        page.wait_for_function("() => state.project.api_connections.find((item) => item.id === 'api_sheet_write')?.allow_writes === false")
        self.close_modal()
        page.click("#sidebarAddBtn")
        page.wait_for_selector("#modalRoot [data-type='api_export']")
        page.click("#modalRoot [data-type='api_export']")
        page.wait_for_selector(".step-link.is-selected")
        self.wait_text("#inspectorScroll", "Send to API needs a REST API connection or a Google connection with Allow writes on")

        # Turn Allow writes back on: Send to API offers the writer and shows the Sheets form.
        page.click("#apisBtn")
        page.wait_for_selector("#modalRoot [data-action='api-add']")
        page.locator("#modalRoot .conn-row", has_text="Sheet writer").locator("[data-action='api-edit']").click()
        page.wait_for_selector("#apiGoogleAllowWrites")
        page.check("#apiGoogleAllowWrites")
        page.click("#apiSaveBtn")
        page.wait_for_function("() => state.project.api_connections.find((item) => item.id === 'api_sheet_write')?.allow_writes === true")
        self.close_modal()
        page.wait_for_selector("#apiExportConnection")
        options = page.eval_on_selector_all("#apiExportConnection option", "els => els.map((el) => el.textContent)")
        self.assertTrue(any("Sheet writer" in text and "writes on" in text for text in options))
        self.assertFalse(any("Sheet reader" in text for text in options))
        page.select_option("#apiExportConnection", "api_sheet_write")
        page.wait_for_selector("#apiExportSpreadsheetId")
        self.wait_text("#inspectorScroll", "Preview does not send the table.")
        page.fill("#apiExportSpreadsheetId", "sheet-123")
        page.fill("#apiExportSheetRange", "WriteCheck!A:D")
        # The append header checkbox starts off and writes include_header.
        self.assertTrue(page.is_visible("#apiExportIncludeHeader"))
        self.assertFalse(page.is_checked("#apiExportIncludeHeader"))
        page.check("#apiExportIncludeHeader")
        page.wait_for_function(
            "() => { const step = state.project.steps.find((item) => item.type === 'api_export'); return step && step.config.include_header === true; }"
        )
        page.uncheck("#apiExportIncludeHeader")
        page.wait_for_function(
            "() => { const step = state.project.steps.find((item) => item.type === 'api_export'); return step && step.config.include_header === false; }"
        )
        page.check("#apiExportIncludeHeader")
        page.wait_for_function(
            "() => { const step = state.project.steps.find((item) => item.type === 'api_export'); return step && step.config.include_header === true; }"
        )
        page.select_option("#apiExportWriteMode", "update")
        page.select_option("#apiExportValueInput", "user_entered")
        export_config = page.evaluate(
            "() => { const step = state.project.steps.find((item) => item.type === 'api_export'); return step && step.config; }"
        )
        self.assertEqual(export_config.get("connection"), "api_sheet_write")
        self.assertEqual(export_config.get("spreadsheet_id"), "sheet-123")
        self.assertEqual(export_config.get("range"), "WriteCheck!A:D")
        self.assertEqual(export_config.get("write_mode"), "update")
        self.assertEqual(export_config.get("value_input"), "user_entered")
        self.assertTrue(export_config.get("include_header"))

        with page.expect_response(lambda r: "/api/project/save" in r.url and r.request.method == "POST") as save_info:
            page.click("#saveBtn")
        self.assertEqual(save_info.value.status, 200)
        saved = json.loads(self.abs_path(project_path).read_text(encoding="utf-8"))
        connections = {item["name"]: item for item in saved["api_connections"]}
        self.assertTrue(connections["Sheet writer"]["allow_writes"])
        self.assertFalse(connections["Sheet reader"]["allow_writes"])
        self.assertEqual(connections["Team Airtable"]["token"], "${AIRTABLE_TOKEN}")
        export_step = next(item for item in saved["steps"] if item["type"] == "api_export")
        self.assertEqual(export_step["config"]["write_mode"], "update")
        self.assertEqual(export_step["config"]["value_input"], "user_entered")
        self.assertTrue(export_step["config"]["include_header"])

        # Clean up the shared entry so other tests in this class start clean.
        page.evaluate(
            """async () => {
                const data = await api('/api/apis/shared');
                const item = (data.connections || []).find((entry) => entry.name === 'Team Airtable');
                if (item) await postJson('/api/apis/shared/delete', { id: item.id });
            }"""
        )

    def test_catalog_across_projects_and_search_ui(self):
        page = self.page
        projects_dir = self.home / "projects"
        projects_dir.mkdir(parents=True, exist_ok=True)
        data_dir = projects_dir / "data"
        data_dir.mkdir(exist_ok=True)
        try:
            (data_dir / "alpha.csv").write_text("region,manager_name\nWest,Mai\nEast,Priya\n", encoding="utf-8")
            (data_dir / "beta.csv").write_text("order_id,status_code\n1,paid\n", encoding="utf-8")
            (projects_dir / "alpha.pymorph").write_text(
                json.dumps(
                    {
                        "name": "Alpha Sales",
                        "steps": [
                            {
                                "id": "load_alpha",
                                "type": "source",
                                "name": "Load alpha.csv",
                                "config": {"path": "data/alpha.csv", "format": "csv"},
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (projects_dir / "beta.pymorph").write_text(
                json.dumps(
                    {
                        "name": "Beta Orders",
                        "steps": [
                            {
                                "id": "load_beta",
                                "type": "source",
                                "name": "Load beta.csv",
                                "config": {"path": "data/beta.csv", "format": "csv"},
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (projects_dir / "broken.pymorph").write_text("{not valid json", encoding="utf-8")

            # Open the catalog: this project scope, with the scope and search controls.
            with page.expect_response(lambda r: "/api/catalog" in r.url and r.request.method == "POST"):
                page.click("#catalogBtn")
            page.wait_for_selector("#modalRoot .catalog-item")
            self.assertEqual(page.input_value("#modalRoot #catalogScope"), "project")
            self.assertEqual(page.input_value("#modalRoot #catalogSearch"), "")
            self.assertEqual(page.locator("#modalRoot .catalog-item").count(), 8)

            # Search finds a column name in this project.
            page.fill("#modalRoot #catalogSearch", "unit_price")
            page.wait_for_function("() => document.querySelectorAll('#modalRoot .catalog-item').length === 4")
            names = page.locator("#modalRoot .catalog-item .catalog-item-name").all_inner_texts()
            self.assertEqual(
                names,
                ["Load orders.csv", "Join orders with regions", "Keep paid orders", "Calculate revenue"],
            )
            self.assertEqual(page.input_value("#modalRoot #catalogSearch"), "unit_price")
            self.assertEqual(page.evaluate("() => document.activeElement?.id || ''"), "catalogSearch")
            self.assertEqual(page.locator("#modalRoot #catalogSearchClear").count(), 1)

            # Clear puts every live table back.
            with page.expect_response(lambda r: "/api/catalog" in r.url and r.request.method == "POST"):
                page.click("#modalRoot #catalogSearchClear")
            page.wait_for_function("() => document.querySelectorAll('#modalRoot .catalog-item').length === 8")
            self.assertEqual(page.input_value("#modalRoot #catalogSearch"), "")

            # Switch the scope to saved projects in projects/.
            with page.expect_response(lambda r: "/api/catalog" in r.url and r.request.method == "POST") as scope_info:
                page.select_option("#modalRoot #catalogScope", "projects")
            self.assertEqual(scope_info.value.status, 200)
            self.assertEqual(scope_info.value.json()["scope"], "projects")
            page.wait_for_selector("#modalRoot .catalog-project-group")
            self.assertEqual(page.evaluate("() => document.activeElement?.id || ''"), "catalogScope")
            side_text = page.inner_text("#modalRoot .catalog-side")
            self.assertIn("Alpha Sales", side_text)
            self.assertIn("Beta Orders", side_text)
            self.assertIn("projects/alpha.pymorph", side_text)
            self.assertIn("projects/beta.pymorph", side_text)

            # A project that cannot load shows a clear error; the others stay.
            modal_text = page.inner_text("#modalRoot .catalog-modal")
            self.assertIn("1 project could not load", modal_text)
            self.assertIn("projects/broken.pymorph", modal_text)
            self.assertIn("Could not load the project", modal_text)
            self.assertEqual(page.locator("#modalRoot .catalog-item").count(), 2)
            detail_text = page.inner_text("#modalRoot .catalog-main")
            self.assertIn("projects/alpha.pymorph", detail_text)
            self.assertIn("to query or save this table", detail_text)
            self.assertEqual(page.locator("#modalRoot #catalogSaveBtn").count(), 0)
            self.assertEqual(page.locator("#modalRoot #catalogQueryBtn").count(), 0)
            self.assertEqual(page.locator("#modalRoot #catalogGoStepBtn").count(), 0)

            # Pick the table from the second project.
            page.locator("#modalRoot .catalog-item", has_text="load_beta_csv").click()
            page.wait_for_function("() => document.querySelector('#modalRoot .catalog-detail h4')?.textContent?.includes('Load beta.csv')")
            self.assertIn("projects/beta.pymorph", page.inner_text("#modalRoot .catalog-main"))

            # Search across projects finds a column, then a column in the other project.
            page.fill("#modalRoot #catalogSearch", "manager_name")
            with page.expect_response(lambda r: "/api/catalog" in r.url and r.request.method == "POST") as search_info:
                page.locator("#modalRoot #catalogSearch").press("Enter")
            self.assertEqual(search_info.value.json()["search"], "manager_name")
            page.wait_for_function("() => document.querySelectorAll('#modalRoot .catalog-item').length === 1")
            self.assertIn("Load alpha.csv", page.inner_text("#modalRoot .catalog-item"))
            summary = page.inner_text("#modalRoot .catalog-summary")
            self.assertIn("1 of 2 tables match", summary)
            self.assertIn("1 project could not load", page.inner_text("#modalRoot .catalog-modal"))

            page.fill("#modalRoot #catalogSearch", "status_code")
            with page.expect_response(lambda r: "/api/catalog" in r.url and r.request.method == "POST"):
                page.locator("#modalRoot #catalogSearch").press("Enter")
            page.wait_for_function("() => document.querySelectorAll('#modalRoot .catalog-item').length === 1")
            self.assertIn("Load beta.csv", page.inner_text("#modalRoot .catalog-item"))

            page.fill("#modalRoot #catalogSearch", "no_such_column")
            with page.expect_response(lambda r: "/api/catalog" in r.url and r.request.method == "POST"):
                page.locator("#modalRoot #catalogSearch").press("Enter")
            page.wait_for_function("() => document.querySelector('#modalRoot .catalog-modal')?.innerText.includes('No tables match')")
            self.assertEqual(page.locator("#modalRoot .catalog-item").count(), 0)
            self.assertIn("projects/broken.pymorph", page.inner_text("#modalRoot .catalog-modal"))

            # Clear brings both projects back.
            with page.expect_response(lambda r: "/api/catalog" in r.url and r.request.method == "POST"):
                page.click("#modalRoot #catalogSearchClear")
            page.wait_for_function("() => document.querySelectorAll('#modalRoot .catalog-item').length === 2")
            page.keyboard.press("Escape")
            page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")
            self.assertEqual(page.evaluate("() => document.activeElement?.id || ''"), "catalogBtn")

            # Back in this project scope, the catalog still shows the open project tables.
            with page.expect_response(lambda r: "/api/catalog" in r.url and r.request.method == "POST"):
                page.click("#catalogBtn")
            page.wait_for_selector("#modalRoot .catalog-item")
            self.assertEqual(page.input_value("#modalRoot #catalogScope"), "project")
            self.assertEqual(page.locator("#modalRoot .catalog-item").count(), 8)
            page.keyboard.press("Escape")
            page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")
        finally:
            shutil.rmtree(data_dir, ignore_errors=True)
            for name in ("alpha.pymorph", "beta.pymorph", "broken.pymorph"):
                try:
                    (projects_dir / name).unlink()
                except OSError:
                    pass

    def test_catalog_and_sql_editor_ui(self):
        page = self.page

        # Step cards show row and column counts next to the live preview.
        card_text = page.locator(".flow-card").nth(5).inner_text()
        self.assertIn("rows", card_text)

        # Open the data catalog from the top bar.
        with page.expect_response(lambda r: "/api/catalog" in r.url and r.request.method == "POST") as cat_info:
            page.click("#catalogBtn")
        self.assertEqual(cat_info.value.status, 200)
        page.wait_for_selector("#modalRoot .catalog-modal")
        page.wait_for_selector("#modalRoot .catalog-item")
        self.assertEqual(page.locator("#modalRoot .catalog-item").count(), 8)
        # The last table is selected by default: Export summary.csv.
        page.wait_for_function("() => document.querySelector('#modalRoot .catalog-detail h4')?.textContent?.includes('Export summary.csv')")
        self.assertIn("export_summary_csv", page.inner_text("#modalRoot .catalog-sqlname"))
        self.assertGreaterEqual(page.locator("#modalRoot .catalog-main .catalog-section .diff-table tbody tr").count(), 1)

        # Pick another table: preview rows, column summary, and lineage show.
        page.locator("#modalRoot .catalog-item", has_text="Summarize by region").click()
        page.wait_for_function("() => document.querySelector('#modalRoot .catalog-detail h4')?.textContent?.includes('Summarize by region')")
        self.assertIn("summarize_by_region", page.inner_text("#modalRoot .catalog-sqlname"))
        detail_text = page.inner_text("#modalRoot .catalog-main")
        self.assertIn("Calculate revenue", detail_text)
        self.assertIn("Sort by revenue", detail_text)
        self.assertIn("West", detail_text)
        self.assertEqual(page.get_attribute("#modalRoot .modal", "role"), "dialog")
        self.assertEqual(page.get_attribute("#modalRoot .modal", "aria-modal"), "true")
        self.assertTrue(page.evaluate("() => document.querySelector('#modalRoot .modal').contains(document.activeElement)"))

        # Query in SQL editor opens the editor with that table prefilled.
        with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST") as sql_info:
            page.locator("#catalogQueryBtn").click()
        self.assertEqual(sql_info.value.status, 200)
        page.wait_for_selector("#modalRoot .sql-modal")
        page.wait_for_selector("#modalRoot [data-sql-table]")
        self.assertEqual(page.locator("#modalRoot [data-sql-table]").count(), 8)
        page.wait_for_function("() => document.querySelector('#sqlEditorInput')?.value.includes('summarize_by_region')")
        self.assertEqual(page.input_value("#sqlEditorInput").strip(), 'SELECT * FROM "summarize_by_region" LIMIT 100;')
        self.assertIn("DuckDB", page.inner_text("#modalRoot .sql-modal .modal-head"))

        # Run a query and check the rows.
        page.fill("#sqlEditorInput", 'SELECT region, revenue FROM "sort_by_revenue" ORDER BY revenue DESC LIMIT 2;')
        with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST") as run_info:
            page.click("#sqlRunBtn")
        self.assertEqual(run_info.value.status, 200)
        page.wait_for_selector("#sqlResult .diff-table tbody tr")
        self.assertEqual(page.locator("#sqlResult .diff-table tbody tr").count(), 2)
        result_text = page.inner_text("#sqlResult")
        self.assertIn("2 rows returned", result_text)
        self.assertIn("West", result_text)
        cells = page.locator("#sqlResult .diff-table tbody tr").first.locator("td").all_inner_texts()
        self.assertEqual(cells, ["1", "West", "2951"])

        # Write statements are blocked with a clear message.
        page.fill("#sqlEditorInput", 'DELETE FROM "sort_by_revenue";')
        with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST") as block_info:
            page.click("#sqlRunBtn")
        self.assertEqual(block_info.value.status, 400)
        page.wait_for_function("() => document.querySelector('#sqlResult')?.innerText.includes('only reads data')")
        self.assertEqual(page.locator("#sqlResult .diff-table").count(), 0)

        # Click a table button to add the name to the query.
        page.fill("#sqlEditorInput", "SELECT * FROM ")
        page.locator("#modalRoot [data-sql-table]", has_text="load_regions_csv").click()
        self.assertEqual(page.input_value("#sqlEditorInput"), 'SELECT * FROM "load_regions_csv"')

        # Escape closes the SQL editor.
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")

        # Open the SQL editor from the top bar: the starter query uses the last table.
        with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST"):
            page.click("#sqlBtn")
        page.wait_for_selector("#modalRoot .sql-modal")
        page.wait_for_selector("#modalRoot [data-sql-table]")
        page.wait_for_function("() => document.querySelector('#sqlEditorInput')?.value.includes('export_summary_csv')")
        self.assertEqual(page.input_value("#sqlEditorInput").strip(), 'SELECT * FROM "export_summary_csv" LIMIT 100;')
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")

        # Open step from the catalog selects the step.
        page.click("#catalogBtn")
        page.wait_for_selector("#modalRoot .catalog-item")
        page.locator("#modalRoot .catalog-item", has_text="Summarize by region").click()
        page.click("#catalogGoStepBtn")
        page.wait_for_function("() => state.selectedId === 'step_summary'")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")

        # A step with an error shows its name and message above the catalog tables.
        page.evaluate(
            """async () => {
                const step = state.project.steps.find((item) => item.id === 'step_filter_paid');
                step.config.conditions[0].column = 'missing_column';
                markDirty();
                await executeRun(false);
            }"""
        )
        page.wait_for_function("() => state.resultMap['step_filter_paid']?.status === 'error'")
        with page.expect_response(lambda r: "/api/catalog" in r.url and r.request.method == "POST"):
            page.click("#catalogBtn")
        page.wait_for_selector("#modalRoot .catalog-modal .callout")
        page.wait_for_selector("#modalRoot .catalog-item")
        callout_text = page.inner_text("#modalRoot .catalog-modal .callout")
        self.assertIn("steps have errors", callout_text)
        self.assertIn("Keep paid orders", callout_text)
        self.assertIn("missing_column", callout_text)
        self.assertEqual(page.locator("#modalRoot .catalog-item").count(), 3)
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")

    def test_sql_editor_views_and_charts_ui(self):
        page = self.page
        views_dir = self.data_dir / "views"
        query = 'SELECT region, revenue FROM "summarize_by_region" ORDER BY revenue DESC;'
        try:
            with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST"):
                page.click("#sqlBtn")
            page.wait_for_selector("#modalRoot [data-sql-table]")
            self.assertIn("Save a query result with Save view", page.inner_text("#modalRoot .sql-views"))
            self.assertEqual(page.locator("#modalRoot [data-sql-view]").count(), 0)

            # Run a query: Save view turns on beside the other result actions.
            page.fill("#sqlEditorInput", query)
            with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST"):
                page.click("#sqlRunBtn")
            page.wait_for_selector("#sqlResult .diff-table tbody tr")
            self.assertFalse(page.locator("#modalRoot #sqlSaveViewBtn").is_disabled())

            # Save a table view. An empty name shows an error in the dialog.
            page.click("#modalRoot #sqlSaveViewBtn")
            page.wait_for_selector("#modalRoot #viewName")
            self.assertEqual(page.get_attribute("#modalRoot .modal", "role"), "dialog")
            self.assertEqual(page.get_attribute("#modalRoot .modal", "aria-label"), "Save view")
            self.assertEqual(page.input_value("#modalRoot #viewName"), "query_result")
            self.assertEqual(page.evaluate("() => document.querySelector('#viewChartFields').style.display"), "none")
            page.fill("#modalRoot #viewName", "")
            page.click("#modalRoot #viewDialogSave")
            page.wait_for_function("() => document.querySelector('#viewDialogError')?.style.display === 'block'")
            self.assertIn("Enter a name for the view.", page.inner_text("#modalRoot #viewDialogError"))
            page.fill("#modalRoot #viewName", "Region table")
            with page.expect_response(lambda r: "/api/views/save" in r.url and r.request.method == "POST") as saved:
                page.click("#modalRoot #viewDialogSave")
            self.assertEqual(saved.value.status, 200)
            page.wait_for_selector("#modalRoot .sql-view-btn")
            self.assertEqual(page.locator("#modalRoot .sql-view-btn").count(), 1)
            self.assertIn("Region table", page.inner_text("#modalRoot .sql-views"))
            self.assertIn("Table", page.inner_text("#modalRoot .sql-view-btn"))
            self.assertIn("Saved the table view", page.inner_text("#sqlResult"))
            self.assertIn("Saved view region_table.", page.inner_text("#toastRoot"))
            self.assertEqual(len(list(views_dir.rglob("views.json"))), 1)

            # Save a bar chart view of revenue totals by region.
            page.click("#modalRoot #sqlSaveViewBtn")
            page.wait_for_selector("#modalRoot #viewKind")
            page.fill("#modalRoot #viewName", "Revenue by region")
            page.select_option("#modalRoot #viewKind", "chart")
            self.assertEqual(page.evaluate("() => document.querySelector('#viewChartFields').style.display"), "")
            self.assertIn("region", page.locator("#modalRoot #viewX option").all_inner_texts())
            y_options = page.locator("#modalRoot #viewY option").all_inner_texts()
            self.assertEqual(y_options[0], "Count rows")
            self.assertIn("Total revenue", y_options)
            self.assertNotIn("Total region", y_options)
            page.select_option("#modalRoot #viewX", "region")
            page.select_option("#modalRoot #viewY", "revenue")
            with page.expect_response(lambda r: "/api/views/save" in r.url and r.request.method == "POST"):
                page.click("#modalRoot #viewDialogSave")
            page.wait_for_function("() => document.querySelectorAll('#modalRoot .sql-view-btn').length === 2")
            self.assertEqual(
                page.locator("#modalRoot [data-sql-view='revenue_by_region'] .sql-view-kind").inner_text(), "Bar chart"
            )

            # Save a bar chart view of row counts by region.
            page.click("#modalRoot #sqlSaveViewBtn")
            page.wait_for_selector("#modalRoot #viewKind")
            page.fill("#modalRoot #viewName", "Regions counted")
            page.select_option("#modalRoot #viewKind", "chart")
            page.select_option("#modalRoot #viewX", "region")
            page.select_option("#modalRoot #viewY", "")
            with page.expect_response(lambda r: "/api/views/save" in r.url and r.request.method == "POST"):
                page.click("#modalRoot #viewDialogSave")
            page.wait_for_function("() => document.querySelectorAll('#modalRoot .sql-view-btn').length === 3")

            # Open the totals chart view: it loads its query, runs it, and draws bars high to low.
            with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST"):
                page.locator("#modalRoot [data-sql-view='revenue_by_region']").click()
            page.wait_for_selector("#modalRoot .view-chart .view-bar-row")
            self.assertEqual(page.input_value("#sqlEditorInput"), query)
            self.assertIn("View: Revenue by region", page.inner_text("#modalRoot .view-head"))
            self.assertIn("Bar chart", page.inner_text("#modalRoot .view-head"))
            self.assertIn("is-selected", page.get_attribute("#modalRoot [data-sql-view='revenue_by_region']", "class"))
            rows = page.locator("#modalRoot .view-chart .view-bar-row")
            self.assertEqual(rows.count(), 4)
            self.assertEqual(page.locator("#modalRoot .view-bar-label").all_inner_texts(), ["West", "East", "South", "North"])
            self.assertEqual(page.locator("#modalRoot .view-bar-value").all_inner_texts(), ["2,951", "2,876", "1,742", "1,565"])
            self.assertIn("Total revenue by region.", page.inner_text("#modalRoot .view-chart-note"))
            widths = page.evaluate(
                "() => Array.from(document.querySelectorAll('#modalRoot .view-bar-fill')).map((el) => parseInt(el.style.width, 10))"
            )
            self.assertEqual(widths[0], 100)
            self.assertEqual(widths, sorted(widths, reverse=True))
            chart = page.locator("#modalRoot .view-chart")
            self.assertEqual(chart.get_attribute("role"), "img")
            self.assertIn("Bar chart: Total revenue by region. West: 2,951", chart.get_attribute("aria-label"))

            # Open the row count chart view: each region has one row.
            with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST"):
                page.locator("#modalRoot [data-sql-view='regions_counted']").click()
            page.wait_for_function("() => document.querySelector('#modalRoot .view-head')?.innerText.includes('Regions counted')")
            page.wait_for_selector("#modalRoot .view-chart .view-bar-row")
            self.assertEqual(page.locator("#modalRoot .view-bar-value").all_inner_texts(), ["1", "1", "1", "1"])
            self.assertIn("Row count by region.", page.inner_text("#modalRoot .view-chart-note"))

            # Open the table view: rows show again, with no chart.
            with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST"):
                page.locator("#modalRoot [data-sql-view='region_table']").click()
            page.wait_for_function("() => document.querySelector('#modalRoot .view-head')?.innerText.includes('View: Region table')")
            page.wait_for_selector("#sqlResult .diff-table tbody tr")
            self.assertEqual(page.locator("#modalRoot .view-chart").count(), 0)
            self.assertEqual(page.locator("#sqlResult .diff-table tbody tr").count(), 4)
            self.assertEqual(page.input_value("#sqlEditorInput"), query)

            # Running an edited query by hand leaves the view and shows a plain result.
            page.fill("#sqlEditorInput", 'SELECT region FROM "summarize_by_region" ORDER BY region LIMIT 2;')
            with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST"):
                page.click("#sqlRunBtn")
            page.wait_for_function("() => !document.querySelector('#modalRoot .view-head')")
            page.wait_for_selector("#sqlResult .diff-table tbody tr")
            self.assertEqual(page.locator("#modalRoot .view-chart").count(), 0)

            # Remove view asks for a confirm first; Escape keeps the view.
            with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST"):
                page.locator("#modalRoot [data-sql-view='revenue_by_region']").click()
            page.wait_for_selector("#modalRoot .view-chart .view-bar-row")
            page.click("#modalRoot #sqlDeleteViewBtn")
            page.wait_for_selector("#modalRoot #confirmOk")
            confirm_text = page.inner_text("#modalRoot .modal-sm")
            self.assertIn("Remove view?", confirm_text)
            self.assertIn("Revenue by region", confirm_text)
            self.assertIn("The query stays in the SQL editor.", confirm_text)
            page.keyboard.press("Escape")
            page.wait_for_selector("#modalRoot .sql-modal")
            self.assertEqual(page.locator("#modalRoot .sql-view-btn").count(), 3)
            self.assertEqual(page.locator("#modalRoot .view-chart .view-bar-row").count(), 4)
            page.click("#modalRoot #sqlDeleteViewBtn")
            page.wait_for_selector("#modalRoot #confirmOk")
            with page.expect_response(lambda r: "/api/views/delete" in r.url and r.request.method == "POST") as deleted:
                page.click("#modalRoot #confirmOk")
            self.assertEqual(deleted.value.status, 200)
            page.wait_for_function("() => document.querySelectorAll('#modalRoot .sql-view-btn').length === 2")
            self.assertIn("Removed view revenue_by_region.", page.inner_text("#toastRoot"))
            self.assertEqual(page.locator("#modalRoot .view-chart").count(), 0)
            self.assertEqual(page.locator("#modalRoot .view-head").count(), 0)
            self.assertEqual(page.input_value("#sqlEditorInput"), query)
            self.assertIn("Removed the view Revenue by region", page.inner_text("#sqlResult"))

            # Views stay after closing the editor and reloading the app.
            page.keyboard.press("Escape")
            page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")
            page.reload(wait_until="load")
            page.wait_for_selector(".step-link")
            with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST"):
                page.click("#sqlBtn")
            page.wait_for_selector("#modalRoot .sql-view-btn")
            self.assertEqual(page.locator("#modalRoot .sql-view-btn").count(), 2)
            self.assertEqual(page.locator("#modalRoot .sql-view-name").all_inner_texts(), ["Region table", "Regions counted"])
            with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST"):
                page.locator("#modalRoot [data-sql-view='regions_counted']").click()
            page.wait_for_selector("#modalRoot .view-chart .view-bar-row")
            self.assertIn("Bar chart", page.inner_text("#modalRoot .view-head"))
        finally:
            shutil.rmtree(views_dir, ignore_errors=True)

    def test_sql_editor_recent_csv_and_step_ui(self):
        page = self.page
        self.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=self.base)

        # Open the SQL editor: no recent queries yet.
        with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST"):
            page.click("#sqlBtn")
        page.wait_for_selector("#modalRoot .sql-modal")
        page.wait_for_selector("#modalRoot [data-sql-table]")
        self.assertEqual(page.locator("#modalRoot [data-sql-recent]").count(), 0)
        self.assertIn("Queries you run show here", page.inner_text("#modalRoot .sql-recent"))

        # Run a query over one table: recent list, Copy CSV, and Use as SQL step turn on.
        query = 'SELECT region, revenue FROM "summarize_by_region" ORDER BY revenue DESC LIMIT 2;'
        page.fill("#sqlEditorInput", query)
        with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST") as run_info:
            page.click("#sqlRunBtn")
        self.assertEqual(run_info.value.status, 200)
        page.wait_for_selector("#sqlResult .diff-table tbody tr")
        self.assertEqual(page.locator("#modalRoot [data-sql-recent]").count(), 1)
        self.assertIn("RECENT", page.inner_text("#modalRoot .sql-recent"))
        self.assertIn("summarize_by_region", page.locator("#modalRoot [data-sql-recent='0']").inner_text())

        # Copy CSV copies the header row and the shown rows.
        page.click("#modalRoot #sqlCopyCsvBtn")
        page.wait_for_function("() => document.querySelector('#toastRoot')?.innerText.includes('Copied 2 rows as CSV.')")
        copied = page.evaluate("() => navigator.clipboard.readText()")
        lines = copied.split("\r\n")
        self.assertEqual(lines[0], "region,revenue")
        self.assertTrue(lines[1].startswith("West,"))
        self.assertTrue(lines[2].startswith("East,"))
        self.assertEqual(lines[3], "")
        self.assertEqual(len(lines), 4)

        # Use as SQL step is on and explains the table and the step it follows.
        self.assertIsNone(page.get_attribute("#modalRoot #sqlUseStepBtn", "disabled"))
        hint = page.inner_text("#modalRoot #sqlUseStepHint")
        self.assertIn("Summarize by region", hint)
        self.assertIn("summarize_by_region", hint)
        self.assertIn("input", hint)

        # Two tables: Use as SQL step stays off with a clear reason.
        page.fill(
            "#sqlEditorInput",
            'SELECT r.region FROM "load_regions_csv" r JOIN "load_orders_csv" o ON o.region = r.region LIMIT 1;',
        )
        with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST"):
            page.click("#sqlRunBtn")
        page.wait_for_function("() => document.querySelector('#sqlUseStepHint')?.innerText.includes('reads 2 tables')")
        self.assertIsNotNone(page.get_attribute("#modalRoot #sqlUseStepBtn", "disabled"))
        self.assertEqual(page.locator("#modalRoot [data-sql-recent]").count(), 2)

        # A query with no table: Use as SQL step stays off too.
        page.fill("#sqlEditorInput", "SELECT 1 AS n;")
        with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST"):
            page.click("#sqlRunBtn")
        page.wait_for_function(
            "() => document.querySelector('#sqlUseStepHint')?.innerText.includes('works when the query reads one table') && !document.querySelector('#sqlUseStepHint')?.innerText.includes('reads 2')"
        )
        self.assertIsNotNone(page.get_attribute("#modalRoot #sqlUseStepBtn", "disabled"))
        self.assertEqual(page.locator("#modalRoot [data-sql-recent]").count(), 3)
        self.assertIn("SELECT 1 AS n;", page.locator("#modalRoot [data-sql-recent='0']").inner_text())

        # Click a recent query to put it back in the editor.
        page.locator("#modalRoot [data-sql-recent='2']").click()
        self.assertEqual(page.input_value("#sqlEditorInput"), query)

        # Recent queries survive closing the editor and reloading the app.
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")
        self.assertEqual(page.evaluate("() => JSON.parse(localStorage.getItem('pymorph:sql-recent') || '[]').length"), 3)
        page.reload(wait_until="load")
        page.wait_for_selector(".step-link")
        with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST"):
            page.click("#sqlBtn")
        page.wait_for_selector("#modalRoot [data-sql-table]")
        self.assertEqual(page.locator("#modalRoot [data-sql-recent]").count(), 3)
        page.locator("#modalRoot [data-sql-recent='2']").click()
        self.assertEqual(page.input_value("#sqlEditorInput"), query)

        # Run the one-table query and add it as a SQL step.
        with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST"):
            page.click("#sqlRunBtn")
        page.wait_for_selector("#modalRoot #sqlUseStepBtn:not([disabled])")
        page.wait_for_function("() => document.querySelector('#sqlUseStepHint')?.innerText.includes('Summarize by region')")
        page.click("#modalRoot #sqlUseStepBtn")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")
        page.wait_for_function(
            "() => { const steps = state.project.steps; const index = steps.findIndex((item) => item.type === 'sql'); return index > 0 && steps.length === 9 && state.selectedId === steps[index].id; }"
        )
        added = page.evaluate(
            """() => {
                const steps = state.project.steps;
                const index = steps.findIndex((item) => item.type === 'sql');
                return { name: steps[index].name, query: steps[index].config.query, prev: steps[index - 1].name };
            }"""
        )
        self.assertEqual(added["prev"], "Summarize by region")
        self.assertEqual(added["name"], "SQL query")
        self.assertEqual(added["query"], "SELECT region, revenue FROM input ORDER BY revenue DESC LIMIT 2;")
        self.assertEqual(page.input_value("#sqlQuery"), added["query"])
        self.assertIn("Added the SQL step", page.inner_text("#toastRoot"))
        # The new step previews its rows: the two top regions in revenue order.
        page.wait_for_function("() => document.querySelector('#previewBody')?.innerText.includes('West')")
        preview_text = page.inner_text("#previewBody")
        self.assertIn("East", preview_text)
        self.assertLess(preview_text.find("West"), preview_text.find("East"))

    def test_remove_saved_catalog_table_and_version_ui(self):
        page = self.page

        # Save the summary table twice so it has two versions.
        with page.expect_response(lambda r: "/api/catalog" in r.url and r.request.method == "POST"):
            page.click("#catalogBtn")
        page.wait_for_selector("#modalRoot .catalog-item")
        for expected in ("v1", "v2"):
            page.locator("#modalRoot .catalog-item", has_text="Summarize by region").click()
            with page.expect_response(lambda r: "/api/catalog/save" in r.url and r.request.method == "POST"):
                page.click("#catalogSaveBtn")
            page.wait_for_function(
                "(text) => document.querySelector('#modalRoot .catalog-item-saved')?.innerText.includes(text)", arg=expected
            )
            page.wait_for_selector("#modalRoot .catalog-item-saved.is-selected")
            page.wait_for_selector("#modalRoot #catalogSavedVersion")
        self.assertEqual(page.locator("#modalRoot .catalog-item-saved").count(), 1)
        self.assertEqual(page.input_value("#modalRoot #catalogSavedVersion"), "2")
        self.assertIn("Version 2 of 2", page.inner_text("#modalRoot .catalog-main"))

        # Escape on the confirm keeps everything.
        page.click("#modalRoot #catalogDeleteVersionBtn")
        page.wait_for_selector("#modalRoot #confirmOk")
        confirm_text = page.inner_text("#modalRoot .modal-sm")
        self.assertIn("Remove version 2?", confirm_text)
        self.assertIn("summarize_by_region", confirm_text)
        self.assertIn("Parquet copy", confirm_text)
        self.assertIn("other saved copy stays", confirm_text)
        page.keyboard.press("Escape")
        page.wait_for_selector("#modalRoot .catalog-modal")
        page.wait_for_selector("#modalRoot .catalog-item-saved")
        self.assertEqual(page.locator("#modalRoot #catalogSavedVersion option").count(), 2)

        # Cancel on the confirm keeps everything too.
        page.click("#modalRoot #catalogDeleteVersionBtn")
        page.wait_for_selector("#modalRoot #confirmCancel")
        page.click("#modalRoot #confirmCancel")
        page.wait_for_selector("#modalRoot .catalog-modal")
        page.wait_for_selector("#modalRoot .catalog-item-saved")
        self.assertEqual(page.locator("#modalRoot #catalogSavedVersion option").count(), 2)
        self.assertIn("v2", page.inner_text("#modalRoot .catalog-item-saved"))

        # Confirm removes version 2 and keeps version 1.
        page.click("#modalRoot #catalogDeleteVersionBtn")
        page.wait_for_selector("#modalRoot #confirmOk")
        self.assertEqual(page.inner_text("#modalRoot #confirmOk"), "Remove version")
        with page.expect_response(lambda r: "/api/catalog/delete" in r.url and r.request.method == "POST") as del_info:
            page.click("#modalRoot #confirmOk")
        self.assertEqual(del_info.value.status, 200)
        page.wait_for_selector("#modalRoot .catalog-modal")
        page.wait_for_function("() => document.querySelector('#modalRoot .catalog-item-saved')?.innerText.includes('v1')")
        page.wait_for_selector("#modalRoot #catalogSavedVersion")
        self.assertEqual(page.locator("#modalRoot #catalogSavedVersion option").count(), 1)
        self.assertEqual(page.input_value("#modalRoot #catalogSavedVersion"), "1")
        self.assertIn("Version 1 of 1", page.inner_text("#modalRoot .catalog-main"))
        self.assertIn("Removed version 2 of summarize_by_region.", page.inner_text("#modalRoot .catalog-modal"))
        self.assertEqual(page.locator("#modalRoot #catalogDeleteVersionBtn").count(), 0)
        self.assertEqual(page.locator("#modalRoot #catalogDeleteTableBtn").count(), 1)

        # Remove the whole saved table with a confirm.
        page.click("#modalRoot #catalogDeleteTableBtn")
        page.wait_for_selector("#modalRoot #confirmOk")
        table_confirm = page.inner_text("#modalRoot .modal-sm")
        self.assertIn("Remove saved table?", table_confirm)
        self.assertIn("1 saved copy", table_confirm)
        self.assertIn("Live step tables stay", table_confirm)
        with page.expect_response(lambda r: "/api/catalog/delete" in r.url and r.request.method == "POST") as table_info:
            page.click("#modalRoot #confirmOk")
        self.assertEqual(table_info.value.status, 200)
        page.wait_for_selector("#modalRoot .catalog-modal")
        page.wait_for_function("() => document.querySelectorAll('#modalRoot .catalog-item-saved').length === 0")
        modal_text = page.inner_text("#modalRoot .catalog-modal")
        self.assertIn("Removed the saved table summarize_by_region and 1 saved copy.", modal_text)
        self.assertEqual(page.locator("#modalRoot .catalog-item").count(), 8)
        self.assertIn("No saved tables yet", page.inner_text("#modalRoot .catalog-side"))
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")

    def test_saved_catalog_tables_and_versions_ui(self):
        page = self.page

        # Open the catalog: no saved tables yet.
        with page.expect_response(lambda r: "/api/catalog" in r.url and r.request.method == "POST"):
            page.click("#catalogBtn")
        page.wait_for_selector("#modalRoot .catalog-item")
        self.assertEqual(page.locator("#modalRoot .catalog-item-saved").count(), 0)
        self.assertIn("No saved tables yet", page.inner_text("#modalRoot .catalog-side"))

        # Select the summary table and save it to the catalog.
        page.locator("#modalRoot .catalog-item", has_text="Summarize by region").click()
        page.wait_for_function("() => document.querySelector('#modalRoot .catalog-detail h4')?.textContent?.includes('Summarize by region')")
        self.assertIsNone(page.get_attribute("#modalRoot #catalogSaveBtn", "disabled"))
        with page.expect_response(lambda r: "/api/catalog/save" in r.url and r.request.method == "POST") as save_info:
            page.click("#catalogSaveBtn")
        self.assertEqual(save_info.value.status, 200)
        page.wait_for_selector("#modalRoot .catalog-item-saved.is-selected")
        page.wait_for_selector("#modalRoot #catalogSavedVersion")
        self.assertEqual(page.locator("#modalRoot .catalog-item-saved").count(), 1)
        saved_text = page.inner_text("#modalRoot .catalog-item-saved")
        self.assertIn("Summarize by region", saved_text)
        self.assertIn("summarize_by_region", saved_text)
        self.assertIn("v1", saved_text)
        self.assertIn("Saved summarize_by_region as version 1.", page.inner_text("#modalRoot .catalog-modal"))
        detail = page.inner_text("#modalRoot .catalog-main")
        self.assertIn("Saved table", detail)
        self.assertIn("Version 1 of 1", detail)
        self.assertIn("Step: Summarize by region", detail)
        self.assertIn("West", detail)
        self.assertEqual(page.locator("#modalRoot #catalogSavedVersion option").count(), 1)
        self.assertEqual(page.input_value("#modalRoot #catalogSavedVersion"), "1")

        # Save the live table again: a second version is kept and both are listed.
        page.locator("#modalRoot .catalog-item", has_text="Summarize by region").click()
        with page.expect_response(lambda r: "/api/catalog/save" in r.url and r.request.method == "POST"):
            page.click("#catalogSaveBtn")
        page.wait_for_function("() => document.querySelector('#modalRoot .catalog-item-saved')?.innerText.includes('v2')")
        page.wait_for_selector("#modalRoot .catalog-item-saved.is-selected")
        page.wait_for_selector("#modalRoot #catalogSavedVersion")
        self.assertEqual(page.locator("#modalRoot #catalogSavedVersion option").count(), 2)
        self.assertEqual(page.input_value("#modalRoot #catalogSavedVersion"), "2")
        options = page.locator("#modalRoot #catalogSavedVersion option").all_inner_texts()
        self.assertTrue(options[0].startswith("Version 2 (latest)"))
        self.assertTrue(options[1].startswith("Version 1"))
        self.assertIn("Version 2 of 2", page.inner_text("#modalRoot .catalog-main"))
        self.assertIn("All 4 rows", page.inner_text("#modalRoot .catalog-main"))

        # Switch to the first version and check its own details.
        page.select_option("#modalRoot #catalogSavedVersion", "1")
        page.wait_for_function("() => document.querySelector('#modalRoot .catalog-main')?.innerText.includes('Version 1 of 2')")
        self.assertIn("All 4 rows", page.inner_text("#modalRoot .catalog-main"))
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")

        # Reload the app: the saved table and its versions are still in the catalog.
        page.reload(wait_until="load")
        page.wait_for_selector(".step-link")
        page.wait_for_selector("#previewBody .data-table, #previewBody .preview-banner")
        with page.expect_response(lambda r: "/api/catalog" in r.url and r.request.method == "POST"):
            page.click("#catalogBtn")
        page.wait_for_selector("#modalRoot .catalog-item-saved")
        self.assertEqual(page.locator("#modalRoot .catalog-item-saved").count(), 1)
        page.locator("#modalRoot .catalog-item-saved", has_text="summarize_by_region").click()
        page.wait_for_selector("#modalRoot #catalogSavedVersion")
        self.assertEqual(page.locator("#modalRoot #catalogSavedVersion option").count(), 2)
        self.assertIn("Version 2 of 2", page.inner_text("#modalRoot .catalog-main"))
        self.assertIn("All 4 rows", page.inner_text("#modalRoot .catalog-main"))
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")

        # Save a SQL result to the catalog with a name.
        with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST"):
            page.click("#sqlBtn")
        page.wait_for_selector("#modalRoot [data-sql-table]")
        page.fill("#sqlEditorInput", 'SELECT region, revenue FROM "sort_by_revenue" ORDER BY revenue DESC LIMIT 2;')
        with page.expect_response(lambda r: "/api/sql" in r.url and r.request.method == "POST"):
            page.click("#sqlRunBtn")
        page.wait_for_selector("#sqlResult .diff-table tbody tr")
        self.assertEqual(page.input_value("#modalRoot #sqlSaveName"), "query_result")
        page.fill("#modalRoot #sqlSaveName", "Top regions")
        with page.expect_response(lambda r: "/api/catalog/save" in r.url and r.request.method == "POST") as sql_save:
            page.click("#modalRoot #sqlSaveBtn")
        self.assertEqual(sql_save.value.status, 200)
        page.wait_for_function("() => document.querySelector('#sqlResult')?.innerText.includes('top_regions')")
        sql_result_text = page.inner_text("#sqlResult")
        self.assertIn("version 1", sql_result_text)
        self.assertEqual(page.input_value("#modalRoot #sqlSaveName"), "Top regions")
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")

        # The SQL result now shows as a saved table in the catalog too.
        with page.expect_response(lambda r: "/api/catalog" in r.url and r.request.method == "POST"):
            page.click("#catalogBtn")
        page.wait_for_selector("#modalRoot .catalog-item-saved")
        self.assertEqual(page.locator("#modalRoot .catalog-item-saved").count(), 2)
        page.locator("#modalRoot .catalog-item-saved", has_text="Top regions").click()
        page.wait_for_function("() => document.querySelector('#modalRoot .catalog-main')?.innerText.includes('top_regions')")
        saved_detail = page.inner_text("#modalRoot .catalog-main")
        self.assertIn("SELECT region, revenue FROM", saved_detail)
        self.assertIn("West", saved_detail)
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")

    def test_accessibility_modal_focus_contrast_and_css(self):
        page = self.page

        def field_issues(root_selector: str):
            return page.evaluate(
                """(rootSelector) => {
                    const root = document.querySelector(rootSelector) || document.body;
                    const visible = (el) => {
                        if (!el.getClientRects || !el.getClientRects().length) return false;
                        const style = getComputedStyle(el);
                        return style.visibility !== 'hidden' && style.display !== 'none';
                    };
                    const issues = [];
                    for (const btn of root.querySelectorAll('button, [role="button"]')) {
                        if (btn.disabled || !visible(btn)) continue;
                        const name = (btn.getAttribute('aria-label') || btn.getAttribute('aria-labelledby') || btn.getAttribute('title') || btn.innerText || btn.textContent || '').trim();
                        if (!name) issues.push('button without name: ' + btn.outerHTML.slice(0, 140));
                    }
                    for (const el of root.querySelectorAll('input, select, textarea')) {
                        const type = String(el.getAttribute('type') || '').toLowerCase();
                        if (type === 'hidden' || el.hidden || !visible(el)) continue;
                        const labelledBy = el.getAttribute('aria-labelledby');
                        const byId = el.id ? document.querySelector('label[for="' + (window.CSS && CSS.escape ? CSS.escape(el.id) : el.id) + '"]') : null;
                        const ok = el.getAttribute('aria-label') || labelledBy || (labelledBy && document.getElementById(labelledBy)) || el.getAttribute('title') || el.closest('label') || byId;
                        if (!ok) issues.push('field without label: ' + el.outerHTML.slice(0, 140));
                    }
                    return issues;
                }""",
                root_selector,
            )

        def dialog_attr_issues():
            return page.evaluate(
                """() => {
                    const dialog = document.querySelector('#modalRoot .modal');
                    if (!dialog) return ['no modal dialog'];
                    const issues = [];
                    if (dialog.getAttribute('role') !== 'dialog') issues.push('modal role is not dialog');
                    if (dialog.getAttribute('aria-modal') !== 'true') issues.push('modal is not aria-modal');
                    if (!(dialog.getAttribute('aria-label') || dialog.getAttribute('aria-labelledby'))) issues.push('modal has no accessible name');
                    return issues;
                }"""
            )

        def assert_focus_trapped():
            inside = page.evaluate(
                """() => {
                    const modal = document.querySelector('#modalRoot .modal');
                    if (!modal) return false;
                    return modal.contains(document.activeElement);
                }"""
            )
            self.assertTrue(inside, "Focus left the modal")
            for _ in range(28):
                page.keyboard.press("Tab")
                self.assertTrue(
                    page.evaluate(
                        "() => !!document.querySelector('#modalRoot .modal') && document.querySelector('#modalRoot .modal').contains(document.activeElement)"
                    ),
                    "Tab moved focus outside the modal",
                )
            for _ in range(4):
                page.keyboard.press("Shift+Tab")
                self.assertTrue(
                    page.evaluate(
                        "() => !!document.querySelector('#modalRoot .modal') && document.querySelector('#modalRoot .modal').contains(document.activeElement)"
                    ),
                    "Shift+Tab moved focus outside the modal",
                )

        # Main workspace.
        self.assertEqual(field_issues("#app"), [], "Main workspace accessibility issues")
        self.assertEqual(
            page.get_attribute("#flowZoomValue", "aria-live"), "polite"
        )

        # History modal on a saved project.
        self.open_saved_copy("projects/ui_followup_a11y.pymorph", "A11y Test")
        page.click("#historyBtn")
        page.wait_for_selector("#histScheduleSave")
        self.wait_modal_open()
        self.assertEqual(dialog_attr_issues(), [])
        self.assertEqual(field_issues("#modalRoot .modal"), [], "History modal accessibility issues")
        self.page.wait_for_timeout(100)
        page.locator("#scheduleMode").focus()
        assert_focus_trapped()
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")
        self.assertEqual(page.evaluate("() => document.activeElement?.id || ''"), "historyBtn")

        # Dashboard modal.
        page.click("#dashboardBtn")
        page.wait_for_selector("#dashboardRefresh")
        page.wait_for_function("() => !document.querySelector('#modalRoot .field-hint')?.textContent?.includes('Loading')")
        self.assertEqual(dialog_attr_issues(), [])
        self.assertEqual(field_issues("#modalRoot .modal"), [], "Dashboard modal accessibility issues")
        self.page.wait_for_timeout(100)
        page.locator("#dashboardRefresh").focus()
        assert_focus_trapped()
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")
        self.assertEqual(page.evaluate("() => document.activeElement?.id || ''"), "dashboardBtn")

        # Secrets modal.
        page.click("#secretsBtn")
        page.wait_for_selector("#secretName")
        self.assertEqual(dialog_attr_issues(), [])
        self.assertEqual(field_issues("#modalRoot .modal"), [], "Secrets modal accessibility issues")
        page.locator("#secretsBtn").focus()
        page.locator("#secretName").focus()
        assert_focus_trapped()
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")
        self.assertEqual(page.evaluate("() => document.activeElement?.id || ''"), "secretsBtn")

        # Add step modal.
        page.click("#sidebarAddBtn")
        page.wait_for_selector("#modalRoot [data-type='plugin']")
        self.assertEqual(dialog_attr_issues(), [])
        self.assertEqual(field_issues("#modalRoot .modal"), [], "Add step modal accessibility issues")
        assert_focus_trapped()
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")
        self.assertEqual(page.evaluate("() => document.activeElement?.id || ''"), "sidebarAddBtn")

        # Project overview and its export bundle modal.
        page.click("#projectOverviewBtn")
        page.wait_for_selector("#exportBundleBtn")
        page.wait_for_selector("#backupsSection .backup-row, #backupsList .field-hint")
        self.assertEqual(field_issues("#app"), [], "Project overview accessibility issues")
        page.click("#exportBundleBtn")
        page.wait_for_selector("#bundleExportConfirm")
        self.assertEqual(dialog_attr_issues(), [])
        self.assertEqual(field_issues("#modalRoot .modal"), [], "Export bundle modal accessibility issues")
        assert_focus_trapped()
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")
        self.assertEqual(page.evaluate("() => document.activeElement?.id || ''"), "exportBundleBtn")

        # Backup compare modal (needs a backup: save twice with a change).
        page.wait_for_selector("#exportBundleBtn")
        page.fill("#projectNameInput", "A11y Test B")
        with page.expect_response(lambda r: "/api/project/save" in r.url and r.request.method == "POST"):
            page.click("#saveBtn")
        page.wait_for_timeout(200)
        page.click("#projectOverviewBtn")
        page.wait_for_selector("#backupsSection .compare-backup-btn")
        with page.expect_response(lambda r: "/api/backups/compare" in r.url and r.request.method == "POST"):
            page.locator("#backupsSection .compare-backup-btn").first.click()
        page.wait_for_function("() => document.querySelector('#modalRoot .modal')?.innerText.includes('Compare backup') && !document.querySelector('#modalRoot .loading-pane')")
        self.assertEqual(dialog_attr_issues(), [])
        self.assertEqual(field_issues("#modalRoot .modal"), [], "Compare backup modal accessibility issues")
        page.locator("#modalRoot .modal .modal-foot .btn-primary").focus()
        assert_focus_trapped()
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")
        self.assertNotEqual(page.evaluate("() => document.activeElement === document.body"), True)

        # High contrast toggle: visual change, aria-pressed, persistence across reload.
        page.evaluate("() => localStorage.removeItem('pymorph:contrast')")
        page.click("#contrastBtn")
        page.wait_for_function("() => document.body.classList.contains('high-contrast')")
        self.assertEqual(page.get_attribute("#contrastBtn", "aria-pressed"), "true")
        sidebar_bg = page.eval_on_selector(".sidebar", "el => getComputedStyle(el).backgroundColor")
        self.assertEqual(sidebar_bg, "rgb(0, 0, 0)")
        page.reload(wait_until="load")
        page.wait_for_selector(".step-link")
        self.assertTrue(page.evaluate("() => document.body.classList.contains('high-contrast')"))
        self.assertEqual(page.get_attribute("#contrastBtn", "aria-pressed"), "true")
        page.click("#contrastBtn")
        page.wait_for_function("() => !document.body.classList.contains('high-contrast')")
        self.assertEqual(page.get_attribute("#contrastBtn", "aria-pressed"), "false")

        # CSS accessibility rules exist.
        css = page.evaluate("() => fetch('/static/app.css').then((response) => response.text())")
        self.assertIn("prefers-reduced-motion", css)
        self.assertIn(":focus-visible", css)
        self.assertIn("high-contrast", css)


if __name__ == "__main__":
    unittest.main()
