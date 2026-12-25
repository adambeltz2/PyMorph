"""Tests for remote S3/SFTP source loading with fake modules, and Parquet preview streaming."""

from __future__ import annotations

import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from pymorph.sources import load_table, load_table_info
from pymorph.table import StepError, Table


class FakeBody:
    def __init__(self, data: bytes):
        self.data = data

    def read(self) -> bytes:
        return self.data


class RemoteSourceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.csv = b"id,name,amount\n1,Ann,10.5\n2,Bob,20\n3,Cy,7\n"

    def tearDown(self):
        self._tmp.cleanup()

    def test_s3_csv_preview_and_missing_package(self):
        calls: list = []
        payload = self.csv

        class FakeClient:
            def get_object(self, Bucket, Key):  # noqa: N803 - boto3 names
                calls.append((Bucket, Key))
                return {"Body": FakeBody(payload)}

        boto3 = types.ModuleType("boto3")
        boto3.client = lambda name: FakeClient()
        with mock.patch.dict(sys.modules, {"boto3": boto3}):
            table, warnings = load_table_info(
                "s3://demo-bucket/folder/orders.csv", {"format": "auto"}, None, preview_rows=2
            )
            self.assertEqual(table.columns, ["id", "name", "amount"])
            self.assertEqual(table.rows, [[1, "Ann", 10.5], [2, "Bob", 20]])
            self.assertEqual(warnings, ["Preview read the first 2 rows of this CSV source. Press Run to use all 3 rows."])
            full = load_table("s3://demo-bucket/folder/orders.csv", {"format": "auto"}, None)
            self.assertEqual(len(full.rows), 3)
            self.assertEqual(calls[0], ("demo-bucket", "folder/orders.csv"))
        with mock.patch.dict(sys.modules, {"boto3": None}):
            with self.assertRaisesRegex(StepError, "S3 files need the 'boto3' package"):
                load_table("s3://demo-bucket/folder/orders.csv", {"format": "auto"}, None)
        with self.assertRaisesRegex(StepError, "s3://bucket/folder/file.csv"):
            load_table("s3://demo-bucket", {"format": "auto"}, None)

    def test_sftp_csv_password_and_key_and_errors(self):
        log: list = []

        class FakeRemoteFile:
            def __init__(self, data):
                self.data = data

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return self.data

        class FakeSFTP:
            def open(self, path, mode):
                log.append(("open", path, mode))
                return FakeRemoteFile(self_csv)

            def close(self):
                log.append(("sftp.close",))

        self_csv = self.csv

        class FakeSSH:
            def set_missing_host_key_policy(self, policy):
                log.append(("policy", policy))

            def connect(self, **kwargs):
                log.append(("connect", kwargs))
                if kwargs.get("hostname") == "bad.test":
                    raise RuntimeError("host unreachable")

            def open_sftp(self):
                log.append(("open_sftp",))
                return FakeSFTP()

            def close(self):
                log.append(("ssh.close",))

        paramiko = types.ModuleType("paramiko")
        paramiko.SSHClient = FakeSSH
        paramiko.AutoAddPolicy = lambda: "auto-add-policy"
        env = {"PYMORPH_SFTP_PASSWORD": "pw", "PYMORPH_SFTP_KEY": ""}
        with mock.patch.dict(sys.modules, {"paramiko": paramiko}), mock.patch.dict(os.environ, env, clear=False):
            os.environ.pop("PYMORPH_SFTP_KEY", None)
            table = load_table("sftp://alice@example.test:2222/exports/orders.csv", {"format": "auto"}, None)
            self.assertEqual(len(table.rows), 3)
            connect = [entry for entry in log if entry[0] == "connect"][0][1]
            self.assertEqual(connect["hostname"], "example.test")
            self.assertEqual(connect["port"], 2222)
            self.assertEqual(connect["username"], "alice")
            self.assertEqual(connect["password"], "pw")
            self.assertNotIn("key_filename", connect)
            self.assertIn(("open", "/exports/orders.csv", "rb"), log)
            self.assertIn(("sftp.close",), log)
            self.assertIn(("ssh.close",), log)

            log.clear()
            os.environ["PYMORPH_SFTP_KEY"] = "/home/alice/.ssh/id_ed25519"
            load_table("sftp://alice@example.test/exports/orders.csv", {"format": "auto"}, None)
            connect = [entry for entry in log if entry[0] == "connect"][0][1]
            self.assertEqual(connect["key_filename"], "/home/alice/.ssh/id_ed25519")
            self.assertNotIn("password", connect)

            with self.assertRaisesRegex(StepError, "Could not connect to SFTP server 'bad.test'"):
                load_table("sftp://alice@bad.test/orders.csv", {"format": "auto"}, None)
        with mock.patch.dict(sys.modules, {"paramiko": None}):
            with self.assertRaisesRegex(StepError, "SFTP files need the 'paramiko' package"):
                load_table("sftp://alice@example.test/orders.csv", {"format": "auto"}, None)
        with self.assertRaisesRegex(StepError, "sftp://user@host/folder/file.csv"):
            load_table("sftp://example.test", {"format": "auto"}, None)

    def test_parquet_preview_reads_batches_and_caps_rows(self):
        import pyarrow.parquet as pq

        rows = [[index, f"row {index}"] for index in range(300)]
        from pymorph.sources import write_table

        path, count, _fmt = write_table(Table(["id", "name"], rows), "big.parquet", {"format": "parquet"}, str(self.tmp))
        self.assertEqual(count, 300)
        with mock.patch.object(pq.ParquetFile, "read", side_effect=AssertionError("full read must not run")):
            table, warnings = load_table_info(path, {"format": "auto"}, str(self.tmp), preview_rows=50)
            self.assertEqual(len(table.rows), 50)
            self.assertEqual(table.rows[-1], [49, "row 49"])
            self.assertEqual(
                warnings,
                ["Preview read the first 50 rows of this Parquet source. Press Run to use all 300 rows."],
            )
            full = load_table(path, {"format": "auto"}, str(self.tmp))
            self.assertEqual(len(full.rows), 300)


if __name__ == "__main__":
    unittest.main()
