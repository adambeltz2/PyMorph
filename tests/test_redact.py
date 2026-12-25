"""Tests for the shared secret masking helpers."""

from __future__ import annotations

import unittest

from pymorph.redact import MASK, blank_secrets, mask_secrets, redact_text


class RedactTests(unittest.TestCase):
    def test_redact_text_masks_url_credentials_and_secret_query_values(self):
        self.assertEqual(
            redact_text("https://alice:topsecret@api.example.com/v1?api_key=qsecret&page=2"),
            "https://alice:***@api.example.com/v1?api_key=***&page=2",
        )
        self.assertEqual(
            redact_text("sftp://bob:sftppass@files.example:2222/exports/orders.csv"),
            "sftp://bob:***@files.example:2222/exports/orders.csv",
        )
        self.assertEqual(
            redact_text("https://example.com:8443/path?token=abc&x=1"),
            "https://example.com:8443/path?token=***&x=1",
        )
        self.assertEqual(
            redact_text("See https://user:pw@host.example/x for details."),
            "See https://user:***@host.example/x for details.",
        )
        self.assertEqual(
            redact_text("https://api.example.com/v1?api_key=${API_KEY}"),
            "https://api.example.com/v1?api_key=${API_KEY}",
        )
        self.assertEqual(redact_text("real-a:b@c://not-a-url"), "real-a:b@c://not-a-url")
        self.assertEqual(redact_text("plain text"), "plain text")
        self.assertIsNone(redact_text(None))

    def test_mask_secrets_masks_keys_headers_and_urls(self):
        source = {
            "password": "pw",
            "base_url": "https://alice:url-pw@api.example.com/v1?api_key=qsecret",
            "headers": [
                {"name": "Authorization", "value": "Bearer header-token"},
                {"name": "X-Extra", "value": "visible"},
            ],
            "token": "${API_TOKEN}",
        }
        masked = mask_secrets(source)
        self.assertEqual(masked["password"], MASK)
        self.assertEqual(masked["token"], MASK)
        self.assertEqual(masked["base_url"], "https://alice:***@api.example.com/v1?api_key=***")
        self.assertEqual(masked["headers"][0]["value"], MASK)
        self.assertEqual(masked["headers"][1]["value"], "visible")
        self.assertEqual(source["password"], "pw")
        self.assertEqual(source["base_url"], "https://alice:url-pw@api.example.com/v1?api_key=qsecret")

    def test_blank_secrets_keeps_placeholders_and_masks_urls(self):
        source = {
            "password": "literal-pw",
            "token": "${API_TOKEN}",
            "path": "sftp://bob:sftp-pw@files.example/orders.csv",
            "headers": [
                {"name": "X-Token", "value": "literal-header"},
                {"name": "X-Token-Ref", "value": "${HEADER_TOKEN}"},
            ],
        }
        blanked = blank_secrets(source)
        self.assertEqual(blanked["password"], "")
        self.assertEqual(blanked["token"], "${API_TOKEN}")
        self.assertEqual(blanked["path"], "sftp://bob:***@files.example/orders.csv")
        self.assertEqual(blanked["headers"][0]["value"], "")
        self.assertEqual(blanked["headers"][1]["value"], "${HEADER_TOKEN}")
        self.assertEqual(source["password"], "literal-pw")


if __name__ == "__main__":
    unittest.main()
