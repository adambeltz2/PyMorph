"""Tests for OS key store secrets, local fallback, and ${secret:NAME} references."""

from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from pymorph import secrets
from pymorph.env_refs import lookup_env, resolve_env_refs
from pymorph.table import ProjectError, StepError
from tests.support import env_overrides


def make_fake_keyring():
    store: dict[tuple[str, str], str] = {}
    log: list[tuple] = []

    class PasswordDeleteError(Exception):
        pass

    class Backend:
        pass

    Backend.__name__ = "FakeKeyring"
    Backend.__module__ = "tests.test_secrets"

    module = types.ModuleType("keyring")
    module.errors = types.SimpleNamespace(PasswordDeleteError=PasswordDeleteError)
    module.log = log
    module.store = store

    def get_keyring():
        return Backend()

    def set_password(service, name, value):
        log.append(("set", service, name))
        store[(service, name)] = value

    def get_password(service, name):
        log.append(("get", service, name))
        return store.get((service, name))

    def delete_password(service, name):
        log.append(("delete", service, name))
        if (service, name) not in store:
            raise PasswordDeleteError("not found")
        store.pop((service, name))

    module.get_keyring = get_keyring
    module.set_password = set_password
    module.get_password = get_password
    module.delete_password = delete_password
    return module


def make_fail_keyring():
    class FailKeyring:
        pass

    FailKeyring.__name__ = "Keyring"
    FailKeyring.__module__ = "keyring.backends.fail"

    module = types.ModuleType("keyring")
    module.errors = types.SimpleNamespace(PasswordDeleteError=type("PasswordDeleteError", (Exception,), {}))
    module.get_keyring = lambda: FailKeyring()
    module.set_password = lambda *a, **k: (_ for _ in ()).throw(AssertionError("fail backend must not be used"))
    module.get_password = lambda *a, **k: (_ for _ in ()).throw(AssertionError("fail backend must not be used"))
    module.delete_password = lambda *a, **k: (_ for _ in ()).throw(AssertionError("fail backend must not be used"))
    return module


class SecretStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.data = self.tmp / "data"
        self.env = mock.patch.dict(
            os.environ,
            {"PYMORPH_DATA_DIR": str(self.data), "PYMORPH_SECRET_BACKEND": ""},
            clear=False,
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self._tmp.cleanup()

    def _modules(self, keyring):
        return mock.patch.dict(sys.modules, {"keyring": keyring})

    def test_os_backend_set_get_list_describe_delete(self):
        keyring = make_fake_keyring()
        with self._modules(keyring):
            self.assertEqual(secrets.backend_name(), "os")
            meta = secrets.set_secret("API_TOKEN", "s3cret-value")
            self.assertEqual(meta["name"], "API_TOKEN")
            self.assertEqual(meta["backend"], "os")
            self.assertTrue(meta["updated_at"])
            self.assertNotIn("value", meta)

            self.assertEqual(secrets.get_secret("API_TOKEN"), "s3cret-value")
            self.assertEqual(keyring.store, {("pymorph-studio", "API_TOKEN"): "s3cret-value"})
            self.assertIn(("set", "pymorph-studio", "API_TOKEN"), keyring.log)

            self.assertEqual(secrets.list_secret_names(), ["API_TOKEN"])
            described = secrets.describe_secrets()
            self.assertEqual(
                described,
                [{"name": "API_TOKEN", "set": True, "backend": "os", "updated_at": meta["updated_at"]}],
            )
            self.assertNotIn("s3cret-value", json.dumps(described))

            index_text = (self.data / "secrets.json").read_text(encoding="utf-8")
            self.assertIn("API_TOKEN", index_text)
            self.assertIn('"os"', index_text)
            self.assertNotIn("s3cret-value", index_text)
            self.assertFalse((self.data / "secrets.local.json").exists())

            self.assertTrue(secrets.delete_secret("API_TOKEN"))
            self.assertIsNone(secrets.get_secret("API_TOKEN"))
            self.assertEqual(keyring.store, {})
            self.assertEqual(secrets.list_secret_names(), [])
            self.assertFalse(secrets.delete_secret("API_TOKEN"))
            index = json.loads((self.data / "secrets.json").read_text(encoding="utf-8"))
            self.assertEqual(index["secrets"], {})

    def test_local_fallback_without_keyring(self):
        with self._modules(None):
            self.assertEqual(secrets.backend_name(), "local")
            meta = secrets.set_secret("DB_PASSWORD", "local-secret")
            self.assertEqual(meta["backend"], "local")
            self.assertEqual(secrets.get_secret("DB_PASSWORD"), "local-secret")

            local_path = self.data / "secrets.local.json"
            self.assertTrue(local_path.is_file())
            local_text = local_path.read_text(encoding="utf-8")
            self.assertEqual(json.loads(local_text), {"DB_PASSWORD": "local-secret"})
            if os.name != "nt":
                self.assertEqual(stat.S_IMODE(local_path.stat().st_mode), 0o600)
            index_text = (self.data / "secrets.json").read_text(encoding="utf-8")
            self.assertIn("DB_PASSWORD", index_text)
            self.assertNotIn("local-secret", index_text)

            described = secrets.describe_secrets()
            self.assertEqual(len(described), 1)
            self.assertEqual(described[0]["name"], "DB_PASSWORD")
            self.assertEqual(described[0]["backend"], "local")
            self.assertTrue(described[0]["set"])
            self.assertNotIn("local-secret", json.dumps(described))
            self.assertEqual(secrets.list_secret_names(), ["DB_PASSWORD"])

            self.assertTrue(secrets.delete_secret("DB_PASSWORD"))
            self.assertIsNone(secrets.get_secret("DB_PASSWORD"))
            self.assertEqual(json.loads(local_path.read_text(encoding="utf-8")), {})
            self.assertFalse(secrets.delete_secret("DB_PASSWORD"))

    def test_forced_local_even_when_keyring_is_available(self):
        keyring = make_fake_keyring()
        with self._modules(keyring), env_overrides(PYMORPH_SECRET_BACKEND="local"):
            self.assertEqual(secrets.backend_name(), "local")
            meta = secrets.set_secret("TOKEN", "file-value")
            self.assertEqual(meta["backend"], "local")
            self.assertEqual(keyring.log, [])
            self.assertEqual(secrets.get_secret("TOKEN"), "file-value")
            self.assertEqual(json.loads((self.data / "secrets.local.json").read_text(encoding="utf-8")), {"TOKEN": "file-value"})

    def test_forced_os_without_keyring_raises_clear_error(self):
        with self._modules(None), env_overrides(PYMORPH_SECRET_BACKEND="os"):
            with self.assertRaisesRegex(ProjectError, "OS key store is not available"):
                secrets.backend_name()
            with self.assertRaisesRegex(ProjectError, "OS key store is not available"):
                secrets.set_secret("TOKEN", "value")
        with env_overrides(PYMORPH_SECRET_BACKEND="bogus"):
            with self.assertRaisesRegex(ProjectError, "must be 'os' or 'local'"):
                secrets.backend_name()

    def test_fail_backend_falls_back_to_local(self):
        with self._modules(make_fail_keyring()):
            self.assertEqual(secrets.backend_name(), "local")
            meta = secrets.set_secret("KEY", "value")
            self.assertEqual(meta["backend"], "local")
            self.assertEqual(secrets.get_secret("KEY"), "value")
            self.assertTrue((self.data / "secrets.local.json").is_file())

    def test_name_and_value_validation(self):
        keyring = make_fake_keyring()
        with self._modules(keyring):
            for name in ("", "   ", "bad-name", "1STARTS_WITH_DIGIT", "has space", "x.y"):
                with self.subTest(name=name):
                    with self.assertRaises(ProjectError):
                        secrets.set_secret(name, "value")
                    with self.assertRaises(ProjectError):
                        secrets.get_secret(name)
                    with self.assertRaises(ProjectError):
                        secrets.delete_secret(name)
            for value in ("", "   ", None):
                with self.subTest(value=value):
                    with self.assertRaisesRegex(ProjectError, "Enter a value for secret 'GOOD_NAME'"):
                        secrets.set_secret("GOOD_NAME", value)
            self.assertEqual(keyring.store, {})
            with self.assertRaisesRegex(ProjectError, "must be 'os' or 'local'"):
                secrets.set_secret("GOOD_NAME", "value", backend="cloud")
            self.assertEqual(secrets.list_secret_names(), [])

    def test_tolerates_corrupt_index_and_local_file(self):
        self.data.mkdir(parents=True, exist_ok=True)
        (self.data / "secrets.json").write_text("{not json", encoding="utf-8")
        (self.data / "secrets.local.json").write_text("not json either", encoding="utf-8")
        with self._modules(None):
            self.assertEqual(secrets.list_secret_names(), [])
            self.assertEqual(secrets.get_secret("ANY"), None)
            self.assertEqual(secrets.describe_secrets(), [])
            secrets.set_secret("RECOVERED", "value")
            self.assertEqual(secrets.get_secret("RECOVERED"), "value")
            self.assertEqual(secrets.list_secret_names(), ["RECOVERED"])

    def test_switching_backend_removes_the_old_copy(self):
        with self._modules(None):
            secrets.set_secret("SWITCH_ME", "old-value")
            self.assertEqual(json.loads((self.data / "secrets.local.json").read_text(encoding="utf-8")), {"SWITCH_ME": "old-value"})
        keyring = make_fake_keyring()
        with self._modules(keyring):
            meta = secrets.set_secret("SWITCH_ME", "new-value")
            self.assertEqual(meta["backend"], "os")
            self.assertEqual(keyring.store, {("pymorph-studio", "SWITCH_ME"): "new-value"})
            self.assertEqual(json.loads((self.data / "secrets.local.json").read_text(encoding="utf-8")), {})
            self.assertEqual(secrets.get_secret("SWITCH_ME"), "new-value")
            index = json.loads((self.data / "secrets.json").read_text(encoding="utf-8"))
            self.assertEqual(index["secrets"]["SWITCH_ME"]["backend"], "os")

    def test_os_keyring_errors_become_project_errors_without_values(self):
        keyring = make_fake_keyring()

        def broken_set(service, name, value):
            raise RuntimeError("keyring is locked")

        keyring.set_password = broken_set
        with self._modules(keyring):
            with self.assertRaisesRegex(ProjectError, "Could not save secret 'LOCKED' to the OS key store: keyring is locked") as caught:
                secrets.set_secret("LOCKED", "super-secret-value")
            self.assertNotIn("super-secret-value", str(caught.exception))
            self.assertEqual(secrets.list_secret_names(), [])

    def test_describe_shows_names_without_stored_value(self):
        self.data.mkdir(parents=True, exist_ok=True)
        (self.data / "secrets.json").write_text(
            json.dumps(
                {
                    "version": 1,
                    "secrets": {
                        "GONE": {"backend": "os", "updated_at": "2026-01-01T00:00:00Z"},
                        "FILE_ONLY": {"backend": "local", "updated_at": "2026-01-02T00:00:00Z"},
                    },
                }
            ),
            encoding="utf-8",
        )
        (self.data / "secrets.local.json").write_text(json.dumps({"FILE_ONLY": "file-secret"}), encoding="utf-8")
        with self._modules(make_fake_keyring()):
            described = {item["name"]: item for item in secrets.describe_secrets()}
            self.assertFalse(described["GONE"]["set"])
            self.assertTrue(described["FILE_ONLY"]["set"])
            self.assertEqual(described["FILE_ONLY"]["backend"], "local")
            self.assertEqual(described["FILE_ONLY"]["updated_at"], "2026-01-02T00:00:00Z")
            self.assertNotIn("file-secret", json.dumps(described))

    def test_secret_references_in_env_refs_and_callers(self):
        with self._modules(None):
            secrets.set_secret("DB_PASSWORD", "pw-from-store")
            secrets.set_secret("API_TOKEN", "token-from-store")

            self.assertEqual(resolve_env_refs("Value ${secret:DB_PASSWORD}"), "Value pw-from-store")
            self.assertEqual(resolve_env_refs("Alias ${keyring:DB_PASSWORD}"), "Alias pw-from-store")
            self.assertEqual(
                resolve_env_refs("${secret:DB_PASSWORD}:${secret:API_TOKEN}"),
                "pw-from-store:token-from-store",
            )
            # Plain references do not read the secret store.
            self.assertIsNone(lookup_env("DB_PASSWORD"))

            with self.assertRaisesRegex(ProjectError, r"^Secret MISSING_SECRET is not set\. Add it in Secrets\.$"):
                resolve_env_refs("${secret:MISSING_SECRET}")
            with self.assertRaisesRegex(ProjectError, r"^Secret MISSING_ALIAS is not set\. Add it in Secrets\.$"):
                resolve_env_refs("${keyring:MISSING_ALIAS}")

            with env_overrides(PLAIN_ENV_KEY="env-value"):
                self.assertEqual(
                    resolve_env_refs("${PLAIN_ENV_KEY}/${secret:API_TOKEN}"),
                    "env-value/token-from-store",
                )
                self.assertEqual(resolve_env_refs("${PLAIN_ENV_KEY}"), "env-value")
                # Same name as a secret still resolves each reference on its own.
                os.environ["DB_PASSWORD"] = "env-password"
                self.assertEqual(
                    resolve_env_refs("${DB_PASSWORD}|${secret:DB_PASSWORD}"),
                    "env-password|pw-from-store",
                )

            with mock.patch.dict(os.environ, {}, clear=True):
                with self.assertRaisesRegex(ValueError, "Environment variable MISSING_ENV is not set"):
                    resolve_env_refs("${MISSING_ENV}")

            from pymorph.apis import _resolve_setting
            from pymorph.databases import _resolve_password

            self.assertEqual(_resolve_setting("Bearer ${secret:API_TOKEN}", "Bearer token"), "Bearer token-from-store")
            self.assertEqual(_resolve_password("${secret:DB_PASSWORD}"), "pw-from-store")
            with self.assertRaisesRegex(ProjectError, "Secret NO_SUCH_SECRET is not set"):
                _resolve_password("${secret:NO_SUCH_SECRET}")

    def test_api_request_body_resolves_secret_and_env_references(self):
        from pymorph.apis import _request_body

        secrets.set_secret("BODY_TOKEN", 'tok-"quoted"')
        secrets.set_secret("BODY_PASSWORD", "pw-from-store")
        body = '{"key": "${secret:BODY_TOKEN}", "nested": [{"pw": "${secret:BODY_PASSWORD}"}], "n": 2}'
        with env_overrides(PLAIN_BODY_ENV="env-value"):
            raw, body_type, has_body = _request_body({"body_type": "json", "body": body}, "POST")
            raw_text, text_type, text_has_body = _request_body(
                {"body_type": "text", "body": "token=${secret:BODY_TOKEN}&env=${PLAIN_BODY_ENV}"}, "PUT"
            )
        self.assertEqual((body_type, has_body), ("json", True))
        self.assertEqual(
            json.loads(raw.decode("utf-8")),
            {"key": 'tok-"quoted"', "nested": [{"pw": "pw-from-store"}], "n": 2},
        )
        self.assertEqual((text_type, text_has_body), ("text", True))
        self.assertEqual(raw_text, b'token=tok-"quoted"&env=env-value')
        self.assertFalse(_request_body({"body_type": "json", "body": body}, "GET")[2])

        with self.assertRaisesRegex(ProjectError, "Secret BODY_MISSING is not set"):
            _request_body({"body_type": "json", "body": '{"key": "${secret:BODY_MISSING}"}'}, "POST")
        with env_overrides(PLAIN_BODY_ENV=None):
            with self.assertRaisesRegex(StepError, "Environment variable PLAIN_BODY_ENV is not set"):
                _request_body({"body_type": "text", "body": "${PLAIN_BODY_ENV}"}, "POST")

    def test_data_dir_isolation(self):
        with self._modules(None):
            secrets.set_secret("ONLY_HERE", "value")
            other = self.tmp / "other-data"
            with env_overrides(PYMORPH_DATA_DIR=str(other), PYMORPH_SECRET_BACKEND=""):
                self.assertEqual(secrets.list_secret_names(), [])
                self.assertIsNone(secrets.get_secret("ONLY_HERE"))
                self.assertFalse((other / "secrets.json").exists())
            self.assertEqual(secrets.list_secret_names(), ["ONLY_HERE"])
            self.assertEqual(secrets.get_secret("ONLY_HERE"), "value")


if __name__ == "__main__":
    unittest.main()
