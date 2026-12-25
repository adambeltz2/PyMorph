"""Tests for documentation, release files, operations files, and clips."""

from __future__ import annotations

import subprocess
import sys
import unittest

import pymorph
from tests.support import ROOT

TUTORIAL = ROOT / "tutorial" / "PyMorph-Studio-Tutorial.md"
GUIDE = ROOT / "tutorial" / "Tutorial-Projects.md"


class DocsAndReleaseTests(unittest.TestCase):
    def test_docs_cover_new_transforms_and_workspace_tools(self):
        tutorial = TUTORIAL.read_text(encoding="utf-8")
        guide = GUIDE.read_text(encoding="utf-8")
        for phrase in (
            "## 38.",
            "## 39.",
            "## 40.",
            "## 41.",
            "## 42.",
            "## 43.",
            "Clean text",
            "Extract with regex",
            "Date math",
            "Fill empty values",
            "Rank rows",
            "Running total",
            "Tutorial 08",
            "08_text_dates_ranking.pymorph",
            "Plugin step",
            "pymorph --check",
            "01_preview_diff.mp4",
            "02_new_transforms.mp4",
            "03_help_and_backups.mp4",
            "04_schedule_alerts.mp4",
        ):
            self.assertIn(phrase, tutorial, f"Main tutorial is missing: {phrase}")
        for phrase in (
            "## Project 08",
            "08_text_dates_ranking.pymorph",
            "Eight tutorial projects",
            "Clean text",
            "Extract with regex",
            "Date math",
            "Fill empty values",
            "Rank rows",
            "Running total",
            "Autosave draft",
            "Project backups",
            "Run guard",
            "Compare steps",
            "Help and What's new",
            "Date math",
            "Plugin step",
            "Secrets key store",
            "Project bundles",
            "Daily and weekly schedules",
            "Update or insert rows",
            "Fuzzy dedupe",
            "Backup Compare",
            "Workflow docs export",
            "Canvas zoom and multi-select",
            "High contrast",
            "Release workflow",
            "Live database CI",
        ):
            self.assertIn(phrase, guide, f"Tutorial projects guide is missing: {phrase}")
        for phrase in (
            "Autosave draft",
            "Project backups",
            "Run guard",
            "Run progress",
            "Compare steps",
            "Expression",
            "Turn a step off",
            "Workflow groups",
            "Canvas notes",
            "Templates and recent projects",
            "Schedule parameters",
            "Schedule alert webhook",
            "Send test alert",
            "Missed-run policy",
            "pagination",
            "MySQL",
            "SQL Server",
            "S3",
            "SFTP",
            "Docker",
            "daily and weekly",
            "Slack",
            "Teams",
            "SMTP",
            "secret:NAME",
            "Export bundle",
            "Import bundle",
            "workflow docs",
            "Timeout",
            "Retries",
            "Resume",
            "Update or insert rows",
            "Fuzzy",
            "reference",
            "Auto layout",
            "multi-select",
            "High contrast",
            "Plugin step",
            "release.yml",
            "live-databases",
        ):
            combined = (tutorial + "\n" + guide).lower()
            self.assertIn(phrase.lower(), combined, f"Docs do not mention: {phrase}")

    def test_changelog_and_versions(self):
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        for version in ("## 0.4.0", "## 0.3.0", "## 0.2.0", "## 0.1.0"):
            self.assertIn(version, changelog)
        self.assertEqual(pymorph.__version__, "0.4.0")
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('version = "0.4.0"', pyproject)
        for pack in ("mysql", "sqlserver", "cloud", "secrets", "browser", "build"):
            self.assertIn(f"{pack} =", pyproject)
        self.assertNotIn("0.2.0", TUTORIAL.read_text(encoding="utf-8"))
        self.assertNotIn("0.2.0", GUIDE.read_text(encoding="utf-8"))

    def test_ci_workflow_matrix_and_commands(self):
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        for token in (
            "ubuntu-latest",
            "windows-latest",
            "macos-15-intel",
            '"3.10"',
            '"3.11"',
            '"3.12"',
            '"3.13"',
            "pymorph test",
            "node --check static/app.js",
            "pymorph --check",
            "start-pymorph.sh",
        ):
            self.assertIn(token, ci)

    def test_docker_and_service_files(self):
        dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        for token in ("FROM python:3.12-slim", "EXPOSE 3000", "HEALTHCHECK", "/api/health", "pymorph", "--no-browser"):
            self.assertIn(token, dockerfile)
        dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8")
        for token in (".venv", ".git", "__pycache__", ".pymorph_data"):
            self.assertIn(token, dockerignore)
        deploy = ROOT / "deploy"
        web = (deploy / "pymorph-web.service").read_text(encoding="utf-8")
        run_service = (deploy / "pymorph-run.service").read_text(encoding="utf-8")
        timer = (deploy / "pymorph-run.timer").read_text(encoding="utf-8")
        readme = (deploy / "README.md").read_text(encoding="utf-8")
        self.assertIn("[Unit]", web)
        self.assertIn("ExecStart=", web)
        self.assertIn("pymorph", web)
        self.assertIn("pymorph run", run_service)
        self.assertIn("[Timer]", timer)
        self.assertIn("OnCalendar=", timer)
        self.assertIn("Task Scheduler", readme)
        self.assertIn("systemctl", readme)
        self.assertIn("docker", readme.lower())

    def test_packaging_build_files(self):
        packaging = ROOT / "packaging"
        spec = packaging / "pymorph.spec"
        script = packaging / "build_executable.py"
        readme = packaging / "README.md"
        for path in (spec, script, readme):
            self.assertTrue(path.is_file(), f"Missing {path}")
        compile(spec.read_text(encoding="utf-8"), str(spec), "exec")
        compile(script.read_text(encoding="utf-8"), str(script), "exec")
        result = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PyInstaller", result.stdout)
        spec_text = spec.read_text(encoding="utf-8")
        for token in ("static", "examples", "tutorial", "CHANGELOG.md", "pymorph-studio"):
            self.assertIn(token, spec_text)
        readme_text = readme.read_text(encoding="utf-8")
        for token in ("build_executable.py", "dist/pymorph-studio", "PyInstaller"):
            self.assertIn(token, readme_text)

    def test_clips_exist_and_are_mp4(self):
        clips = ROOT / "tutorial" / "clips"
        names = (
            "01_preview_diff.mp4",
            "02_new_transforms.mp4",
            "03_help_and_backups.mp4",
            "04_schedule_alerts.mp4",
        )
        for name in names:
            path = clips / name
            self.assertTrue(path.is_file(), f"Missing short clip: {name}")
            data = path.read_bytes()
            self.assertGreater(len(data), 2000, f"Clip {name} is too small")
            self.assertEqual(data[4:8], b"ftyp", f"Clip {name} is not an MP4 file")
        tutorial = TUTORIAL.read_text(encoding="utf-8")
        for name in names:
            self.assertIn(name, tutorial)


if __name__ == "__main__":
    unittest.main()
