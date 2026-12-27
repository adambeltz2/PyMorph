"""Shared API connections stored in the app data folder.

A shared connection can be added to any project. Sign-in secrets must be
environment references such as ``${API_TOKEN}`` or ``${secret:GOOGLE_KEY}``;
plain secret values are rejected so the shared file never holds a secret.
"""

from __future__ import annotations

import json
import os
import re
import uuid
from pathlib import Path
from typing import Any

from .apis import clean_api_connection
from .runtime import data_dir
from .table import ProjectError

SHARED_FILE_NAME = "api_connections.json"
SHARED_VERSION = 1
ENV_REF_RE = re.compile(r"^\$\{(?:(?:secret|keyring):)?[A-Za-z_][A-Za-z0-9_]*\}$")
SECRET_FIELDS = (
    ("token", "Bearer token"),
    ("password", "Basic auth password"),
    ("header_value", "API key header value"),
    ("credentials", "service account key JSON"),
)


def shared_store_path() -> Path:
    return data_dir() / SHARED_FILE_NAME


def _read_store() -> dict[str, Any]:
    path = shared_store_path()
    if not path.exists():
        return {"version": SHARED_VERSION, "connections": []}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ProjectError(f"Could not read the shared API connections file: {exc.strerror or exc}") from None
    try:
        payload = json.loads(text)
    except (ValueError, UnicodeDecodeError):
        raise ProjectError("The shared API connections file is not valid JSON.") from None
    if not isinstance(payload, dict) or not isinstance(payload.get("connections"), list):
        raise ProjectError("The shared API connections file has an unexpected format.")
    return payload


def _write_store(connections: list[dict[str, Any]]) -> None:
    path = shared_store_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".json.tmp")
        temp.write_text(
            json.dumps({"version": SHARED_VERSION, "connections": connections}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        try:
            os.chmod(temp, 0o600)
        except OSError:
            pass
        os.replace(temp, path)
    except OSError as exc:
        raise ProjectError(f"Could not save the shared API connections file: {exc.strerror or exc}") from None


def _check_secret_refs(connection: dict[str, Any]) -> None:
    for field, label in SECRET_FIELDS:
        value = str(connection.get(field) or "").strip()
        if value and not ENV_REF_RE.match(value):
            raise ProjectError(
                f"Shared connections must keep the {label} by reference. "
                "Replace the secret with an environment variable such as ${API_TOKEN}."
            )


def list_shared_connections() -> list[dict[str, Any]]:
    """Return every shared API connection, cleaned and with no secret values."""
    payload = _read_store()
    result: list[dict[str, Any]] = []
    for item in payload.get("connections") or []:
        if not isinstance(item, dict):
            raise ProjectError("The shared API connections file has an unexpected format.")
        result.append(clean_api_connection(item))
    return result


def get_shared_connection(connection_id: Any) -> dict[str, Any] | None:
    wanted = str(connection_id or "").strip()
    if not wanted:
        return None
    for item in list_shared_connections():
        if item.get("id") == wanted:
            return item
    return None


def save_shared_connection(raw: dict[str, Any]) -> dict[str, Any]:
    """Add or update a shared connection. Rejects plain secret values."""
    if not isinstance(raw, dict):
        raise ProjectError("The shared connection must be an object.")
    clean = clean_api_connection(raw)
    _check_secret_refs(clean)
    clean["shared_id"] = ""
    payload = _read_store()
    existing: list[dict[str, Any]] = []
    for item in payload.get("connections") or []:
        if isinstance(item, dict):
            existing.append(clean_api_connection(item))
    wanted_id = clean.get("id") or ""
    match_index = -1
    if wanted_id:
        for index, item in enumerate(existing):
            if item.get("id") == wanted_id:
                match_index = index
                break
    if match_index < 0:
        for index, item in enumerate(existing):
            if str(item.get("name") or "").lower() == str(clean.get("name") or "").lower() and item.get("provider") == clean.get("provider"):
                match_index = index
                break
    if match_index >= 0:
        clean["id"] = existing[match_index]["id"]
        existing[match_index] = clean
    else:
        taken = {str(item.get("id") or "") for item in existing}
        new_id = ""
        while not new_id or new_id in taken:
            new_id = f"shared_{uuid.uuid4().hex[:8]}"
        clean["id"] = new_id
        existing.append(clean)
    _write_store(existing)
    return clean


def delete_shared_connection(connection_id: Any) -> bool:
    wanted = str(connection_id or "").strip()
    if not wanted:
        return False
    payload = _read_store()
    existing = [item for item in (payload.get("connections") or []) if isinstance(item, dict)]
    kept = [item for item in existing if str(item.get("id") or "") != wanted]
    if len(kept) == len(existing):
        return False
    _write_store([clean_api_connection(item) for item in kept])
    return True
