"""Tests for project bundles, workflow documentation export, and backup history diffs."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path
from unittest import mock

from pymorph import __version__
from pymorph.backups import (
    compare_backup,
    diff_projects,
    list_backups,
    read_backup,
    restore_backup,
)
from pymorph.bundles import (
    BUNDLE_FORMAT,
    BUNDLE_FORMAT_VERSION,
    MANIFEST_NAME,
    BUNDLE_PROJECT_NAME,
    _validate_member,
    export_project_bundle,
    import_project_bundle,
)
from pymorph.docs_export import export_workflow_docs, workflow_markdown
from pymorph.projects import new_project, save_project_file
from pymorph.runner import run_project
from pymorph.table import ProjectError

CSV_TEXT = "id,name,amount\n1,Ann,10\n2,Bob,20\n3,Cy,4\n"


def make_project() -> dict:
    return {
        "version": 1,
        "name": "Sales bundle",
        "description": "Monthly sales workflow.",
        "params": [{"name": "min_amount", "default": "5", "description": "Smallest amount"}],
        "connections": [
            {
                "id": "conn_pg",
                "name": "Warehouse",
                "kind": "postgres",
                "host": "db.example",
                "port": 5432,
                "database": "sales",
                "user": "reader",
                "password": "literal-db-secret",
                "ssl_mode": "prefer",
            },
            {
                "id": "conn_sqlite",
                "name": "Local copy",
                "kind": "sqlite",
                "path": "data/missing.sqlite",
            },
        ],
        "api_connections": [
            {
                "id": "api1",
                "name": "Shop API",
                "base_url": "https://api.example.com",
                "auth_type": "bearer",
                "token": "literal-api-token",
                "headers": [
                    {"name": "X-Extra", "value": "yes"},
                    {"name": "Authorization", "value": "Bearer literal-header-token"},
                    {"name": "X-Token", "value": "${API_TOKEN}"},
                ],
            }
        ],
        "steps": [
            {
                "id": "load",
                "type": "source",
                "name": "Load orders",
                "config": {"path": "data/orders.csv", "format": "csv"},
            },
            {
                "id": "double",
                "type": "derive",
                "name": "Double amount",
                "config": {"column": "double_amount", "expression": "[amount] * 2", "type": "number"},
            },
            {
                "id": "save",
                "type": "export",
                "name": "Write result",
                "config": {"path": "exports/result.csv", "auto_export": True},
            },
            {
                "id": "plugin_rule",
                "type": "plugin",
                "name": "Custom rule",
                "disabled": True,
                "config": {"path": "plugins/rule.py", "function": "transform"},
            },
            {
                "id": "outside",
                "type": "source",
                "name": "Outside file",
                "disabled": True,
                "config": {"path": "../outside.csv", "format": "csv"},
            },
        ],
        "groups": [{"id": "g1", "name": "Prepare", "color": "#3b82f6", "step_ids": ["load", "double"], "collapsed": False}],
        "notes": [{"id": "n1", "text": "Check totals before Friday."}],
    }


def write_workspace(root: Path) -> Path:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / "orders.csv").write_text(CSV_TEXT, encoding="utf-8")
    (root / "plugins").mkdir(parents=True, exist_ok=True)
    (root / "plugins" / "rule.py").write_text("def transform(table, params):\n    return table\n", encoding="utf-8")
    (root / "notes.txt").write_text("shared note\n", encoding="utf-8")
    (root / "exports").mkdir(parents=True, exist_ok=True)
    (root / "exports" / "old.csv").write_text("stale\n", encoding="utf-8")
    (root / ".env").write_text("DB_PASSWORD=env-secret-value\nAPI_TOKEN=api-token-secret-value\n", encoding="utf-8")
    (root / ".pymorph_data").mkdir(parents=True, exist_ok=True)
    (root / ".pymorph_data" / "history.json").write_text("[]\n", encoding="utf-8")
    (root / ".git").mkdir(parents=True, exist_ok=True)
    (root / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (root / "__pycache__").mkdir(parents=True, exist_ok=True)
    (root / "__pycache__" / "rule.cpython-312.pyc").write_bytes(b"\x00\x01")
    outside = root.parent / "outside.csv"
    outside.write_text("x\n1\n", encoding="utf-8")
    return root / "sales.pymorph"


class BundleExportTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.project_dir = self.tmp / "project"
        self.project_dir.mkdir()
        self.project_path = write_workspace(self.project_dir)
        save_project_file(make_project(), str(self.project_path))
        self.zip_path = export_project_bundle(self.project_path)

    def tearDown(self):
        self._tmp.cleanup()

    def test_export_layout_cleaned_secrets_and_skipped_files(self):
        self.assertEqual(self.zip_path, self.project_dir / "sales-bundle.zip")
        with zipfile.ZipFile(self.zip_path) as archive:
            names = archive.namelist()
            manifest = json.loads(archive.read(MANIFEST_NAME))
            project = json.loads(archive.read(BUNDLE_PROJECT_NAME))
            raw_zip = self.zip_path.read_bytes()
        self.assertEqual(manifest["format"], BUNDLE_FORMAT)
        self.assertEqual(manifest["format_version"], BUNDLE_FORMAT_VERSION)
        self.assertEqual(manifest["project_name"], "Sales bundle")
        self.assertTrue(manifest["created_at"].endswith("Z"))
        self.assertEqual(manifest["project_file"], BUNDLE_PROJECT_NAME)
        self.assertEqual(
            [entry["path"] for entry in manifest["files"]],
            ["data/orders.csv", "notes.txt", "plugins/rule.py"],
        )
        for path in ("data/orders.csv", "notes.txt", "plugins/rule.py"):
            self.assertIn(path, names)
        self.assertIn(MANIFEST_NAME, names)
        self.assertIn(BUNDLE_PROJECT_NAME, names)
        # Skipped files and folders.
        for skipped in (
            "exports/old.csv",
            ".env",
            ".pymorph_data/history.json",
            ".git/config",
            "__pycache__/rule.cpython-312.pyc",
            "sales.pymorph",
            "sales-bundle.zip",
        ):
            self.assertNotIn(skipped, names)
        # Warnings for referenced files that could not be included.
        warnings = "\n".join(manifest["warnings"])
        self.assertIn("data/missing.sqlite", warnings)
        self.assertIn("outside.csv", warnings)
        # Secrets are gone from the zip bytes and the cleaned project.
        for secret in (
            "literal-db-secret",
            "literal-api-token",
            "literal-header-token",
            "env-secret-value",
            "api-token-secret-value",
        ):
            self.assertNotIn(secret.encode("utf-8"), raw_zip)
        pg = next(item for item in project["connections"] if item["id"] == "conn_pg")
        self.assertEqual(pg["password"], "")
        api = project["api_connections"][0]
        self.assertEqual(api["token"], "")
        headers = {item["name"]: item["value"] for item in api["headers"]}
        self.assertEqual(headers["X-Extra"], "yes")
        self.assertEqual(headers["Authorization"], "")
        self.assertEqual(headers["X-Token"], "${API_TOKEN}")
        self.assertEqual(project["steps"][0]["config"]["path"], "data/orders.csv")
        self.assertEqual(len(project["steps"]), 5)
        self.assertEqual(manifest["app_version"], __version__)
        self.assertEqual([entry["path"] for entry in manifest["files"]], sorted(entry["path"] for entry in manifest["files"]))

    def test_export_keeps_env_reference_in_password(self):
        project = make_project()
        project["connections"][0]["password"] = "${DB_PASSWORD}"
        save_project_file(project, str(self.project_path))
        zip_path = export_project_bundle(self.project_path, self.tmp / "custom.zip")
        with zipfile.ZipFile(zip_path) as archive:
            cleaned = json.loads(archive.read(BUNDLE_PROJECT_NAME))
        self.assertEqual(cleaned["connections"][0]["password"], "${DB_PASSWORD}")

    def test_export_masks_url_credentials_and_query_secrets(self):
        project = make_project()
        project["api_connections"][0]["base_url"] = "https://api.example.com/v1?api_key=bundle-query-secret"
        project["steps"].append(
            {
                "id": "remote",
                "type": "source",
                "name": "Remote file",
                "disabled": True,
                "config": {"path": "sftp://bob:bundled-sftp-secret@files.example/sales/orders.csv"},
            }
        )
        save_project_file(project, str(self.project_path))
        zip_path = export_project_bundle(self.project_path, self.tmp / "urls.zip")
        raw_zip = zip_path.read_bytes()
        with zipfile.ZipFile(zip_path) as archive:
            cleaned = json.loads(archive.read(BUNDLE_PROJECT_NAME))
        for secret in ("bundle-query-secret", "bundled-sftp-secret"):
            self.assertNotIn(secret.encode("utf-8"), raw_zip)
        self.assertEqual(cleaned["api_connections"][0]["base_url"], "https://api.example.com/v1?api_key=***")
        remote = next(step for step in cleaned["steps"] if step["id"] == "remote")
        self.assertEqual(remote["config"]["path"], "sftp://bob:***@files.example/sales/orders.csv")

    def test_export_json_step_secrets_are_masked(self):
        project = make_project()
        project["steps"][1]["config"]["password"] = "step-password-secret"
        project["steps"][1]["config"]["token"] = "${STEP_TOKEN}"
        save_project_file(project, str(self.project_path))
        zip_path = export_project_bundle(self.project_path, self.tmp / "step.zip")
        with zipfile.ZipFile(zip_path) as archive:
            cleaned = json.loads(archive.read(BUNDLE_PROJECT_NAME))
        self.assertEqual(cleaned["steps"][1]["config"]["password"], "")
        self.assertEqual(cleaned["steps"][1]["config"]["token"], "${STEP_TOKEN}")

    def test_export_dest_options_and_repeat_export(self):
        folder = self.tmp / "bundles"
        first = export_project_bundle(self.project_path, folder=folder)
        self.assertEqual(first, folder.resolve() / "sales-bundle.zip")
        dest_dir = self.tmp / "outdir"
        dest_dir.mkdir()
        second = export_project_bundle(self.project_path, dest_dir)
        self.assertEqual(second, dest_dir.resolve() / "sales-bundle.zip")
        third = export_project_bundle(self.project_path, self.tmp / "third")
        self.assertEqual(third.name, "third.zip")
        with zipfile.ZipFile(third) as archive:
            self.assertEqual(archive.testzip(), None)
        # Exporting to the default name twice does not bundle the old zip.
        export_project_bundle(self.project_path)
        with zipfile.ZipFile(self.project_dir / "sales-bundle.zip") as archive:
            self.assertNotIn("sales-bundle.zip", archive.namelist())
            self.assertNotIn("sales.pymorph", archive.namelist())

    def test_export_validation_errors(self):
        with self.assertRaisesRegex(ProjectError, "Choose a saved project"):
            export_project_bundle("")
        with self.assertRaisesRegex(ProjectError, "not found"):
            export_project_bundle(self.tmp / "missing.pymorph")
        other = self.tmp / "not-project.txt"
        other.write_text("x", encoding="utf-8")
        with self.assertRaisesRegex(ProjectError, r"\.pymorph"):
            export_project_bundle(other)

    def test_export_caps(self):
        # A single large file is skipped; a referenced large file adds a warning.
        with mock.patch("pymorph.bundles.MAX_FILE_BYTES", 5):
            zip_path = export_project_bundle(self.project_path, self.tmp / "small.zip")
        with zipfile.ZipFile(zip_path) as archive:
            names = archive.namelist()
            manifest = json.loads(archive.read(MANIFEST_NAME))
        self.assertNotIn("data/orders.csv", names)
        self.assertNotIn("notes.txt", names)
        self.assertNotIn("plugins/rule.py", names)
        warnings = "\n".join(manifest["warnings"])
        self.assertIn("data/orders.csv", warnings)
        self.assertIn("larger than", warnings)
        # Too many files.
        with mock.patch("pymorph.bundles.MAX_FILES", 1):
            with self.assertRaisesRegex(ProjectError, "more than 1 files"):
                export_project_bundle(self.project_path, self.tmp / "many.zip")
        # Total size limit.
        with mock.patch("pymorph.bundles.MAX_TOTAL_BYTES", 10):
            with self.assertRaisesRegex(ProjectError, "larger than"):
                export_project_bundle(self.project_path, self.tmp / "big.zip")
        self.assertFalse((self.tmp / "big.zip").exists())
        self.assertFalse((self.tmp / "many.zip").exists())


class BundleImportTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.project_dir = self.tmp / "project"
        self.project_dir.mkdir()
        self.project_path = write_workspace(self.project_dir)
        save_project_file(make_project(), str(self.project_path))
        self.zip_path = export_project_bundle(self.project_path)

    def tearDown(self):
        self._tmp.cleanup()

    def test_import_roundtrip_runs_project(self):
        dest = self.tmp / "imported"
        result = import_project_bundle(self.zip_path, dest)
        self.assertEqual(set(result), {"project_path", "project_dir", "name", "files", "manifest"})
        self.assertEqual(result["project_dir"], str(dest.resolve()))
        self.assertEqual(result["project_path"], str(dest.resolve() / "sales.pymorph"))
        self.assertEqual(result["name"], "Sales bundle")
        self.assertEqual(result["files"], ["data/orders.csv", "notes.txt", "plugins/rule.py"])
        self.assertEqual(result["manifest"]["format"], BUNDLE_FORMAT)
        self.assertTrue((dest / "data" / "orders.csv").is_file())
        self.assertTrue((dest / "plugins" / "rule.py").is_file())
        self.assertEqual((dest / "data" / "orders.csv").read_text(encoding="utf-8"), CSV_TEXT)
        self.assertFalse((dest / ".env").exists())
        self.assertFalse((dest / "exports" / "old.csv").exists())
        self.assertFalse((dest / "manifest.json").exists())
        from pymorph.projects import load_project_file

        project = load_project_file(result["project_path"])
        self.assertEqual(project["name"], "Sales bundle")
        self.assertEqual(project["connections"][0]["password"], "")
        self.assertEqual(project["api_connections"][0]["token"], "")
        preview = run_project(project, result["project_dir"], execute_exports=False)
        self.assertTrue(preview["ok"], [item.get("error") for item in preview["results"]])
        self.assertEqual(preview["results"][0]["rows"], [[1, "Ann", 10], [2, "Bob", 20], [3, "Cy", 4]])
        self.assertEqual(preview["results"][1]["rows"], [[1, "Ann", 10, 20], [2, "Bob", 20, 40], [3, "Cy", 4, 8]])
        run = run_project(project, result["project_dir"], execute_exports=True)
        self.assertTrue(run["ok"], [item.get("error") for item in run["results"]])
        self.assertEqual((Path(result["project_dir"]) / "exports" / "result.csv").is_file(), True)

    def test_import_into_non_empty_folder_and_overwrite(self):
        dest = self.tmp / "existing"
        dest.mkdir()
        (dest / "other.txt").write_text("keep\n", encoding="utf-8")
        result = import_project_bundle(self.zip_path, dest)
        self.assertEqual(result["project_dir"], str((dest / "sales").resolve()))
        self.assertTrue((dest / "sales" / "sales.pymorph").is_file())
        self.assertTrue((dest / "other.txt").is_file())
        with self.assertRaisesRegex(ProjectError, "already has"):
            import_project_bundle(self.zip_path, dest)
        (dest / "sales" / "data" / "orders.csv").write_text("changed\n", encoding="utf-8")
        again = import_project_bundle(self.zip_path, dest, overwrite=True)
        self.assertEqual(again["project_dir"], str((dest / "sales").resolve()))
        self.assertEqual((dest / "sales" / "data" / "orders.csv").read_text(encoding="utf-8"), CSV_TEXT)
        # An existing empty folder is used directly.
        empty = self.tmp / "empty"
        empty.mkdir()
        direct = import_project_bundle(self.zip_path, empty)
        self.assertEqual(direct["project_dir"], str(empty.resolve()))
        # A destination that is a file is rejected.
        bad_dest = self.tmp / "file.txt"
        bad_dest.write_text("x", encoding="utf-8")
        with self.assertRaisesRegex(ProjectError, "file, not a folder"):
            import_project_bundle(self.zip_path, bad_dest)

    def test_import_input_errors(self):
        with self.assertRaisesRegex(ProjectError, "Choose a bundle"):
            import_project_bundle("", self.tmp / "x")
        with self.assertRaisesRegex(ProjectError, "not found"):
            import_project_bundle(self.tmp / "missing.zip", self.tmp / "x")
        with self.assertRaisesRegex(ProjectError, "Choose a folder"):
            import_project_bundle(self.zip_path, "")
        not_zip = self.tmp / "not.zip"
        not_zip.write_text("hello", encoding="utf-8")
        with self.assertRaisesRegex(ProjectError, "not a valid bundle zip"):
            import_project_bundle(not_zip, self.tmp / "x")

    def _write_zip(self, entries: dict[str, bytes | str], name: str = "bad-bundle.zip") -> Path:
        path = self.tmp / name
        with zipfile.ZipFile(path, "w") as archive:
            for member, data in entries.items():
                archive.writestr(member, data)
        return path

    def _valid_entries(self) -> dict[str, bytes | str]:
        manifest = {
            "format": BUNDLE_FORMAT,
            "format_version": BUNDLE_FORMAT_VERSION,
            "app_version": __version__,
            "project_name": "Bad",
            "created_at": "2026-01-01T00:00:00Z",
            "project_file": BUNDLE_PROJECT_NAME,
            "files": [],
            "warnings": [],
        }
        project = {"version": 1, "name": "Bad", "steps": []}
        return {
            MANIFEST_NAME: json.dumps(manifest),
            BUNDLE_PROJECT_NAME: json.dumps(project),
            "data/file.txt": "data",
        }

    def test_import_rejects_zip_slip_absolute_backslash_and_symlinks(self):
        entries = self._valid_entries()
        # Python's zipfile turns backslashes into slashes on Windows, so check the rule directly.
        with self.assertRaisesRegex(ProjectError, "not allowed"):
            _validate_member("data\\evil.txt")
        bad_names = ["../evil.txt", "data/../../evil.txt", "/abs.txt", "C:/evil.txt", "a//b.txt"]
        if os.sep == "/":
            bad_names.append("data\\evil.txt")
        for bad_name in bad_names:
            with self.subTest(bad_name=bad_name):
                path = self._write_zip({**entries, bad_name: "x"})
                with self.assertRaisesRegex(ProjectError, "not allowed"):
                    import_project_bundle(path, self.tmp / "unsafe")
                self.assertFalse((self.tmp / "unsafe").exists())
        # Symlink member.
        path = self.tmp / "symlink.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for member, data in self._valid_entries().items():
                archive.writestr(member, data)
            info = zipfile.ZipInfo("data/link.txt")
            info.external_attr = (0o120777 << 16)
            archive.writestr(info, "target")
        with self.assertRaisesRegex(ProjectError, "symbolic link"):
            import_project_bundle(path, self.tmp / "unsafe")
        self.assertFalse((self.tmp / "unsafe").exists())

    def test_import_rejects_bad_manifest_and_project(self):
        entries = self._valid_entries()
        with self.assertRaisesRegex(ProjectError, "not a PyMorph project bundle"):
            import_project_bundle(self._write_zip({BUNDLE_PROJECT_NAME: entries[BUNDLE_PROJECT_NAME]}), self.tmp / "x1")
        bad_manifest = {**entries, MANIFEST_NAME: json.dumps({"format": "other", "format_version": 1})}
        with self.assertRaisesRegex(ProjectError, "not a PyMorph project bundle"):
            import_project_bundle(self._write_zip(bad_manifest), self.tmp / "x2")
        future = json.loads(entries[MANIFEST_NAME])
        future["format_version"] = 99
        with self.assertRaisesRegex(ProjectError, "Unsupported bundle format version"):
            import_project_bundle(self._write_zip({**entries, MANIFEST_NAME: json.dumps(future)}), self.tmp / "x3")
        bad_json = {**entries, BUNDLE_PROJECT_NAME: "{not json"}
        with self.assertRaisesRegex(ProjectError, "not valid JSON"):
            import_project_bundle(self._write_zip(bad_json), self.tmp / "x4")
        bad_project = {**entries, BUNDLE_PROJECT_NAME: json.dumps({"version": 1, "steps": "nope"})}
        with self.assertRaisesRegex(ProjectError, "'steps'"):
            import_project_bundle(self._write_zip(bad_project), self.tmp / "x5")
        bad_manifest_json = {**entries, MANIFEST_NAME: "[1, 2"}
        with self.assertRaisesRegex(ProjectError, "not valid JSON"):
            import_project_bundle(self._write_zip(bad_manifest_json), self.tmp / "x6")
        for folder in ("x1", "x2", "x3", "x4", "x5", "x6"):
            self.assertFalse((self.tmp / folder).exists())

    def test_import_rejects_duplicate_and_oversized_members(self):
        entries = self._valid_entries()
        duplicate = self.tmp / "dupe.zip"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(duplicate, "w") as archive:
                for member, data in entries.items():
                    archive.writestr(member, data)
                archive.writestr("data/file.txt", "again")
        with self.assertRaisesRegex(ProjectError, "more than once"):
            import_project_bundle(duplicate, self.tmp / "dupe")
        many = {**entries, "data/one.txt": "1", "data/two.txt": "2", "data/three.txt": "3"}
        with mock.patch("pymorph.bundles.MAX_FILES", 2):
            with self.assertRaisesRegex(ProjectError, "more than 2 files"):
                import_project_bundle(self._write_zip(many), self.tmp / "many")
        with mock.patch("pymorph.bundles.MAX_FILE_BYTES", 2):
            with self.assertRaisesRegex(ProjectError, "larger than"):
                import_project_bundle(self._write_zip(entries), self.tmp / "large")
        with mock.patch("pymorph.bundles.MAX_TOTAL_BYTES", 20):
            with self.assertRaisesRegex(ProjectError, "larger than"):
                import_project_bundle(self._write_zip(entries), self.tmp / "total")
        self.assertFalse((self.tmp / "dupe").exists())
        self.assertFalse((self.tmp / "many").exists())


class WorkflowDocsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.project = make_project()
        self.project["name"] = "Sales | bundle"
        self.project["params"][0]["description"] = "Smallest | amount\nin dollars"
        self.project["steps"] = [
            {
                "id": "load",
                "type": "source",
                "name": "Load orders",
                "config": {"path": "data/orders.csv", "format": "csv", "empty": "", "limit": "", "flags": []},
            },
            {
                "id": "regions",
                "type": "source",
                "name": "Load regions",
                "config": {"path": "data/regions.csv"},
            },
            {
                "id": "join",
                "type": "join",
                "name": "Join regions",
                "config": {"right_step": "regions", "how": "left", "left_on": ["region"], "right_on": ["region"]},
            },
            {
                "id": "double",
                "type": "derive",
                "name": "Double amount",
                "config": {
                    "column": "double_amount",
                    "expression": "[amount] * 2",
                    "type": "number",
                    "password": "step-password-secret",
                    "token": "${API_TOKEN}",
                    "headers": [
                        {"name": "Authorization", "value": "Bearer header-secret"},
                        {"name": "X-Extra", "value": "yes"},
                    ],
                },
            },
            {
                "id": "append",
                "type": "union",
                "name": "Append rows",
                "disabled": True,
                "config": {"other_step": "join", "strategy": "by_name"},
            },
        ]
        self.project["groups"] = [
            {"id": "g1", "name": "Prepare", "color": "#3b82f6", "step_ids": ["load", "regions", "join"], "collapsed": False}
        ]

    def tearDown(self):
        self._tmp.cleanup()

    def test_markdown_sections_values_and_masking(self):
        text = workflow_markdown(self.project, str(self.tmp))
        self.assertTrue(text.startswith("# Sales | bundle\n"))
        self.assertIn("Monthly sales workflow.", text)
        self.assertIn("## Parameters", text)
        self.assertIn("| min_amount | 5 | Smallest \\| amount in dollars |", text)
        self.assertIn("## Database connections", text)
        self.assertIn("| Warehouse | postgres | db.example:5432 / sales |", text)
        self.assertIn("| Local copy | sqlite | data/missing.sqlite |", text)
        self.assertIn("## API connections", text)
        self.assertIn("| Shop API | https://api.example.com | bearer |", text)
        self.assertIn("## Steps", text)
        self.assertIn("### 1. Load orders", text)
        self.assertIn("- **Type:** Load file", text)
        self.assertIn("- **State:** On", text)
        self.assertIn("- **Group:** Prepare", text)
        self.assertIn("- **Uses data from:** Load regions (regions)", text)
        self.assertIn("- **Uses data from:** Join regions (join)", text)
        self.assertIn("- **State:** Off", text)
        self.assertIn("### 5. Append rows", text)
        self.assertIn("- `expression`: `[amount] * 2`", text)
        self.assertIn("- `password`: `***`", text)
        self.assertIn("- `token`: `***`", text)
        self.assertIn("## Workflow groups", text)
        self.assertIn("| Prepare | Load orders, Load regions, Join regions |", text)
        self.assertIn("## Canvas notes", text)
        self.assertIn("- Check totals before Friday.", text)
        for secret in (
            "literal-db-secret",
            "literal-api-token",
            "literal-header-token",
            "step-password-secret",
            "header-secret",
            "api-token-secret-value",
        ):
            self.assertNotIn(secret, text)
        # Empty settings are not listed.
        self.assertNotIn("- `empty`:", text)
        self.assertNotIn("- `limit`:", text)
        self.assertNotIn("- `flags`:", text)
        # Header values are masked only for secret-like header names.
        self.assertIn('{"name": "X-Extra", "value": "yes"}', text)
        self.assertIn('{"name": "Authorization", "value": "***"}', text)
        # Same input gives the same text.
        self.assertEqual(text, workflow_markdown(self.project, str(self.tmp)))

    def test_markdown_masks_url_credentials_and_query_secrets(self):
        self.project["api_connections"][0]["base_url"] = (
            "https://alice:url-base-secret@api.example.com/v1?api_key=query-secret&page=2"
        )
        self.project["steps"][0]["config"]["path"] = "sftp://bob:sftp-path-secret@files.example/orders.csv"
        text = workflow_markdown(self.project, str(self.tmp))
        for secret in ("url-base-secret", "query-secret", "sftp-path-secret"):
            self.assertNotIn(secret, text)
        self.assertIn("| Shop API | https://alice:***@api.example.com/v1?api_key=***&page=2 | bearer |", text)
        self.assertIn("`sftp://bob:***@files.example/orders.csv`", text)

    def test_markdown_empty_project(self):
        text = workflow_markdown(new_project("Blank"), None)
        self.assertTrue(text.startswith("# Blank\n"))
        self.assertIn("No parameters are defined.", text)
        self.assertIn("No database connections.", text)
        self.assertIn("No API connections.", text)
        self.assertIn("No steps are defined.", text)
        self.assertNotIn("## Workflow groups", text)
        self.assertNotIn("## Canvas notes", text)
        with self.assertRaisesRegex(ProjectError, "project must be an object"):
            workflow_markdown("nope")

    def test_export_writes_default_and_custom_paths(self):
        default = export_workflow_docs(self.project, self.tmp)
        self.assertEqual(default.parent, self.tmp)
        self.assertEqual(default.name, "Sales-bundle-workflow.md")
        self.assertEqual(default.read_text(encoding="utf-8"), workflow_markdown(self.project, str(self.tmp)))
        named = export_workflow_docs(self.project, self.tmp, project_name="sales_report")
        self.assertEqual(named.name, "sales_report-workflow.md")
        relative = export_workflow_docs(self.project, self.tmp, "docs/flow")
        self.assertEqual(relative, self.tmp / "docs" / "flow.md")
        self.assertTrue(relative.is_file())
        docs_dir = self.tmp / "docs_dir"
        docs_dir.mkdir()
        in_dir = export_workflow_docs(self.project, self.tmp, docs_dir)
        self.assertEqual(in_dir, docs_dir / "Sales-bundle-workflow.md")
        with self.assertRaisesRegex(ProjectError, "Choose a folder"):
            export_workflow_docs(self.project, "")
        with self.assertRaisesRegex(ProjectError, "project must be an object"):
            export_workflow_docs([], self.tmp)


class BackupHistoryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.path = self.tmp / "history.pymorph"
        self.first = make_project()
        self.first["api_connections"][0]["header_value"] = "old-header-secret"
        save_project_file(self.first, str(self.path))
        self.second = make_project()
        self.second["name"] = "Sales bundle v2"
        self.second["description"] = "Updated description."
        self.second["params"][0]["default"] = "10"
        self.second["params"].append({"name": "region", "default": "West", "description": "Region"})
        self.second["connections"][0]["password"] = "new-db-secret"
        self.second["connections"][0]["host"] = "db2.example"
        self.second["connections"].append(
            {"id": "conn_mysql", "name": "MySQL", "kind": "mysql", "host": "mysql.example", "database": "shop", "user": "root", "password": "mysql-secret"}
        )
        self.second["api_connections"] = [
            {
                "id": "api1",
                "name": "Shop API v2",
                "base_url": "https://api.example.com",
                "auth_type": "header",
                "token": "",
                "header_name": "X-Key",
                "header_value": "new-header-secret",
                "headers": [
                    {"name": "X-Extra", "value": "no"},
                    {"name": "Authorization", "value": "Bearer new-bearer-secret"},
                ],
            }
        ]
        # Remove the plugin step, change one step's name/disabled/config, add a step.
        self.second["steps"] = [step for step in self.second["steps"] if step["id"] != "plugin_rule"]
        self.second["steps"][0]["name"] = "Load orders v2"
        self.second["steps"][1]["config"]["expression"] = "[amount] * 3"
        self.second["steps"][1]["config"]["password"] = "new-step-secret"
        self.second["steps"][1]["disabled"] = True
        self.second["steps"].append(
            {
                "id": "check",
                "type": "check",
                "name": "Check data",
                "config": {"checks": [{"type": "row_count", "op": "gte", "value": 1}]},
            }
        )
        self.second["groups"][0]["name"] = "Prepare v2"
        self.second["notes"][0]["text"] = "New note."
        save_project_file(self.second, str(self.path))
        self.backups = list_backups(self.path)
        self.assertEqual(len(self.backups), 1)
        self.backup_name = self.backups[0]["name"]

    def tearDown(self):
        self._tmp.cleanup()

    def test_read_backup_and_compare_changes(self):
        backup = read_backup(self.path, self.backup_name)
        self.assertEqual(backup["name"], "Sales bundle")
        self.assertEqual(backup["description"], "Monthly sales workflow.")
        result = compare_backup(self.path, self.backup_name)
        self.assertEqual(set(result), {"backup", "current", "diff", "identical"})
        self.assertFalse(result["identical"])
        self.assertEqual(result["backup"]["name"], self.backup_name)
        self.assertEqual(result["current"]["path"], str(self.path.resolve()))
        self.assertEqual(result["current"]["name"], "Sales bundle v2")
        diff = result["diff"]
        self.assertFalse(diff["identical"])
        self.assertEqual(diff["name"], {"before": "Sales bundle", "after": "Sales bundle v2"})
        self.assertEqual(diff["description"], {"before": "Monthly sales workflow.", "after": "Updated description."})
        self.assertEqual(diff["summary"]["steps_added"], 1)
        self.assertEqual(diff["summary"]["steps_removed"], 1)
        self.assertEqual(diff["summary"]["steps_changed"], 2)
        self.assertEqual([item["id"] for item in diff["steps"]["added"]], ["check"])
        self.assertEqual([item["id"] for item in diff["steps"]["removed"]], ["plugin_rule"])
        self.assertEqual([item["id"] for item in diff["steps"]["changed"]], ["load", "double"])
        self.assertFalse(diff["steps"]["order_changed"])

        changed = {item["id"]: item for item in diff["steps"]["changed"]}
        self.assertEqual(changed["load"]["fields"], [{"field": "name", "before": "Load orders", "after": "Load orders v2"}])
        self.assertEqual(changed["double"]["fields"], [{"field": "disabled", "before": False, "after": True}])
        config_changes = {item["key"]: item for item in changed["double"]["config"]}
        self.assertEqual(
            config_changes["expression"],
            {"key": "expression", "before": "[amount] * 2", "after": "[amount] * 3"},
        )
        self.assertEqual(config_changes["password"], {"key": "password", "after": "***"})

        self.assertEqual(len(diff["params"]["added"]), 1)
        self.assertEqual(diff["params"]["added"][0]["name"], "region")
        self.assertEqual(diff["params"]["changed"][0]["changes"][0]["field"], "default")
        conn_changes = {item["id"]: item for item in diff["connections"]["changed"]}
        conn_fields = {item["field"]: item for item in conn_changes["conn_pg"]["changes"]}
        self.assertEqual(conn_fields["host"]["before"], "db.example")
        self.assertEqual(conn_fields["host"]["after"], "db2.example")
        self.assertEqual(conn_fields["password"], {"field": "password", "before": "***", "after": "***"})
        self.assertEqual([item["id"] for item in diff["connections"]["added"]], ["conn_mysql"])
        api_changes = diff["api_connections"]["changed"][0]
        api_fields = {item["field"]: item for item in api_changes["changes"]}
        self.assertEqual(api_fields["header_value"]["before"], "***")
        self.assertEqual(api_fields["header_value"]["after"], "***")
        self.assertEqual(api_fields["token"]["before"], "***")
        self.assertEqual(api_fields["token"]["after"], "***")
        self.assertEqual(api_fields["headers"]["before"][1]["value"], "***")
        self.assertEqual(api_fields["headers"]["after"][1]["value"], "***")
        self.assertEqual(api_fields["token"]["before"], "***")
        self.assertEqual(diff["groups"]["changed"][0]["id"], "g1")
        self.assertEqual(diff["notes"]["changed"][0]["id"], "n1")

        packed = json.dumps(result)
        for secret in (
            "literal-db-secret",
            "new-db-secret",
            "old-header-secret",
            "literal-api-token",
            "literal-header-token",
            "mysql-secret",
            "new-header-secret",
            "new-bearer-secret",
            "new-step-secret",
            "env-secret-value",
        ):
            self.assertNotIn(secret, packed)

    def test_compare_identical_and_custom_current(self):
        backup = read_backup(self.path, self.backup_name)
        same = compare_backup(self.path, self.backup_name, current=backup)
        self.assertTrue(same["identical"])
        self.assertTrue(same["diff"]["identical"])
        self.assertTrue(diff_projects(backup, backup)["identical"])
        # The saved current project still differs from the backup.
        self.assertFalse(compare_backup(self.path, self.backup_name)["identical"])
        with self.assertRaisesRegex(ProjectError, "project object"):
            compare_backup(self.path, self.backup_name, current="nope")

    def test_diff_order_change_and_no_changes(self):
        before = make_project()
        after = make_project()
        self.assertTrue(diff_projects(before, after)["identical"])
        after["steps"][0], after["steps"][1] = after["steps"][1], after["steps"][0]
        diff = diff_projects(before, after)
        self.assertFalse(diff["identical"])
        self.assertTrue(diff["steps"]["order_changed"])
        self.assertEqual(diff["steps"]["changed"], [])
        self.assertEqual(diff_projects(before, {})["summary"]["steps_removed"], len(before["steps"]))
        self.assertTrue(diff_projects(None, None)["identical"])

    def test_backup_name_validation_and_restore(self):
        for bad in ("", "..", "../history.pymorph", "sub/name.bak", "sub\\name.bak", "missing.bak"):
            with self.subTest(bad=bad):
                with self.assertRaises(ProjectError):
                    read_backup(self.path, bad)
                with self.assertRaises(ProjectError):
                    compare_backup(self.path, bad)
                with self.assertRaises(ProjectError):
                    restore_backup(self.path, bad)
        restored = restore_backup(self.path, self.backup_name)
        self.assertEqual(restored, self.path.resolve())
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["name"], "Sales bundle")
        self.assertTrue(compare_backup(self.path, self.backup_name)["identical"])


class BackupUrlMaskingTests(unittest.TestCase):
    def test_backup_compare_masks_url_credentials_and_query_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "urls.pymorph"
            first = make_project()
            first["api_connections"][0]["base_url"] = "https://api.example.com/v1?api_key=old-query-secret"
            first["steps"][0]["config"]["path"] = "sftp://bob:old-sftp-secret@old.example/orders.csv"
            save_project_file(first, str(path))
            second = make_project()
            second["api_connections"][0]["base_url"] = "https://api.example.com/v2?api_key=new-query-secret"
            second["steps"][0]["config"]["path"] = "sftp://bob:new-sftp-secret@new.example/orders.csv"
            save_project_file(second, str(path))
            backups = list_backups(path)
            self.assertTrue(backups)
            payload = compare_backup(path, backups[0]["name"])
            packed = json.dumps(payload)
            for secret in ("old-query-secret", "new-query-secret", "old-sftp-secret", "new-sftp-secret"):
                self.assertNotIn(secret, packed)
            self.assertFalse(payload["identical"])
            self.assertIn("https://api.example.com/v1?api_key=***", packed)
            self.assertIn("https://api.example.com/v2?api_key=***", packed)
            self.assertIn("sftp://bob:***@old.example/orders.csv", packed)
            self.assertIn("sftp://bob:***@new.example/orders.csv", packed)


if __name__ == "__main__":
    unittest.main()
