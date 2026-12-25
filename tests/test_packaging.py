"""Tests for packaging: pyproject, launcher, start scripts, and the self-test helper."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pymorph
from pymorph import launcher, selftest
from pymorph import server as server_module
from tests.support import ROOT

try:
    import tomllib
except ImportError:  # Python 3.10
    try:
        import tomli as tomllib
    except ImportError:
        tomllib = None


class PackagingTests(unittest.TestCase):
    def test_pyproject_defines_command_and_assets(self):
        if tomllib is None:
            self.skipTest("tomllib (Python 3.11+) or tomli is needed to read pyproject.toml")
        data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        project = data["project"]
        self.assertEqual(project["name"], "pymorph-studio")
        self.assertEqual(project["version"], pymorph.__version__)
        self.assertEqual(project["scripts"]["pymorph"], "pymorph.launcher:main")
        self.assertIn("pgserver>=0.1.4", " ".join(project["optional-dependencies"]["test"]))
        package = data["tool"]["setuptools"]
        self.assertEqual(package["packages"], ["pymorph"])
        data_files = package["data-files"]
        static_files = data_files["share/pymorph/static"]
        for name in ("static/index.html", "static/app.js", "static/app.css", "static/favicon.svg"):
            self.assertIn(name, static_files)
        self.assertIn("examples/regional_sales.pymorph", data_files["share/pymorph/examples"])
        self.assertIn("examples/data/*", data_files["share/pymorph/examples/data"])
        tutorial_files = data_files["share/pymorph/examples/tutorials"]
        self.assertIn("examples/tutorials/*.pymorph", tutorial_files)
        self.assertIn("examples/tutorials/mock_api.py", tutorial_files)
        self.assertIn("examples/tutorials/data/*", data_files["share/pymorph/examples/tutorials/data"])
        self.assertIn("tutorial/*.md", data_files["share/pymorph/tutorial"])
        checked_patterns = (
            data_files["share/pymorph/examples/data"]
            + data_files["share/pymorph/examples"]
            + tutorial_files
            + data_files["share/pymorph/examples/tutorials/data"]
            + data_files["share/pymorph/tutorial"]
        )
        for pattern in checked_patterns:
            matches = list(ROOT.glob(pattern))
            self.assertTrue(matches, f"No files match {pattern}")
        self.assertEqual(len(list(ROOT.glob("examples/tutorials/*.pymorph"))), 8)
        self.assertIn("CHANGELOG.md", data_files["share/pymorph"])
        for extra in ("mysql", "sqlserver", "cloud", "browser", "build"):
            self.assertIn(extra, project["optional-dependencies"])

    def test_launcher_help_and_version(self):
        out = []
        with mock.patch("builtins.print", side_effect=lambda *args, **kwargs: out.append(" ".join(str(a) for a in args))):
            self.assertEqual(launcher.main(["--help"]), 0)
            self.assertEqual(launcher.main(["--version"]), 0)
        text = "\n".join(out)
        self.assertIn("pymorph run PROJECT", text)
        self.assertIn("pymorph test", text)
        self.assertIn(pymorph.__version__, text)

    def test_launcher_dispatches_run_and_test(self):
        calls = []
        with mock.patch("pymorph.cli.main", side_effect=lambda argv: calls.append(("run", list(argv))) or 7):
            self.assertEqual(launcher.main(["run", "flow.pymorph", "--param", "a=b"]), 7)
        with mock.patch("pymorph.selftest.main", side_effect=lambda argv: calls.append(("test", list(argv))) or 3):
            self.assertEqual(launcher.main(["test", "-v"]), 3)
        self.assertEqual(calls, [("run", ["flow.pymorph", "--param", "a=b"]), ("test", ["-v"])])

    def test_app_wrapper_and_module_entry_points(self):
        env = dict(os.environ, PYMORPH_DATA_DIR=str(Path(tempfile.gettempdir()) / "pymorph-packaging-test"))
        version = subprocess.run([sys.executable, str(ROOT / "app.py"), "--version"], cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(version.returncode, 0, version.stderr)
        self.assertIn(f"PyMorph Studio {pymorph.__version__}", version.stdout)
        help_test = subprocess.run([sys.executable, str(ROOT / "app.py"), "test", "--help"], cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(help_test.returncode, 0, help_test.stderr)
        self.assertIn("regression", help_test.stdout.lower())
        module_help = subprocess.run([sys.executable, "-m", "pymorph.selftest", "--help"], cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(module_help.returncode, 0, module_help.stderr)
        self.assertIn("regression", module_help.stdout.lower())
        module_launcher = subprocess.run([sys.executable, "-m", "pymorph.launcher", "--version"], cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(module_launcher.returncode, 0, module_launcher.stderr)
        self.assertIn(pymorph.__version__, module_launcher.stdout)

    def test_start_scripts_exist_for_windows_and_mac(self):
        bash_script = ROOT / "start-pymorph.sh"
        command_script = ROOT / "start-pymorph.command"
        batch_script = ROOT / "start-pymorph.bat"
        for path in (bash_script, command_script, batch_script):
            self.assertTrue(path.is_file(), f"{path.name} is missing")
        self.assertIn("app.py", bash_script.read_text(encoding="utf-8"))
        self.assertIn("start-pymorph.sh", command_script.read_text(encoding="utf-8"))
        self.assertIn("app.py", batch_script.read_text(encoding="utf-8"))
        self.assertIn("python", batch_script.read_text(encoding="utf-8"))
        if os.name == "posix":
            mode = bash_script.stat().st_mode
            self.assertTrue(mode & stat.S_IXUSR, "start-pymorph.sh should be executable")
            self.assertTrue(command_script.stat().st_mode & stat.S_IXUSR)
            syntax = subprocess.run(["bash", "-n", str(bash_script)], capture_output=True, text=True, timeout=30)
            self.assertEqual(syntax.returncode, 0, syntax.stderr)
            syntax = subprocess.run(["bash", "-n", str(command_script)], capture_output=True, text=True, timeout=30)
            self.assertEqual(syntax.returncode, 0, syntax.stderr)

    def test_selftest_helpers(self):
        tests_dir = selftest._tests_dir(ROOT)
        self.assertEqual(tests_dir, (ROOT / "tests").resolve())
        ok, message = selftest._check_js(ROOT)
        if shutil.which("node"):
            self.assertEqual((ok, message), (True, "ok"))
        else:
            self.assertTrue(ok)
            self.assertIn("skipped", message)
        with tempfile.TemporaryDirectory() as folder:
            fake = Path(folder)
            ok, message = selftest._check_js(fake)
            self.assertTrue(ok)
            self.assertIn("skipped", message)
            (fake / "static").mkdir()
            (fake / "static" / "app.js").write_text("function broken( {", encoding="utf-8")
            if shutil.which("node"):
                ok, message = selftest._check_js(fake)
                self.assertFalse(ok)
                self.assertTrue(message)

    def test_app_root_resolution(self):
        with tempfile.TemporaryDirectory() as folder:
            fake_home = Path(folder) / "home"
            (fake_home / "static").mkdir(parents=True)
            (fake_home / "static" / "index.html").write_text("<html></html>", encoding="utf-8")
            with mock.patch.dict(os.environ, {"PYMORPH_HOME": str(fake_home)}):
                self.assertEqual(server_module._find_app_root(), fake_home.resolve())
        with tempfile.TemporaryDirectory() as folder:
            prefix = Path(folder) / "prefix"
            install_root = prefix / "share" / "pymorph"
            (install_root / "static").mkdir(parents=True)
            (install_root / "static" / "index.html").write_text("<html></html>", encoding="utf-8")
            fake_module = prefix / "lib" / "site-packages" / "pymorph" / "server.py"
            with mock.patch.dict(os.environ, {"PYMORPH_HOME": ""}):
                with mock.patch.object(server_module.sys, "prefix", str(prefix)):
                    with mock.patch.object(server_module, "__file__", str(fake_module)):
                        self.assertEqual(server_module._find_app_root(), install_root.resolve())
        with mock.patch.dict(os.environ, {"PYMORPH_HOME": ""}):
            found = server_module._find_app_root()
            # Source runs use the repo folder; installed runs use <prefix>/share/pymorph.
            self.assertIn(found, {ROOT.resolve(), (Path(sys.prefix) / "share" / "pymorph").resolve()})
            self.assertTrue((found / "static" / "index.html").is_file())
            self.assertTrue((found / "examples" / "regional_sales.pymorph").is_file())
            self.assertTrue((found / "examples" / "tutorials" / "01_sales_report.pymorph").is_file())
            self.assertTrue((found / "tutorial" / "Tutorial-Projects.md").is_file())


if __name__ == "__main__":
    unittest.main()
