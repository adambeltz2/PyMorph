"""Secret storage for connections, API tokens, and other private values.

Values go to the operating system key store when the optional ``keyring``
package is installed and has a usable backend. Otherwise they go to a local
JSON file in the runtime data folder with owner-only permissions.

The index file ``secrets.json`` stores only names and metadata (backend and
update time). It never stores secret values.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import runtime
from .table import ProjectError

KEYRING_SERVICE = "pymorph-studio"
INDEX_NAME = "secrets.json"
LOCAL_FILE_NAME = "secrets.local.json"
BACKENDS = ("os", "local")

_SECRET_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_ENV_BACKEND = "PYMORPH_SECRET_BACKEND"

_OS_UNAVAILABLE = (
    "The OS key store is not available. Install the optional 'keyring' package, "
    "or set PYMORPH_SECRET_BACKEND=local to use the local secret file."
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def validate_secret_name(name: Any) -> str:
    """Return a clean secret name, or raise ProjectError when it is not valid."""
    text = str(name or "").strip()
    if not text:
        raise ProjectError("Enter a secret name.")
    if not _SECRET_NAME_RE.match(text):
        raise ProjectError(
            "Secret names must start with a letter or underscore and use only letters, numbers, "
            "and underscores."
        )
    return text


def _env_backend_choice() -> str:
    raw = os.environ.get(_ENV_BACKEND, "").strip().lower()
    if not raw:
        return ""
    if raw in ("local", "file"):
        return "local"
    if raw in ("os", "keyring"):
        return "os"
    raise ProjectError(f"{_ENV_BACKEND} must be 'os' or 'local'.")


def _import_keyring() -> Any | None:
    try:
        import keyring  # type: ignore

        return keyring
    except Exception:
        return None


def _usable_keyring() -> Any | None:
    """Return the keyring module when it has a usable backend, else None."""
    keyring = _import_keyring()
    if keyring is None:
        return None
    try:
        backend = keyring.get_keyring()
    except Exception:
        return None
    if backend is None:
        return None
    cls = type(backend)
    module = str(getattr(cls, "__module__", "") or "")
    if module == "keyring.backends.fail" or module.startswith("keyring.backends.fail."):
        return None
    return keyring


def _resolve_backend(choice: str | None = None) -> str:
    selected = str(choice or "").strip().lower()
    if not selected:
        selected = _env_backend_choice()
    if selected in ("keyring", "os"):
        selected = "os"
    elif selected in ("file", "local"):
        selected = "local"
    elif selected:
        raise ProjectError("Secret backend must be 'os' or 'local'.")
    if selected == "local":
        return "local"
    if selected == "os":
        if _usable_keyring() is None:
            raise ProjectError(_OS_UNAVAILABLE)
        return "os"
    return "os" if _usable_keyring() is not None else "local"


def backend_name() -> str:
    """Return the active backend: 'os' or 'local'."""
    return _resolve_backend(None)


# ---------------------------------------------------------------------------
# Index (names and metadata only)


def _index_path() -> Path:
    return runtime.data_dir() / INDEX_NAME


def _local_path() -> Path:
    return runtime.data_dir() / LOCAL_FILE_NAME


def _read_index() -> dict[str, dict[str, str]]:
    try:
        raw = json.loads(_index_path().read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    items = raw.get("secrets")
    if not isinstance(items, dict):
        return {}
    result: dict[str, dict[str, str]] = {}
    for name, entry in items.items():
        if not isinstance(entry, dict):
            continue
        key = str(name or "")
        if not key or not _SECRET_NAME_RE.match(key):
            continue
        backend = entry.get("backend") if entry.get("backend") in BACKENDS else "local"
        updated = entry.get("updated_at") if isinstance(entry.get("updated_at"), str) else ""
        result[key] = {"backend": backend, "updated_at": updated}
    return result


def _write_json(path: Path, data: dict[str, Any], *, private: bool = False) -> None:
    folder = path.parent
    try:
        folder.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".secrets-", suffix=".tmp", dir=str(folder))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2, sort_keys=True)
                handle.write("\n")
            if private and os.name != "nt":
                try:
                    os.chmod(tmp_name, 0o600)
                except OSError:
                    pass
            os.replace(tmp_name, path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
    except OSError as exc:
        label = "local secret file" if private else "secret index"
        raise ProjectError(f"Could not write the {label}: {exc.strerror or exc}") from None


def _write_index(entries: dict[str, dict[str, str]]) -> None:
    _write_json(_index_path(), {"version": 1, "secrets": entries})


# ---------------------------------------------------------------------------
# Local fallback storage


def _read_local() -> dict[str, str]:
    try:
        raw = json.loads(_local_path().read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {
        str(key): str(value)
        for key, value in raw.items()
        if isinstance(key, str) and _SECRET_NAME_RE.match(key) and isinstance(value, str)
    }


def _write_local(values: dict[str, str]) -> None:
    _write_json(_local_path(), values, private=True)


# ---------------------------------------------------------------------------
# OS key store


def _error_text(exc: Exception) -> str:
    return (str(exc) or type(exc).__name__)[:200]


def _os_set(name: str, value: str) -> None:
    keyring = _usable_keyring()
    if keyring is None:
        raise ProjectError(_OS_UNAVAILABLE)
    try:
        keyring.set_password(KEYRING_SERVICE, name, value)
    except Exception as exc:
        raise ProjectError(f"Could not save secret '{name}' to the OS key store: {_error_text(exc)}") from None


def _os_get(name: str) -> str | None:
    keyring = _usable_keyring()
    if keyring is None:
        return None
    try:
        value = keyring.get_password(KEYRING_SERVICE, name)
    except Exception as exc:
        raise ProjectError(f"Could not read secret '{name}' from the OS key store: {_error_text(exc)}") from None
    return value if isinstance(value, str) else None


def _os_delete(name: str) -> bool:
    keyring = _usable_keyring()
    if keyring is None:
        return False
    try:
        keyring.delete_password(KEYRING_SERVICE, name)
    except Exception as exc:
        errors = getattr(keyring, "errors", None)
        missing_type = getattr(errors, "PasswordDeleteError", None)
        if isinstance(missing_type, type) and isinstance(exc, missing_type):
            return False
        raise ProjectError(f"Could not delete secret '{name}' from the OS key store: {_error_text(exc)}") from None
    return True


# ---------------------------------------------------------------------------
# Public API


def set_secret(name: Any, value: Any, *, backend: str | None = None) -> dict[str, Any]:
    """Store or replace a secret. Returns metadata only (never the value)."""
    clean_name = validate_secret_name(name)
    text = "" if value is None else str(value)
    if not text or not text.strip():
        raise ProjectError(f"Enter a value for secret '{clean_name}'.")
    chosen = _resolve_backend(backend)
    entries = _read_index()
    previous = entries.get(clean_name)
    previous_backend = previous.get("backend") if isinstance(previous, dict) else None

    if chosen == "os":
        _os_set(clean_name, text)
    else:
        local = _read_local()
        local[clean_name] = text
        _write_local(local)

    updated_at = _now_iso()
    entries[clean_name] = {"backend": chosen, "updated_at": updated_at}
    _write_index(entries)

    if previous_backend and previous_backend != chosen:
        # Remove a stale copy from the other backend. Best effort only.
        try:
            if previous_backend == "os":
                _os_delete(clean_name)
            else:
                local = _read_local()
                if clean_name in local:
                    local.pop(clean_name, None)
                    _write_local(local)
        except ProjectError:
            pass
    return {"name": clean_name, "backend": chosen, "updated_at": updated_at}


def get_secret(name: Any) -> str | None:
    """Return a secret value, or None when it is not set."""
    clean_name = validate_secret_name(name)
    entries = _read_index()
    entry = entries.get(clean_name)
    backend = entry.get("backend") if isinstance(entry, dict) else None
    if backend == "os":
        value = _os_get(clean_name)
        if value is not None:
            return value
        # A missing keyring package can happen after the secret was saved.
        return _read_local().get(clean_name)
    if backend == "local":
        value = _read_local().get(clean_name)
        if value is not None:
            return value
        return _os_get(clean_name)
    # No index entry (or a corrupt index): try the active backend, then the other.
    active = _resolve_backend(None)
    if active == "os":
        value = _os_get(clean_name)
        return value if value is not None else _read_local().get(clean_name)
    value = _read_local().get(clean_name)
    return value if value is not None else _os_get(clean_name)


def delete_secret(name: Any) -> bool:
    """Delete a secret. Returns True when a stored value was removed."""
    clean_name = validate_secret_name(name)
    entries = _read_index()
    entry = entries.get(clean_name)
    backend = entry.get("backend") if isinstance(entry, dict) else None
    removed = False
    if backend == "os":
        removed = _os_delete(clean_name)
        local = _read_local()
        if clean_name in local:
            local.pop(clean_name, None)
            _write_local(local)
            removed = True
    elif backend == "local":
        local = _read_local()
        if clean_name in local:
            local.pop(clean_name, None)
            _write_local(local)
            removed = True
        if _os_delete(clean_name):
            removed = True
    else:
        local = _read_local()
        if clean_name in local:
            local.pop(clean_name, None)
            _write_local(local)
            removed = True
        if _os_delete(clean_name):
            removed = True
    if clean_name in entries:
        entries.pop(clean_name, None)
        _write_index(entries)
    return removed


def list_secret_names() -> list[str]:
    """Return saved secret names (never values), sorted by name."""
    names = set(_read_index())
    names.update(_read_local())
    return sorted(names)


def describe_secrets() -> list[dict[str, Any]]:
    """Return metadata for the settings screen. Values are never included."""
    entries = _read_index()
    local_names = set(_read_local())
    names = sorted(set(entries) | local_names)
    result: list[dict[str, Any]] = []
    for name in names:
        entry = entries.get(name) if isinstance(entries.get(name), dict) else None
        backend = entry.get("backend") if entry else "local"
        updated_at = entry.get("updated_at") if entry else ""
        try:
            is_set = get_secret(name) is not None
        except ProjectError:
            is_set = False
        result.append(
            {
                "name": name,
                "set": bool(is_set),
                "backend": backend,
                "updated_at": updated_at,
            }
        )
    return result
