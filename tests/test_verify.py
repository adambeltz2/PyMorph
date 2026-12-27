"""Tests for the install, bundle, and Docker image check command."""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pymorph import launcher, verify
from tests.support import ROOT

WORKFLOWS = ROOT / ".github" / "workflows"


class VerifyCommandTests(unittest.TestCase):
    def test_verify_passes_on_source_checkout(self):
        out = io.StringIO()
        code = verify.run_verify(out=out)
        text = out.getvalue()
        self.assertEqual(code, 0, text)
        for label in ("Python", "Packages", "Write access", "App files", "Server", "Workflow"):
            self.assertIn(f"[OK] {label}:", text)
        self.assertIn("Install check passed.", text)
        self.assertIn("Read 2 rows, kept 1 row, and wrote exports/verify.csv", text)

    def test_verify_fails_when_app_files_are_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            out = io.StringIO()
            code = verify.run_verify(out=out, root=Path(temp))
        text = out.getvalue()
        self.assertEqual(code, 1)
        self.assertIn("[FAIL] App files:", text)
        self.assertIn("1 check failed", text)

    def test_app_files_check_reports_missing_files(self):
        with tempfile.TemporaryDirectory() as temp:
            ok, message = verify.check_app_files(Path(temp))
        self.assertFalse(ok)
        self.assertIn("static/index.html", message)
        self.assertIn("tutorial/*.md", message)

    def test_verify_help_and_launcher_dispatch(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = verify.main(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("pymorph verify", out.getvalue())
        self.assertIn("pymorph verify", launcher.USAGE)
        with mock.patch("pymorph.verify.main", return_value=0) as called:
            self.assertEqual(launcher.main(["verify", "--quiet"]), 0)
        called.assert_called_once_with(["--quiet"])

    def test_docs_and_release_workflow_include_verify(self):
        for rel in ("README.md", "deploy/README.md", "CHANGELOG.md"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("pymorph verify", text, f"{rel} is missing pymorph verify")
        packaging_readme = (ROOT / "packaging" / "README.md").read_text(encoding="utf-8")
        self.assertIn("pymorph-studio verify", packaging_readme)
        self.assertIn("pymorph-studio.exe verify", packaging_readme)
        spec = (ROOT / "packaging" / "pymorph.spec").read_text(encoding="utf-8")
        self.assertIn('"pymorph.verify"', spec)
        release = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
        for token in (
            "Check the bundle (Linux)",
            "Check the bundle (Windows)",
            "Check the bundle (macOS)",
            "pymorph-studio.exe verify",
            "pymorph verify",
            "docker build -t pymorph-studio-verify .",
            "curl -fsS http://127.0.0.1:3990/api/health",
        ):
            self.assertIn(token, release, f"release.yml is missing: {token}")


if __name__ == "__main__":
    unittest.main()
