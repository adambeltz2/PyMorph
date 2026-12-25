"""Regression tests for PyMorph Studio.

Run the whole suite with ``pymorph test`` or ``python app.py test``.

The golden demo snapshot catches unexpected changes in engine output. After an
intended change to results, update the snapshot once with:

    PYMORPH_UPDATE_GOLDEN=1 python -m unittest tests.test_regression
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from pymorph import steps as steps_module
from pymorph.projects import DEFAULT_STEP_NAMES, load_project_file
from pymorph.runner import run_project
from pymorph.server import create_server
from pymorph.steps import STEP_TYPES
from tests.support import ROOT

GOLDEN_PATH = ROOT / "tests" / "golden" / "demo_preview.json"
PRIMARY_STEP_KEYS = (
    "id",
    "index",
    "name",
    "type",
    "status",
    "error",
    "warnings",
    "columns",
    "rows",
    "row_count",
    "col_count",
    "will_export",
    "exported",
)


def demo_snapshot() -> dict:
    """Run a clean copy of the demo project and return a stable snapshot."""
    with tempfile.TemporaryDirectory() as folder:
        examples = Path(folder) / "examples"
        shutil.copytree(
            ROOT / "examples",
            examples,
            ignore=shutil.ignore_patterns("*.pymorph.bak", "__pycache__", "exports", ".pymorph_state.json"),
        )
        demo = examples / "regional_sales.pymorph"
        project = load_project_file(str(demo))
        preview = run_project(project, str(examples), execute_exports=False, preview_limit=250, project_path=str(demo))
        preview_steps = [{key: item[key] for key in PRIMARY_STEP_KEYS} for item in preview["results"]]
        run = run_project(project, str(examples), execute_exports=True, preview_limit=250, project_path=str(demo))
        export_file = examples / "exports" / "region_summary.csv"
        return {
            "preview": {
                "ok": preview["ok"],
                "step_count": preview["step_count"],
                "ok_count": preview["ok_count"],
                "error_count": preview["error_count"],
                "steps": preview_steps,
            },
            "run": {
                "ok": run["ok"],
                "exported": run["exported"],
                "export_text": export_file.read_text(encoding="utf-8-sig").replace("\r\n", "\n"),
            },
        }


class GoldenDemoTests(unittest.TestCase):
    def test_demo_matches_golden_snapshot(self):
        current = demo_snapshot()
        if os.environ.get("PYMORPH_UPDATE_GOLDEN") == "1":
            GOLDEN_PATH.parent.mkdir(parents=True, exist_ok=True)
            GOLDEN_PATH.write_text(json.dumps(current, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            self.skipTest("Golden snapshot was updated.")
        self.assertTrue(GOLDEN_PATH.is_file(), "The golden demo snapshot is missing. Run PYMORPH_UPDATE_GOLDEN=1 python -m unittest tests.test_regression once.")
        golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
        self.assertEqual(current["preview"], golden["preview"], "Demo preview output changed. If the change is intended, update tests/golden/demo_preview.json.")
        self.assertEqual(current["run"], golden["run"], "Demo Run exports changed. If the change is intended, update tests/golden/demo_preview.json.")


class PlatformGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
        cls.html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
        cls.tutorial = (ROOT / "tutorial" / "PyMorph-Studio-Tutorial.md").read_text(encoding="utf-8")

    @staticmethod
    def _between(text: str, start: str, end: str) -> str:
        begin = text.index(start) + len(start)
        return text[begin:text.index(end, begin)]

    def test_engine_step_registry_is_complete(self):
        self.assertEqual(len(STEP_TYPES), len(set(STEP_TYPES)), "STEP_TYPES has duplicates")
        self.assertEqual(set(STEP_TYPES), set(DEFAULT_STEP_NAMES), "DEFAULT_STEP_NAMES and STEP_TYPES differ")
        self.assertEqual(set(STEP_TYPES), set(steps_module._EXECUTORS), "Every step type needs an executor in _EXECUTORS")
        for step_type, executor in steps_module._EXECUTORS.items():
            self.assertTrue(callable(executor), f"{step_type} executor is not callable")
        for step_type in STEP_TYPES:
            self.assertTrue(DEFAULT_STEP_NAMES[step_type].strip(), f"{step_type} has no default name")

    def test_frontend_knows_every_step_type(self):
        meta_block = self._between(self.js, "const TYPE_META = {", "const ADD_ORDER = [")
        meta_keys = set(re.findall(r"^  ([a-z_0-9]+): \{ label:", meta_block, re.M))
        renderer_keys = set(re.findall(r"^STEP_RENDERERS\.([a-z_0-9]+) = \{", self.js, re.M))
        base_block = self._between(self.js, "const STEP_BASE_NAMES = {", "};")
        base_keys = set(re.findall(r"\b([a-z_0-9]+): '", base_block))
        order_block = self._between(self.js, "const ADD_ORDER = [", "];")
        order_types = set(re.findall(r"'([a-z_0-9]+)'", order_block))
        engine_types = set(STEP_TYPES)
        self.assertEqual(meta_keys, engine_types, "TYPE_META in static/app.js does not match engine step types")
        self.assertEqual(renderer_keys, engine_types, "STEP_RENDERERS must have a renderer for every engine step type")
        self.assertEqual(base_keys, engine_types, "STEP_BASE_NAMES must have a name for every engine step type")
        self.assertEqual(order_types, engine_types, "ADD_ORDER must list every engine step type exactly once")

    def test_icons_exist_for_all_step_types(self):
        meta_block = self._between(self.js, "const TYPE_META = {", "const ADD_ORDER = [")
        icons_block = self._between(self.js, "const ICONS = {", "};")
        icon_keys = set(re.findall(r"^  ([A-Za-z]+): '", icons_block, re.M))
        used_icons = set(re.findall(r"icon: '([A-Za-z]+)'", meta_block))
        self.assertTrue(used_icons, "No step icons found in TYPE_META")
        self.assertEqual(used_icons - icon_keys, set(), "TYPE_META uses an icon that is not in ICONS")

    def test_new_feature_ui_hooks_exist(self):
        self.assertIn('id="historyBtn"', self.html)
        self.assertIn('id="sidebarPasteBtn"', self.html)
        self.assertIn('id="runBtn"', self.html)
        for marker in (
            "function openRunParamsModal",
            "function openHistoryModal",
            "function refreshHistoryModal",
            "function historyEntryHtml",
            "function saveScheduleFromModal",
            "function sendTestAlertFromModal",
            "id=\"scheduleTestAlert\"",
            "function incrementalFieldsHtml",
            "function bindIncrementalFields",
            "function copySelectedStep",
            "function pasteStep",
            "function reorderStep",
            "function clearDropMarks",
            "function updateClipboardUI",
            "data-action=\"copy-step\"",
            "data-action=\"add-check-rule\"",
            "data-action=\"add-param\"",
            "data-param-index",
            "draggable=\"true\"",
            "project_path: state.path || null",
        ):
            self.assertIn(marker, self.js, f"Missing UI hook in static/app.js: {marker}")

    def test_tutorial_covers_new_features(self):
        for phrase in (
            "Project parameters",
            "Check data",
            "Run history",
            "Schedule",
            "Incremental",
            "Split column",
            "Merge columns",
            "Format dates",
            "Top N rows",
            "pymorph test",
            "regression",
            "Tutorial 01",
            "Tutorial 07",
            "Tutorial-Projects.md",
            "Install PyMorph Studio on Windows, macOS, and Linux",
        ):
            self.assertIn(phrase.lower(), self.tutorial.lower(), f"The tutorial does not mention {phrase}")


class EndpointSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._data = tempfile.TemporaryDirectory()
        cls._old_data = os.environ.get("PYMORPH_DATA_DIR")
        cls._old_interval = os.environ.get("PYMORPH_SCHEDULER_INTERVAL")
        os.environ["PYMORPH_DATA_DIR"] = cls._data.name
        os.environ["PYMORPH_SCHEDULER_INTERVAL"] = "3600"
        cls.server = create_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(timeout=5)
        cls.server.server_close()
        for key, old in (("PYMORPH_DATA_DIR", cls._old_data), ("PYMORPH_SCHEDULER_INTERVAL", cls._old_interval)):
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old
        cls._data.cleanup()

    def request(self, method: str, path: str, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read().decode("utf-8"))

    def test_health_state_preview_and_routes(self):
        status, health = self.request("GET", "/api/health")
        self.assertEqual((status, health["ok"]), (200, True))
        status, state = self.request("GET", "/api/state")
        self.assertEqual(status, 200)
        self.assertTrue(state["results"]["ok"])
        self.assertEqual(len(state["project"]["steps"]), 8)
        self.assertEqual(state["project"]["params"], [])
        self.assertEqual(state["path"], "examples/regional_sales.pymorph")
        self.assertEqual([item["type"] for item in state["step_types"]], list(DEFAULT_STEP_NAMES))

        for step_type in ("split", "merge", "date", "top_n", "check"):
            self.assertIn(step_type, [item["type"] for item in state["step_types"]])

        status, preview = self.request(
            "POST",
            "/api/preview",
            {"project": state["project"], "project_dir": state["project_dir"], "preview_limit": 3},
        )
        self.assertEqual(status, 200)
        self.assertTrue(preview["ok"])
        self.assertEqual(preview["step_count"], 8)
        self.assertEqual(preview["executed_exports"], False)

        with urllib.request.urlopen(self.base + "/", timeout=15) as response:
            html = response.read().decode("utf-8")
        self.assertIn("/static/app.js", html)
        status, missing = self.request("GET", "/api/unknown-route")
        self.assertEqual(status, 404)
        status, error = self.request("POST", "/api/preview", {"project": "not-an-object"})
        self.assertEqual(status, 400)
        self.assertIn("project object", error["error"])


if __name__ == "__main__":
    unittest.main()
