"""Tests for the project .env editor: validation, read/write, and env lookup."""

from __future__ import annotations

import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pymorph import project_env
from pymorph.env_refs import clear_dotenv_cache, lookup_env
from pymorph.projects import new_project, save_project_file
from pymorph.table import ProjectError


class ProjectEnvTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.project_path = self.tmp / "sales.pymorph"
        save_project_file(new_project("Sales"), str(self.project_path))
        clear_dotenv_cache()

    def tearDown(self):
        clear_dotenv_cache()
        self._tmp.cleanup()

    def test_read_write_and_lookup_uses_saved_values(self):
        initial = project_env.read_project_env(str(self.project_path))
        self.assertFalse(initial["exists"])
        self.assertEqual(initial["text"], "")
        self.assertEqual(initial["names"], [])
        self.assertEqual(initial["path"], str(self.tmp / ".env"))

        saved = project_env.write_project_env(
            str(self.project_path), "API_TOKEN=one\r\n# note\r\nexport DB_PASSWORD='p w'\r\n"
        )
        text = (self.tmp / ".env").read_text(encoding="utf-8")
        self.assertEqual(text, "API_TOKEN=one\n# note\nexport DB_PASSWORD='p w'\n")
        self.assertEqual(saved["text"], text)
        self.assertEqual(saved["names"], ["API_TOKEN", "DB_PASSWORD"])
        self.assertTrue(saved["exists"])

        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(lookup_env("API_TOKEN", str(self.tmp)), "one")
            self.assertEqual(lookup_env("DB_PASSWORD", str(self.tmp)), "p w")
        # The next lookup must see a same-size change without a stale cache entry.
        project_env.write_project_env(str(self.project_path), "API_TOKEN=two\n")
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(lookup_env("API_TOKEN", str(self.tmp)), "two")
            self.assertIsNone(lookup_env("DB_PASSWORD", str(self.tmp)))
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE((self.tmp / ".env").stat().st_mode), 0o600)
        empty = project_env.write_project_env(str(self.project_path), "  \n\n")
        self.assertEqual(empty["text"], "")
        self.assertEqual(empty["names"], [])
        self.assertEqual((self.tmp / ".env").read_text(encoding="utf-8"), "")

    def test_validation_and_unsaved_project_errors(self):
        cases = [
            ("NO_EQUALS", "not NAME=value"),
            ("1BAD=value", "invalid variable name"),
            ("bad-name=value", "invalid variable name"),
            ("A=1\n\nBAD LINE", "Line 3"),
        ]
        for text, fragment in cases:
            with self.subTest(text=text):
                with self.assertRaisesRegex(ProjectError, fragment):
                    project_env.validate_env_text(text)
        with self.assertRaisesRegex(ProjectError, "null characters"):
            project_env.validate_env_text("A=1\n\x00")
        with self.assertRaisesRegex(ProjectError, "64 KB"):
            project_env.validate_env_text("A=" + "x" * (project_env.MAX_ENV_BYTES + 1))
        with self.assertRaisesRegex(ProjectError, "must be a string"):
            project_env.validate_env_text(123)
        with self.assertRaisesRegex(ProjectError, "Save the project"):
            project_env.read_project_env("")
        with self.assertRaisesRegex(ProjectError, "Save the project"):
            project_env.write_project_env("", "A=1")
        with self.assertRaisesRegex(ProjectError, "project folder was not found"):
            project_env.write_project_env(str(self.tmp / "missing" / "p.pymorph"), "A=1")
        # A failed save leaves the old file in place.
        project_env.write_project_env(str(self.project_path), "A=1\n")
        with self.assertRaises(ProjectError):
            project_env.write_project_env(str(self.project_path), "A=1\nBAD LINE")
        self.assertEqual((self.tmp / ".env").read_text(encoding="utf-8"), "A=1\n")
        text = project_env.validate_env_text(" # top comment\nexport TOKEN='x y'\n\nB=2 # comment")
        self.assertEqual(text, " # top comment\nexport TOKEN='x y'\n\nB=2 # comment\n")

    @unittest.skipIf(os.name == "nt", "symlink creation needs extra rights on Windows")
    def test_symlink_env_is_not_overwritten(self):
        target = self.tmp / "elsewhere.txt"
        target.write_text("keep me", encoding="utf-8")
        (self.tmp / ".env").symlink_to(target)
        with self.assertRaisesRegex(ProjectError, "is a link"):
            project_env.write_project_env(str(self.project_path), "A=1")
        self.assertEqual(target.read_text(encoding="utf-8"), "keep me")


if __name__ == "__main__":
    unittest.main()
