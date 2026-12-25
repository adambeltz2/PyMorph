"""Tests for project parameters: ${name} values in settings, CLI, and API."""

from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from pymorph.cli import main as cli_main
from pymorph.history import load_runs
from pymorph.params import apply_params, clean_params, parse_param_overrides, resolve_param_values
from pymorph.projects import normalize_project, save_project_file
from pymorph.runner import run_project
from pymorph.server import create_server
from pymorph.table import ProjectError

SALES_CSV = "region,amount\nWest,10\nEast,20\nWest,5\n"


def make_param_project() -> dict:
    return {
        "name": "Param flow",
        "params": [
            {"name": "input", "default": "sales.csv", "description": "Source file"},
            {"name": "region", "default": "", "description": "Region to keep"},
            {"name": "out", "default": "out/result", "description": "Export name"},
        ],
        "connections": [],
        "api_connections": [],
        "steps": [
            {"id": "load", "type": "source", "name": "Load sales", "config": {"path": "${input}", "format": "csv"}},
            {
                "id": "keep",
                "type": "filter",
                "name": "Filter region",
                "config": {
                    "match": "all",
                    "case_sensitive": False,
                    "conditions": [{"column": "region", "op": "eq", "value": "${region}"}],
                },
            },
            {"id": "exp", "type": "export", "name": "Export result", "config": {"path": "${out}.csv", "format": "csv", "delimiter": ","}},
        ],
    }


class ParamsUnitTests(unittest.TestCase):
    def test_clean_params(self):
        cleaned = clean_params([{"name": " region ", "default": "West", "description": " Pick one "}, {"name": "limit"}])
        self.assertEqual(cleaned, [
            {"name": "region", "default": "West", "description": "Pick one"},
            {"name": "limit", "default": "", "description": ""},
        ])
        self.assertEqual(clean_params(None), [])
        for bad, message in [
            ("nope", "must be a list"),
            ([{"default": "x"}], "has no name"),
            ([{"name": "1bad"}], "can use only letters"),
            ([{"name": "a-b"}], "can use only letters"),
            ([{"name": "x"}, {"name": "x"}], "used more than once"),
        ]:
            with self.assertRaisesRegex(ProjectError, message):
                clean_params(bad)
        with self.assertRaisesRegex(ProjectError, "at most 50"):
            clean_params([{"name": f"p{i}"} for i in range(51)])

    def test_normalize_project_adds_and_checks_params(self):
        project = normalize_project({"name": "P", "steps": [], "params": [{"name": "region", "default": "West"}]})
        self.assertEqual(project["params"], [{"name": "region", "default": "West", "description": ""}])
        old = normalize_project({"name": "Old", "steps": []})
        self.assertEqual(old["params"], [])
        with self.assertRaisesRegex(ProjectError, "letters, numbers"):
            normalize_project({"name": "Bad", "steps": [], "params": [{"name": "bad name"}]})

    def test_parse_param_overrides(self):
        self.assertEqual(parse_param_overrides(None), {})
        self.assertEqual(parse_param_overrides({"region": "East", "n": 2}), {"region": "East", "n": "2"})
        self.assertEqual(parse_param_overrides(["region=East", "sql=a=b c"]), {"region": "East", "sql": "a=b c"})
        with self.assertRaisesRegex(ProjectError, "NAME=VALUE"):
            parse_param_overrides(["region"])
        with self.assertRaisesRegex(ProjectError, "letters, numbers"):
            parse_param_overrides(["1bad=x"])

    def test_resolve_param_values(self):
        project = {"params": [{"name": "region", "default": "West"}, {"name": "minimum", "default": ""}]}
        with self.assertRaisesRegex(ProjectError, "Parameter 'minimum' has no value"):
            resolve_param_values(project)
        with self.assertRaisesRegex(ProjectError, "Parameter 'minimum' has no value"):
            resolve_param_values(project, {"minimum": ""})
        self.assertEqual(resolve_param_values(project, {"minimum": "5"}), {"region": "West", "minimum": "5"})
        with self.assertRaisesRegex(ProjectError, "Unknown parameter 'nope'"):
            resolve_param_values(project, {"nope": "1", "minimum": "5"})

    def test_substitution_replaces_only_defined_params(self):
        project = {
            "name": "P",
            "params": [{"name": "region", "default": "West"}, {"name": "table", "default": "orders"}],
            "connections": [{"name": "db", "counter": "${table}"}],
            "api_connections": [{"name": "api", "base_url": "https://example.test/${region}"}],
            "steps": [
                {
                    "id": "s1",
                    "type": "source",
                    "name": "Load",
                    "config": {
                        "path": "${region}/${table}.csv",
                        "query": "SELECT * FROM ${table} WHERE note = '${HOME}' AND x = '${table}'",
                        "list": ["${region}", 5],
                    },
                }
            ],
        }
        original = json.dumps(project, sort_keys=True)
        updated, values = apply_params(project, {"region": "East"})
        self.assertEqual(values, {"region": "East", "table": "orders"})
        config = updated["steps"][0]["config"]
        self.assertEqual(config["path"], "East/orders.csv")
        self.assertEqual(config["query"], "SELECT * FROM orders WHERE note = '${HOME}' AND x = 'orders'")
        self.assertEqual(config["list"], ["East", 5])
        self.assertEqual(updated["connections"][0]["counter"], "orders")
        self.assertEqual(updated["api_connections"][0]["base_url"], "https://example.test/East")
        self.assertEqual(json.dumps(project, sort_keys=True), original)

    def test_project_without_params_is_unchanged(self):
        project = {"name": "P", "steps": [{"id": "s", "type": "source", "name": "Load", "config": {"path": "${ENV}.csv"}}]}
        updated, values = apply_params(project, None)
        self.assertIs(updated, project)
        self.assertEqual(values, {})


class ParamsRunTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        (self.tmp / "sales.csv").write_text(SALES_CSV, encoding="utf-8")
        self._env = os.environ.get("PYMORPH_DATA_DIR")
        os.environ["PYMORPH_DATA_DIR"] = str(self.tmp / "data")

    def tearDown(self):
        if self._env is None:
            os.environ.pop("PYMORPH_DATA_DIR", None)
        else:
            os.environ["PYMORPH_DATA_DIR"] = self._env
        self._tmp.cleanup()

    def test_params_work_in_filter_paths_and_export(self):
        project = make_param_project()
        preview = run_project(project, str(self.tmp), execute_exports=False, params={"region": "West"})
        self.assertTrue(preview["ok"], preview)
        self.assertEqual(preview["results"][1]["row_count"], 2)
        self.assertEqual([row[0] for row in preview["results"][1]["rows"]], ["West", "West"])
        self.assertFalse((self.tmp / "out").exists())

        run = run_project(project, str(self.tmp), execute_exports=True, params={"region": "East", "out": "east_only"})
        self.assertTrue(run["ok"], run)
        self.assertEqual(run["exported"], [{"step_id": "exp", "path": "east_only.csv", "rows": 1}])
        lines = (self.tmp / "east_only.csv").read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(lines, ["region,amount", "East,20"])

        with self.assertRaisesRegex(ProjectError, "Parameter 'region' has no value"):
            run_project(project, str(self.tmp), execute_exports=False)
        self.assertFalse((self.tmp / "out").exists())

    def test_cli_param_option_and_history(self):
        project = normalize_project(make_param_project())
        _saved, path = save_project_file(project, str(self.tmp / "flow.pymorph"))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli_main(["run", path, "--param", "region=West", "--param", "out=cli_out"])
        self.assertEqual(code, 0, err.getvalue())
        self.assertIn("OK", out.getvalue())
        lines = (self.tmp / "cli_out.csv").read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(lines, ["region,amount", "West,10", "West,5"])
        history = load_runs(path)
        self.assertEqual(history["total"], 1)
        entry = history["entries"][0]
        self.assertTrue(entry["ok"])
        self.assertEqual(entry["trigger"], "cli")
        self.assertEqual(entry["params"], {"region": "West", "out": "cli_out"})

        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = cli_main([path, "--no-history"])
        self.assertEqual(code, 2)
        self.assertIn("Parameter 'region' has no value", err.getvalue())
        self.assertEqual(load_runs(path)["total"], 1)

        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = cli_main([path, "--param", "region=West", "--param", "nope=1"])
        self.assertEqual(code, 2)
        self.assertIn("Unknown parameter 'nope'", err.getvalue())


class ParamsServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._data = tempfile.TemporaryDirectory()
        cls._old_data = os.environ.get("PYMORPH_DATA_DIR")
        os.environ["PYMORPH_DATA_DIR"] = cls._data.name
        os.environ["PYMORPH_SCHEDULER_INTERVAL"] = "3600"
        cls.server = create_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)
        if cls._old_data is None:
            os.environ.pop("PYMORPH_DATA_DIR", None)
        else:
            os.environ["PYMORPH_DATA_DIR"] = cls._old_data
        os.environ.pop("PYMORPH_SCHEDULER_INTERVAL", None)
        cls._data.cleanup()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        (self.tmp / "sales.csv").write_text(SALES_CSV, encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def request(self, method, path, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read().decode("utf-8"))

    def test_preview_run_params_and_history(self):
        project = normalize_project(make_param_project())
        saved, path = save_project_file(project, str(self.tmp / "flow.pymorph"))
        base = {"project": saved, "project_dir": str(self.tmp), "project_path": path, "preview_limit": 50}

        status, payload = self.request("POST", "/api/preview", {**base, "params": {"region": "West"}})
        self.assertEqual(status, 200, payload)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["results"][1]["row_count"], 2)
        self.assertEqual(self.request("GET", "/api/history?project_path=" + urllib.parse.quote(path))[1]["total"], 0)

        status, payload = self.request("POST", "/api/run", base)
        self.assertEqual(status, 400)
        self.assertIn("Parameter 'region' has no value", payload["error"])
        history = self.request("GET", "/api/history?project_path=" + urllib.parse.quote(path))[1]
        self.assertEqual(history["total"], 1)
        self.assertFalse(history["entries"][0]["ok"])
        self.assertIn("Parameter 'region' has no value", history["entries"][0]["error"])

        status, payload = self.request("POST", "/api/run", {**base, "params": {"region": "East", "out": "from_api"}})
        self.assertEqual(status, 200, payload)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["exported"][0]["path"], "from_api.csv")
        self.assertTrue((self.tmp / "from_api.csv").is_file())
        history = self.request("GET", "/api/history?project_path=" + urllib.parse.quote(path))[1]
        self.assertEqual(history["total"], 2)
        entry = history["entries"][0]
        self.assertTrue(entry["ok"])
        self.assertEqual(entry["trigger"], "run")
        self.assertEqual(entry["params"], {"region": "East", "out": "from_api"})
        self.assertEqual(entry["exported"][0]["path"], "from_api.csv")


if __name__ == "__main__":
    unittest.main()
