"""Tests for cloud exports to S3 and SFTP."""

from __future__ import annotations

import logging
import os
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from pymorph.sources import display_path, load_table, write_table
from pymorph.table import StepError, Table
from tests.support import SftpHarness, env_overrides, has_module

TABLE = Table(["id", "name", "amount"], [[1, "Ann", 10.5], [2, "Bob", 20]])


@unittest.skipUnless(has_module("boto3") and has_module("moto"), "live S3 export test needs the boto3 and moto packages")
class CloudExportS3Tests(unittest.TestCase):
    def setUp(self):
        from moto.server import ThreadedMotoServer

        self.server = ThreadedMotoServer(ip_address="127.0.0.1", port=0, verbose=False)
        self.server.start()
        host, port = self.server.get_host_and_port()
        endpoint = f"http://{host}:{port}"
        env = {
            "AWS_ACCESS_KEY_ID": "testing",
            "AWS_SECRET_ACCESS_KEY": "testing",
            "AWS_SESSION_TOKEN": "testing",
            "AWS_DEFAULT_REGION": "us-east-1",
            "AWS_ENDPOINT_URL": endpoint,
            "AWS_ENDPOINT_URL_S3": endpoint,
        }
        self._old_env = {key: os.environ.get(key) for key in env}
        os.environ.update(env)
        import boto3

        self.client = boto3.client("s3")
        self.client.create_bucket(Bucket="pymorph-export-bucket")

    def tearDown(self):
        self.server.stop()
        for key, value in self._old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_s3_csv_roundtrip_with_real_boto3(self):
        target, count, fmt = write_table(
            TABLE, "s3://pymorph-export-bucket/exports/orders.csv", {"format": "auto"}, None
        )
        self.assertEqual(target, "s3://pymorph-export-bucket/exports/orders.csv")
        self.assertEqual((count, fmt), (2, "csv"))
        obj = self.client.get_object(Bucket="pymorph-export-bucket", Key="exports/orders.csv")
        body = obj["Body"].read()
        self.assertTrue(body.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"id,name,amount", body)

        loaded = load_table("s3://pymorph-export-bucket/exports/orders.csv", {"format": "auto"}, None)
        self.assertEqual(loaded.columns, ["id", "name", "amount"])
        self.assertEqual(loaded.rows, [[1, "Ann", 10.5], [2, "Bob", 20]])

    def test_s3_json_and_parquet_roundtrip(self):
        target, count, fmt = write_table(
            TABLE, "s3://pymorph-export-bucket/exports/orders.json", {"format": "auto"}, None
        )
        self.assertEqual((target, count, fmt), ("s3://pymorph-export-bucket/exports/orders.json", 2, "json"))
        loaded = load_table(target, {"format": "auto"}, None)
        self.assertEqual(loaded.columns, ["id", "name", "amount"])
        self.assertEqual(loaded.rows, [[1, "Ann", 10.5], [2, "Bob", 20]])

        target, count, fmt = write_table(
            TABLE, "s3://pymorph-export-bucket/exports/orders.parquet", {"format": "auto"}, None
        )
        self.assertEqual((count, fmt), (2, "parquet"))
        loaded = load_table(target, {"format": "auto"}, None)
        self.assertEqual(loaded.rows, [[1, "Ann", 10.5], [2, "Bob", 20]])

    def test_s3_path_without_extension_gets_format_extension(self):
        target, count, fmt = write_table(
            TABLE, "s3://pymorph-export-bucket/exports/orders", {"format": "csv"}, None
        )
        self.assertEqual(target, "s3://pymorph-export-bucket/exports/orders.csv")
        self.assertEqual((count, fmt), (2, "csv"))
        names = [item["Key"] for item in self.client.list_objects_v2(Bucket="pymorph-export-bucket").get("Contents", [])]
        self.assertIn("exports/orders.csv", names)

    def test_s3_invalid_path_and_partition_rejection(self):
        with self.assertRaisesRegex(StepError, r"Enter an S3 file path like s3://bucket/folder/file\.csv"):
            write_table(TABLE, "s3://pymorph-export-bucket", {"format": "csv"}, None)
        with self.assertRaisesRegex(StepError, "only available for local Parquet exports"):
            write_table(
                TABLE,
                "s3://pymorph-export-bucket/exports/by_id.parquet",
                {"format": "parquet", "partition_by": "id"},
                None,
            )

    def test_s3_missing_package_and_server_error(self):
        with mock.patch.dict("sys.modules", {"boto3": None}):
            with self.assertRaisesRegex(StepError, "S3 files need the 'boto3' package"):
                write_table(TABLE, "s3://pymorph-export-bucket/exports/orders.csv", {"format": "auto"}, None)

        class FailingClient:
            def put_object(self, **kwargs):
                raise RuntimeError("access denied")

        fake = types.ModuleType("boto3")
        fake.client = lambda name: FailingClient()
        with mock.patch.dict("sys.modules", {"boto3": fake}):
            with self.assertRaisesRegex(StepError, "Could not write S3 file 's3://bucket/key.csv': access denied"):
                write_table(TABLE, "s3://bucket/key.csv", {"format": "csv"}, None)

    def test_display_path_keeps_remote_urls(self):
        self.assertEqual(display_path("s3://bucket/folder/key.csv", "/tmp"), "s3://bucket/folder/key.csv")
        self.assertEqual(
            display_path("sftp://alice@host:2222/exports/key.csv", "/tmp"),
            "sftp://alice@host:2222/exports/key.csv",
        )


@unittest.skipUnless(has_module("paramiko"), "live SFTP export test needs the paramiko package")
class CloudExportSFTPTests(unittest.TestCase):
    def test_sftp_write_then_read_against_local_server(self):
        transport_logger = logging.getLogger("paramiko.transport")
        old_level = transport_logger.level
        transport_logger.setLevel(logging.CRITICAL)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "sftp"
            (root / "exports").mkdir(parents=True)
            # The shared test server only opens files that already exist.
            (root / "exports" / "orders.csv").write_bytes(b"")
            server = SftpHarness(str(root)).start()
            old_password = os.environ.get("PYMORPH_SFTP_PASSWORD")
            old_key = os.environ.get("PYMORPH_SFTP_KEY")
            try:
                os.environ["PYMORPH_SFTP_PASSWORD"] = server.password
                os.environ.pop("PYMORPH_SFTP_KEY", None)
                url = f"sftp://{server.username}@127.0.0.1:{server.port}/exports/orders.csv"
                target, count, fmt = write_table(TABLE, url, {"format": "auto"}, None)
                self.assertEqual((target, count, fmt), (url, 2, "csv"))
                self.assertTrue((root / "exports" / "orders.csv").is_file())
                loaded = load_table(url, {"format": "auto"}, None)
                self.assertEqual(loaded.columns, ["id", "name", "amount"])
                self.assertEqual(loaded.rows, [[1, "Ann", 10.5], [2, "Bob", 20]])

                with self.assertRaisesRegex(StepError, "Could not write SFTP file"):
                    # The folder is missing, and the shared test server has no mkdir support.
                    write_table(
                        TABLE,
                        f"sftp://{server.username}@127.0.0.1:{server.port}/new/orders.csv",
                        {"format": "csv"},
                        None,
                    )
            finally:
                transport_logger.setLevel(old_level)
                if old_password is None:
                    os.environ.pop("PYMORPH_SFTP_PASSWORD", None)
                else:
                    os.environ["PYMORPH_SFTP_PASSWORD"] = old_password
                if old_key is None:
                    os.environ.pop("PYMORPH_SFTP_KEY", None)
                else:
                    os.environ["PYMORPH_SFTP_KEY"] = old_key
                server.stop()

    def test_sftp_uses_credentials_from_project_dotenv(self):
        transport_logger = logging.getLogger("paramiko.transport")
        old_level = transport_logger.level
        transport_logger.setLevel(logging.CRITICAL)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "sftp"
            project = Path(tmp) / "project"
            (root / "exports").mkdir(parents=True)
            project.mkdir()
            (root / "exports" / "orders.csv").write_bytes(b"")
            (project / ".env").write_text(
                f"PYMORPH_SFTP_PASSWORD={SftpHarness.password}\n", encoding="utf-8"
            )
            server = SftpHarness(str(root)).start()
            try:
                with env_overrides(PYMORPH_SFTP_PASSWORD=None, PYMORPH_SFTP_KEY=None):
                    url = f"sftp://{SftpHarness.username}@127.0.0.1:{server.port}/exports/orders.csv"
                    target, count, fmt = write_table(TABLE, url, {"format": "auto"}, str(project))
                    self.assertEqual((target, count, fmt), (url, 2, "csv"))
                    loaded = load_table(url, {"format": "auto"}, str(project))
                    self.assertEqual(loaded.columns, ["id", "name", "amount"])
                    self.assertEqual(loaded.rows, [[1, "Ann", 10.5], [2, "Bob", 20]])

                    bad_url = (
                        f"sftp://{SftpHarness.username}:url-secret@127.0.0.1:{server.port}/new/orders.csv"
                    )
                    with self.assertRaises(StepError) as caught:
                        write_table(TABLE, bad_url, {"format": "csv"}, str(project))
                    self.assertIn("Could not write SFTP file", str(caught.exception))
                    self.assertNotIn("url-secret", str(caught.exception))
                    self.assertIn(f"{SftpHarness.username}:***@", str(caught.exception))
            finally:
                transport_logger.setLevel(old_level)
                server.stop()

    def test_sftp_invalid_paths_missing_package_and_new_folders(self):
        with self.assertRaisesRegex(StepError, r"Enter an SFTP file path like sftp://user@host/folder/file\.csv"):
            write_table(TABLE, "sftp://alice@host", {"format": "csv"}, None)
        with self.assertRaisesRegex(StepError, "The SFTP port must be a whole number between 1 and 65535"):
            write_table(TABLE, "sftp://alice@host:bad/orders.csv", {"format": "csv"}, None)
        with self.assertRaisesRegex(StepError, "only available for local Parquet exports"):
            write_table(TABLE, "sftp://alice@host/orders.parquet", {"format": "parquet", "partition_by": "id"}, None)
        with mock.patch.dict("sys.modules", {"paramiko": None}):
            with self.assertRaisesRegex(StepError, "SFTP files need the 'paramiko' package"):
                write_table(TABLE, "sftp://alice@host/folder/orders.csv", {"format": "csv"}, None)

        log: list = []

        class FakeRemoteFile:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def write(self, data):
                log.append(("write", bytes(data)))

        class FakeSFTP:
            def stat(self, path):
                log.append(("stat", path))
                raise OSError("missing")

            def mkdir(self, path):
                log.append(("mkdir", path))

            def open(self, path, mode):
                log.append(("open", path, mode))
                return FakeRemoteFile()

            def close(self):
                log.append(("sftp.close",))

        class FakeSSH:
            def set_missing_host_key_policy(self, policy):
                log.append(("policy", policy))

            def connect(self, **kwargs):
                log.append(("connect", kwargs))

            def open_sftp(self):
                log.append(("open_sftp",))
                return FakeSFTP()

            def close(self):
                log.append(("ssh.close",))

        paramiko = types.ModuleType("paramiko")
        paramiko.SSHClient = FakeSSH
        paramiko.AutoAddPolicy = lambda: "auto-add-policy"
        env = {"PYMORPH_SFTP_PASSWORD": "pw", "PYMORPH_SFTP_KEY": ""}
        with mock.patch.dict("sys.modules", {"paramiko": paramiko}), mock.patch.dict(os.environ, env, clear=False):
            os.environ.pop("PYMORPH_SFTP_KEY", None)
            target, count, fmt = write_table(
                TABLE, "sftp://alice@host:2222/new/folder/orders.csv", {"format": "csv"}, None
            )
        self.assertEqual((target, count, fmt), ("sftp://alice@host:2222/new/folder/orders.csv", 2, "csv"))
        self.assertEqual([entry for entry in log if entry[0] == "connect"][0][1]["password"], "pw")
        self.assertEqual([entry for entry in log if entry[0] == "connect"][0][1]["port"], 2222)
        self.assertIn(("mkdir", "/new"), log)
        self.assertIn(("mkdir", "/new/folder"), log)
        self.assertIn(("open", "/new/folder/orders.csv", "wb"), log)
        written = b"".join(entry[1] for entry in log if entry[0] == "write")
        self.assertIn(b"id,name,amount", written)
        self.assertIn(("sftp.close",), log)
        self.assertIn(("ssh.close",), log)


class CloudExportSharedTests(unittest.TestCase):
    def test_local_export_still_works_and_remote_partition_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = str(Path(tmp).resolve())
            target, count, fmt = write_table(TABLE, "local.csv", {"format": "auto"}, tmp)
            self.assertEqual(Path(target), Path(tmp).resolve() / "local.csv")
            self.assertEqual((count, fmt), (2, "csv"))
            self.assertTrue(Path(target).is_file())
        for scheme in ("s3://bucket/folder/file.parquet", "sftp://alice@host/folder/file.parquet"):
            with self.subTest(scheme=scheme):
                with self.assertRaisesRegex(StepError, "only available for local Parquet exports"):
                    write_table(TABLE, scheme, {"format": "parquet", "partition_by": "id"}, None)


if __name__ == "__main__":
    unittest.main()
