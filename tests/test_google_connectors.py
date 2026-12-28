"""Google Sheets and BigQuery connector tests (local mock Google server only)."""

from __future__ import annotations

import base64
import hashlib
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, unquote, urlsplit

from pymorph.apis import (
    clean_api_connection,
    fetch_api_table,
    list_bigquery_datasets,
    list_bigquery_tables,
    list_google_sheet_tabs,
    plan_api_export,
    plan_api_request,
    send_api_table,
    test_api_connection,
)
from pymorph.bundles import export_project_bundle
from pymorph.docs_export import workflow_markdown
from pymorph.google import (
    SHA256_DIGEST_INFO,
    bigquery_insert_id,
    bigquery_to_table,
    build_service_account_jwt,
    clear_token_cache,
    load_service_account,
    rsa_private_numbers,
    sheets_to_table,
    spreadsheet_id,
)
from pymorph.projects import load_project_file, new_project, normalize_project, save_project_file
from pymorph.runner import run_project
from pymorph.table import ProjectError, StepError, Table
from tests.support import ROOT, env_overrides

TEST_PRIVATE_KEY = """-----BEGIN PRIVATE KEY-----
MIIEvAIBADANBgkqhkiG9w0BAQEFAASCBKYwggSiAgEAAoIBAQDLb5NwSUhfGO2M
rkyRK5C+H0linuUGAdt4j1T+Uvr8qNoKIYtkyz0Epb8tb6qSTJfSpQWUrWkXlR+t
OvjYOTRiRMm+D6cT5V3ZvKWx/XU6ZQTdnRYmuthEn73SDeWHdN2k487fMD3n37Jx
x/W2wYe0GzNwSSeFI27AeXe8deUt/npYzqO7Q034zACdYB0NNMhGgyD4D8p0iL5O
Kq0LyVBZ+YxuKzsn1Hq7FJk2Pd4XjC8sheqajpjoJX4cKU6KAldm4+bDPQB4UfOV
O1I7vUmmk1a5+T0QGHSCSQ2Ltxbjmgcl8spV6NcNm8qqN4CJfgA8YwKaj/3FSUz5
dWyel4vFAgMBAAECggEADdE5+yQrE3Ryu/2hqzGBjvw6hIWEyivpn25iyDRUIkGI
r6v4FwQ71Hs6eShOtkmX/UFil+bQTr787Avnl24JOgxwhGV1RGNthKqsuWJc6jau
xiuTc9V4d26/GouBlbnxDPBBHoUdC0j1CofZj0xlPm0jiQKa+c6+iLmnUYhTZNR3
NEmt8wRTjZN8xeuQb4ZlYmS8AeSNLXCddRF6phvU2I+G+12+fdh5dznC1UMiwdxy
qcQPNJKOn4CqC00yxXtDYdYvXcUDZhJsX4SQMjmQ+ugIlWkQuFIyrHzISPpY3lRB
+2Mqn9GzH3DDwq+cHpMBsg1nLOmYVL+jcl2KYg8FQQKBgQDkZfCso03gqpH0pD2d
u2gFE6ps1bKR0pHkav0t8v1xPJjQ4L/6AQW6/E03xqvlZBDmyBkYX4Abf0LTlffX
oRFL+tuoiswn7AazqDqp4w0hhNkdp8W4uTLt+9u8g+jEoiY+Fw3gUVZe4Z3ffTCz
gMc3aQOmUawTupkln8wprEdiQQKBgQDkBV0jo8EdqDsIfBHthYqhBRbDxSmksrZQ
c7zVHYNzxmJMIRFfHDLYUfBXEWVtaEmMRdg9pBn3dgKniRkW8OBRBSO1LBF7Po/6
yRNdjMsPgPsVJMw7fiOJvDBWlG3s/usIaeJIRDDCjjMxIKtAy4OZA/bkLoFpOViu
Y1aaQiGAhQKBgGV6HWq2y90sK9kkN/Qi1d6blDby43oCsqtoFcEamxx6rfLwSJuN
ZLxlaPGFJc6vnQrMkMnRdJvC+TAFC68UcxjtBjdmI7sBFSExd48PwD/KRKT2a9Td
BBHUuxaRDRSAbrlbiODHgrZ5S6mGd+LpLpoh4Gs/ElNZrr2WuCEz2CuBAoGATdlC
9lMHML/p/7iUSlqofNcG8anT0OYu9oK9OqmL4rAdiU5U5vrypQY8nw1SaqsLSTfj
XxAyyVjiCR72kO2GOEMf8M/t2/z9HSsfUHYsMcvgbVSV4c3sBi9Y9YZRjXNu/P1h
gzi8yP/RnHlB3qpc8JX46eiyyCELFObXf20KkR0CgYAsCt3nn5TMhP+cXJyQ4YlW
gbgYkVCObSX09Dqw4+vDYcyMThdFB72a41qExy6jgt5RNdop/8lOUP4DSVBsXpiF
Bz5aX4vyIqn0YkkbzssogzVjOYfZ5FUUoVg1S6Z452uHU1YQt3obj9RJ60gj7Fob
LlDaL3ONsXk2Kbrl5RVgrw==
-----END PRIVATE KEY-----"""

SHEETS_SCHEMA = [
    {"name": "id", "type": "INTEGER", "mode": "NULLABLE"},
    {"name": "name", "type": "STRING", "mode": "NULLABLE"},
    {"name": "amount", "type": "FLOAT", "mode": "NULLABLE"},
    {"name": "active", "type": "BOOLEAN", "mode": "NULLABLE"},
    {"name": "tags", "type": "STRING", "mode": "REPEATED"},
    {"name": "meta", "type": "RECORD", "mode": "NULLABLE", "fields": [{"name": "tier", "type": "STRING"}]},
    {"name": "note", "type": "STRING", "mode": "NULLABLE"},
]
BIGQUERY_ROWS = [
    {
        "f": [
            {"v": "1"},
            {"v": "Ann"},
            {"v": "10.5"},
            {"v": "true"},
            {"v": ["a", "b"]},
            {"v": {"f": [{"v": "gold"}]}},
            {"v": None},
        ]
    },
    {
        "f": [
            {"v": "2"},
            {"v": "Bob"},
            {"v": "20"},
            {"v": "false"},
            {"v": []},
            {"v": {"f": [{"v": "silver"}]}},
            {"v": "hello"},
        ]
    },
]


class FakeGoogleHandler(BaseHTTPRequestHandler):
    hits: list[dict] = []
    write_attempts: dict[str, int] = {}

    def log_message(self, *args):  # noqa: D102 - keep test output quiet
        return

    def _send(self, status: int, payload: object) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _record(self, method: str) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        entry = {
            "method": method,
            "path": self.path,
            "headers": {name.lower(): value for name, value in self.headers.items()},
            "body": body.decode("utf-8"),
        }
        self.__class__.hits.append(entry)
        return entry

    def do_POST(self):  # noqa: N802
        entry = self._record("POST")
        parsed = urlsplit(self.path)
        if parsed.path == "/token":
            form = parse_qs(entry["body"])
            if form.get("grant_type") != ["urn:ietf:params:oauth:grant-type:jwt-bearer"] or not form.get("assertion"):
                self._send(400, {"error": "invalid_request"})
                return
            self._send(200, {"access_token": "test-access-token", "expires_in": 3600, "token_type": "Bearer"})
            return
        if parsed.path == "/token-denied":
            self._send(400, {"error": "invalid_grant", "error_description": "Invalid JWT Signature."})
            return
        if parsed.path.startswith("/v4/spreadsheets/") and parsed.path.endswith(":append"):
            if entry["headers"].get("authorization") != "Bearer test-access-token":
                self._send(401, {"error": {"code": 401, "message": "Invalid Credentials"}})
                return
            parts = parsed.path.split("/")
            sheet = unquote(parts[3]) if len(parts) > 3 else ""
            if sheet == "denied":
                self._send(403, {"error": {"code": 403, "message": "The caller does not have permission"}})
                return
            if sheet == "flaky":
                count = self.__class__.write_attempts.get("flaky", 0) + 1
                self.__class__.write_attempts["flaky"] = count
                if count == 1:
                    self._send(503, {"error": {"code": 503, "message": "Backend unavailable"}})
                    return
            body = json.loads(entry["body"] or "{}")
            self._send(200, {"spreadsheetId": sheet, "updates": {"updatedRows": len(body.get("values") or [])}})
            return
        if parsed.path.startswith("/bigquery/v2/projects/") and parsed.path.endswith("/insertAll"):
            if entry["headers"].get("authorization") != "Bearer test-access-token":
                self._send(401, {"error": {"code": 401, "message": "Invalid Credentials"}})
                return
            parts = parsed.path.split("/")
            table = parts[-2] if len(parts) > 2 else ""
            if table == "denied":
                self._send(403, {"error": {"code": 403, "message": "Access denied"}})
                return
            if table == "flaky":
                count = self.__class__.write_attempts.get("bq-flaky", 0) + 1
                self.__class__.write_attempts["bq-flaky"] = count
                if count == 1:
                    self._send(503, {"error": {"code": 503, "message": "Backend unavailable"}})
                    return
            if table == "reject":
                self._send(
                    200,
                    {"insertErrors": [{"index": 1, "errors": [{"reason": "invalid", "message": "no such field: nope"}]}]},
                )
                return
            self._send(200, {})
            return
        if parsed.path.startswith("/bigquery/v2/projects/") and parsed.path.endswith("/queries"):
            if entry["headers"].get("authorization") != "Bearer test-access-token":
                self._send(401, {"error": {"code": 401, "message": "Request is missing required authentication credential."}})
                return
            self._handle_query(entry, parsed)
            return
        self._send(404, {"error": {"code": 404, "message": "Unknown test route"}})

    def do_PUT(self):  # noqa: N802
        entry = self._record("PUT")
        parsed = urlsplit(self.path)
        if parsed.path.startswith("/v4/spreadsheets/") and "/values/" in parsed.path:
            if entry["headers"].get("authorization") != "Bearer test-access-token":
                self._send(401, {"error": {"code": 401, "message": "Invalid Credentials"}})
                return
            parts = parsed.path.split("/")
            sheet = unquote(parts[3]) if len(parts) > 3 else ""
            if sheet == "denied":
                self._send(403, {"error": {"code": 403, "message": "The caller does not have permission"}})
                return
            body = json.loads(entry["body"] or "{}")
            values = body.get("values") or []
            self._send(
                200,
                {"spreadsheetId": sheet, "updatedRows": len(values), "updatedCells": sum(len(row) for row in values)},
            )
            return
        self._send(404, {"error": {"code": 404, "message": "Unknown test route"}})

    def _handle_query(self, entry: dict, parsed: urlsplit) -> None:
        body = json.loads(entry["body"] or "{}")
        sql = str(body.get("query") or "")
        if "badsql" in sql:
            self._send(400, {"error": {"code": 400, "message": "Syntax error: Unexpected keyword FROM", "status": "INVALID_ARGUMENT"}})
            return
        if "missing" in sql:
            self._send(404, {"error": {"code": 404, "message": "Not found: Table proj:dataset.t", "status": "NOT_FOUND"}})
            return
        if "slow" in sql:
            self._send(200, {"jobComplete": False, "jobReference": {"jobId": "job-slow", "projectId": "key-proj"}})
            return
        if "neverdone" in sql:
            self._send(200, {"jobComplete": False, "jobReference": {"jobId": "job-never"}})
            return
        if "nojob" in sql:
            self._send(200, {"jobComplete": False})
            return
        if "empty" in sql:
            self._send(200, {"jobComplete": True, "jobReference": {"jobId": "job-empty"}, "schema": {"fields": SHEETS_SCHEMA[:2]}, "rows": []})
            return
        if "paged" in sql:
            page = body.get("pageToken", "")
            if not page:
                self._send(
                    200,
                    {
                        "jobComplete": True,
                        "jobReference": {"jobId": "job-paged"},
                        "schema": {"fields": [{"name": "id", "type": "INTEGER"}]},
                        "rows": [{"f": [{"v": "1"}]}, {"f": [{"v": "2"}]}],
                        "pageToken": "p2",
                    },
                )
            elif page == "p2":
                self._send(
                    200,
                    {
                        "jobComplete": True,
                        "schema": {"fields": [{"name": "id", "type": "INTEGER"}]},
                        "rows": [{"f": [{"v": "3"}]}, {"f": [{"v": "4"}]}],
                        "pageToken": "p3",
                    },
                )
            else:
                self._send(
                    200,
                    {
                        "jobComplete": True,
                        "schema": {"fields": [{"name": "id", "type": "INTEGER"}]},
                        "rows": [{"f": [{"v": "5"}]}, {"f": [{"v": "6"}]}],
                    },
                )
            return
        self._send(200, {"jobComplete": True, "jobReference": {"jobId": "job-ok"}, "schema": {"fields": SHEETS_SCHEMA}, "rows": BIGQUERY_ROWS})

    def do_GET(self):  # noqa: N802
        entry = self._record("GET")
        parsed = urlsplit(self.path)
        query = parse_qs(parsed.query)
        if entry["headers"].get("authorization") != "Bearer test-access-token":
            self._send(401, {"error": {"code": 401, "message": "Invalid Credentials", "status": "UNAUTHENTICATED"}})
            return
        if parsed.path.startswith("/v4/spreadsheets/"):
            parts = parsed.path.split("/")
            if len(parts) == 4:
                sheet = unquote(parts[3])
                if sheet == "denied":
                    self._send(403, {"error": {"code": 403, "message": "The caller does not have permission", "status": "PERMISSION_DENIED"}})
                    return
                self._send(
                    200,
                    {
                        "properties": {"title": "Test Sheet"},
                        "sheets": [{"properties": {"title": "Orders"}}, {"properties": {"title": "Archive"}}],
                    },
                )
                return
            if len(parts) < 6 or parts[4] != "values":
                self._send(404, {"error": {"code": 404, "message": "Not found"}})
                return
            sheet = unquote(parts[3])
            sheet_range = unquote(parts[5])
            if sheet == "server-error":
                self._send(500, {"error": {"code": 500, "message": "Internal error"}})
                return
            if sheet == "denied":
                self._send(403, {"error": {"code": 403, "message": "The caller does not have permission", "status": "PERMISSION_DENIED"}})
                return
            if sheet == "missing":
                self._send(404, {"error": {"code": 404, "message": "Requested entity was not found.", "status": "NOT_FOUND"}})
                return
            if sheet == "empty":
                self._send(200, {"range": sheet_range, "majorDimension": "ROWS"})
                return
            if sheet == "headeronly":
                self._send(200, {"range": sheet_range, "majorDimension": "ROWS", "values": [["id", "name"]]})
                return
            if query.get("valueRenderOption") == ["FORMATTED_VALUE"]:
                self._send(
                    200,
                    {
                        "range": sheet_range,
                        "majorDimension": "ROWS",
                        "values": [["id", "name", "amount", "code"], ["1", "Ann", "10.50", "00417"], ["2", "Bob", "20", "00418"]],
                    },
                )
                return
            self._send(
                200,
                {
                    "range": sheet_range,
                    "majorDimension": "ROWS",
                    "values": [["id", "name", "amount", "active"], [1, "Ann", 10.5, True], [2, "Bob", 20, False], [3, "", None, ""]],
                },
            )
            return
        if parsed.path.startswith("/bigquery/v2/projects/"):
            bq_parts = parsed.path.split("/")
            if len(bq_parts) == 6 and bq_parts[5] == "datasets":
                self._send(
                    200,
                    {
                        "datasets": [
                            {"datasetReference": {"datasetId": "sales", "projectId": bq_parts[4]}},
                            {"datasetReference": {"datasetId": "logs", "projectId": bq_parts[4]}},
                        ]
                    },
                )
                return
            if len(bq_parts) == 8 and bq_parts[5] == "datasets" and bq_parts[7] == "tables":
                dataset = unquote(bq_parts[6])
                if dataset == "denied":
                    self._send(403, {"error": {"code": 403, "message": "Access denied"}})
                    return
                self._send(
                    200,
                    {"tables": [{"tableReference": {"tableId": "orders", "datasetId": dataset, "projectId": bq_parts[4]}}]},
                )
                return
        if parsed.path.startswith("/bigquery/v2/projects/") and "/queries/" in parsed.path:
            job_id = parsed.path.rsplit("/", 1)[-1]
            if job_id == "job-never":
                self._send(200, {"jobComplete": False, "jobReference": {"jobId": job_id}})
                return
            if job_id == "job-slow":
                if not query.get("pageToken"):
                    self._send(
                        200,
                        {
                            "jobComplete": True,
                            "jobReference": {"jobId": job_id},
                            "schema": {"fields": [{"name": "id", "type": "INTEGER"}]},
                            "rows": [{"f": [{"v": "9"}]}],
                        },
                    )
                else:
                    self._send(400, {"error": {"code": 400, "message": "unexpected page token"}})
                return
            if query.get("pageToken") == ["p3"]:
                self._send(
                    200,
                    {
                        "jobComplete": True,
                        "schema": {"fields": [{"name": "id", "type": "INTEGER"}]},
                        "rows": [{"f": [{"v": "5"}]}, {"f": [{"v": "6"}]}],
                    },
                )
                return
            self._send(
                200,
                {
                    "jobComplete": True,
                    "schema": {"fields": [{"name": "id", "type": "INTEGER"}]},
                    "rows": [{"f": [{"v": "3"}]}, {"f": [{"v": "4"}]}],
                    "pageToken": "p3",
                },
            )
            return
        self._send(404, {"error": {"code": 404, "message": "Unknown test route"}})


class GoogleConnectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeGoogleHandler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def setUp(self):
        FakeGoogleHandler.hits.clear()
        FakeGoogleHandler.write_attempts.clear()
        clear_token_cache()
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.sleeps: list[float] = []

    def tearDown(self):
        clear_token_cache()
        self._tmp.cleanup()

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)

    def account_dict(self, token_path: str = "/token", **overrides) -> dict:
        key = {
            "type": "service_account",
            "project_id": "key-proj",
            "private_key_id": "kid-1",
            "private_key": TEST_PRIVATE_KEY,
            "client_email": "pymorph-test@example.iam.gserviceaccount.com",
            "token_uri": self.base + token_path,
        }
        key.update(overrides)
        return key

    def credentials(self, token_path: str = "/token", **overrides) -> str:
        return json.dumps(self.account_dict(token_path, **overrides))

    def connection(self, provider: str, **overrides):
        raw = {
            "id": "google_conn",
            "name": "Google test",
            "provider": provider,
            "base_url": self.base,
            "credentials": self.credentials(),
            "timeout_seconds": 20,
        }
        raw.update(overrides)
        return clean_api_connection(raw)

    def hits(self, path_part: str) -> list[dict]:
        return [hit for hit in FakeGoogleHandler.hits if path_part in hit["path"]]

    # -- connection settings and credentials --------------------------------

    def test_clean_connection_defaults_and_provider_rules(self):
        legacy = clean_api_connection({"name": "Old", "base_url": "https://api.example.com", "auth_type": "bearer", "token": "tok"})
        self.assertEqual(legacy["provider"], "rest")
        self.assertEqual(legacy["credentials"], "")
        self.assertEqual(legacy["auth_type"], "bearer")
        unknown = clean_api_connection({"provider": "snowflake", "name": "X"})
        self.assertEqual(unknown["provider"], "rest")

        sheets = clean_api_connection(
            {
                "name": "Sheet",
                "provider": "google_sheets",
                "auth_type": "bearer",
                "token": "should-clear",
                "password": "should-clear",
                "header_value": "should-clear",
                "headers": [{"name": "X", "value": "1"}],
                "credentials": '{"type":"service_account"}',
                "timeout_seconds": "999",
            }
        )
        self.assertEqual(sheets["provider"], "google_sheets")
        self.assertEqual(sheets["auth_type"], "service_account")
        self.assertEqual(sheets["token"], "")
        self.assertEqual(sheets["password"], "")
        self.assertEqual(sheets["header_value"], "")
        self.assertEqual(sheets["headers"], [])
        self.assertEqual(sheets["credentials"], '{"type":"service_account"}')
        self.assertEqual(sheets["timeout_seconds"], 30)
        rest = clean_api_connection({"provider": "rest", "credentials": "secret"})
        self.assertEqual(rest["credentials"], "")

        with self.assertRaisesRegex(ProjectError, "Remove the user name and password"):
            clean_api_connection({"provider": "google_sheets", "base_url": "https://alice:secret@example.com"})
        with self.assertRaisesRegex(StepError, "base URL must start with http"):
            test_api_connection(self.connection("google_sheets", base_url="ftp://example.test"))
        self.assertEqual(FakeGoogleHandler.hits, [])

    def test_service_account_loads_from_json_env_var_and_file(self):
        account = load_service_account(self.connection("google_sheets"))
        self.assertEqual(account["client_email"], "pymorph-test@example.iam.gserviceaccount.com")
        self.assertEqual(account["project_id"], "key-proj")
        self.assertEqual(account["token_uri"], self.base + "/token")

        with env_overrides(GOOGLE_TEST_KEY=self.credentials()):
            conn = self.connection("google_sheets", credentials="${GOOGLE_TEST_KEY}")
            self.assertEqual(load_service_account(conn)["client_email"], account["client_email"])

        key_path = self.tmp / "keys" / "service.json"
        key_path.parent.mkdir()
        key_path.write_text(self.credentials(), encoding="utf-8")
        with env_overrides(GOOGLE_TEST_KEY_PATH="keys/service.json"):
            conn = self.connection("google_sheets", credentials="${GOOGLE_TEST_KEY_PATH}")
            self.assertEqual(load_service_account(conn, str(self.tmp))["client_email"], account["client_email"])

        with env_overrides(PYMORPH_MISSING_GOOGLE_KEY=None):
            with self.assertRaisesRegex(StepError, r"Service account key: Environment variable PYMORPH_MISSING_GOOGLE_KEY is not set"):
                load_service_account(self.connection("google_sheets", credentials="${PYMORPH_MISSING_GOOGLE_KEY}"))

    def test_service_account_rejects_bad_keys_without_leaking_contents(self):
        cases = [
            ({"credentials": ""}, "Enter the Google service account key JSON"),
            ({"credentials": "not json"}, "not valid JSON"),
            ({"credentials": "[]"}, "must be a JSON object"),
            ({"credentials": self.credentials(type="authorized_user")}, "service account key"),
            ({"credentials": self.credentials(client_email="")}, "no client_email"),
            ({"credentials": self.credentials(private_key="")}, "no private_key"),
            ({"credentials": self.credentials(private_key="secret-private-material")}, "not a PEM key"),
            ({"credentials": self.credentials(token_uri="ftp://example.test/token")}, "token_uri"),
            ({"credentials": self.credentials(private_key="-----BEGIN PRIVATE KEY-----\nnot-base64!!\n-----END PRIVATE KEY-----")}, "not valid PEM data"),
            ({"credentials": self.credentials(private_key="-----BEGIN RSA PRIVATE KEY-----\nAAAA\n-----END RSA PRIVATE KEY-----")}, "not a valid RSA key"),
            (
                {"credentials": self.credentials(private_key="-----BEGIN ENCRYPTED PRIVATE KEY-----\nAAAA\n-----END ENCRYPTED PRIVATE KEY-----")},
                "unencrypted RSA PEM key",
            ),
        ]
        for overrides, message in cases:
            with self.subTest(overrides=overrides):
                conn = clean_api_connection({"name": "Bad", "provider": "google_sheets", **overrides})
                with self.assertRaisesRegex(StepError, message) as caught:
                    load_service_account(conn)
                self.assertNotIn("PRIVATE KEY", str(caught.exception))
                self.assertNotIn("secret-private-material", str(caught.exception))

    # -- JWT signing ---------------------------------------------------------

    def test_service_account_jwt_is_signed_and_has_expected_claims(self):
        account = load_service_account(self.connection("google_sheets"))
        modulus, private_exponent = rsa_private_numbers(TEST_PRIVATE_KEY)
        self.assertEqual((modulus, private_exponent), (account["n"], account["d"]))
        token = build_service_account_jwt(account, "https://www.googleapis.com/auth/spreadsheets.readonly", now=1_700_000_000)
        header_b64, claims_b64, signature_b64 = token.split(".")
        header = json.loads(base64.urlsafe_b64decode(header_b64 + "=="))
        claims = json.loads(base64.urlsafe_b64decode(claims_b64 + "=="))
        self.assertEqual(header, {"alg": "RS256", "kid": "kid-1", "typ": "JWT"})
        self.assertEqual(claims["iss"], account["client_email"])
        self.assertEqual(claims["scope"], "https://www.googleapis.com/auth/spreadsheets.readonly")
        self.assertEqual(claims["aud"], self.base + "/token")
        self.assertEqual((claims["iat"], claims["exp"]), (1_700_000_000, 1_700_003_600))

        signature = base64.urlsafe_b64decode(signature_b64 + "==")
        size = (modulus.bit_length() + 7) // 8
        padded = b"\x00\x01" + b"\xff" * (size - 32 - 19 - 3) + b"\x00" + SHA256_DIGEST_INFO + hashlib.sha256(
            f"{header_b64}.{claims_b64}".encode("ascii")
        ).digest()
        self.assertEqual(pow(int.from_bytes(signature, "big"), 65537, modulus).to_bytes(size, "big"), padded)

        tampered = build_service_account_jwt(account, "scope-b", now=1_700_000_000)
        self.assertNotEqual(tampered.split(".")[2], signature_b64)

    # -- token exchange ------------------------------------------------------

    def test_test_connection_gets_token_and_caches_it(self):
        conn = self.connection("google_sheets")
        result = test_api_connection(conn)
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], 200)
        self.assertIn("Google Sheets", result["message"])
        self.assertIn("read-only scope", result["message"])
        token_hits = self.hits("/token")
        self.assertEqual(len(token_hits), 1)
        sent = parse_qs(token_hits[0]["body"])
        self.assertEqual(sent["grant_type"], ["urn:ietf:params:oauth:grant-type:jwt-bearer"])
        self.assertEqual(len(sent["assertion"][0].split(".")), 3)
        self.assertNotIn("test-access-token", token_hits[0]["body"])
        self.assertEqual(token_hits[0]["headers"]["content-type"], "application/x-www-form-urlencoded")

        # The cached token is reused by a Sheets fetch and by another test.
        fetch_api_table(conn, {"spreadsheet_id": "sheet123", "range": "Sheet1!A1:D"})
        result = test_api_connection(self.connection("bigquery"))
        self.assertIn("Google BigQuery", result["message"])
        self.assertEqual(len(self.hits("/token")), 2)
        sheets_hit = self.hits("/v4/spreadsheets/")[0]
        self.assertEqual(sheets_hit["headers"]["authorization"], "Bearer test-access-token")
        # BigQuery uses its own scope, so it asks for a second token.
        self.assertEqual(len(self.hits("/token")), 2)

    def test_token_errors_are_clear_and_hide_credentials(self):
        conn = self.connection("google_sheets", credentials=self.credentials("/token-denied"))
        with self.assertRaisesRegex(StepError, r"Google sign-in failed \(HTTP 400.*Invalid JWT Signature") as caught:
            test_api_connection(conn)
        message = str(caught.exception)
        self.assertNotIn("PRIVATE KEY", message)
        self.assertNotIn("test-access-token", message)
        self.assertNotIn("assertion", message.lower())

        unreachable = clean_api_connection(
            {
                "provider": "google_sheets",
                "credentials": self.credentials(token_uri="http://127.0.0.1:1/token"),
                "timeout_seconds": 2,
            }
        )
        with self.assertRaisesRegex(StepError, "Could not reach Google sign-in"):
            test_api_connection(unreachable)
        timed_out = clean_api_connection(
            {
                "provider": "google_sheets",
                "credentials": self.credentials(token_uri="http://127.0.0.1:1/token"),
                "timeout_seconds": 2,
            }
        )
        with mock.patch("pymorph.google.urllib.request.urlopen", side_effect=TimeoutError("slow")):
            with self.assertRaisesRegex(StepError, "Google sign-in timed out after 2 seconds"):
                test_api_connection(timed_out)

    # -- Google Sheets -------------------------------------------------------

    def test_sheets_plan_validates_without_network(self):
        conn = self.connection("google_sheets")
        method, safe = plan_api_request(conn, {"spreadsheet_id": "sheet123", "range": "Sheet1!A1:D"})
        self.assertEqual(method, "GET")
        self.assertIn("/v4/spreadsheets/sheet123/values/", safe)
        self.assertEqual(FakeGoogleHandler.hits, [])
        method, safe = plan_api_request(conn, {"spreadsheet_id": "sheet123"})
        self.assertTrue(safe.endswith("/values/A%3AZ"))
        self.assertEqual(spreadsheet_id("https://docs.google.com/spreadsheets/d/abc_123-XYZ/edit#gid=0"), "abc_123-XYZ")
        self.assertEqual(spreadsheet_id(" abc_123-XYZ "), "abc_123-XYZ")

        cases = [
            ({}, "Enter the Google Sheet ID"),
            ({"spreadsheet_id": "https://example.test/nope"}, "Could not find a spreadsheet ID"),
            ({"spreadsheet_id": "bad id!"}, "characters that are not allowed"),
            ({"spreadsheet_id": "sheet123", "range": "Sheet1\nA:Z"}, "sheet range"),
            ({"spreadsheet_id": "sheet123", "value_render": "html"}, "Choose Unformatted values or Formatted text"),
            ({"spreadsheet_id": "sheet123", "timeout": 0}, "Request timeout"),
            ({"spreadsheet_id": "sheet123", "retries": 9}, "Request retries"),
        ]
        for config, message in cases:
            with self.subTest(config=config):
                with self.assertRaisesRegex(StepError, message):
                    fetch_api_table(conn, config)
        self.assertEqual(FakeGoogleHandler.hits, [])

    def test_sheets_fetch_values_formatted_and_errors(self):
        conn = self.connection("google_sheets")
        table = fetch_api_table(conn, {"spreadsheet_id": "sheet123", "range": "Sheet1!A1:D"})
        self.assertEqual(table.columns, ["id", "name", "amount", "active"])
        self.assertEqual(
            table.rows,
            [[1, "Ann", 10.5, True], [2, "Bob", 20, False], [3, None, None, None]],
        )
        hit = self.hits("/v4/spreadsheets/")[-1]
        self.assertEqual(unquote(urlsplit(hit["path"]).path), "/v4/spreadsheets/sheet123/values/Sheet1!A1:D")
        query = parse_qs(urlsplit(hit["path"]).query)
        self.assertEqual(query["majorDimension"], ["ROWS"])
        self.assertEqual(query["valueRenderOption"], ["UNFORMATTED_VALUE"])

        formatted = fetch_api_table(
            conn, {"spreadsheet_id": "sheet123", "value_render": "formatted"}
        )
        self.assertEqual(formatted.columns, ["id", "name", "amount", "code"])
        self.assertEqual(formatted.rows, [[1, "Ann", 10.5, "00417"], [2, "Bob", 20, "00418"]])
        self.assertIn("valueRenderOption=FORMATTED_VALUE", self.hits("/v4/spreadsheets/")[-1]["path"])

        header_only = fetch_api_table(conn, {"spreadsheet_id": "headeronly"})
        self.assertEqual(header_only.columns, ["id", "name"])
        self.assertEqual(header_only.rows, [])

        with self.assertRaisesRegex(StepError, "Google Sheet range is empty"):
            fetch_api_table(conn, {"spreadsheet_id": "empty"})
        with self.assertRaisesRegex(StepError, r"Google Sheets request failed \(HTTP 403\): The caller does not have permission"):
            fetch_api_table(conn, {"spreadsheet_id": "denied"})
        with self.assertRaisesRegex(StepError, r"Google Sheets request failed \(HTTP 404\): Requested entity was not found"):
            fetch_api_table(conn, {"spreadsheet_id": "missing"})
        with self.assertRaisesRegex(StepError, r"Google Sheets request failed \(HTTP 500\): Internal error"):
            fetch_api_table(conn, {"spreadsheet_id": "server-error"})

    def test_sheets_parser_edge_cases(self):
        table = sheets_to_table({"values": [["", "name", "name"], [1, "Ann", "A"]]})
        self.assertEqual(table.columns, ["Column 1", "name", "name_2"])
        self.assertEqual(table.rows, [[1, "Ann", "A"]])
        with self.assertRaisesRegex(StepError, "no header row"):
            sheets_to_table({"values": [[], ["x"]]})
        with self.assertRaisesRegex(StepError, "not a JSON object"):
            sheets_to_table([])

    # -- BigQuery ------------------------------------------------------------

    def test_bigquery_plan_validates_without_network(self):
        conn = self.connection("bigquery")
        method, safe = plan_api_request(conn, {"sql": "SELECT 1"})
        self.assertEqual(method, "POST")
        self.assertEqual(safe, f"{self.base}/bigquery/v2/projects/key-proj/queries")
        self.assertEqual(FakeGoogleHandler.hits, [])

        cases = [
            ({}, "Enter a SQL query"),
            ({"sql": "SELECT 1", "max_rows": 0}, "BigQuery max rows must be a whole number between 1 and 1000000"),
            ({"sql": "SELECT 1", "max_rows": "many"}, "BigQuery max rows"),
            ({"sql": "SELECT 1", "project": "bad project"}, "project ID has characters"),
            ({"sql": "SELECT 1", "location": "us east"}, "location has characters"),
            ({"sql": "SELECT 1", "retries": 9}, "Request retries"),
        ]
        for config, message in cases:
            with self.subTest(config=config):
                with self.assertRaisesRegex(StepError, message):
                    fetch_api_table(conn, config)
        no_project = clean_api_connection(
            {"provider": "bigquery", "base_url": self.base, "credentials": self.credentials(project_id="")}
        )
        with self.assertRaisesRegex(StepError, "has no project_id"):
            plan_api_request(no_project, {"sql": "SELECT 1"})
        self.assertEqual(FakeGoogleHandler.hits, [])

    def test_bigquery_query_parses_types_locations_and_user_errors(self):
        conn = self.connection("bigquery")
        table = fetch_api_table(
            conn,
            {"sql": "SELECT * FROM t", "project": "other-proj", "location": "EU", "max_rows": 50},
            warnings=[],
        )
        self.assertEqual(table.columns, ["id", "name", "amount", "active", "tags", "meta", "note"])
        self.assertEqual(
            table.rows,
            [
                [1, "Ann", 10.5, True, '["a","b"]', '{"tier":"gold"}', None],
                [2, "Bob", 20.0, False, "[]", '{"tier":"silver"}', "hello"],
            ],
        )
        hit = self.hits("/bigquery/v2/projects/other-proj/queries")[0]
        self.assertEqual(hit["method"], "POST")
        self.assertEqual(hit["headers"]["authorization"], "Bearer test-access-token")
        self.assertEqual(hit["headers"]["content-type"], "application/json")
        body = json.loads(hit["body"])
        self.assertEqual(body["query"], "SELECT * FROM t")
        self.assertIs(body["useLegacySql"], False)
        self.assertEqual(body["location"], "EU")
        self.assertEqual(body["maxResults"], 50)

        with self.assertRaisesRegex(StepError, r"BigQuery request failed \(HTTP 400\): Syntax error: Unexpected keyword FROM"):
            fetch_api_table(conn, {"sql": "badsql"})
        with self.assertRaisesRegex(StepError, r"BigQuery request failed \(HTTP 404\): Not found: Table proj:dataset.t"):
            fetch_api_table(conn, {"sql": "missing"})

    def test_bigquery_pagination_uses_query_results_and_max_rows_warning(self):
        conn = self.connection("bigquery")
        warnings: list[str] = []
        table = fetch_api_table(conn, {"sql": "SELECT * FROM paged", "max_rows": 3}, warnings=warnings)
        self.assertEqual(table.columns, ["id"])
        self.assertEqual(table.rows, [[1], [2], [3]])
        self.assertEqual(
            warnings,
            ["BigQuery returned more than 3 rows. Read the first 3 rows; increase Max rows to read more."],
        )
        results = [hit for hit in FakeGoogleHandler.hits if "/queries/job-paged" in hit["path"]]
        self.assertEqual(len(results), 1)
        result_query = parse_qs(urlsplit(results[0]["path"]).query)
        self.assertEqual(result_query["pageToken"], ["p2"])
        self.assertEqual(result_query["maxResults"], ["1"])

        FakeGoogleHandler.hits.clear()
        warnings = []
        table = fetch_api_table(conn, {"sql": "SELECT * FROM paged", "max_rows": 6}, warnings=warnings)
        self.assertEqual(table.rows, [[1], [2], [3], [4], [5], [6]])
        self.assertEqual(warnings, [])
        results = [hit for hit in FakeGoogleHandler.hits if "/queries/job-paged" in hit["path"]]
        self.assertEqual([parse_qs(urlsplit(hit["path"]).query).get("pageToken") for hit in results], [["p2"], ["p3"]])

    def test_bigquery_waits_for_job_completion_and_handles_empty(self):
        conn = self.connection("bigquery")
        table = fetch_api_table(conn, {"sql": "SELECT * FROM slow"}, sleep=self.sleep)
        self.assertEqual(table.columns, ["id"])
        self.assertEqual(table.rows, [[9]])
        self.assertEqual(self.sleeps, [1.0])
        results = [hit for hit in FakeGoogleHandler.hits if "/queries/job-slow" in hit["path"]]
        self.assertEqual(len(results), 1)
        self.assertNotIn("pageToken", urlsplit(results[0]["path"]).query)

        empty = fetch_api_table(conn, {"sql": "SELECT * FROM empty"})
        self.assertEqual(empty.columns, ["id", "name"])
        self.assertEqual(empty.rows, [])

        with self.assertRaisesRegex(StepError, "returned no job ID"):
            fetch_api_table(conn, {"sql": "SELECT * FROM nojob"})
        self.sleeps.clear()
        with self.assertRaisesRegex(StepError, "did not finish the query after 10 checks"):
            fetch_api_table(conn, {"sql": "SELECT * FROM neverdone"}, sleep=self.sleep)
        self.assertEqual(len(self.sleeps), 10)

    def test_bigquery_parser_edge_cases(self):
        table = bigquery_to_table({"fields": SHEETS_SCHEMA}, [])
        self.assertEqual(table.columns, ["id", "name", "amount", "active", "tags", "meta", "note"])
        self.assertEqual(table.rows, [])
        self.assertEqual(bigquery_to_table({}, []), Table([], []))
        missing_cells = bigquery_to_table(
            {"fields": [{"name": "a", "type": "INTEGER"}, {"name": "a", "type": "STRING"}]},
            [{"f": [{"v": "7"}]}],
        )
        self.assertEqual(missing_cells.columns, ["a", "a_2"])
        self.assertEqual(missing_cells.rows, [[7, None]])

    # -- runner, projects, docs, bundles -------------------------------------

    def test_runner_preview_run_and_export_rejection(self):
        sheets_conn = {"name": "Sheet", "provider": "google_sheets", "base_url": self.base, "credentials": self.credentials()}
        bigquery_conn = {"name": "BQ", "provider": "bigquery", "base_url": self.base, "credentials": self.credentials()}
        project = normalize_project(
            {
                "name": "Google flow",
                "api_connections": [sheets_conn, bigquery_conn],
                "steps": [
                    {"id": "sheet", "type": "api", "name": "Read sheet", "config": {"connection": "api_conn_1", "spreadsheet_id": "sheet123", "range": "A1:D"}},
                    {"id": "bq", "type": "api", "name": "Read BQ", "config": {"connection": "api_conn_2", "sql": "SELECT 1"}},
                    {"id": "bad_export", "type": "api_export", "name": "Send sheet", "config": {"connection": "api_conn_1", "method": "POST", "path": "/x"}},
                ],
            }
        )
        self.assertEqual([item["provider"] for item in project["api_connections"]], ["google_sheets", "bigquery"])
        self.assertEqual(project["api_connections"][0]["auth_type"], "service_account")

        preview = run_project(project, str(self.tmp), execute_exports=False)
        self.assertEqual(preview["results"][0]["status"], "ok")
        self.assertEqual(preview["results"][0]["row_count"], 3)
        self.assertEqual(preview["results"][1]["status"], "ok")
        self.assertEqual(preview["results"][1]["row_count"], 2)
        self.assertEqual(preview["results"][2]["status"], "error")
        self.assertIn("Turn on Allow writes", preview["results"][2]["error"])

        run = run_project(project, str(self.tmp), execute_exports=True)
        self.assertEqual(run["results"][0]["status"], "ok")
        self.assertEqual(run["results"][1]["status"], "ok")
        self.assertEqual(run["results"][2]["status"], "error")

        with self.assertRaisesRegex(StepError, "Turn on Allow writes"):
            plan_api_export(self.connection("google_sheets"), {"spreadsheet_id": "sheet123", "range": "A1:D"})
        with self.assertRaisesRegex(StepError, "Turn on Allow writes"):
            send_api_table(self.connection("google_sheets"), {"spreadsheet_id": "sheet123", "range": "A1:D"}, Table(["id"], [[1]]))

    def test_project_roundtrip_docs_and_bundle_secret_handling(self):
        project = new_project("Google saved")
        project["api_connections"] = [
            {
                "name": "Sheet",
                "provider": "google_sheets",
                "base_url": self.base,
                "credentials": self.credentials(),
                "auth_type": "bearer",
                "token": "stale-token",
            },
            {
                "name": "Plain",
                "base_url": "https://api.example.com",
                "auth_type": "none",
            },
        ]
        project["steps"] = [{"id": "s1", "type": "api", "name": "Sheet", "config": {"connection": "api_conn_1", "spreadsheet_id": "sheet123"}}]
        path = self.tmp / "google.pymorph"
        saved, saved_path = save_project_file(project, str(path))
        self.assertEqual(saved["api_connections"][0]["provider"], "google_sheets")
        self.assertEqual(saved["api_connections"][0]["auth_type"], "service_account")
        self.assertEqual(saved["api_connections"][0]["token"], "")
        self.assertEqual(saved["api_connections"][1]["provider"], "rest")
        loaded = load_project_file(saved_path)
        self.assertEqual(loaded, saved)

        text = workflow_markdown(loaded, str(self.tmp))
        self.assertIn("| Sheet | " + self.base + " | service_account | google_sheets |", text)
        self.assertIn("| Plain | https://api.example.com | none | rest |", text)
        self.assertNotIn("BEGIN PRIVATE KEY", text)
        self.assertNotIn("pymorph-test@example.iam.gserviceaccount.com", text)

        zip_path = export_project_bundle(saved_path, self.tmp / "google.zip")
        raw_zip = zip_path.read_bytes()
        self.assertNotIn(b"BEGIN PRIVATE KEY", raw_zip)
        with zipfile.ZipFile(zip_path) as archive:
            cleaned = json.loads(archive.read("project.pymorph"))
        self.assertEqual(cleaned["api_connections"][0]["credentials"], "")
        self.assertEqual(cleaned["api_connections"][0]["provider"], "google_sheets")

        # An environment placeholder stays in the bundle instead of the key text.
        project["api_connections"][0]["credentials"] = "${GOOGLE_SERVICE_ACCOUNT_JSON}"
        save_project_file(project, str(saved_path))
        zip_path = export_project_bundle(saved_path, self.tmp / "google-env.zip")
        with zipfile.ZipFile(zip_path) as archive:
            cleaned = json.loads(archive.read("project.pymorph"))
        self.assertEqual(cleaned["api_connections"][0]["credentials"], "${GOOGLE_SERVICE_ACCOUNT_JSON}")
        self.assertNotIn(b"BEGIN PRIVATE KEY", zip_path.read_bytes())


    # -- writes, pickers, and writes in a run --------------------------------

    def test_allow_writes_setting_and_write_scope(self):
        default = clean_api_connection({"name": "S", "provider": "google_sheets", "credentials": self.credentials()})
        self.assertIs(default["allow_writes"], False)
        on = clean_api_connection({"name": "S", "provider": "google_sheets", "credentials": self.credentials(), "allow_writes": True})
        self.assertIs(on["allow_writes"], True)
        as_string = clean_api_connection(
            {"name": "S", "provider": "bigquery", "credentials": self.credentials(), "allow_writes": "true"}
        )
        self.assertIs(as_string["allow_writes"], True)
        for provider in ("rest", "airtable"):
            other = clean_api_connection({"name": "X", "provider": provider, "allow_writes": True, "token": "tok"})
            self.assertIs(other["allow_writes"], False)

        FakeGoogleHandler.hits.clear()
        clear_token_cache()
        test_api_connection(on)
        assertion = parse_qs(self.hits("/token")[-1]["body"])["assertion"][0]
        claims = json.loads(base64.urlsafe_b64decode(assertion.split(".")[1] + "=="))
        self.assertEqual(claims["scope"], "https://www.googleapis.com/auth/spreadsheets")
        self.assertIn("write scope", test_api_connection(on)["message"])
        # Reads still use the read-only scope and a separate cached token.
        fetch_api_table(self.connection("google_sheets"), {"spreadsheet_id": "sheet123"})
        self.assertEqual(len(self.hits("/token")), 2)
        last = parse_qs(self.hits("/token")[-1]["body"])["assertion"][0]
        last_claims = json.loads(base64.urlsafe_b64decode(last.split(".")[1] + "=="))
        self.assertEqual(last_claims["scope"], "https://www.googleapis.com/auth/spreadsheets.readonly")

    def test_google_write_plans_validate_without_network(self):
        off = self.connection("google_sheets")
        config = {"spreadsheet_id": "sheet123", "range": "Sheet2!A:D"}
        with self.assertRaisesRegex(StepError, "Turn on Allow writes"):
            plan_api_export(off, config)
        self.assertEqual(FakeGoogleHandler.hits, [])
        sheets = self.connection("google_sheets", allow_writes=True)
        method, safe = plan_api_export(sheets, config)
        self.assertEqual(method, "POST")
        self.assertIn("/v4/spreadsheets/sheet123/values/", safe)
        self.assertTrue(safe.endswith(":append"))
        method, safe = plan_api_export(sheets, {**config, "write_mode": "update", "value_input": "user_entered"})
        self.assertEqual(method, "PUT")
        self.assertTrue(unquote(safe).endswith("/values/Sheet2!A:D"))
        bigquery = self.connection("bigquery", allow_writes=True)
        method, safe = plan_api_export(bigquery, {"table": "sales.orders"})
        self.assertEqual(method, "POST")
        self.assertTrue(safe.endswith("/bigquery/v2/projects/key-proj/datasets/sales/tables/orders/insertAll"))
        _method, safe = plan_api_export(bigquery, {"table": "other.ds.t", "project": "ignored"})
        self.assertIn("/projects/other/datasets/ds/tables/t/insertAll", safe)
        cases = [
            ({}, "Enter the Google Sheet ID"),
            ({"spreadsheet_id": "sheet123"}, "Enter the Google Sheet range"),
            ({**config, "write_mode": "merge"}, "Append rows or Update range"),
            ({**config, "value_input": "html"}, "Raw or User-entered"),
            ({**config, "include_header": "maybe"}, "Include column header row when appending"),
            ({"spreadsheet_id": "sheet123", "range": "A1:D", "retries": 9}, "Request retries"),
        ]
        method, _safe = plan_api_export(sheets, {**config, "include_header": True})
        self.assertEqual(method, "POST")
        for overrides, message in cases:
            with self.subTest(config=overrides):
                with self.assertRaisesRegex(StepError, message):
                    plan_api_export(sheets, overrides)
        for target, message in [
            ({}, "Enter the BigQuery table"),
            ({"table": "justtable"}, "dataset.table"),
            ({"table": "bad name.orders"}, "dataset name"),
            ({"table": "sales.orders", "retries": 9}, "Request retries"),
        ]:
            with self.subTest(target=target):
                with self.assertRaisesRegex(StepError, message):
                    plan_api_export(bigquery, target)
        airtable = clean_api_connection({"name": "AT", "provider": "airtable", "token": "pat"})
        with self.assertRaisesRegex(StepError, "REST API or Google connection"):
            plan_api_export(airtable, {"table": "x"})
        self.assertEqual(FakeGoogleHandler.hits, [])

    def test_sheets_append_and_update_send_rows(self):
        conn = self.connection("google_sheets", allow_writes=True)
        table = Table(["id", "name", "amount", "active"], [[1, "Ann", 10.5, True], [2, "Bob", None, False]])
        FakeGoogleHandler.hits.clear()
        clear_token_cache()
        method, safe, count = send_api_table(
            conn, {"spreadsheet_id": "sheet123", "range": "Sheet2!A:D"}, table, sleep=self.sleep
        )
        self.assertEqual((method, count), ("POST", 2))
        self.assertTrue(safe.endswith(":append"))
        hit = self.hits("/v4/spreadsheets/")[-1]
        query = parse_qs(urlsplit(hit["path"]).query)
        self.assertEqual(query["valueInputOption"], ["RAW"])
        self.assertEqual(query["insertDataOption"], ["INSERT_ROWS"])
        self.assertEqual(
            json.loads(hit["body"]),
            {"majorDimension": "ROWS", "values": [[1, "Ann", 10.5, True], [2, "Bob", "", False]]},
        )
        self.assertEqual(hit["headers"]["authorization"], "Bearer test-access-token")
        assertion = parse_qs(self.hits("/token")[-1]["body"])["assertion"][0]
        claims = json.loads(base64.urlsafe_b64decode(assertion.split(".")[1] + "=="))
        self.assertEqual(claims["scope"], "https://www.googleapis.com/auth/spreadsheets")

        method, safe, count = send_api_table(
            conn,
            {"spreadsheet_id": "sheet123", "range": "Sheet2!A1:D", "write_mode": "update", "value_input": "user_entered"},
            table,
            sleep=self.sleep,
        )
        self.assertEqual((method, count), ("PUT", 2))
        hit = self.hits("/v4/spreadsheets/")[-1]
        self.assertEqual(hit["method"], "PUT")
        self.assertEqual(parse_qs(urlsplit(hit["path"]).query)["valueInputOption"], ["USER_ENTERED"])
        sent = json.loads(hit["body"])["values"]
        self.assertEqual(sent[0], ["id", "name", "amount", "active"])
        self.assertEqual(sent[1], [1, "Ann", 10.5, True])
        self.assertEqual(sent[2], [2, "Bob", "", False])
        # The write token is cached between sends.
        self.assertEqual(len(self.hits("/token")), 1)

        # Append can write the column header row first; off is the default.
        method, _safe, count = send_api_table(
            conn, {"spreadsheet_id": "sheet123", "range": "Sheet2!A:D", "include_header": True}, table, sleep=self.sleep
        )
        self.assertEqual((method, count), ("POST", 2))
        hit = self.hits("/v4/spreadsheets/")[-1]
        self.assertEqual(
            json.loads(hit["body"])["values"],
            [["id", "name", "amount", "active"], [1, "Ann", 10.5, True], [2, "Bob", "", False]],
        )
        _method, _safe, header_append = send_api_table(
            conn,
            {"spreadsheet_id": "sheet123", "range": "Sheet2!A:D", "include_header": "true"},
            Table(["id", "name"], []),
            sleep=self.sleep,
        )
        self.assertEqual(header_append, 0)
        hit = self.hits("/v4/spreadsheets/")[-1]
        self.assertEqual(json.loads(hit["body"])["values"], [["id", "name"]])

        with self.assertRaisesRegex(StepError, "There are no rows to send to Google Sheets"):
            send_api_table(conn, {"spreadsheet_id": "sheet123", "range": "Sheet2!A:D"}, Table(["id"], []))
        _method, _safe, header_only = send_api_table(
            conn, {"spreadsheet_id": "sheet123", "range": "Sheet2!A1:D", "write_mode": "update"}, Table(["id", "name"], [])
        )
        self.assertEqual(header_only, 0)

    def test_sheets_write_retries_and_errors_hide_secrets(self):
        conn = self.connection("google_sheets", allow_writes=True)
        table = Table(["id"], [[1]])
        method, _safe, count = send_api_table(
            conn, {"spreadsheet_id": "flaky", "range": "Sheet2!A:D", "retries": 1}, table, sleep=self.sleep
        )
        self.assertEqual((method, count), ("POST", 1))
        self.assertEqual(self.sleeps, [0.5])
        self.assertEqual(len([hit for hit in self.hits("/v4/spreadsheets/flaky") if hit["method"] == "POST"]), 2)
        with self.assertRaisesRegex(
            StepError, r"Google Sheets request failed \(HTTP 403\): The caller does not have permission"
        ) as caught:
            send_api_table(conn, {"spreadsheet_id": "denied", "range": "Sheet2!A:D"}, table)
        self.assertNotIn("PRIVATE KEY", str(caught.exception))
        self.assertNotIn("test-access-token", str(caught.exception))

    def test_bigquery_insert_send_and_errors(self):
        conn = self.connection("bigquery", allow_writes=True)
        table = Table(["id", "name", "active"], [[1, "Ann", True], [2, "Bob", False]])
        FakeGoogleHandler.hits.clear()
        clear_token_cache()
        method, safe, count = send_api_table(conn, {"table": "sales.orders"}, table, sleep=self.sleep)
        self.assertEqual((method, count), ("POST", 2))
        self.assertTrue(safe.endswith("/bigquery/v2/projects/key-proj/datasets/sales/tables/orders/insertAll"))
        hit = self.hits("/insertAll")[-1]
        rows = json.loads(hit["body"])["rows"]
        self.assertEqual(
            [row["json"] for row in rows],
            [{"id": 1, "name": "Ann", "active": True}, {"id": 2, "name": "Bob", "active": False}],
        )
        ids = [row["insertId"] for row in rows]
        self.assertEqual(len(set(ids)), 2)
        for value in ids:
            self.assertTrue(value.startswith("pymorph-"))
            self.assertLessEqual(len(value), 128)
        # The same table, row number, and values give the same insertId on a later send.
        send_api_table(conn, {"table": "sales.orders"}, table, sleep=self.sleep)
        again = json.loads(self.hits("/insertAll")[-1]["body"])["rows"]
        self.assertEqual([row["insertId"] for row in again], ids)
        # A retry after HTTP 503 repeats the same insertId, so BigQuery can drop the duplicate.
        self.assertEqual(
            bigquery_insert_id("p.s.t", 0, {"b": 2, "a": 1}),
            bigquery_insert_id("p.s.t", 0, {"a": 1, "b": 2}),
        )
        self.assertNotEqual(
            bigquery_insert_id("p.s.t", 0, {"a": 1}),
            bigquery_insert_id("p.s.t", 1, {"a": 1}),
        )
        self.assertNotEqual(
            bigquery_insert_id("p.s.t", 0, {"a": 1}),
            bigquery_insert_id("p.s.other", 0, {"a": 1}),
        )
        FakeGoogleHandler.write_attempts.clear()
        flaky = send_api_table(
            conn, {"table": "sales.flaky", "retries": 1}, table, sleep=self.sleep
        )
        self.assertEqual(flaky, ("POST", safe.replace("/orders/insertAll", "/flaky/insertAll"), 2))
        flaky_hits = self.hits("/flaky/insertAll")
        self.assertEqual(len(flaky_hits), 2)
        self.assertEqual(json.loads(flaky_hits[0]["body"]), json.loads(flaky_hits[1]["body"]))
        assertion = parse_qs(self.hits("/token")[-1]["body"])["assertion"][0]
        claims = json.loads(base64.urlsafe_b64decode(assertion.split(".")[1] + "=="))
        self.assertEqual(claims["scope"], "https://www.googleapis.com/auth/bigquery.insertdata")
        with self.assertRaisesRegex(StepError, "BigQuery insert failed: row 2: no such field: nope"):
            send_api_table(conn, {"table": "sales.reject"}, table)
        with self.assertRaisesRegex(StepError, r"BigQuery request failed \(HTTP 403\): Access denied") as caught:
            send_api_table(conn, {"table": "sales.denied"}, table)
        self.assertNotIn("test-access-token", str(caught.exception))
        with self.assertRaisesRegex(StepError, "There are no rows to send to BigQuery"):
            send_api_table(conn, {"table": "sales.orders"}, Table(["id"], []))

    def test_check_data_before_send_blocks_bad_rows_and_sends_good_rows(self):
        (self.tmp / "good.csv").write_text("id,name\n1,Ann\n2,Bob\n", encoding="utf-8")
        (self.tmp / "bad.csv").write_text("id,name\n1,Ann\n2,\n", encoding="utf-8")

        def project_for(path: str) -> dict:
            return normalize_project(
                {
                    "name": "Checked send",
                    "api_connections": [
                        {
                            "name": "Warehouse",
                            "provider": "bigquery",
                            "base_url": self.base,
                            "credentials": self.credentials(),
                            "allow_writes": True,
                        }
                    ],
                    "steps": [
                        {"id": "src", "type": "source", "name": "Rows", "config": {"path": path}},
                        {
                            "id": "chk",
                            "type": "check",
                            "name": "Check rows",
                            "config": {
                                "checks": [
                                    {"type": "no_empty", "column": "name"},
                                    {"type": "unique", "columns": ["id"]},
                                ]
                            },
                        },
                        {
                            "id": "send",
                            "type": "api_export",
                            "name": "Send rows",
                            "config": {"connection": "api_conn_1", "table": "sales.orders"},
                        },
                    ],
                }
            )

        FakeGoogleHandler.hits.clear()
        clear_token_cache()
        preview = run_project(project_for("bad.csv"), str(self.tmp), execute_exports=False)
        self.assertFalse(preview["ok"])
        self.assertIn("Check failed: column 'name' has 1 empty value", preview["results"][1]["error"])
        self.assertEqual(preview["results"][2]["status"], "error")
        self.assertIn("Skipped because 'Check rows' has an error.", preview["results"][2]["error"])
        bad_run = run_project(project_for("bad.csv"), str(self.tmp), execute_exports=True)
        self.assertFalse(bad_run["ok"])
        self.assertEqual(bad_run["exported"], [])
        self.assertEqual(self.hits("/insertAll"), [])

        good_run = run_project(project_for("good.csv"), str(self.tmp), execute_exports=True)
        self.assertTrue(good_run["ok"], good_run)
        self.assertEqual(good_run["results"][1]["status"], "ok")
        self.assertTrue(good_run["results"][2]["exported"])
        self.assertEqual(good_run["results"][2]["export_rows"], 2)
        hit = self.hits("/insertAll")[-1]
        rows = json.loads(hit["body"])["rows"]
        self.assertEqual(
            [row["json"] for row in rows],
            [{"id": 1, "name": "Ann"}, {"id": 2, "name": "Bob"}],
        )

    def test_docs_and_ui_cover_insert_ids_and_append_header(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        tutorial = (ROOT / "tutorial" / "PyMorph-Studio-Tutorial.md").read_text(encoding="utf-8")
        guide = (ROOT / "tutorial" / "Tutorial-Projects.md").read_text(encoding="utf-8")
        app = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
        for token in ("insertId", "Allow writes"):
            self.assertIn(token, readme, f"README.md is missing {token}")
            self.assertIn(token, tutorial, f"Tutorial is missing {token}")
            self.assertIn(token, guide, f"Tutorial projects guide is missing {token}")
        self.assertIn("Include column header row when appending", tutorial)
        for text in (readme, tutorial, guide):
            self.assertIn("short dedupe window", text)
        self.assertIn("apiExportIncludeHeader", app)
        self.assertIn("Include column header row when appending", app)
        self.assertIn("stable insertId", app)

    def test_picker_helpers_list_sheet_tabs_and_bigquery_tables(self):
        sheets = self.connection("google_sheets")
        self.assertEqual(list_google_sheet_tabs(sheets, "sheet123"), ["Orders", "Archive"])
        self.assertEqual(
            list_google_sheet_tabs(sheets, "https://docs.google.com/spreadsheets/d/sheet123/edit"),
            ["Orders", "Archive"],
        )
        with self.assertRaisesRegex(StepError, "Enter the Google Sheet ID"):
            list_google_sheet_tabs(sheets, "")
        with self.assertRaisesRegex(StepError, r"Google Sheets request failed \(HTTP 403\)"):
            list_google_sheet_tabs(sheets, "denied")
        bigquery = self.connection("bigquery")
        self.assertEqual(list_bigquery_datasets(bigquery), ["sales", "logs"])
        self.assertEqual(list_bigquery_datasets(bigquery, "other-proj"), ["sales", "logs"])
        self.assertEqual(list_bigquery_tables(bigquery, "", "sales"), ["orders"])
        with self.assertRaisesRegex(StepError, "dataset name has characters"):
            list_bigquery_tables(bigquery, "", "bad name")
        with self.assertRaisesRegex(StepError, r"BigQuery request failed \(HTTP 403\): Access denied"):
            list_bigquery_tables(bigquery, "", "denied")

    def test_google_write_runner_preview_run_and_docs_mask_secrets(self):
        (self.tmp / "rows.csv").write_text("id,name\n1,Ann\n2,Bob\n", encoding="utf-8")
        project = normalize_project(
            {
                "name": "Google write flow",
                "api_connections": [
                    {
                        "name": "Sheet writer",
                        "provider": "google_sheets",
                        "base_url": self.base,
                        "credentials": self.credentials(),
                        "allow_writes": True,
                    }
                ],
                "steps": [
                    {"id": "src", "type": "source", "name": "Rows", "config": {"path": "rows.csv"}},
                    {
                        "id": "send",
                        "type": "api_export",
                        "name": "Send rows",
                        "config": {"connection": "api_conn_1", "spreadsheet_id": "sheet123", "range": "Sheet2!A:D"},
                    },
                ],
            }
        )
        preview = run_project(project, str(self.tmp), execute_exports=False)
        self.assertEqual(preview["results"][1]["status"], "ok")
        self.assertIn("Preview does not send the table", " ".join(preview["results"][1].get("warnings") or []))
        self.assertEqual(self.hits(":append"), [])

        run = run_project(project, str(self.tmp), execute_exports=True)
        self.assertEqual(run["results"][1]["status"], "ok")
        self.assertTrue(run["results"][1]["exported"])
        self.assertEqual(run["results"][1]["export_rows"], 2)
        self.assertTrue(str(run["results"][1]["export_target"]).endswith(":append"))
        hit = self.hits(":append")[-1]
        self.assertEqual(json.loads(hit["body"])["values"], [[1, "Ann"], [2, "Bob"]])

        saved, saved_path = save_project_file(project, str(self.tmp / "write.pymorph"))
        docs = workflow_markdown(saved, str(self.tmp))
        self.assertIn("Sheet writer", docs)
        self.assertNotIn("BEGIN PRIVATE KEY", docs)
        self.assertNotIn("pymorph-test@example.iam.gserviceaccount.com", docs)
        self.assertNotIn("test-access-token", docs)
        bundle = export_project_bundle(saved_path, self.tmp / "write.zip")
        raw = bundle.read_bytes()
        self.assertNotIn(b"BEGIN PRIVATE KEY", raw)
        self.assertNotIn(b"test-access-token", raw)
        with zipfile.ZipFile(bundle) as archive:
            cleaned = json.loads(archive.read("project.pymorph"))
        self.assertEqual(cleaned["api_connections"][0]["credentials"], "")
        self.assertTrue(cleaned["api_connections"][0]["allow_writes"])


    def test_server_sample_and_picker_routes(self):
        from tests.support import AppServer

        server = AppServer().start()
        try:
            def post(route: str, payload: dict) -> tuple[int, dict]:
                request = urllib.request.Request(
                    server.base + route,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(request, timeout=15) as response:
                        return response.status, json.loads(response.read().decode("utf-8"))
                except urllib.error.HTTPError as exc:
                    return exc.code, json.loads(exc.read().decode("utf-8"))

            conn = {
                "id": "g",
                "name": "Google",
                "provider": "google_sheets",
                "base_url": self.base,
                "credentials": self.credentials(),
            }
            status, payload = post(
                "/api/apis/picker", {"connection": conn, "what": "sheets", "spreadsheet_id": "sheet123"}
            )
            self.assertEqual((status, payload["items"]), (200, ["Orders", "Archive"]))
            status, payload = post(
                "/api/apis/sample",
                {"connection": conn, "config": {"spreadsheet_id": "sheet123", "range": "Sheet1!A1:D"}},
            )
            self.assertEqual(status, 200)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["columns"], ["id", "name", "amount", "active"])
            self.assertEqual(payload["row_count"], 3)
            self.assertEqual(len(payload["rows"]), 3)
            self.assertNotIn("PRIVATE KEY", json.dumps(payload))
            self.assertNotIn("test-access-token", json.dumps(payload))

            rest = {"name": "REST", "base_url": self.base, "auth_type": "none"}
            status, error = post("/api/apis/sample", {"connection": rest, "config": {"method": "POST", "path": "/"}})
            self.assertEqual(status, 400)
            self.assertIn("GET requests only", error["error"])
            status, error = post("/api/apis/picker", {"connection": rest, "what": "sheets", "spreadsheet_id": "x"})
            self.assertEqual(status, 400)
            self.assertIn("Google Sheets connection", error["error"])
            status, error = post("/api/apis/picker", {"connection": conn, "what": "nope"})
            self.assertEqual(status, 400)
            self.assertIn("Choose sheets", error["error"])
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
