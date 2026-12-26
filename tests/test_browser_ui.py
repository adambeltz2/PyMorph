"""Browser smoke tests with Playwright.

These tests start a temporary copy of PyMorph Studio and drive the real pages.
They skip with a clear message when Playwright or Chromium is not installed.

Install the tools with:
    python -m pip install playwright
    python -m playwright install chromium
"""

from __future__ import annotations

import json
import time
import unittest
from pathlib import Path

from tests.support import AppServer

try:
    from playwright.sync_api import sync_playwright
except Exception:  # pragma: no cover - optional dependency
    sync_playwright = None


class BrowserUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if sync_playwright is None:
            raise unittest.SkipTest(
                "Playwright is not installed. Run: python -m pip install playwright && python -m playwright install chromium"
            )
        try:
            cls.app = AppServer().start()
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
        try:
            self.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=self.base)
        except Exception:
            pass
        self.page = self.context.new_page()
        self.page.set_default_timeout(12000)
        self.page_errors: list[str] = []
        self.page.on("pageerror", lambda error: self.page_errors.append(str(error)))
        self.page.goto(self.base + "/", wait_until="load")
        self.page.wait_for_selector(".step-link")
        self.page.wait_for_selector("#previewBody .data-table, #previewBody .preview-banner")

    def tearDown(self):
        try:
            self.context.close()
        finally:
            self.assertEqual(self.page_errors, [], f"Uncaught page errors: {self.page_errors}")

    # -- helpers ---------------------------------------------------------

    def select_sidebar_step(self, name: str):
        self.page.locator(".step-link", has_text=name).first.click()
        self.page.wait_for_timeout(150)

    def wait_text(self, selector: str, text: str, timeout: int = 12000):
        self.page.wait_for_function(
            "(args) => { const el = document.querySelector(args.selector); return !!el && (el.textContent || '').includes(args.text); }",
            arg={"selector": selector, "text": text},
            timeout=timeout,
        )

    def close_modal(self):
        self.page.locator("#modalRoot [data-action='modal-close']").first.click()
        self.page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")

    def choose_template(self, template_id: str):
        self.page.click("#newBtn")
        self.page.wait_for_selector("#modalRoot [data-template]")
        self.page.click(f"#modalRoot [data-template='{template_id}']")
        self.page.wait_for_timeout(250)
        if self.page.locator("#confirmOk").count() and self.page.locator("#confirmOk").is_visible():
            self.page.click("#confirmOk")
        self.page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")

    def open_project_via_api(self, relative_path: str):
        self.page.evaluate(
            """async (path) => {
                const data = await postJson('/api/project/open', { path });
                adoptState(data, { selectDefault: true });
            }""",
            relative_path,
        )
        self.page.wait_for_selector(".step-link")
        self.page.wait_for_timeout(200)

    # -- tests -----------------------------------------------------------

    def test_help_modal_shows_project_instructions_tutorial_and_changelog(self):
        self.page.click("#helpBtn")
        self.page.wait_for_selector("#helpContent")
        self.wait_text("#helpContent", "project instructions")
        self.page.click("#helpTabTutorial")
        self.wait_text("#helpContent", "Install PyMorph Studio")
        self.page.click("#helpTabProjects")
        self.wait_text("#helpContent", "Tutorial projects")
        self.page.click("#helpTabChanges")
        self.wait_text("#helpContent", "0.5.0")
        self.assertIn("0.5.0", self.page.inner_text("#helpVersion"))
        self.close_modal()

    def test_step_search_disable_duplicate_notes_and_groups(self):
        page = self.page
        self.assertEqual(page.locator(".step-link").count(), 8)

        page.fill("#stepSearch", "filter")
        page.wait_for_function("() => document.querySelectorAll('.step-link').length < 8")
        page.fill("#stepSearch", "zzzz-nothing")
        page.wait_for_selector("#stepSearchEmpty:not([hidden])")
        page.fill("#stepSearch", "")
        page.wait_for_function("() => document.querySelectorAll('.step-link').length === 8")

        self.select_sidebar_step("Keep paid orders")
        page.click("#stepEnabledToggle")
        page.wait_for_function("() => document.querySelector('.flow-card.is-disabled') !== null")
        self.assertIn("Step is off", page.inner_text("#stepEnabledLabel"))
        page.click("#stepEnabledToggle")
        page.wait_for_function("() => document.querySelector('.flow-card.is-disabled') === null")
        self.assertIn("Step is on", page.inner_text("#stepEnabledLabel"))

        self.select_sidebar_step("Calculate revenue")
        before = page.locator(".step-link").count()
        page.click("#duplicateStepBtn")
        page.wait_for_function("(count) => document.querySelectorAll('.step-link').length === count + 1", arg=before)
        page.click("#undoBtn")
        page.wait_for_function("(count) => document.querySelectorAll('.step-link').length === count", arg=before)

        page.click("#addNoteBtn")
        page.wait_for_selector("#flowNotes .flow-note textarea")
        note = page.locator("#flowNotes .flow-note textarea").first
        note.fill("Check the West total")
        self.assertEqual(note.input_value(), "Check the West total")

        page.click("#projectOverviewBtn")
        page.wait_for_selector("#addGroupBtn")
        page.click("#addGroupBtn")
        page.wait_for_selector("#groupName")
        page.fill("#groupName", "Load steps")
        page.select_option("#groupFrom", index=0)
        page.select_option("#groupTo", index=2)
        page.click("#saveGroupBtn")
        page.wait_for_selector(".step-group")
        self.assertIn("load steps", page.inner_text(".step-group").lower())
        page.click(".step-group .group-toggle")
        page.wait_for_selector(".step-group-hidden")
        self.assertIn("3 steps hidden", page.inner_text(".step-group-hidden"))
        page.click(".step-group .group-toggle")
        page.wait_for_function("() => document.querySelector('.step-group-hidden') === null")

    def test_preview_tools_compare_export_and_failing_rows(self):
        page = self.page
        self.select_sidebar_step("Keep paid orders")
        page.wait_for_selector("#previewBody .data-table")

        header = page.locator("#previewBody th.sortable").filter(has_text="order_id").first
        header.click()
        page.wait_for_selector("#previewBody .sort-arrow")
        self.assertEqual(page.inner_text("#previewBody .sort-arrow").strip(), "▲")
        asc_values = page.eval_on_selector_all("#previewBody td[data-action='select-cell'][data-col='0']", "els => els.map(el => el.textContent.trim())")
        self.assertEqual(asc_values, sorted(asc_values))
        header.click()
        page.wait_for_function("() => document.querySelector('#previewBody .sort-arrow')?.textContent.includes('▼')")
        desc_values = page.eval_on_selector_all("#previewBody td[data-action='select-cell'][data-col='0']", "els => els.map(el => el.textContent.trim())")
        self.assertEqual(desc_values, sorted(desc_values, reverse=True))
        header.click()
        page.wait_for_function("() => !document.querySelector('#previewBody .sort-arrow')")

        page.click("#previewBody td[data-action='select-cell'][data-row='1'][data-col='0']")
        page.click("#previewBody td[data-action='select-cell'][data-row='2'][data-col='1']", modifiers=["Shift"])
        self.assertEqual(page.locator("#previewBody td.is-selected").count(), 4)
        self.assertFalse(page.is_disabled("#copyCellsBtn"))
        page.click("#copyCellsBtn")
        self.wait_text("#toastRoot", "Copied")

        with page.expect_download() as download_info:
            page.click("#exportPreviewBtn")
        download = download_info.value
        self.assertTrue(download.suggested_filename.startswith("preview-"), download.suggested_filename)
        self.assertTrue(download.suggested_filename.endswith(".csv"))
        content = Path(download.path()).read_text(encoding="utf-8-sig")
        self.assertIn("order_id", content.splitlines()[0])
        self.assertGreater(len(content.splitlines()), 1)

        page.click("#compareStepBtn")
        page.wait_for_selector("#diffResult .diff-summary")
        diff_text = page.inner_text("#diffResult")
        self.assertIn("Rows before", diff_text)
        self.assertIn("Rows removed", diff_text)
        self.assertIn("Keep paid orders", page.inner_text("#modalRoot"))
        self.close_modal()

        # Make Tutorial 08's check fail with duplicate regions to see failing rows.
        page.evaluate(
            """async () => {
                const data = await postJson('/api/project/open', { path: 'examples/tutorials/08_text_dates_ranking.pymorph' });
                const check = data.project.steps.find((step) => step.type === 'check');
                check.config.checks = [{ type: 'unique', columns: ['region'] }];
                adoptState(data, { selectDefault: false });
                selectStep(check.id);
                await executeRun(false);
            }"""
        )
        page.wait_for_selector("#previewBody tr.is-failing")
        self.wait_text("#previewBody", "Failing row(s):")
        self.assertGreaterEqual(page.locator("#previewBody tr.is-failing").count(), 1)

    def test_templates_expression_help_and_run_guard(self):
        page = self.page
        self.choose_template("sales_summary")
        page.wait_for_function("() => document.querySelectorAll('.step-link').length === 5")
        page.wait_for_selector("#previewBody .data-table tbody tr")
        page.wait_for_function("() => document.querySelectorAll('#previewBody .data-table tbody tr').length === 4")

        self.select_sidebar_step("Add revenue")
        page.wait_for_selector("#deriveExpression")
        self.wait_text("#exprStatus", "Expression is valid.")
        page.fill("#deriveExpression", "round([units] * 2")
        page.wait_for_function(
            "() => document.querySelector('#exprStatus')?.classList.contains('error') === true"
        )
        self.assertIn("never closed", page.inner_text("#exprStatus"))
        page.fill("#deriveExpression", "")
        page.type("#deriveExpression", "[uni")
        page.wait_for_selector("#exprSuggest .expr-suggest-btn")
        page.click("#exprSuggest .expr-suggest-btn")
        self.assertIn("[units]", page.input_value("#deriveExpression"))

        self.choose_template("blank")
        page.wait_for_function("() => document.querySelectorAll('.step-link').length === 0")
        page.click("#sidebarAddBtn")
        page.wait_for_selector("#modalRoot [data-type='filter']")
        page.click("#modalRoot [data-type='filter']")
        page.wait_for_selector("#previewBody .error-message")
        page.click("#runBtn")
        page.wait_for_selector("#confirmOk")
        self.assertIn("Steps with errors", page.inner_text("#modalRoot"))
        self.assertIn("Run anyway", page.inner_text("#confirmOk"))
        page.click("#confirmCancel")
        page.wait_for_function("() => !document.querySelector('#modalRoot .modal-backdrop')")

    def test_run_progress_appears_while_run_is_pending(self):
        page = self.page
        self.choose_template("sales_summary")
        page.wait_for_selector("#previewBody .data-table tbody tr")

        def slow_run(route):
            time.sleep(0.8)
            route.continue_()

        page.route("**/api/run", slow_run)
        page.click("#runBtn")
        page.wait_for_selector("#runProgress:not([hidden])")
        self.assertIn("Running", page.inner_text("#runProgressText"))
        page.wait_for_function("() => document.querySelector('#runProgress')?.hidden === true", timeout=15000)
        page.wait_for_timeout(300)
        page.unroute("**/api/run")

    def test_schedule_modal_shows_parameters_webhook_and_missed_policy(self):
        page = self.page
        self.open_project_via_api("examples/tutorials/03_parameters_and_pivot.pymorph")
        page.click("#historyBtn")
        page.wait_for_selector("#histScheduleSave")
        page.wait_for_selector("input[data-schedule-param='region']")
        self.assertEqual(page.input_value("input[data-schedule-param='region']"), "West")
        self.assertEqual(page.input_value("input[data-schedule-param='min_units']"), "1")
        self.assertTrue(page.locator("#scheduleWebhook").is_visible())
        options = page.eval_on_selector_all("#scheduleMissedPolicy option", "els => els.map(el => el.value)")
        self.assertEqual(options, ["skip", "run_once"])

        page.fill("input[data-schedule-param='region']", "East")
        page.fill("#scheduleWebhook", "https://example.test/hook")
        page.select_option("#scheduleMissedPolicy", "skip")
        with page.expect_response(lambda response: "/api/schedule" in response.url and response.request.method == "POST") as response_info:
            page.click("#histScheduleSave")
        response = response_info.value
        payload = json.loads(response.request.post_data or "{}")
        self.assertEqual(payload.get("params"), {"region": "East", "min_units": "1"})
        self.assertEqual(payload.get("alert_webhook"), "https://example.test/hook")
        self.assertEqual(payload.get("missed_policy"), "skip")
        self.assertEqual(response.status, 200)
        self.assertEqual(response.json().get("params", {}).get("region"), "East")

    def test_draft_restore_and_backup_restore(self):
        page = self.page
        page.fill("#projectNameInput", "Draft test name")
        page.wait_for_timeout(1000)
        page.reload(wait_until="load")
        page.wait_for_selector(".step-link")
        page.wait_for_selector("#draftBanner:not([hidden])")
        self.assertIn("Unsaved draft", page.inner_text("#draftBanner"))
        page.click("#restoreDraftBtn")
        page.wait_for_function("() => document.querySelector('#projectNameInput')?.value === 'Draft test name'")

        # Start a clean saved copy in projects/ so backups can be created and restored.
        page.evaluate(
            """async () => {
                const initial = await api('/api/state');
                const saved = await postJson('/api/project/save', { project: initial.project, path: 'projects/ui_backup_test.pymorph' });
                const opened = await postJson('/api/project/open', { path: saved.path });
                adoptState(opened, { selectDefault: false });
            }"""
        )
        page.wait_for_function("() => document.querySelector('#projectNameInput')?.value.includes('Regional')")
        page.evaluate("() => { clearDraft(); }")
        page.fill("#projectNameInput", "Backup A")
        with page.expect_response(lambda response: "/api/project/save" in response.url):
            page.click("#saveBtn")
        page.fill("#projectNameInput", "Backup B")
        with page.expect_response(lambda response: "/api/project/save" in response.url):
            page.click("#saveBtn")
        page.wait_for_timeout(300)
        page.click("#projectOverviewBtn")
        page.wait_for_selector("#backupsSection .restore-backup-btn")
        self.assertIn("backups", page.inner_text("#backupsSection").lower())
        page.locator("#backupsSection .restore-backup-btn").first.click()
        page.wait_for_selector("#confirmOk")
        with page.expect_response(lambda response: "/api/backups/restore" in response.url):
            page.click("#confirmOk")
        page.wait_for_function("() => document.querySelector('#projectNameInput')?.value === 'Backup A'")
        self.wait_text("#toastRoot", "Backup restored")


if __name__ == "__main__":
    unittest.main()
