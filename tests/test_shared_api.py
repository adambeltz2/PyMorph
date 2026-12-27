"""Shared API connection store and server route tests."""

from __future__ import annotations

import json
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from pymorph.shared import (
    delete_shared_connection,
    get_shared_connection,
    list_shared_connections,
    save_shared_connection,
    shared_store_path,
)
from pymorph.table import ProjectError
from tests.support import AppServer, env_overrides


class SharedApiStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_save_list_update_and_delete_roundtrip(self):
        with env_overrides(PYMORPH_DATA_DIR=str(self.tmp)):
            self.assertEqual(list_shared_connections(), [])
            saved = save_shared_connection(
                {
                    "name": "Orders API",
                    "base_url": "https://api.example.com/v1",
                    "auth_type": "bearer",
                    "token": "${ORDERS_TOKEN}",
                    "headers": [{"name": "X-Client", "value": "pymorph"}],
                }
            )
            self.assertTrue(saved["id"].startswith("shared_"))
            self.assertEqual(saved["shared_id"], "")
            self.assertEqual(shared_store_path().parent, self.tmp.resolve())
            self.assertEqual(get_shared_connection(saved["id"])["name"], "Orders API")
            raw_store = shared_store_path().read_text(encoding="utf-8")
            self.assertNotIn("plain-secret", raw_store)

            # Saving a connection with the same name and provider updates it.
            updated = save_shared_connection(
                {
                    "name": "Orders API",
                    "base_url": "https://api.example.com/v2",
                    "auth_type": "header",
                    "header_name": "X-API-Key",
                    "header_value": "${ORDERS_KEY}",
                }
            )
            self.assertEqual(updated["id"], saved["id"])
            self.assertEqual(len(list_shared_connections()), 1)
            self.assertEqual(list_shared_connections()[0]["base_url"], "https://api.example.com/v2")

            google = save_shared_connection(
                {
                    "name": "Sheet writer",
                    "provider": "google_sheets",
                    "credentials": "${GOOGLE_SERVICE_ACCOUNT_JSON}",
                    "allow_writes": True,
                    "shared_id": "shared_other",
                }
            )
            self.assertEqual(google["provider"], "google_sheets")
            self.assertEqual(google["shared_id"], "")
            self.assertEqual(google["allow_writes"], True)
            self.assertEqual(google["auth_type"], "service_account")
            self.assertEqual(len(list_shared_connections()), 2)

            self.assertTrue(delete_shared_connection(saved["id"]))
            self.assertFalse(delete_shared_connection(saved["id"]))
            self.assertEqual([item["name"] for item in list_shared_connections()], ["Sheet writer"])

    def test_plain_secret_values_are_rejected(self):
        with env_overrides(PYMORPH_DATA_DIR=str(self.tmp)):
            cases = [
                ({"name": "A", "provider": "airtable", "token": "patPlainSecret"}, "Bearer token"),
                ({"name": "B", "provider": "rest", "auth_type": "basic", "username": "u", "password": "pw-plain"}, "Basic auth password"),
                ({"name": "C", "auth_type": "header", "header_name": "X-Key", "header_value": "key-plain"}, "API key header value"),
                ({"name": "D", "provider": "google_sheets", "credentials": '{"private_key": "secret"}'}, "service account key JSON"),
            ]
            for raw, field_label in cases:
                with self.subTest(name=raw["name"]):
                    with self.assertRaisesRegex(ProjectError, f"keep the {field_label} by reference"):
                        save_shared_connection(raw)
            self.assertEqual(list_shared_connections(), [])
            self.assertFalse(shared_store_path().exists())

            secret_ref = save_shared_connection(
                {"name": "Keyring API", "provider": "airtable", "token": "${secret:AIRTABLE_PAT}"}
            )
            self.assertEqual(secret_ref["token"], "${secret:AIRTABLE_PAT}")

    def test_corrupt_store_and_invalid_input(self):
        with env_overrides(PYMORPH_DATA_DIR=str(self.tmp)):
            shared_store_path().write_text("{bad json", encoding="utf-8")
            with self.assertRaisesRegex(ProjectError, "not valid JSON"):
                list_shared_connections()
            shared_store_path().write_text('{"connections": "nope"}', encoding="utf-8")
            with self.assertRaisesRegex(ProjectError, "unexpected format"):
                list_shared_connections()
            with self.assertRaisesRegex(ProjectError, "must be an object"):
                save_shared_connection([])  # type: ignore[arg-type]


class SharedApiServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = AppServer().start()

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def _post(self, route: str, payload: dict) -> tuple[int, dict]:
        request = urllib.request.Request(
            self.server.base + route,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def _get(self, route: str) -> dict:
        with urllib.request.urlopen(self.server.base + route, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))

    def test_shared_routes_save_list_reject_and_delete(self):
        self.assertEqual(self._get("/api/apis/shared")["connections"], [])
        status, saved = self._post(
            "/api/apis/shared/save",
            {"connection": {"name": "Team API", "base_url": "https://api.example.com", "auth_type": "bearer", "token": "${TEAM_TOKEN}"}},
        )
        self.assertEqual(status, 200)
        shared_id = saved["connection"]["id"]
        self.assertTrue(shared_id.startswith("shared_"))
        listed = self._get("/api/apis/shared")["connections"]
        self.assertEqual([item["name"] for item in listed], ["Team API"])
        self.assertNotIn("plain-secret", json.dumps(listed))

        status, error = self._post(
            "/api/apis/shared/save",
            {"connection": {"name": "Bad", "base_url": "https://api.example.com", "auth_type": "bearer", "token": "plain-secret"}},
        )
        self.assertEqual(status, 400)
        self.assertIn("by reference", error["error"])
        self.assertNotIn("plain-secret", json.dumps(error))

        status, error = self._post("/api/apis/shared/save", {"connection": "nope"})
        self.assertEqual(status, 400)
        status, deleted = self._post("/api/apis/shared/delete", {"id": shared_id})
        self.assertEqual((status, deleted), (200, {"deleted": True}))
        status, _error = self._post("/api/apis/shared/delete", {"id": shared_id})
        self.assertEqual(status, 404)
        self.assertEqual(self._get("/api/apis/shared")["connections"], [])


class SharedDocsTests(unittest.TestCase):
    def test_docs_cover_shared_flag_marker_and_update_confirm(self):
        root = Path(__file__).resolve().parent.parent
        readme = (root / "README.md").read_text(encoding="utf-8")
        tutorial = (root / "tutorial" / "PyMorph-Studio-Tutorial.md").read_text(encoding="utf-8")
        guide = (root / "tutorial" / "Tutorial-Projects.md").read_text(encoding="utf-8")
        changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
        roadmap = (root / "ROADMAP.md").read_text(encoding="utf-8")
        for phrase in ("--shared", "From shared connection", "Update shared connection"):
            self.assertIn(phrase, readme)
            self.assertIn(phrase, tutorial)
            self.assertIn(phrase, guide)
            self.assertIn(phrase, changelog)
        self.assertIn("Shared connections polish", roadmap)
        self.assertNotIn("| 4 | Shared connections polish | 1 to 2 days | Add", roadmap)
        self.assertIn("follow-up 4", roadmap.lower())


if __name__ == "__main__":
    unittest.main()
