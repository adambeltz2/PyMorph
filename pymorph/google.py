"""Google Sheets and BigQuery connector helpers (standard library only).

A Google service account key signs a short-lived JWT (RS256) that is exchanged
for an access token. Access tokens are kept in memory until shortly before
they expire. Response parsers turn Google Sheets values and BigQuery rows into
PyMorph tables.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from .env_refs import resolve_env_refs
from .structured import unique_headers
from .table import ProjectError, StepError, Table

GOOGLE_PROVIDERS = ("google_sheets", "bigquery")
DEFAULT_TOKEN_URI = "https://oauth2.googleapis.com/token"
DEFAULT_BASE_URLS = {
    "google_sheets": "https://sheets.googleapis.com",
    "bigquery": "https://bigquery.googleapis.com",
}
GOOGLE_SCOPES = {
    "google_sheets": "https://www.googleapis.com/auth/spreadsheets.readonly",
    "bigquery": "https://www.googleapis.com/auth/bigquery.readonly",
}
GOOGLE_WRITE_SCOPES = {
    "google_sheets": "https://www.googleapis.com/auth/spreadsheets",
    "bigquery": "https://www.googleapis.com/auth/bigquery.insertdata",
}
GOOGLE_LABELS = {"google_sheets": "Google Sheets", "bigquery": "Google BigQuery"}
SHA256_DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")
TOKEN_LIFETIME_SECONDS = 3600
TOKEN_REFRESH_MARGIN_SECONDS = 60

_TOKEN_CACHE: dict[str, tuple[str, float]] = {}
_TOKEN_LOCK = threading.Lock()


def clear_token_cache() -> None:
    """Drop saved access tokens (used by tests)."""
    with _TOKEN_LOCK:
        _TOKEN_CACHE.clear()


class _DerError(ValueError):
    pass


def _der_tlv(data: bytes, pos: int) -> tuple[int, bytes, int]:
    if pos + 2 > len(data):
        raise _DerError("truncated")
    tag = data[pos]
    length = data[pos + 1]
    pos += 2
    if length & 0x80:
        count = length & 0x7F
        if count == 0 or count > 4 or pos + count > len(data):
            raise _DerError("bad length")
        length = int.from_bytes(data[pos : pos + count], "big")
        pos += count
    if pos + length > len(data):
        raise _DerError("past end")
    return tag, data[pos : pos + length], pos + length


def _der_children(data: bytes, tag: int = 0x30) -> list[tuple[int, bytes]]:
    if not data or data[0] != tag:
        raise _DerError("not a sequence")
    _, content, end = _der_tlv(data, 0)
    if end != len(data):
        raise _DerError("trailing data")
    children: list[tuple[int, bytes]] = []
    pos = 0
    while pos < len(content):
        child_tag, value, pos = _der_tlv(content, pos)
        children.append((child_tag, value))
    return children


def _pkcs1_numbers(pkcs1: bytes) -> tuple[int, int]:
    children = _der_children(pkcs1)
    if len(children) < 4 or any(tag != 0x02 for tag, _value in children[:4]):
        raise _DerError("not an RSA key")
    modulus = int.from_bytes(children[1][1], "big")
    private_exponent = int.from_bytes(children[3][1], "big")
    if modulus <= 0 or private_exponent <= 0:
        raise _DerError("empty RSA values")
    return modulus, private_exponent


def rsa_private_numbers(private_key: str) -> tuple[int, int]:
    """Return the RSA modulus and private exponent from a PEM key string."""
    text = str(private_key or "")
    match = re.search(r"-----BEGIN ([A-Z0-9 ]+)-----(.*?)-----END \1-----", text, re.S)
    if not match:
        raise StepError("The service account private_key is not a PEM key.")
    label = match.group(1).strip()
    if label not in ("PRIVATE KEY", "RSA PRIVATE KEY"):
        raise StepError("The service account private_key must be an unencrypted RSA PEM key.")
    body = re.sub(r"\s+", "", match.group(2))
    try:
        der = base64.b64decode(body, validate=True)
    except Exception:
        raise StepError("The service account private_key is not valid PEM data.") from None
    try:
        if label == "RSA PRIVATE KEY":
            pkcs1 = der
        else:
            outer = _der_children(der)
            if len(outer) < 3 or outer[2][0] != 0x04:
                raise _DerError("missing key block")
            pkcs1 = outer[2][1]
        return _pkcs1_numbers(pkcs1)
    except (_DerError, ValueError):
        raise StepError("The service account private_key is not a valid RSA key.") from None


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def rsa_sha256_sign(message: bytes, modulus: int, private_exponent: int) -> bytes:
    """Sign bytes with RSASSA-PKCS1-v1_5 and SHA-256 (RS256)."""
    size = (modulus.bit_length() + 7) // 8
    tail = SHA256_DIGEST_INFO + hashlib.sha256(message).digest()
    if size < len(tail) + 11:
        raise StepError("The service account RSA key is too small for RS256.")
    padded = b"\x00\x01" + b"\xff" * (size - len(tail) - 3) + b"\x00" + tail
    signature = pow(int.from_bytes(padded, "big"), private_exponent, modulus)
    return signature.to_bytes(size, "big")


def build_service_account_jwt(account: dict[str, Any], scope: str, now: float | None = None) -> str:
    """Build a signed JWT assertion for a Google service account."""
    issued = int(now if now is not None else time.time())
    header = {"alg": "RS256", "typ": "JWT"}
    if account.get("private_key_id"):
        header["kid"] = account["private_key_id"]
    claims = {
        "iss": account["client_email"],
        "scope": scope,
        "aud": account["token_uri"],
        "iat": issued,
        "exp": issued + TOKEN_LIFETIME_SECONDS,
    }
    signing_input = (
        _b64url(json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8"))
        + "."
        + _b64url(json.dumps(claims, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    )
    signature = rsa_sha256_sign(signing_input.encode("ascii"), account["n"], account["d"])
    return signing_input + "." + _b64url(signature)


def _resolve_credentials_text(connection: dict[str, Any], base_dir: str | None) -> str:
    raw = str(connection.get("credentials") or "").strip()
    if not raw:
        raise StepError(
            "Enter the Google service account key JSON in the connection settings. "
            "You can use ${ENV_VAR}, or an environment variable that holds a path to the key file."
        )
    try:
        text = resolve_env_refs(raw, base_dir=base_dir).strip()
    except (ValueError, ProjectError) as exc:
        raise StepError(f"Service account key: {exc}") from None
    if text.startswith(("{", "[")):
        return text
    if not text:
        raise StepError("Service account key: the environment variable is empty.")
    path = Path(text).expanduser()
    if not path.is_absolute():
        path = Path(base_dir or ".") / path
    if path.is_file():
        try:
            return path.read_text(encoding="utf-8-sig")
        except OSError as exc:
            raise StepError(
                f"Could not read the service account key file '{text}': {exc.strerror or exc}"
            ) from None
        except UnicodeDecodeError:
            raise StepError(f"The service account key file '{text}' is not valid UTF-8 text.") from None
    if text.lower().endswith(".json") or "/" in text or "\\" in text:
        raise StepError(f"Could not read the service account key file '{text}': file not found")
    # Plain text that is not a file path: let the JSON reader show a clear error.
    return text


def load_service_account(connection: dict[str, Any], base_dir: str | None = None) -> dict[str, Any]:
    """Read and check a Google service account key without touching the network."""
    text = _resolve_credentials_text(connection, base_dir)
    try:
        raw = json.loads(text)
    except json.JSONDecodeError:
        raise StepError("The Google service account key is not valid JSON.") from None
    if not isinstance(raw, dict):
        raise StepError("The Google service account key must be a JSON object.")
    key_type = str(raw.get("type") or "").strip()
    if key_type and key_type != "service_account":
        raise StepError("The Google key must be a service account key (type: service_account).")
    client_email = str(raw.get("client_email") or "").strip()
    if not client_email:
        raise StepError("The Google service account key has no client_email.")
    private_key = str(raw.get("private_key") or "").strip()
    if not private_key:
        raise StepError("The Google service account key has no private_key.")
    token_uri = str(raw.get("token_uri") or DEFAULT_TOKEN_URI).strip() or DEFAULT_TOKEN_URI
    parsed = urllib.parse.urlsplit(token_uri)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise StepError("The service account token_uri must start with https:// and include a host name.")
    modulus, private_exponent = rsa_private_numbers(private_key)
    return {
        "client_email": client_email,
        "private_key_id": str(raw.get("private_key_id") or ""),
        "token_uri": token_uri,
        "project_id": str(raw.get("project_id") or "").strip(),
        "n": modulus,
        "d": private_exponent,
    }


def _token_cache_key(account: dict[str, Any], scope: str) -> str:
    material = "|".join(
        [
            account["client_email"],
            scope,
            account["token_uri"],
            account.get("private_key_id", ""),
            str(account["n"]),
        ]
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def _google_error_detail(raw: bytes) -> str:
    try:
        text = raw.decode("utf-8", errors="replace")
    except Exception:
        return ""
    try:
        payload = json.loads(text)
    except (ValueError, TypeError):
        payload = None
    detail = ""
    if isinstance(payload, dict):
        error = payload.get("error")
        description = payload.get("error_description")
        if isinstance(error, dict):
            detail = str(error.get("message") or error.get("status") or "")
        elif isinstance(error, str):
            detail = error
        if description:
            detail = f"{detail}: {description}" if detail else str(description)
    if not detail:
        detail = text
    detail = re.sub(r"\s+", " ", detail).strip()
    return detail[:300]


def google_scope(provider: str, write: bool = False) -> str:
    """Return the read-only or write OAuth scope for a Google connector."""
    return GOOGLE_WRITE_SCOPES[provider] if write else GOOGLE_SCOPES[provider]


def google_access_token(
    account: dict[str, Any],
    provider: str,
    *,
    timeout: int,
    verify_tls: bool,
    write: bool = False,
) -> str:
    """Exchange the service account JWT for an access token and cache it.

    A connection with writes off uses the read-only scope. Writes use the
    narrower write scope for the provider.
    """
    scope = google_scope(provider, write)
    cache_key = _token_cache_key(account, scope)
    now = time.time()
    with _TOKEN_LOCK:
        cached = _TOKEN_CACHE.get(cache_key)
    if cached and cached[1] - TOKEN_REFRESH_MARGIN_SECONDS > now:
        return cached[0]
    assertion = build_service_account_jwt(account, scope, now)
    token_uri = account["token_uri"]
    body = urllib.parse.urlencode(
        {"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion}
    ).encode("utf-8")
    request = urllib.request.Request(
        token_uri,
        data=body,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "User-Agent": "PyMorph Studio/1.0",
        },
        method="POST",
    )
    context = ssl.create_default_context() if verify_tls else ssl._create_unverified_context()
    safe_uri = urllib.parse.urlunsplit(
        (urllib.parse.urlsplit(token_uri).scheme, urllib.parse.urlsplit(token_uri).netloc, urllib.parse.urlsplit(token_uri).path, "", "")
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            raw = response.read(1024 * 1024 + 1)
    except urllib.error.HTTPError as exc:
        try:
            detail_raw = exc.read(2048)
        except Exception:
            detail_raw = b""
        reason = exc.reason
        try:
            exc.close()
        except Exception:
            pass
        detail = _google_error_detail(detail_raw)
        message = f"Google sign-in failed (HTTP {exc.code} {reason})."
        if detail:
            message = f"{message} {detail}"
        raise StepError(message) from None
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, ssl.SSLError):
            raise StepError(f"Could not verify the secure connection to Google sign-in at {safe_uri}: {reason}") from None
        raise StepError(f"Could not reach Google sign-in at {safe_uri}: {reason}") from None
    except (TimeoutError, socket.timeout):
        raise StepError(f"Google sign-in timed out after {timeout} seconds at {safe_uri}.") from None
    except ssl.SSLError as exc:
        raise StepError(f"Could not verify the secure connection to Google sign-in at {safe_uri}: {exc}") from None
    except OSError as exc:
        raise StepError(f"Could not reach Google sign-in at {safe_uri}: {exc}") from None
    if len(raw) > 1024 * 1024:
        raise StepError("Google sign-in returned a response that is too large.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise StepError("Google sign-in returned a response that is not valid JSON.") from None
    token = str(payload.get("access_token") or "") if isinstance(payload, dict) else ""
    if not token:
        raise StepError("Google sign-in did not return an access token.")
    try:
        expires_in = int(payload.get("expires_in") or TOKEN_LIFETIME_SECONDS)
    except (TypeError, ValueError):
        expires_in = TOKEN_LIFETIME_SECONDS
    expires_in = max(60, min(expires_in, 24 * 3600))
    with _TOKEN_LOCK:
        _TOKEN_CACHE[cache_key] = (token, now + expires_in)
    return token


def spreadsheet_id(raw: Any) -> str:
    """Return a spreadsheet ID from an ID or a Google Sheets URL."""
    text = str(raw or "").strip()
    if not text:
        raise StepError("Enter the Google Sheet ID or URL in the step settings.")
    if "://" in text or "/" in text:
        match = re.search(r"/spreadsheets/d/([A-Za-z0-9_-]+)", text)
        if not match:
            raise StepError("Could not find a spreadsheet ID in the Google Sheets URL.")
        value = match.group(1)
    else:
        value = text
    if not re.fullmatch(r"[A-Za-z0-9_-]+", value) or len(value) > 200:
        raise StepError("The Google Sheet ID has characters that are not allowed.")
    return value


def sheet_range(raw: Any) -> str:
    """Validate a Google Sheets A1 range. A blank range reads A:Z on the first sheet."""
    text = str(raw or "").strip() if raw is not None else ""
    if not text:
        return "A:Z"
    if len(text) > 500 or any(ch in text for ch in ("\r", "\n", "\x00")):
        raise StepError("The sheet range has characters that are not allowed.")
    return text


def sheet_value_render(raw: Any) -> str:
    """Return the Google Sheets valueRenderOption for a step setting."""
    text = str(raw or "unformatted").strip().lower() or "unformatted"
    if text in ("unformatted", "unformatted_value", "raw", "values"):
        return "UNFORMATTED_VALUE"
    if text in ("formatted", "formatted_value", "text"):
        return "FORMATTED_VALUE"
    raise StepError("Choose Unformatted values or Formatted text for Google Sheets.")


def sheet_write_mode(raw: Any) -> str:
    """Return append or update for a Send to API step on a Google Sheets connection."""
    text = str(raw or "append").strip().lower() or "append"
    if text in ("append", "add", "insert"):
        return "append"
    if text in ("update", "replace", "overwrite"):
        return "update"
    raise StepError("Choose Append rows or Update range for the Google Sheets write mode.")


def sheet_value_input(raw: Any) -> str:
    """Return the Google Sheets valueInputOption (RAW or USER_ENTERED) for a write."""
    text = str(raw or "raw").strip().lower() or "raw"
    if text in ("raw", "unformatted"):
        return "RAW"
    if text in ("user_entered", "user", "entered", "formatted"):
        return "USER_ENTERED"
    raise StepError("Choose Raw or User-entered values for Google Sheets writes.")


def sheet_include_header(raw: Any) -> bool:
    """Return whether a Google Sheets append write puts the column header row first."""
    if raw is None:
        return False
    if isinstance(raw, bool):
        return raw
    text = str(raw).strip().lower()
    if text in ("", "0", "false", "no", "off"):
        return False
    if text in ("1", "true", "yes", "on"):
        return True
    raise StepError("Choose on or off for Include column header row when appending.")


def bigquery_write_table(raw_table: Any, project: Any, account_project: Any) -> dict[str, str]:
    """Parse a BigQuery target table (dataset.table or project.dataset.table)."""
    text = str(raw_table or "").strip().strip("`")
    if not text:
        raise StepError("Enter the BigQuery table as dataset.table or project.dataset.table in the step settings.")
    parts = text.split(".")
    if len(parts) == 2:
        dataset, table = parts
        chosen_project = str(project or "").strip() or str(account_project or "").strip()
    elif len(parts) == 3:
        chosen_project, dataset, table = parts
    else:
        raise StepError("Enter the BigQuery table as dataset.table or project.dataset.table in the step settings.")
    if not chosen_project:
        raise StepError(
            "Enter a BigQuery project ID in the step settings. The service account key has no project_id."
        )
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,200}", chosen_project):
        raise StepError("The BigQuery project ID has characters that are not allowed.")
    dataset = str(dataset or "").strip()
    table = str(table or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]{0,1023}", dataset):
        raise StepError("The BigQuery dataset name has characters that are not allowed.")
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]{0,1023}", table):
        raise StepError("The BigQuery table name has characters that are not allowed.")
    return {"project": chosen_project, "dataset": dataset, "table": table}


def bigquery_insert_id(table_path: str, index: int, record: dict[str, Any]) -> str:
    """Return a stable insertId for one BigQuery row so a retry does not add it twice."""
    raw = json.dumps(
        {"table": table_path, "index": index, "row": record},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return "pymorph-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _sheet_cell(value: Any, formatted: bool) -> Any:
    if value is None:
        return None
    if formatted:
        from .sources import infer_scalar

        return infer_scalar(str(value))
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        return None if value == "" else value
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def sheets_to_table(payload: Any, *, formatted: bool = False) -> Table:
    """Turn a Google Sheets values.get response into a table. The first row is the header."""
    if not isinstance(payload, dict):
        raise StepError("The Google Sheets response is not a JSON object.")
    values = payload.get("values")
    if not isinstance(values, list) or not values:
        raise StepError("The Google Sheet range is empty. It needs a header row.")
    raw_header = values[0] if isinstance(values[0], list) else []
    if not raw_header or all(cell is None or str(cell).strip() == "" for cell in raw_header):
        raise StepError("The Google Sheet range has no header row.")
    headers = unique_headers(["" if cell is None else str(cell) for cell in raw_header])
    width = len(headers)
    rows: list[list[Any]] = []
    for raw in values[1:]:
        if not isinstance(raw, list):
            continue
        if not raw or all(cell is None or str(cell).strip() == "" for cell in raw):
            continue
        cells = [_sheet_cell(cell, formatted) for cell in raw[:width]]
        if len(cells) < width:
            cells.extend([None] * (width - len(cells)))
        rows.append(cells)
    return Table(headers, rows)


def _bigquery_scalar(value: Any, field_type: str) -> Any:
    if value is None:
        return None
    kind = field_type.upper()
    if kind in ("INTEGER", "INT64"):
        try:
            return int(str(value).strip())
        except (TypeError, ValueError):
            return value
    if kind in ("FLOAT", "FLOAT64"):
        try:
            number = float(str(value).strip())
        except (TypeError, ValueError):
            return value
        if number != number or number in (float("inf"), float("-inf")):
            return None
        return number
    if kind in ("BOOLEAN", "BOOL"):
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text == "true":
            return True
        if text == "false":
            return False
        return value
    if kind in ("NUMERIC", "BIGNUMERIC", "DECIMAL", "BIGDECIMAL"):
        try:
            return float(str(value).strip())
        except (TypeError, ValueError):
            return value
    return str(value)


def _bigquery_cell(cell: Any, field: dict[str, Any]) -> Any:
    field_type = str(field.get("type") or "STRING")
    mode = str(field.get("mode") or "NULLABLE").upper()
    value = cell.get("v") if isinstance(cell, dict) else None
    if value is None:
        return None
    if mode == "REPEATED":
        items = value if isinstance(value, list) else []
        converted = []
        for item in items:
            item_value = item.get("v") if isinstance(item, dict) else item
            converted.append(_bigquery_cell({"v": item_value}, {**field, "mode": "NULLABLE"}))
        return json.dumps(converted, ensure_ascii=False, separators=(",", ":"))
    if field_type.upper() in ("RECORD", "STRUCT"):
        child_fields = [item for item in (field.get("fields") or []) if isinstance(item, dict)]
        child_cells = value.get("f") if isinstance(value, dict) else None
        if isinstance(child_cells, list) and child_fields:
            record = {
                str(child.get("name") or f"field_{index + 1}"): _bigquery_cell(
                    child_cells[index] if index < len(child_cells) else {}, child
                )
                for index, child in enumerate(child_fields)
            }
            return json.dumps(record, ensure_ascii=False, separators=(",", ":"))
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        return str(value)
    return _bigquery_scalar(value, field_type)


def bigquery_to_table(schema: Any, rows: Any) -> Table:
    """Turn BigQuery schema fields and REST rows into a table."""
    fields = []
    if isinstance(schema, dict):
        fields = [item for item in (schema.get("fields") or []) if isinstance(item, dict)]
    names = unique_headers([str(field.get("name") or "") for field in fields])
    if not names:
        return Table([], [])
    width = len(names)
    data: list[list[Any]] = []
    for row in rows if isinstance(rows, list) else []:
        cells = row.get("f") if isinstance(row, dict) else None
        if not isinstance(cells, list):
            continue
        values = [
            _bigquery_cell(cells[index] if index < len(cells) else {}, fields[index]) if index < len(fields) else None
            for index in range(width)
        ]
        data.append(values)
    return Table(names, data)


def bigquery_error_message(payload: Any) -> str:
    """Return a short error message from a BigQuery error response, or an empty string."""
    if not isinstance(payload, dict):
        return ""
    candidates: list[Any] = []
    if isinstance(payload.get("errors"), list):
        candidates = payload["errors"]
    elif isinstance(payload.get("error"), dict):
        candidates = [payload["error"]]
    elif isinstance(payload.get("error"), str) and payload["error"].strip():
        return re.sub(r"\s+", " ", payload["error"]).strip()[:300]
    elif isinstance(payload.get("status"), dict) and isinstance(payload["status"].get("errors"), list):
        candidates = payload["status"]["errors"]
    for item in candidates:
        if isinstance(item, dict):
            text = str(item.get("message") or item.get("reason") or "").strip()
            if text:
                return re.sub(r"\s+", " ", text)[:300]
    return ""


def bigquery_insert_error_message(payload: Any) -> str:
    """Return a short message from a BigQuery insertAll insertErrors list."""
    if not isinstance(payload, dict):
        return ""
    entries = payload.get("insertErrors")
    if not isinstance(entries, list):
        return ""
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        errors = entry.get("errors")
        first = errors[0] if isinstance(errors, list) and errors and isinstance(errors[0], dict) else {}
        text = str(first.get("message") or first.get("reason") or "").strip()
        if text:
            try:
                row = int(entry.get("index")) + 1
            except (TypeError, ValueError):
                row = 0
            label = f"row {row}: " if row else ""
            return re.sub(r"\s+", " ", f"{label}{text}")[:300]
    return ""


def google_base_url(connection: dict[str, Any], provider: str) -> str:
    """Return the API base URL for a Google connector. Blank means the Google endpoint."""
    base = str(connection.get("base_url") or "").strip()
    if not base:
        return DEFAULT_BASE_URLS[provider]
    parsed = urllib.parse.urlsplit(base)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise StepError("The API base URL must start with http:// or https:// and include a host name.")
    if parsed.username is not None or parsed.password is not None:
        raise StepError("The API base URL must not include a user name or password.")
    return base.rstrip("/")
