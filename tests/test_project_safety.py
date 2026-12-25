"""Tests for backups, run locks, recent projects, and table diff."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from pymorph.backups import BACKUP_DIR_NAME, list_backups, make_backup, restore_backup
from pymorph.diff import diff_tables
from pymorph.locks import LockBusy, acquire_project_lock, lock_path, lock_status
from pymorph.recent import list_recent, record_recent
from pymorph.table import ProjectError, Table

try:
    from tests.support import env_overrides
except ImportError:  # unittest discovery with tests/ as the top-level folder
    from support import env_overrides


class BackupTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.project = self.tmp / "sales.pymorph"

    def tearDown(self):
        self._tmp.cleanup()

    def test_backup_only_on_change_and_list(self):
        self.assertIsNone(make_backup(self.project))
        self.project.write_text("one", encoding="utf-8")
        self.assertIsNone(make_backup(self.project, previous_text="one"))
        backup_dir = self.tmp / BACKUP_DIR_NAME
        self.assertFalse(backup_dir.exists())
        first = make_backup(self.project)
        self.assertIsNotNone(first)
        self.assertTrue(first.is_file())
        self.assertEqual(first.read_text(encoding="utf-8"), "one")
        self.assertEqual(first.parent, backup_dir.resolve())
        listed = list_backups(self.project)
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0]["name"], first.name)
        self.assertTrue(listed[0]["created_at"].endswith("Z"))
        self.assertEqual(listed[0]["size"], 3)

    def test_rotation_keeps_newest_and_newest_first(self):
        self.project.write_text("one", encoding="utf-8")
        make_backup(self.project)
        self.project.write_text("two", encoding="utf-8")
        second = make_backup(self.project, keep=2)
        self.project.write_text("three", encoding="utf-8")
        third = make_backup(self.project, keep=2)
        self.project.write_text("four", encoding="utf-8")
        fourth = make_backup(self.project, keep=2)
        names = [item["name"] for item in list_backups(self.project)]
        self.assertEqual(len(names), 2)
        self.assertEqual(names, [fourth.name, third.name])
        self.assertNotIn(second.name, names)
        self.assertEqual(fourth.read_text(encoding="utf-8"), "four")
        self.assertEqual(third.read_text(encoding="utf-8"), "three")

    def test_restore_and_validation(self):
        self.project.write_text("old", encoding="utf-8")
        backup = make_backup(self.project)
        self.project.write_text("new", encoding="utf-8")
        restored = restore_backup(self.project, backup.name)
        self.assertEqual(restored, self.project.resolve())
        self.assertEqual(self.project.read_text(encoding="utf-8"), "old")
        for bad in ("", "../evil", "sub/file.bak", "..", "missing.pymorph.bak"):
            with self.assertRaises(ProjectError):
                restore_backup(self.project, bad)


class LockTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.project = self.tmp / "flow.pymorph"
        self.locks = self.tmp / "locks"

    def tearDown(self):
        self._tmp.cleanup()

    def test_acquire_conflict_release_and_status(self):
        first = acquire_project_lock(self.project, owner="run", folder=self.locks)
        self.assertTrue(first.lock_file.is_file())
        self.assertEqual(first.lock_file, lock_path(self.project, self.locks))
        status = lock_status(self.project, folder=self.locks)
        self.assertIsNotNone(status)
        self.assertFalse(status["stale"])
        self.assertEqual(status["owner"], "run")
        with self.assertRaises(LockBusy) as caught:
            acquire_project_lock(self.project, owner="cli", folder=self.locks)
        self.assertIn("Another run is already active", str(caught.exception))
        self.assertIn("owner run", str(caught.exception))
        self.assertEqual(caught.exception.owner, "run")
        self.assertEqual(caught.exception.project_path, str(self.project.resolve()))
        first.release()
        first.release()
        self.assertIsNone(lock_status(self.project, folder=self.locks))
        second = acquire_project_lock(self.project, owner="cli", folder=self.locks)
        second.release()

    def test_stale_lock_is_replaced(self):
        lock = acquire_project_lock(self.project, owner="old", folder=self.locks)
        lock.lock_file.write_text(
            json.dumps({"pid": 2**31 - 1, "owner": "dead", "started_at": 1, "project": str(self.project), "token": "x"}),
            encoding="utf-8",
        )
        fresh = acquire_project_lock(self.project, folder=self.locks)
        self.assertNotEqual(fresh.token, "x")
        fresh.release()
        held = acquire_project_lock(self.project, folder=self.locks, stale_seconds=1000)
        with self.assertRaises(LockBusy):
            acquire_project_lock(self.project, folder=self.locks, stale_seconds=1000)
        held.release()
        with env_overrides(PYMORPH_LOCK_STALE_SECONDS="0"):
            stale = acquire_project_lock(self.project, folder=self.locks, stale_seconds=0)
            self.assertTrue(lock_status(self.project, folder=self.locks)["stale"])
            stale.release()

    def test_release_does_not_remove_other_lock(self):
        first = acquire_project_lock(self.project, folder=self.locks)
        first.lock_file.unlink()
        second = acquire_project_lock(self.project, folder=self.locks)
        first.release()
        self.assertTrue(second.lock_file.is_file())
        second.release()


class RecentTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self._env = env_overrides(PYMORPH_DATA_DIR=str(self.tmp / "runtime"))
        self._env.__enter__()
        self.a = self.tmp / "a.pymorph"
        self.b = self.tmp / "b.pymorph"
        self.a.write_text("{}", encoding="utf-8")
        self.b.write_text("{}", encoding="utf-8")

    def tearDown(self):
        self._env.__exit__(None, None, None)
        self._tmp.cleanup()

    def test_order_dedupe_missing_and_limit(self):
        self.assertEqual(record_recent(""), [])
        record_recent(str(self.a), "A")
        record_recent(str(self.b), "B")
        entries = record_recent(str(self.a), "A again")
        self.assertEqual([item["path"] for item in entries], [str(self.a.resolve()), str(self.b.resolve())])
        self.assertEqual(entries[0]["name"], "A again")
        self.assertTrue(entries[0]["opened_at"].endswith("Z"))
        self.b.unlink()
        self.assertEqual([item["path"] for item in list_recent()], [str(self.a.resolve())])
        for index in range(12):
            path = self.tmp / f"extra{index}.pymorph"
            path.write_text("{}", encoding="utf-8")
            record_recent(str(path))
        recent = list_recent()
        self.assertEqual(len(recent), 10)
        self.assertEqual(recent[0]["path"], str((self.tmp / "extra11.pymorph").resolve()))

    def test_corrupt_file_is_ignored(self):
        runtime = Path(os.environ["PYMORPH_DATA_DIR"])
        runtime.mkdir(parents=True, exist_ok=True)
        (runtime / "recent.json").write_text("{bad", encoding="utf-8")
        self.assertEqual(list_recent(), [])


class DiffTests(unittest.TestCase):
    def test_identical_and_changed_cells(self):
        table = {"columns": ["id", "amount"], "rows": [[1, 10], [2, 20]]}
        identical = diff_tables(table, table)
        self.assertTrue(identical["same"])
        self.assertEqual(identical["changed_count"], 0)

        after = {"columns": ["id", "amount"], "rows": [[1, 10], [2, 25]]}
        changed = diff_tables(table, after)
        self.assertFalse(changed["same"])
        self.assertEqual(changed["changed_count"], 1)
        self.assertEqual(
            changed["changed_rows"],
            [{"row": 2, "cells": [{"column": "amount", "before": 20, "after": 25}]}],
        )
        self.assertEqual(changed["added_count"], 0)
        self.assertEqual(changed["removed_count"], 0)

    def test_filter_added_and_added_column(self):
        before = {"columns": ["id", "amount"], "rows": [[1, 10], [2, 20], [3, 30]]}
        filtered = {"columns": ["id", "amount"], "rows": [[1, 10], [3, 30]]}
        result = diff_tables(before, filtered)
        self.assertEqual(result["removed_count"], 1)
        self.assertEqual(result["removed_rows"], [[2, 20]])
        self.assertEqual(result["added_count"], 0)

        with_column = {"columns": ["id", "amount", "note"], "rows": [[1, 10, "a"], [2, 20, "b"], [3, 30, "c"]]}
        col_result = diff_tables(before, with_column)
        self.assertEqual(col_result["columns_added"], ["note"])
        self.assertEqual(col_result["columns_removed"], [])
        self.assertEqual(col_result["added_count"], 0)
        self.assertEqual(col_result["removed_count"], 0)
        self.assertFalse(col_result["same"])

        with_extra = {"columns": ["id", "amount"], "rows": [[1, 10], [2, 20], [3, 30], [4, 40]]}
        added = diff_tables(before, with_extra)
        self.assertEqual(added["added_count"], 1)
        self.assertEqual(added["added_rows"], [[4, 40]])

    def test_limit_no_common_columns_and_table_object(self):
        before = {"columns": ["id"], "rows": [[1], [2], [3], [4], [5]]}
        after = {"columns": ["id"], "rows": [[1]]}
        limited = diff_tables(before, after, limit=2)
        self.assertEqual(limited["removed_count"], 4)
        self.assertEqual(len(limited["removed_rows"]), 2)
        self.assertTrue(limited["truncated"])

        left = Table(["a"], [[1], [2]])
        right = Table(["b"], [[3]])
        no_common = diff_tables(left, right, limit=50)
        self.assertEqual(no_common["columns_added"], ["b"])
        self.assertEqual(no_common["columns_removed"], ["a"])
        self.assertEqual(no_common["added_count"], 1)
        self.assertEqual(no_common["removed_count"], 2)
        self.assertEqual(no_common["added_rows"], [[3]])


if __name__ == "__main__":
    unittest.main()
