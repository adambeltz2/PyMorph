"""Airtable read connector helpers (standard library only).

An Airtable connection uses a personal access token (PAT) with the
``data.records:read`` scope on the base. The token is sent as a Bearer token
to the Airtable Web API. Records are turned into a table where each column is
a field name; ``id`` and ``createdTime`` are kept as the first columns.
"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlsplit

from .structured import unique_headers
from .table import StepError, Table

AIRTABLE_DEFAULT_BASE_URL = "https://api.airtable.com"
AIRTABLE_LABEL = "Airtable"
AIRTABLE_DEFAULT_MAX_ROWS = 1000
AIRTABLE_PAGE_SIZE = 100
_BASE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def airtable_base_url(connection: dict[str, Any]) -> str:
    """Return the API base URL for an Airtable connection. Blank means Airtable."""
    base = str(connection.get("base_url") or "").strip()
    if not base:
        return AIRTABLE_DEFAULT_BASE_URL
    parsed = urlsplit(base)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise StepError("The API base URL must start with http:// or https:// and include a host name.")
    if parsed.username is not None or parsed.password is not None:
        raise StepError("The API base URL must not include a user name or password.")
    return base.rstrip("/")


def _clean_name(value: Any, label: str, limit: int = 200) -> str:
    text = str(value or "").strip() if value is not None else ""
    if len(text) > limit or any(ch in text for ch in ("\r", "\n", "\x00")):
        raise StepError(f"The Airtable {label} has characters that are not allowed.")
    return text


def airtable_base_id(raw_base: Any, raw_table: Any = "") -> tuple[str, str]:
    """Return (base_id, table_from_url) from a base ID or an Airtable URL."""
    text = str(raw_base or "").strip()
    table = ""
    if not text:
        raise StepError("Enter the Airtable base ID or URL in the step settings.")
    if "://" in text or "/" in text:
        base_match = re.search(r"/(app[A-Za-z0-9]+)", text)
        if not base_match:
            raise StepError("Could not find a base ID in the Airtable URL.")
        value = base_match.group(1)
        table_match = re.search(r"/(tbl[A-Za-z0-9]+)", text)
        if table_match:
            table = table_match.group(1)
    else:
        value = text
    if not _BASE_ID_RE.fullmatch(value):
        raise StepError("The Airtable base ID has characters that are not allowed.")
    return value, table


def airtable_table_name(raw_table: Any, table_from_url: str = "") -> str:
    """Validate an Airtable table name or table ID."""
    text = _clean_name(raw_table, "table name") or table_from_url
    if not text:
        raise StepError("Enter the Airtable table name or ID in the step settings.")
    return text


def airtable_view_name(raw_view: Any) -> str:
    """Validate an optional Airtable view name or ID."""
    return _clean_name(raw_view, "view name")


def _airtable_cell(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def airtable_to_table(payload: Any) -> Table:
    """Turn an Airtable list-records response into a table."""
    if not isinstance(payload, dict):
        raise StepError("The Airtable response is not a JSON object.")
    records = payload.get("records")
    if not isinstance(records, list):
        raise StepError("The Airtable response has no records list.")
    columns = ["id", "createdTime"]
    seen = set(columns)
    field_names: list[str] = []
    for record in records:
        if not isinstance(record, dict):
            continue
        fields = record.get("fields") if isinstance(record.get("fields"), dict) else {}
        for name in fields:
            text = str(name)
            if text not in seen:
                seen.add(text)
                field_names.append(text)
    columns = unique_headers(columns + field_names)
    rows: list[list[Any]] = []
    for record in records:
        if not isinstance(record, dict):
            continue
        fields = record.get("fields") if isinstance(record.get("fields"), dict) else {}
        row = [record.get("id"), record.get("createdTime")]
        row.extend(_airtable_cell(fields.get(name)) for name in field_names)
        rows.append(row)
    return Table(columns, rows)
