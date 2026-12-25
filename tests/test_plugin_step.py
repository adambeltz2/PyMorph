"""Tests for the Plugin step and its Python plugin loader."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from pymorph.projects import DEFAULT_STEP_NAMES
from pymorph.runner import run_project
from pymorph.steps import STEP_TYPES
from pymorph.table import StepError, Table
from tests.support import run_step


def run_plugin_step(table: Table, config: dict, base_dir: str) -> Table:
    return run_step("plugin", table, config, step_id="plug", base_dir=base_dir)


class PluginTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        self.table = Table(["id", "name"], [[1, "Ann"], [2, "Bob"]])

    def tearDown(self):
        self._tmp.cleanup()

    def write_plugin(self, text: str, name: str = "plug.py", folder: str = "") -> Path:
        target = self.root / folder / name if folder else self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return target


class PluginRegistrationTests(unittest.TestCase):
    def test_plugin_type_is_registered(self):
        self.assertIn("plugin", STEP_TYPES)
        self.assertEqual(DEFAULT_STEP_NAMES["plugin"], "Plugin step")
        from pymorph import steps as steps_module

        self.assertIn("plugin", steps_module._EXECUTORS)
        self.assertTrue(callable(steps_module._EXECUTORS["plugin"]))


class PluginResultTests(PluginTestCase):
    def test_table_dict_and_pair_return_shapes(self):
        self.write_plugin(
            "from pymorph.table import Table\n"
            "def transform(table, params):\n"
            "    return Table(table.columns + ['tag'], [list(row) + [params.get('tag', 'x')] for row in table.rows])\n"
        )
        out = run_plugin_step(self.table, {"path": "plug.py", "params": {"tag": "VIP"}}, str(self.root))
        self.assertEqual(out.columns, ["id", "name", "tag"])
        self.assertEqual(out.rows, [[1, "Ann", "VIP"], [2, "Bob", "VIP"]])

        self.write_plugin(
            "def transform(table, params):\n"
            "    return {'columns': ['name'], 'rows': [['only']]}\n",
            name="dict_plugin.py",
        )
        out = run_plugin_step(self.table, {"path": "dict_plugin.py"}, str(self.root))
        self.assertEqual((out.columns, out.rows), (["name"], [["only"]]))

        self.write_plugin(
            "def transform(table, params):\n"
            "    return (['id', 'double'], [[row[0], row[0] * 2] for row in table.rows])\n",
            name="pair_plugin.py",
        )
        out = run_plugin_step(self.table, {"path": "pair_plugin.py"}, str(self.root))
        self.assertEqual(out.columns, ["id", "double"])
        self.assertEqual(out.rows, [[1, 2], [2, 4]])

    def test_plugin_gets_a_copy_and_does_not_change_the_previous_table(self):
        self.write_plugin(
            "def transform(table, params):\n"
            "    table.columns.append('extra')\n"
            "    table.rows[0][0] = 999\n"
            "    return {'columns': ['id', 'name'], 'rows': [list(row) for row in table.rows]}\n"
        )
        out = run_plugin_step(self.table, {"path": "plug.py"}, str(self.root))
        self.assertEqual(out.rows, [[999, "Ann"], [2, "Bob"]])
        self.assertEqual(self.table.columns, ["id", "name"])
        self.assertEqual(self.table.rows, [[1, "Ann"], [2, "Bob"]])

    def test_params_are_text_values_and_custom_function_names(self):
        self.write_plugin(
            "def clean(table, params):\n"
            "    text = f\"{params['tag']}|{params['n']}|{params['b']}|{params['z']!r}|{params['f']}|{float(params['f'])}\"\n"
            "    return {'columns': ['value'], 'rows': [[text]]}\n",
            name="clean.py",
        )
        out = run_plugin_step(
            self.table,
            {
                "path": "clean.py",
                "function": "clean",
                "params": {" tag ": "x", "n": 5, "b": True, "z": None, "f": "1.5"},
            },
            str(self.root),
        )
        self.assertEqual(out.rows, [["x|5|True|''|1.5|1.5"]])
        self.write_plugin("def transform(table, params):\n    return {'columns': ['p'], 'rows': [[len(params)]]}\n", name="defaults.py")
        out = run_plugin_step(self.table, {"path": "defaults.py"}, str(self.root))
        self.assertEqual(out.rows, [[0]])
        out = run_plugin_step(self.table, {"path": "defaults.py", "function": "  ", "params": None}, str(self.root))
        self.assertEqual(out.rows, [[0]])

    def test_empty_result_is_allowed(self):
        self.write_plugin("def transform(table, params):\n    return {'columns': [], 'rows': []}\n")
        out = run_plugin_step(self.table, {"path": "plug.py"}, str(self.root))
        self.assertEqual((out.columns, out.rows), ([], []))

    def test_invalid_return_shapes(self):
        cases = [
            ("return None", "return a Table, a dict with columns and rows, or a \\(columns, rows\\) pair"),
            ("return {'columns': ['a']}", "needs 'columns' and 'rows'"),
            ("return {'rows': [[1]]}", "needs 'columns' and 'rows'"),
            ("return ('a', 'b', 'c')", "return a Table, a dict with columns and rows"),
            ("return ['a']", "return a Table, a dict with columns and rows"),
            ("return 'abc'", "return a Table, a dict with columns and rows"),
            ("return {'columns': 'ab', 'rows': []}", "columns must be a list of names"),
            ("return {'columns': [1], 'rows': []}", "column names must be non-empty text"),
            ("return {'columns': [''], 'rows': []}", "column names must be non-empty text"),
            ("return {'columns': ['a'], 'rows': 'nope'}", "rows must be a list of rows"),
            ("return {'columns': ['a'], 'rows': [5]}", "row 1 is not a list of cells"),
            ("return {'columns': ['a', 'b'], 'rows': [['a']]}", "row 1 has 1 cell, but there are 2 columns"),
            ("return {'columns': ['a'], 'rows': [['a', 'b']]}", "row 1 has 2 cells, but there is 1 column"),
        ]
        for body, message in cases:
            with self.subTest(body=body):
                self.write_plugin(f"def transform(table, params):\n    {body}\n")
                with self.assertRaisesRegex(StepError, message):
                    run_plugin_step(self.table, {"path": "plug.py"}, str(self.root))

    def test_runtime_errors_are_wrapped_with_the_file_name(self):
        self.write_plugin("def transform(table, params):\n    raise ValueError('boom')\n", name="boom.py")
        with self.assertRaises(StepError) as caught:
            run_plugin_step(self.table, {"path": "boom.py"}, str(self.root))
        text = str(caught.exception)
        self.assertTrue(text.startswith("Plugin step failed: boom.py:"), text)
        self.assertIn("ValueError: boom", text)

        self.write_plugin(
            "from pymorph.table import StepError\n"
            "def transform(table, params):\n"
            "    raise StepError('bad data')\n",
            name="raises.py",
        )
        with self.assertRaisesRegex(StepError, "Plugin step failed: raises.py: bad data"):
            run_plugin_step(self.table, {"path": "raises.py"}, str(self.root))

        self.write_plugin("raise RuntimeError('import problem')\n", name="import_bad.py")
        with self.assertRaisesRegex(StepError, "Plugin step failed: import_bad.py: import problem"):
            run_plugin_step(self.table, {"path": "import_bad.py"}, str(self.root))

        self.write_plugin("def transform(table, params)\n    return None\n", name="syntax.py")
        with self.assertRaisesRegex(StepError, "Plugin step failed: syntax.py:"):
            run_plugin_step(self.table, {"path": "syntax.py"}, str(self.root))

    def test_missing_or_non_callable_function(self):
        self.write_plugin("def other(table, params):\n    return {'columns': [], 'rows': []}\n")
        with self.assertRaisesRegex(StepError, "Plugin file 'plug.py' has no function named 'transform'\\."):
            run_plugin_step(self.table, {"path": "plug.py"}, str(self.root))
        with self.assertRaisesRegex(StepError, "Plugin file 'plug.py' has no function named 'clean'\\."):
            run_plugin_step(self.table, {"path": "plug.py", "function": "clean"}, str(self.root))
        self.write_plugin("transform = 5\n", name="not_callable.py")
        with self.assertRaisesRegex(StepError, "has no function named 'transform'"):
            run_plugin_step(self.table, {"path": "not_callable.py"}, str(self.root))

    def test_plugin_reloads_after_the_file_changes(self):
        self.write_plugin("def transform(table, params):\n    return {'columns': ['v'], 'rows': [['v1']]}\n")
        self.assertEqual(run_plugin_step(self.table, {"path": "plug.py"}, str(self.root)).rows, [["v1"]])
        self.write_plugin(
            "# second version of the plugin\n"
            "def transform(table, params):\n"
            "    return {'columns': ['v'], 'rows': [['v2']]}\n"
        )
        self.assertEqual(run_plugin_step(self.table, {"path": "plug.py"}, str(self.root)).rows, [["v2"]])


class PluginResolutionTests(PluginTestCase):
    def test_path_errors(self):
        self.write_plugin("def transform(table, params):\n    return {'columns': [], 'rows': []}\n")
        (self.root / "note.txt").write_text("not a plugin", encoding="utf-8")
        (self.root / "folder.py").mkdir()
        outside_dir = tempfile.TemporaryDirectory()
        self.addCleanup(outside_dir.cleanup)
        outside = Path(outside_dir.name).resolve() / "outside.py"
        outside.write_text("def transform(table, params):\n    return {'columns': [], 'rows': []}\n", encoding="utf-8")

        cases = [
            ({"path": ""}, "Choose a Python plugin file \\(.py\\)\\."),
            ({}, "Choose a Python plugin file \\(.py\\)\\."),
            ({"path": "  "}, "Choose a Python plugin file \\(.py\\)\\."),
            ({"path": "missing.py"}, "Plugin file was not found: missing.py"),
            ({"path": "note.txt"}, "Plugin file 'note.txt' must be a .py Python file"),
            ({"path": "missing.txt"}, "Plugin file 'missing.txt' must be a .py Python file"),
            ({"path": "folder.py"}, "Plugin path 'folder.py' is a folder. Choose a .py file."),
            ({"path": str(outside)}, "must be inside the project folder"),
        ]
        for config, message in cases:
            with self.subTest(config=config):
                with self.assertRaisesRegex(StepError, message):
                    run_plugin_step(self.table, config, str(self.root))

        # A relative path that points outside the project folder is rejected too.
        project = self.root / "project"
        project.mkdir()
        parent_plugin = self.root / "outside.py"
        parent_plugin.write_text("def transform(table, params):\n    return {'columns': [], 'rows': []}\n", encoding="utf-8")
        with self.assertRaisesRegex(StepError, "must be inside the project folder"):
            run_plugin_step(self.table, {"path": "../outside.py"}, str(project))

    def test_relative_absolute_and_subfolder_paths(self):
        self.write_plugin(
            "def transform(table, params):\n    return {'columns': ['ok'], 'rows': [[1]]}\n",
            name="tool.py",
            folder="plugins",
        )
        for config in (
            {"path": "plugins/tool.py"},
            {"path": str(self.root / "plugins" / "tool.py")},
            {"path": "./plugins/../plugins/tool.py"},
        ):
            with self.subTest(config=config):
                self.assertEqual(run_plugin_step(self.table, config, str(self.root)).rows, [[1]])

    def test_invalid_params(self):
        self.write_plugin("def transform(table, params):\n    return {'columns': [], 'rows': []}\n")
        cases = [
            ({"params": "tag=x"}, "Plugin params must be an object of NAME: VALUE pairs"),
            ({"params": ["tag"]}, "Plugin params must be an object of NAME: VALUE pairs"),
            ({"params": {"": "x"}}, "Plugin param names cannot be empty"),
            ({"params": {"tag": {"nested": 1}}}, "Plugin param 'tag' must be a text value"),
            ({"params": {"tag": ["a"]}}, "Plugin param 'tag' must be a text value"),
        ]
        for extra, message in cases:
            with self.subTest(extra=extra):
                with self.assertRaisesRegex(StepError, message):
                    run_plugin_step(self.table, {"path": "plug.py", **extra}, str(self.root))


class PluginProjectTests(PluginTestCase):
    def write_data(self):
        (self.root / "data.csv").write_text("id,name\n1,Ann\n2,Bob\n", encoding="utf-8")

    def test_plugin_step_previews_and_exports_in_a_project(self):
        self.write_data()
        self.write_plugin(
            "def transform(table, params):\n"
            "    tag = params.get('tag', 'x')\n"
            "    return {'columns': table.columns + ['tag'], 'rows': [list(row) + [tag] for row in table.rows]}\n"
        )
        project = {
            "name": "Plugin flow",
            "steps": [
                {"id": "src", "type": "source", "name": "Load data", "config": {"path": "data.csv", "format": "csv"}},
                {"id": "tag", "type": "plugin", "config": {"path": "plug.py", "params": {"tag": "VIP"}}},
                {"id": "exp", "type": "export", "name": "Export", "config": {"path": "out/data.csv", "format": "csv"}},
            ],
        }
        preview = run_project(project, str(self.root), execute_exports=False)
        self.assertTrue(preview["ok"], [item.get("error") for item in preview["results"]])
        step = preview["results"][1]
        self.assertEqual(step["name"], "Plugin step")
        self.assertEqual(step["type"], "plugin")
        self.assertEqual(step["columns"], ["id", "name", "tag"])
        self.assertEqual(step["rows"], [[1, "Ann", "VIP"], [2, "Bob", "VIP"]])
        self.assertFalse(step["exported"])
        self.assertFalse((self.root / "out").exists())

        run = run_project(project, str(self.root), execute_exports=True)
        self.assertTrue(run["ok"], [item.get("error") for item in run["results"]])
        lines = (self.root / "out" / "data.csv").read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(lines, ["id,name,tag", "1,Ann,VIP", "2,Bob,VIP"])

    def test_plugin_errors_skip_later_steps(self):
        self.write_data()
        self.write_plugin("def transform(table, params):\n    raise ValueError('no good')\n")
        project = {
            "name": "Broken plugin",
            "steps": [
                {"id": "src", "type": "source", "name": "Load data", "config": {"path": "data.csv", "format": "csv"}},
                {"id": "plug", "type": "plugin", "name": "Broken plugin", "config": {"path": "plug.py"}},
                {"id": "exp", "type": "export", "name": "Export", "config": {"path": "out/data.csv", "format": "csv"}},
            ],
        }
        result = run_project(project, str(self.root), execute_exports=True)
        self.assertFalse(result["ok"])
        self.assertEqual(result["results"][1]["status"], "error")
        self.assertTrue(result["results"][1]["error"].startswith("Plugin step failed: plug.py:"))
        self.assertIn("ValueError: no good", result["results"][1]["error"])
        self.assertEqual(result["results"][2]["status"], "error")
        self.assertIn("Skipped because 'Broken plugin' has an error.", result["results"][2]["error"])
        self.assertFalse((self.root / "out" / "data.csv").exists())

    def test_project_file_keeps_plugin_settings(self):
        from pymorph.projects import normalize_project

        project = normalize_project(
            {
                "name": "Plugin saved",
                "steps": [
                    {"id": "plug", "type": "plugin", "config": {"path": "plugins/clean.py", "function": "clean", "params": {"tag": "x"}}}
                ],
            }
        )
        self.assertEqual(project["steps"][0]["name"], "Plugin step")
        self.assertEqual(project["steps"][0]["config"]["path"], "plugins/clean.py")
        self.assertEqual(project["steps"][0]["config"]["function"], "clean")


if __name__ == "__main__":
    unittest.main()
