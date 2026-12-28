"""Saved web API connections and HTTP request execution.

Only the Python standard library is used. Preview planning validates settings
without touching the network; fetch_api_table sends the request and parses the
response with the shared JSON/XML readers or a small CSV reader.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import math
import re
import socket
import ssl
import time
import urllib.error
import urllib.request
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from typing import Any

from .airtable import (
    AIRTABLE_DEFAULT_MAX_ROWS,
    AIRTABLE_LABEL,
    AIRTABLE_PAGE_SIZE,
    airtable_base_id,
    airtable_base_url,
    airtable_table_name,
    airtable_to_table,
    airtable_view_name,
)
from .env_refs import resolve_env_refs
from .google import (
    GOOGLE_LABELS,
    GOOGLE_PROVIDERS,
    bigquery_error_message,
    bigquery_insert_error_message,
    bigquery_insert_id,
    bigquery_to_table,
    bigquery_write_table,
    google_access_token,
    google_base_url,
    load_service_account,
    sheet_include_header,
    sheet_range,
    sheet_value_input,
    sheet_value_render,
    sheet_write_mode,
    sheets_to_table,
    spreadsheet_id,
)
from .sources import infer_scalar
from .structured import json_to_table, unique_headers, xml_to_table
from .table import ProjectError, StepError, Table, json_safe

API_PROVIDERS = ("rest", "google_sheets", "bigquery", "airtable")
API_AUTH_TYPES = ("none", "bearer", "basic", "header")
API_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
API_EXPORT_METHODS = ("POST", "PUT", "PATCH")
API_BODY_TYPES = ("json", "text")
API_RESPONSE_FORMATS = ("auto", "json", "xml", "csv")
API_PAGINATION_MODES = ("none", "page", "offset")
PAGINATION_DEFAULTS = {
    "pagination": "none",
    "page_param": "page",
    "page_start": 1,
    "page_size_param": "page_size",
    "page_size": 100,
    "offset_param": "offset",
    "max_pages": 50,
    "resume": False,
}
RETRY_STATUS_CODES = (429, 500, 502, 503, 504)
MAX_REQUEST_RETRIES = 5
MAX_RETRY_BACKOFF = 10.0
DEFAULT_RETRY_BACKOFF = 0.5
MAX_RETRY_DELAY = 10.0
MAX_RETRY_AFTER = 30.0
MAX_RESPONSE_BYTES = 16 * 1024 * 1024
BIGQUERY_DEFAULT_MAX_ROWS = 10_000
BIGQUERY_MAX_PAGE_SIZE = 10_000
BIGQUERY_POLL_LIMIT = 10
_HEADER_NAME_RE = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")


def api_provider(connection: Any) -> str:
    """Return the connection provider. Old REST connections have no provider field."""
    if not isinstance(connection, dict):
        return "rest"
    provider = str(connection.get("provider") or "rest").strip().lower()
    return provider if provider in API_PROVIDERS else "rest"


def clean_api_connection(raw: dict[str, Any]) -> dict[str, Any]:
    provider = str(raw.get("provider") or "rest").strip().lower()
    if provider not in API_PROVIDERS:
        provider = "rest"
    auth_type = str(raw.get("auth_type") or "none").strip().lower()
    if auth_type not in API_AUTH_TYPES:
        auth_type = "none"
    headers: list[dict[str, str]] = []
    raw_headers = raw.get("headers")
    if isinstance(raw_headers, list):
        for item in raw_headers:
            if isinstance(item, dict):
                name = str(item.get("name") or "").strip()
                value = str(item.get("value") or "")
            elif isinstance(item, (list, tuple)) and len(item) == 2:
                name = str(item[0] or "").strip()
                value = str(item[1] or "")
            else:
                continue
            if name:
                headers.append({"name": name, "value": value})
    try:
        timeout = int(raw.get("timeout_seconds") or 30)
    except (TypeError, ValueError):
        timeout = 30
    if timeout < 1 or timeout > 120:
        timeout = 30
    verify = raw.get("verify_tls", True)
    if isinstance(verify, str):
        verify = verify.strip().lower() not in ("", "0", "false", "no", "off")
    base_url = str(raw.get("base_url") or "").strip()
    if base_url:
        parsed = urlsplit(base_url)
        if parsed.username is not None or parsed.password is not None:
            raise ProjectError(
                "Remove the user name and password from the API base URL. Use the sign-in settings instead."
            )
    credentials = str(raw.get("credentials") or "")
    allow_writes = raw.get("allow_writes", False)
    if isinstance(allow_writes, str):
        allow_writes = allow_writes.strip().lower() in ("1", "true", "yes", "on")
    allow_writes = bool(allow_writes) and provider in GOOGLE_PROVIDERS
    if provider == "airtable":
        auth_type = "bearer"
        token = str(raw.get("token") or "")
        username = ""
        password = ""
        header_name = ""
        header_value = ""
        credentials = ""
        headers = []
    elif provider in GOOGLE_PROVIDERS:
        auth_type = "service_account"
        token = ""
        username = ""
        password = ""
        header_name = ""
        header_value = ""
        headers = []
    else:
        credentials = ""
        token = str(raw.get("token") or "")
        username = str(raw.get("username") or "").strip()
        password = str(raw.get("password") or "")
        header_name = str(raw.get("header_name") or "").strip()
        header_value = str(raw.get("header_value") or "")
    return {
        "id": str(raw.get("id") or "").strip(),
        "name": str(raw.get("name") or "").strip() or "API connection",
        "provider": provider,
        "base_url": base_url,
        "auth_type": auth_type,
        "token": token,
        "username": username,
        "password": password,
        "header_name": header_name,
        "header_value": header_value,
        "credentials": credentials,
        "headers": headers,
        "allow_writes": allow_writes,
        "shared_id": str(raw.get("shared_id") or "").strip(),
        "verify_tls": bool(verify),
        "timeout_seconds": timeout,
    }


def _resolve_setting(value: str, label: str, base_dir: str | None = None) -> str:
    try:
        return resolve_env_refs(value, base_dir=base_dir)
    except ValueError as exc:
        raise StepError(f"{label}: {exc}") from None


def _validate_header(name: str, value: str) -> None:
    if not _HEADER_NAME_RE.match(name or ""):
        raise StepError(f"Header name '{name}' has characters that are not allowed.")
    if "\r" in value or "\n" in value:
        raise StepError(f"Header '{name}' has a line break in its value.")


def _validate_base_url(connection: dict[str, Any]) -> str:
    base = str(connection.get("base_url") or "").strip()
    if not base:
        raise StepError("Enter the API base URL in the connection settings.")
    parsed = urlsplit(base)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise StepError("The API base URL must start with http:// or https:// and include a host name.")
    if parsed.username is not None or parsed.password is not None:
        raise StepError(
            "The API base URL must not include a user name or password. Use the sign-in settings instead."
        )
    return base.rstrip("/")


def _safe_url(url: str) -> str:
    parsed = urlsplit(url)
    host = parsed.hostname or ""
    try:
        port = parsed.port
    except ValueError:
        port = None
    if port:
        host = f"{host}:{port}"
    return urlunsplit((parsed.scheme, host, parsed.path, "", ""))


def _config_pairs(raw: Any) -> list[tuple[str, str]]:
    items: list[tuple[Any, Any]] = []
    if isinstance(raw, dict):
        items = list(raw.items())
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict):
                items.append((item.get("name"), item.get("value")))
            elif isinstance(item, (list, tuple)) and len(item) == 2:
                items.append((item[0], item[1]))
            elif isinstance(item, str):
                name, _, value = item.partition("=")
                items.append((name, value))
    pairs: list[tuple[str, str]] = []
    for name, value in items:
        clean_name = str(name or "").strip()
        if not clean_name:
            continue
        pairs.append((clean_name, "" if value is None else str(value)))
    return pairs


def _build_request_url(
    connection: dict[str, Any], config: dict[str, Any], base_dir: str | None = None
) -> tuple[str, str]:
    """Return (url with resolved query params, safe url without query)."""
    base = _validate_base_url(connection)
    path = str(config.get("path") or "").strip()
    lower_path = path.lower()
    if lower_path.startswith(("http://", "https://")):
        raw_url = path
    elif "://" in path:
        raise StepError("The request URL must start with http:// or https:// and include a host name.")
    else:
        raw_url = base + ("/" + path.lstrip("/") if path else "")
    parsed = urlsplit(raw_url)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise StepError("The request URL must start with http:// or https:// and include a host name.")
    existing = parse_qsl(parsed.query, keep_blank_values=True)
    extra = [
        (name, _resolve_setting(value, f"Query parameter '{name}'", base_dir))
        for name, value in _config_pairs(config.get("params"))
    ]
    query = urlencode(existing + extra) if extra else parsed.query
    full_url = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, query, ""))
    safe_url = _safe_url(full_url)
    if parsed.username or parsed.password:
        # Safe URL already drops user info. Reject embedded credentials so secrets stay in the connection.
        raise StepError("Remove the user name or password from the URL. Put sign-in details in the API connection settings.")
    return full_url, safe_url


def _auth_settings(connection: dict[str, Any]) -> dict[str, str]:
    auth_type = str(connection.get("auth_type") or "none").strip().lower()
    if auth_type == "none":
        return {}
    if auth_type == "bearer":
        token = str(connection.get("token") or "")
        if not token.strip():
            raise StepError("Enter a bearer token in the API connection settings. You can use ${ENV_VAR}.")
        return {"kind": "bearer", "value": token}
    if auth_type == "basic":
        username = str(connection.get("username") or "").strip()
        if not username:
            raise StepError("Enter the user name for the basic auth API connection.")
        return {"kind": "basic", "username": username, "password": str(connection.get("password") or "")}
    if auth_type == "header":
        name = str(connection.get("header_name") or "").strip()
        if not name:
            raise StepError("Enter the API key header name in the API connection settings.")
        value = str(connection.get("header_value") or "")
        if not value.strip():
            raise StepError("Enter the API key value in the API connection settings. You can use ${ENV_VAR}.")
        _validate_header(name, value)
        return {"kind": "header", "name": name, "value": value}
    raise StepError("Choose an API authentication type in the connection settings.")


def _auth_headers(connection: dict[str, Any], base_dir: str | None = None) -> dict[str, str]:
    settings = _auth_settings(connection)
    kind = settings.get("kind")
    if kind == "bearer":
        token = _resolve_setting(settings["value"], "Bearer token", base_dir).strip()
        if not token:
            raise StepError("The bearer token is empty after resolving environment variables.")
        return {"Authorization": f"Bearer {token}"}
    if kind == "basic":
        password = _resolve_setting(settings.get("password", ""), "Basic auth password", base_dir)
        raw = base64.b64encode(f"{settings['username']}:{password}".encode("utf-8")).decode("ascii")
        return {"Authorization": f"Basic {raw}"}
    if kind == "header":
        value = _resolve_setting(settings["value"], "API key value", base_dir)
        _validate_header(settings["name"], value)
        return {settings["name"]: value}
    return {}


def _build_headers(
    connection: dict[str, Any],
    config: dict[str, Any],
    *,
    body_type: str = "json",
    has_body: bool = False,
    base_dir: str | None = None,
) -> dict[str, str]:
    merged: dict[str, tuple[str, str]] = {}

    def put(name: str, value: str) -> None:
        name = str(name or "").strip()
        value = str(value or "")
        _validate_header(name, value)
        merged[name.lower()] = (name, value)

    put("Accept", "application/json, application/xml, text/xml, text/csv, */*")
    put("User-Agent", "PyMorph Studio/1.0")
    for item in connection.get("headers") or []:
        if isinstance(item, dict):
            name = str(item.get("name") or "").strip()
            if name:
                put(name, _resolve_setting(str(item.get("value") or ""), f"Header '{name}'", base_dir))
    for name, value in _auth_headers(connection, base_dir).items():
        put(name, value)
    if has_body:
        has_content_type = "content-type" in merged
        if not has_content_type:
            default = "application/json" if body_type == "json" else "text/plain; charset=utf-8"
            put("Content-Type", default)
    return {name: value for name, value in merged.values()}


def _resolve_body_value(value: Any, base_dir: str | None) -> Any:
    if isinstance(value, str):
        return _resolve_setting(value, "Request body", base_dir)
    if isinstance(value, list):
        return [_resolve_body_value(item, base_dir) for item in value]
    if isinstance(value, dict):
        return {key: _resolve_body_value(item, base_dir) for key, item in value.items()}
    return value


def _request_body(config: dict[str, Any], method: str, base_dir: str | None = None) -> tuple[bytes | None, str, bool]:
    body_type = str(config.get("body_type") or "json").strip().lower()
    if body_type not in API_BODY_TYPES:
        raise StepError("Choose JSON or Plain text for the request body.")
    if method not in ("POST", "PUT", "PATCH"):
        return None, body_type, False
    raw = str(config.get("body") or "")
    if not raw.strip():
        return None, body_type, False
    if body_type == "json":
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise StepError(
                f"The request body is not valid JSON (line {exc.lineno}, column {exc.colno}: {exc.msg})."
            ) from None
        payload = _resolve_body_value(payload, base_dir)
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), body_type, True
    return _resolve_setting(raw, "Request body", base_dir).encode("utf-8"), body_type, True


def _timeout_seconds(connection: dict[str, Any]) -> int:
    try:
        timeout = int(connection.get("timeout_seconds") or 30)
    except (TypeError, ValueError):
        timeout = 30
    return min(120, max(1, timeout))


def _verify_tls(connection: dict[str, Any]) -> bool:
    verify = connection.get("verify_tls", True)
    if isinstance(verify, str):
        return verify.strip().lower() not in ("", "0", "false", "no", "off")
    return bool(verify)


def _setting_text(config: dict[str, Any], name: str) -> str:
    raw = config.get(name)
    if raw is None:
        return ""
    return str(raw).strip()


def _whole_setting(config: dict[str, Any], name: str, default: Any, minimum: int, maximum: int, label: str, unit: str = "") -> Any:
    text = _setting_text(config, name)
    if not text:
        return default
    suffix = f" {unit}" if unit else ""
    message = f"{label} must be a whole number between {minimum} and {maximum}{suffix}."
    if isinstance(config.get(name), bool) or any(ch in text.lower() for ch in (".", "e")):
        raise StepError(message)
    try:
        value = int(text)
    except (TypeError, ValueError):
        raise StepError(message) from None
    if value < minimum or value > maximum:
        raise StepError(message)
    return value


def _decimal_setting(config: dict[str, Any], name: str, default: float, minimum: float, maximum: float, label: str) -> float:
    text = _setting_text(config, name)
    if not text:
        return default
    message = f"{label} must be a number between {minimum:g} and {maximum:g} seconds."
    if isinstance(config.get(name), bool) or any(word in text.lower() for word in ("nan", "inf")):
        raise StepError(message)
    try:
        value = float(text)
    except (TypeError, ValueError):
        raise StepError(message) from None
    if not math.isfinite(value) or value < minimum or value > maximum:
        raise StepError(message)
    return value


def _bool_setting(config: dict[str, Any], name: str, default: bool) -> bool:
    raw = config.get(name)
    if raw is None or (isinstance(raw, str) and raw.strip() == ""):
        return default
    if isinstance(raw, bool):
        return raw
    text = str(raw).strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off"):
        return False
    raise StepError(f"Pagination setting '{name}' must be true or false.")


def request_settings(connection: Any, config: dict[str, Any]) -> dict[str, Any]:
    """Validate request controls for an API step.

    Step config keys: ``timeout`` (whole seconds 1-120; default is the
    connection timeout), ``retries`` (0-5; default 0), and ``retry_backoff``
    (seconds 0-10; default 0.5). Retries apply to HTTP 429, 500, 502, 503, and
    504 and to connection or timeout errors, with exponential backoff.
    """
    timeout = _whole_setting(config, "timeout", None, 1, 120, "Request timeout", "seconds")
    if timeout is None:
        timeout = _timeout_seconds(connection) if isinstance(connection, dict) else 30
    retries = _whole_setting(config, "retries", 0, 0, MAX_REQUEST_RETRIES, "Request retries")
    backoff = _decimal_setting(config, "retry_backoff", DEFAULT_RETRY_BACKOFF, 0.0, MAX_RETRY_BACKOFF, "Retry backoff")
    return {"timeout": timeout, "retries": retries, "retry_backoff": backoff}


def _int_setting(config: dict[str, Any], name: str, default: int, minimum: int, maximum: int) -> int:
    raw = config.get(name)
    if raw is None or (isinstance(raw, str) and raw.strip() == ""):
        return default
    if isinstance(raw, bool):
        raise StepError(f"Pagination setting '{name}' must be a whole number.")
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        raise StepError(f"Pagination setting '{name}' must be a whole number.") from None
    if value < minimum or value > maximum:
        raise StepError(f"Pagination setting '{name}' must be between {minimum} and {maximum}.")
    return value


def _param_name(config: dict[str, Any], name: str, default: str) -> str:
    value = str(config.get(name) if config.get(name) not in (None, "") else default).strip()
    if not value:
        raise StepError(f"Enter a query parameter name for '{name}'.")
    if "\r" in value or "\n" in value or " " in value:
        raise StepError(f"Query parameter name '{value}' has characters that are not allowed.")
    return value


def pagination_settings(config: dict[str, Any]) -> dict[str, Any]:
    """Validate and return pagination settings with defaults filled in."""
    mode = str(config.get("pagination") or "none").strip().lower() or "none"
    if mode not in API_PAGINATION_MODES:
        raise StepError("Choose None, Page number, or Offset for pagination.")
    resume = _bool_setting(config, "resume", False)
    if resume and mode == "none":
        raise StepError("Turn on pagination (Page number or Offset) to use resume, or turn resume off.")
    return {
        "pagination": mode,
        "page_param": _param_name(config, "page_param", PAGINATION_DEFAULTS["page_param"]),
        "page_start": _int_setting(config, "page_start", PAGINATION_DEFAULTS["page_start"], 0, 1_000_000),
        "page_size_param": _param_name(config, "page_size_param", PAGINATION_DEFAULTS["page_size_param"]),
        "page_size": _int_setting(config, "page_size", PAGINATION_DEFAULTS["page_size"], 1, 10_000),
        "offset_param": _param_name(config, "offset_param", PAGINATION_DEFAULTS["offset_param"]),
        "max_pages": _int_setting(config, "max_pages", PAGINATION_DEFAULTS["max_pages"], 1, 1_000),
        "resume": resume,
    }


def sample_request_config(config: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of a REST step config that sends one sample request.

    The first page parameters are kept (page number or offset 0, and page size),
    and the sample read stops after the first response.
    """
    paging = pagination_settings(config)
    mode = paging["pagination"]
    sample = dict(config)
    if mode == "page":
        extra = [
            (paging["page_param"], str(paging["page_start"])),
            (paging["page_size_param"], str(paging["page_size"])),
        ]
        sample = _paged_config(config, extra)
    elif mode == "offset":
        extra = [
            (paging["offset_param"], "0"),
            (paging["page_size_param"], str(paging["page_size"])),
        ]
        sample = _paged_config(config, extra)
    sample["pagination"] = "none"
    sample["resume"] = False
    return sample


def resume_signature(connection: Any, config: dict[str, Any], base_dir: str | None = None) -> str:
    """Return a stable signature for pagination resume state.

    The signature covers the request method, the URL with its configured
    query parameters (not the page or offset values), the pagination mode, and
    the page/offset parameter settings. Saved progress applies only when its
    ``signature`` matches this value. The signature is a hash, so it does not
    expose resolved query values or sign-in details.
    """
    if not isinstance(connection, dict):
        raise StepError("The saved API connection was not found. Choose a connection in the step settings.")
    plan_api_request(connection, config, base_dir)
    paging = pagination_settings(config)
    method = str(config.get("method") or "GET").strip().upper()
    url, _safe = _build_request_url(connection, config, base_dir)
    material = {
        "method": method,
        "url": url,
        "pagination": paging["pagination"],
        "page_param": paging["page_param"],
        "page_start": paging["page_start"],
        "page_size_param": paging["page_size_param"],
        "page_size": paging["page_size"],
        "offset_param": paging["offset_param"],
    }
    encoded = json.dumps(material, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _clear_resume_state(resume_state: dict[str, Any]) -> None:
    for marker in ("signature", "next_page", "next_offset"):
        resume_state.pop(marker, None)


def _resume_start(resume_state: Any, signature: str, paging: dict[str, Any]) -> int | None:
    if not isinstance(resume_state, dict) or not signature:
        return None
    if str(resume_state.get("signature") or "") != signature:
        return None
    key = "next_page" if paging["pagination"] == "page" else "next_offset"
    raw = resume_state.get(key)
    if raw is None or isinstance(raw, bool):
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    minimum = paging["page_start"] if paging["pagination"] == "page" else 0
    if value < minimum:
        return None
    return value


def _bigquery_settings(config: dict[str, Any], account: dict[str, Any]) -> dict[str, Any]:
    sql = str(config.get("sql") or "").strip()
    if not sql:
        raise StepError("Enter a SQL query in the step settings.")
    project = str(config.get("project") or "").strip() or str(account.get("project_id") or "").strip()
    if not project:
        raise StepError(
            "Enter a BigQuery project ID in the step settings. The service account key has no project_id."
        )
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,200}", project):
        raise StepError("The BigQuery project ID has characters that are not allowed.")
    location = str(config.get("location") or "").strip()
    if location and not re.fullmatch(r"[A-Za-z0-9-]{1,64}", location):
        raise StepError("The BigQuery location has characters that are not allowed.")
    max_rows = _whole_setting(
        config, "max_rows", BIGQUERY_DEFAULT_MAX_ROWS, 1, 1_000_000, "BigQuery max rows"
    )
    return {
        "sql": sql,
        "project": project,
        "location": location,
        "max_rows": int(max_rows),
        "page_size": min(BIGQUERY_MAX_PAGE_SIZE, int(max_rows)),
    }


def _plan_google_sheets(connection: dict[str, Any], config: dict[str, Any], base_dir: str | None) -> tuple[str, str]:
    request_settings(connection, config)
    load_service_account(connection, base_dir)
    sheet = spreadsheet_id(config.get("spreadsheet_id"))
    value_range = sheet_range(config.get("range"))
    sheet_value_render(config.get("value_render"))
    base = google_base_url(connection, "google_sheets")
    safe_url = f"{base}/v4/spreadsheets/{quote(sheet, safe='')}/values/{quote(value_range, safe='')}"
    return "GET", safe_url


def _plan_bigquery(connection: dict[str, Any], config: dict[str, Any], base_dir: str | None) -> tuple[str, str]:
    request_settings(connection, config)
    account = load_service_account(connection, base_dir)
    settings = _bigquery_settings(config, account)
    base = google_base_url(connection, "bigquery")
    safe_url = f"{base}/bigquery/v2/projects/{quote(settings['project'], safe='')}/queries"
    return "POST", safe_url


def _airtable_token(connection: dict[str, Any], base_dir: str | None = None) -> str:
    raw = str(connection.get("token") or "")
    if not raw.strip():
        raise StepError(
            "Enter the Airtable personal access token in the API connection settings. You can use ${ENV_VAR}."
        )
    token = _resolve_setting(raw, "Airtable personal access token", base_dir).strip()
    if not token:
        raise StepError("The Airtable personal access token is empty after resolving environment variables.")
    return token


def _airtable_settings(config: dict[str, Any]) -> dict[str, Any]:
    base_id, table_from_url = airtable_base_id(config.get("base_id"), config.get("table"))
    table = airtable_table_name(config.get("table"), table_from_url)
    view = airtable_view_name(config.get("view"))
    max_rows = _whole_setting(
        config, "max_rows", AIRTABLE_DEFAULT_MAX_ROWS, 1, 100_000, "Airtable max rows"
    )
    return {"base_id": base_id, "table": table, "view": view, "max_rows": int(max_rows)}


def _plan_airtable(connection: dict[str, Any], config: dict[str, Any], base_dir: str | None) -> tuple[str, str]:
    request_settings(connection, config)
    _airtable_token(connection, base_dir)
    settings = _airtable_settings(config)
    base = airtable_base_url(connection)
    safe_url = f"{base}/v0/{quote(settings['base_id'], safe='')}/{quote(settings['table'], safe='')}"
    return "GET", safe_url


def _fetch_airtable(
    connection: dict[str, Any],
    config: dict[str, Any],
    base_dir: str | None,
    warnings: list[str] | None,
    *,
    sleep: Any = time.sleep,
) -> Table:
    _method, safe_url = _plan_airtable(connection, config, base_dir)
    controls = request_settings(connection, config)
    token = _airtable_token(connection, base_dir)
    settings = _airtable_settings(config)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "PyMorph Studio/1.0",
    }
    context = ssl.create_default_context() if _verify_tls(connection) else ssl._create_unverified_context()
    records: list[Any] = []
    offset = ""
    pages = 0
    limit = int(settings["max_rows"])
    while True:
        remaining = limit - len(records)
        params: dict[str, str] = {"pageSize": str(min(AIRTABLE_PAGE_SIZE, max(1, remaining)))}
        if settings["view"]:
            params["view"] = str(settings["view"])
        if offset:
            params["offset"] = offset
        url = f"{safe_url}?{urlencode(params)}"
        raw, _content_type = _google_fetch(
            url, headers, "GET", None, controls["timeout"], context, safe_url, controls, AIRTABLE_LABEL, sleep
        )
        payload = _google_json(raw, AIRTABLE_LABEL)
        _raise_google_error(payload, AIRTABLE_LABEL)
        if not isinstance(payload, dict):
            raise StepError("The Airtable response is not a JSON object.")
        batch = payload.get("records")
        if not isinstance(batch, list):
            raise StepError("The Airtable response has no records list.")
        records.extend(batch)
        next_offset = str(payload.get("offset") or "")
        pages += 1
        if len(records) >= limit:
            if (len(records) > limit or next_offset) and warnings is not None:
                warnings.append(
                    f"Airtable returned more than {limit:,} rows. "
                    f"Read the first {limit:,} rows; increase Max rows to read more."
                )
            records = records[:limit]
            break
        if not next_offset or next_offset == offset:
            break
        if pages >= 1000:
            raise StepError("Airtable returned too many pages. Check the table and try again.")
        offset = next_offset
    return airtable_to_table({"records": records})


def _google_metadata_fetch(
    connection: dict[str, Any],
    provider: str,
    base_dir: str | None,
    url: str,
    safe_url: str,
    *,
    write: bool = False,
) -> Any:
    controls = request_settings(connection, {})
    account = load_service_account(connection, base_dir)
    token = google_access_token(
        account,
        provider,
        timeout=controls["timeout"],
        verify_tls=_verify_tls(connection),
        write=write,
    )
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "PyMorph Studio/1.0",
    }
    context = ssl.create_default_context() if _verify_tls(connection) else ssl._create_unverified_context()
    raw, _content_type = _google_fetch(
        url, headers, "GET", None, controls["timeout"], context, safe_url, controls, GOOGLE_LABELS[provider], time.sleep
    )
    payload = _google_json(raw, GOOGLE_LABELS[provider])
    _raise_google_error(payload, GOOGLE_LABELS[provider])
    return payload


def list_google_sheet_tabs(connection: Any, spreadsheet: Any, base_dir: str | None = None) -> list[str]:
    """List the sheet tab titles of a spreadsheet (read-only scope)."""
    if not isinstance(connection, dict):
        raise StepError("The saved API connection was not found.")
    sheet = spreadsheet_id(spreadsheet)
    base = google_base_url(connection, "google_sheets")
    safe_url = f"{base}/v4/spreadsheets/{quote(sheet, safe='')}"
    url = f"{safe_url}?fields=properties.title,sheets.properties.title"
    payload = _google_metadata_fetch(connection, "google_sheets", base_dir, url, safe_url, write=False)
    sheets = payload.get("sheets") if isinstance(payload, dict) else None
    titles: list[str] = []
    if isinstance(sheets, list):
        for item in sheets:
            props = item.get("properties") if isinstance(item, dict) else None
            title = str(props.get("title") or "").strip() if isinstance(props, dict) else ""
            if title and title not in titles:
                titles.append(title)
    return titles


def _bigquery_picker_project(connection: dict[str, Any], project: Any, base_dir: str | None) -> str:
    account = load_service_account(connection, base_dir)
    text = str(project or "").strip() or str(account.get("project_id") or "").strip()
    if not text:
        raise StepError(
            "Enter a BigQuery project ID in the step settings. The service account key has no project_id."
        )
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,200}", text):
        raise StepError("The BigQuery project ID has characters that are not allowed.")
    return text


def list_bigquery_datasets(connection: Any, project: Any = "", base_dir: str | None = None) -> list[str]:
    """List dataset IDs in a BigQuery project (read-only scope)."""
    if not isinstance(connection, dict):
        raise StepError("The saved API connection was not found.")
    chosen = _bigquery_picker_project(connection, project, base_dir)
    base = google_base_url(connection, "bigquery")
    safe_url = f"{base}/bigquery/v2/projects/{quote(chosen, safe='')}/datasets"
    url = f"{safe_url}?maxResults=50&all=false"
    payload = _google_metadata_fetch(connection, "bigquery", base_dir, url, safe_url, write=False)
    items = payload.get("datasets") if isinstance(payload, dict) else None
    names: list[str] = []
    if isinstance(items, list):
        for item in items:
            ref = item.get("datasetReference") if isinstance(item, dict) else None
            name = str(ref.get("datasetId") or "").strip() if isinstance(ref, dict) else ""
            if name and name not in names:
                names.append(name)
    return names


def list_bigquery_tables(
    connection: Any, project: Any, dataset: Any, base_dir: str | None = None
) -> list[str]:
    """List table IDs in a BigQuery dataset (read-only scope)."""
    if not isinstance(connection, dict):
        raise StepError("The saved API connection was not found.")
    chosen = _bigquery_picker_project(connection, project, base_dir)
    name = str(dataset or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]{0,1023}", name):
        raise StepError("The BigQuery dataset name has characters that are not allowed.")
    base = google_base_url(connection, "bigquery")
    safe_url = f"{base}/bigquery/v2/projects/{quote(chosen, safe='')}/datasets/{quote(name, safe='')}/tables"
    url = f"{safe_url}?maxResults=50"
    payload = _google_metadata_fetch(connection, "bigquery", base_dir, url, safe_url, write=False)
    items = payload.get("tables") if isinstance(payload, dict) else None
    names: list[str] = []
    if isinstance(items, list):
        for item in items:
            ref = item.get("tableReference") if isinstance(item, dict) else None
            table_id = str(ref.get("tableId") or "").strip() if isinstance(ref, dict) else ""
            if table_id and table_id not in names:
                names.append(table_id)
    return names


def plan_api_request(connection: Any, config: dict[str, Any], base_dir: str | None = None) -> tuple[str, str]:
    """Validate an API step without network access. Returns (method, safe URL)."""
    if not isinstance(connection, dict):
        raise StepError("The saved API connection was not found. Choose a connection in the step settings.")
    provider = api_provider(connection)
    if provider == "google_sheets":
        return _plan_google_sheets(connection, config, base_dir)
    if provider == "bigquery":
        return _plan_bigquery(connection, config, base_dir)
    if provider == "airtable":
        return _plan_airtable(connection, config, base_dir)
    method = str(config.get("method") or "GET").strip().upper()
    if method not in API_METHODS:
        raise StepError("Choose an API method: GET, POST, PUT, PATCH, or DELETE.")
    paging = pagination_settings(config)
    if paging["pagination"] != "none" and method != "GET":
        raise StepError("Pagination is only available for GET requests.")
    request_settings(connection, config)
    _auth_settings(connection)
    for item in connection.get("headers") or []:
        if isinstance(item, dict):
            header_name = str(item.get("name") or "").strip()
            if header_name:
                _validate_header(header_name, str(item.get("value") or ""))
    _, safe_url = _build_request_url(connection, config, base_dir)
    _request_body(config, method, base_dir)
    return method, safe_url


def test_api_connection(connection: Any, base_dir: str | None = None) -> dict[str, Any]:
    """Check the connection. REST sends a GET request; Google connectors fetch a token."""
    if not isinstance(connection, dict):
        raise StepError("The API connection is not valid.")
    provider = api_provider(connection)
    if provider in GOOGLE_PROVIDERS:
        write = bool(connection.get("allow_writes"))
        google_base_url(connection, provider)
        account = load_service_account(connection, base_dir)
        google_access_token(
            account,
            provider,
            timeout=_timeout_seconds(connection),
            verify_tls=_verify_tls(connection),
            write=write,
        )
        access = "write" if write else "read-only"
        return {
            "ok": True,
            "status": 200,
            "content_type": "application/json",
            "message": f"Signed in to {GOOGLE_LABELS[provider]} with a service account and the {access} scope.",
        }
    if provider == "airtable":
        base = airtable_base_url(connection)
        token = _airtable_token(connection, base_dir)
        controls = request_settings(connection, {})
        url = f"{base}/v0/meta/whoami"
        safe_url = _safe_url(url)
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "User-Agent": "PyMorph Studio/1.0",
        }
        context = ssl.create_default_context() if _verify_tls(connection) else ssl._create_unverified_context()
        raw, _content_type = _google_fetch(
            url, headers, "GET", None, controls["timeout"], context, safe_url, controls, AIRTABLE_LABEL, time.sleep
        )
        payload = _google_json(raw, AIRTABLE_LABEL)
        _raise_google_error(payload, AIRTABLE_LABEL)
        detail = ""
        if isinstance(payload, dict) and payload.get("id"):
            detail = f" as {payload['id']}"
        return {
            "ok": True,
            "status": 200,
            "content_type": "application/json",
            "message": f"Connected to Airtable{detail} with the personal access token.",
        }
    base = _validate_base_url(connection)
    _auth_settings(connection)
    headers = _build_headers(connection, {}, body_type="json", has_body=False, base_dir=base_dir)
    timeout = _timeout_seconds(connection)
    safe_url = _safe_url(base)
    request = urllib.request.Request(base, headers=headers, method="GET")
    context = ssl.create_default_context() if _verify_tls(connection) else ssl._create_unverified_context()
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            status = getattr(response, "status", None) or response.getcode()
            content_type = response.headers.get("Content-Type", "") or ""
    except urllib.error.HTTPError as exc:
        status = exc.code
        reason = exc.reason
        try:
            exc.close()
        except Exception:
            pass
        if status in (401, 403):
            raise StepError(
                f"The API server answered HTTP {status} {reason} at {safe_url}. Check the sign-in details."
            ) from None
        if 400 <= status < 500:
            return {
                "ok": True,
                "status": status,
                "content_type": "",
                "message": (
                    f"Reached the API server at {safe_url} (HTTP {status} {reason}). "
                    "The base URL works, but it has no page at that path. Requests will use the paths in each step."
                ),
            }
        raise StepError(f"The API server answered HTTP {status} {reason} at {safe_url}.") from None
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, (TimeoutError, socket.timeout)):
            raise StepError(f"The API request timed out after {timeout} seconds at {safe_url}.") from None
        if isinstance(reason, ssl.SSLError):
            raise StepError(f"Could not verify the secure connection to {safe_url}: {reason}") from None
        raise StepError(f"Could not reach the API at {safe_url}: {reason}") from None
    except (TimeoutError, socket.timeout):
        raise StepError(f"The API request timed out after {timeout} seconds at {safe_url}.") from None
    except ssl.SSLError as exc:
        raise StepError(f"Could not verify the secure connection to {safe_url}: {exc}") from None
    except OSError as exc:
        raise StepError(f"Could not reach the API at {safe_url}: {exc}") from None
    detail = f", {content_type}" if content_type else ""
    return {
        "ok": True,
        "status": status,
        "content_type": content_type,
        "message": f"Connected to the API at {safe_url} (HTTP {status}{detail}).",
    }


def _charset_from_content_type(content_type: str) -> str:
    match = re.search(r"charset\s*=\s*[\"']?([\w.\-]+)", content_type or "", re.IGNORECASE)
    return match.group(1) if match else ""


def _decode_text(raw: bytes, content_type: str, *, json_mode: bool = False) -> str:
    charset = _charset_from_content_type(content_type)
    if charset:
        try:
            return raw.decode(charset)
        except LookupError:
            raise StepError(f"The API response names an unknown text encoding '{charset}'.") from None
        except UnicodeDecodeError:
            raise StepError(f"The API response is not valid {charset} text.") from None
    if json_mode:
        try:
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise StepError("The API response is not valid UTF-8 JSON text.") from None
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def _detect_response_format(config: dict[str, Any], content_type: str, raw: bytes) -> str:
    chosen = str(config.get("response_format") or "auto").strip().lower()
    if chosen == "auto":
        mime = (content_type or "").split(";")[0].strip().lower()
        if "json" in mime:
            return "json"
        if "xml" in mime:
            return "xml"
        if mime in ("text/csv", "application/csv") or "csv" in mime:
            return "csv"
        first = raw.lstrip()[:1]
        if first in (b"{", b"["):
            return "json"
        if first == b"<":
            return "xml"
        raise StepError(
            f"Could not detect the API response format (Content-Type: {mime or 'none'}). "
            "Choose JSON, XML, or CSV in the step settings."
        )
    if chosen not in API_RESPONSE_FORMATS:
        raise StepError("Choose Auto-detect, JSON, XML, or CSV for the API response format.")
    return chosen


def _csv_to_table(text: str) -> Table:
    rows = list(csv.reader(io.StringIO(text, newline="")))
    while rows and all(str(cell).strip() == "" for cell in rows[0]):
        rows.pop(0)
    if not rows:
        raise StepError("The API returned an empty CSV response.")
    headers = unique_headers(rows[0])
    width = len(headers)
    data_rows: list[list[Any]] = []
    for raw in rows[1:]:
        if not raw or all(str(cell).strip() == "" for cell in raw):
            continue
        if len(raw) > width:
            raise StepError(f"A CSV response row has more values than the header row ({width} columns).")
        values = [infer_scalar(str(cell)) for cell in raw[:width]]
        if len(values) < width:
            values.extend([None] * (width - len(values)))
        data_rows.append(values)
    return Table(headers, data_rows)


def _parse_api_response(raw: bytes, content_type: str, config: dict[str, Any]) -> Table:
    if not raw or not raw.strip():
        raise StepError("The API returned an empty response.")
    response_format = _detect_response_format(config, content_type, raw)
    if response_format == "json":
        text = _decode_text(raw, content_type, json_mode=True)
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise StepError(
                f"The API response is not valid JSON (line {exc.lineno}, column {exc.colno}: {exc.msg})."
            ) from None
        return json_to_table(
            payload,
            record_path=str(config.get("record_path") or ""),
            flatten=bool(config.get("flatten", True)),
        )
    if response_format == "xml":
        return xml_to_table(raw, row_path=str(config.get("record_path") or ""))
    return _csv_to_table(_decode_text(raw, content_type))


def _error_excerpt(exc: urllib.error.HTTPError) -> str:
    try:
        raw = exc.read(2048)
    except Exception:
        return ""
    if not raw:
        return ""
    text = raw.decode("utf-8", errors="replace")
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return ""
    return f"Details: {text[:300]}"


def _retry_after_delay(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        seconds = float(text)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(seconds) or seconds < 0:
        return None
    return min(seconds, MAX_RETRY_AFTER)


def _retry_delay(attempt: int, backoff: float, retry_after: Any = None) -> float:
    honored = _retry_after_delay(retry_after)
    if honored is not None:
        return honored
    return min(MAX_RETRY_DELAY, max(0.0, backoff) * (2 ** attempt))


def _sleep_before_retry(sleep: Any, attempt: int, backoff: float, retry_after: Any = None) -> None:
    delay = _retry_delay(attempt, backoff, retry_after)
    if delay > 0:
        sleep(delay)


def _open_response(
    url: str,
    headers: dict[str, str],
    method: str,
    body: bytes | None,
    timeout: int,
    context: Any,
    safe_url: str,
    *,
    retries: int = 0,
    retry_backoff: float = DEFAULT_RETRY_BACKOFF,
    sleep: Any = time.sleep,
):
    """Open the URL, retrying retryable HTTP statuses and connection errors.

    Returns the open response object. Raises StepError with the same messages
    as a single request after the final attempt.
    """
    attempts = max(0, int(retries))
    for attempt in range(attempts + 1):
        request = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            return urllib.request.urlopen(request, timeout=timeout, context=context)
        except urllib.error.HTTPError as exc:
            status = exc.code
            retry_after = None
            try:
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
            except Exception:
                retry_after = None
            if status in RETRY_STATUS_CODES and attempt < attempts:
                try:
                    exc.close()
                except Exception:
                    pass
                _sleep_before_retry(sleep, attempt, retry_backoff, retry_after)
                continue
            detail = _error_excerpt(exc)
            reason = exc.reason
            try:
                exc.close()
            except Exception:
                pass
            message = f"API request failed: HTTP {status} {reason} at {safe_url}."
            if detail:
                message = f"{message} {detail}"
            raise StepError(message) from None
        except urllib.error.URLError as exc:
            reason = exc.reason
            if not isinstance(reason, ssl.SSLError) and attempt < attempts:
                _sleep_before_retry(sleep, attempt, retry_backoff)
                continue
            if isinstance(reason, (TimeoutError, socket.timeout)):
                raise StepError(f"The API request timed out after {timeout} seconds at {safe_url}.") from None
            if isinstance(reason, ssl.SSLError):
                raise StepError(f"Could not verify the secure connection to {safe_url}: {reason}") from None
            raise StepError(f"Could not reach the API at {safe_url}: {reason}") from None
        except (TimeoutError, socket.timeout):
            if attempt < attempts:
                _sleep_before_retry(sleep, attempt, retry_backoff)
                continue
            raise StepError(f"The API request timed out after {timeout} seconds at {safe_url}.") from None
        except ssl.SSLError as exc:
            raise StepError(f"Could not verify the secure connection to {safe_url}: {exc}") from None
        except Exception as exc:
            if attempt < attempts and isinstance(exc, (ConnectionError, OSError)):
                _sleep_before_retry(sleep, attempt, retry_backoff)
                continue
            raise StepError(f"The API request failed at {safe_url}: {exc}") from None
    raise StepError(f"The API request failed at {safe_url}.")  # pragma: no cover - loop always returns or raises


def _fetch_bytes(
    url: str,
    headers: dict[str, str],
    method: str,
    body: bytes | None,
    timeout: int,
    context: Any,
    safe_url: str,
    *,
    retries: int = 0,
    retry_backoff: float = DEFAULT_RETRY_BACKOFF,
    sleep: Any = time.sleep,
) -> tuple[bytes, str]:
    with _open_response(
        url,
        headers,
        method,
        body,
        timeout,
        context,
        safe_url,
        retries=retries,
        retry_backoff=retry_backoff,
        sleep=sleep,
    ) as response:
        content_type = response.headers.get("Content-Type", "") or ""
        raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise StepError(
            f"The API response is larger than {MAX_RESPONSE_BYTES // (1024 * 1024)} MB. "
            "Ask for fewer rows or narrow the request."
        )
    return raw, content_type


def _paged_config(config: dict[str, Any], extra: list[tuple[str, str]]) -> dict[str, Any]:
    pairs = [
        {"name": name, "value": value}
        for name, value in _config_pairs(config.get("params"))
        if name not in {extra_name for extra_name, _ in extra}
    ]
    pairs.extend({"name": name, "value": value} for name, value in extra)
    page_config = dict(config)
    page_config["params"] = pairs
    return page_config


def _google_json(raw: bytes, label: str) -> Any:
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise StepError(f"The {label} response is not valid JSON.") from None


def _raise_google_error(payload: Any, label: str) -> None:
    message = bigquery_error_message(payload)
    if message:
        raise StepError(f"{label} request failed: {message}")


def _google_step_error(exc: StepError, label: str) -> StepError | None:
    """Turn an HTTP error excerpt from a Google API into a short readable error."""
    text = str(exc)
    marker = " Details: "
    if "API request failed: HTTP " not in text or marker not in text:
        return None
    head, _sep, tail = text.partition(marker)
    status_match = re.search(r"HTTP (\d{3})", head)
    status = status_match.group(1) if status_match else ""
    detail = ""
    try:
        detail = bigquery_error_message(json.loads(tail))
    except ValueError:
        quoted = re.search(r'"message"\s*:\s*"((?:[^"\\]|\\.)*)"', tail)
        if quoted:
            detail = quoted.group(1).replace('\\"', '"').replace("\\\\", "\\")
    if not detail:
        return None
    where = f" (HTTP {status})" if status else ""
    return StepError(f"{label} request failed{where}: {detail[:300]}")


def _google_fetch(url: str, headers: dict[str, str], method: str, body: bytes | None, timeout: int, context: Any, safe_url: str, controls: dict[str, Any], label: str, sleep: Any) -> tuple[bytes, str]:
    try:
        return _fetch_bytes(
            url,
            headers,
            method,
            body,
            timeout,
            context,
            safe_url,
            retries=controls["retries"],
            retry_backoff=controls["retry_backoff"],
            sleep=sleep,
        )
    except StepError as exc:
        raise _google_step_error(exc, label) or exc from None


def _fetch_google_sheets(
    connection: dict[str, Any],
    config: dict[str, Any],
    base_dir: str | None,
    *,
    sleep: Any = time.sleep,
) -> Table:
    _method, safe_url = _plan_google_sheets(connection, config, base_dir)
    controls = request_settings(connection, config)
    account = load_service_account(connection, base_dir)
    sheet = spreadsheet_id(config.get("spreadsheet_id"))
    value_range = sheet_range(config.get("range"))
    render = sheet_value_render(config.get("value_render"))
    base = google_base_url(connection, "google_sheets")
    token = google_access_token(
        account,
        "google_sheets",
        timeout=controls["timeout"],
        verify_tls=_verify_tls(connection),
    )
    query = urlencode({"majorDimension": "ROWS", "valueRenderOption": render})
    url = f"{base}/v4/spreadsheets/{quote(sheet, safe='')}/values/{quote(value_range, safe='')}?{query}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "PyMorph Studio/1.0",
    }
    context = ssl.create_default_context() if _verify_tls(connection) else ssl._create_unverified_context()
    raw, _content_type = _google_fetch(
        url, headers, "GET", None, controls["timeout"], context, safe_url, controls, "Google Sheets", sleep
    )
    payload = _google_json(raw, "Google Sheets")
    _raise_google_error(payload, "Google Sheets")
    return sheets_to_table(payload, formatted=render == "FORMATTED_VALUE")


def _bigquery_results_url(
    base: str, project: str, job_id: str, *, page_token: str, page_size: int, location: str
) -> str:
    params: dict[str, str] = {"maxResults": str(page_size)}
    if page_token:
        params["pageToken"] = page_token
    if location:
        params["location"] = location
    return f"{base}/bigquery/v2/projects/{project}/queries/{quote(job_id, safe='')}?{urlencode(params)}"


def _fetch_bigquery(
    connection: dict[str, Any],
    config: dict[str, Any],
    base_dir: str | None,
    warnings: list[str] | None,
    *,
    sleep: Any = time.sleep,
) -> Table:
    _method, safe_url = _plan_bigquery(connection, config, base_dir)
    controls = request_settings(connection, config)
    account = load_service_account(connection, base_dir)
    settings = _bigquery_settings(config, account)
    base = google_base_url(connection, "bigquery")
    token = google_access_token(
        account,
        "bigquery",
        timeout=controls["timeout"],
        verify_tls=_verify_tls(connection),
    )
    project = quote(settings["project"], safe="")
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "PyMorph Studio/1.0",
    }
    context = ssl.create_default_context() if _verify_tls(connection) else ssl._create_unverified_context()
    body: dict[str, Any] = {
        "query": settings["sql"],
        "useLegacySql": False,
        "maxResults": settings["page_size"],
        "timeoutMs": 30000,
    }
    if settings["location"]:
        body["location"] = settings["location"]
    query_url = f"{base}/bigquery/v2/projects/{project}/queries"

    def fetch(url: str, method: str, payload: bytes | None) -> Any:
        raw, _content_type = _google_fetch(
            url, headers, method, payload, controls["timeout"], context, safe_url, controls, "BigQuery", sleep
        )
        data = _google_json(raw, "BigQuery")
        _raise_google_error(data, "BigQuery")
        return data

    payload = fetch(query_url, "POST", json.dumps(body, separators=(",", ":")).encode("utf-8"))
    if not isinstance(payload, dict):
        raise StepError("The BigQuery response is not a JSON object.")
    job = payload.get("jobReference") if isinstance(payload.get("jobReference"), dict) else {}
    job_id = str(job.get("jobId") or "")
    rows: list[Any] = []
    schema = payload.get("schema")
    page_token = str(payload.get("pageToken") or "")
    complete = payload.get("jobComplete", True) is not False
    polls = 0
    while not complete:
        if not job_id:
            raise StepError("BigQuery did not finish the query and returned no job ID.")
        if polls >= BIGQUERY_POLL_LIMIT:
            raise StepError(
                f"BigQuery did not finish the query after {BIGQUERY_POLL_LIMIT} checks. "
                "Try again, or make the query smaller."
            )
        polls += 1
        sleep(1.0)
        result_url = _bigquery_results_url(
            base, project, job_id, page_token="", page_size=settings["page_size"], location=settings["location"]
        )
        payload = fetch(result_url, "GET", None)
        if not isinstance(payload, dict):
            raise StepError("The BigQuery response is not a JSON object.")
        complete = payload.get("jobComplete", True) is not False
        if complete:
            schema = payload.get("schema") or schema
            rows = list(payload.get("rows") or []) if isinstance(payload.get("rows"), list) else []
            page_token = str(payload.get("pageToken") or "")
    if complete and polls == 0:
        rows = list(payload.get("rows") or []) if isinstance(payload.get("rows"), list) else []
    while page_token and len(rows) < settings["max_rows"]:
        remaining = settings["max_rows"] - len(rows)
        batch = min(settings["page_size"], remaining)
        result_url = _bigquery_results_url(
            base, project, job_id, page_token=page_token, page_size=batch, location=settings["location"]
        )
        payload = fetch(result_url, "GET", None)
        if not isinstance(payload, dict):
            raise StepError("The BigQuery response is not a JSON object.")
        extra = payload.get("rows") if isinstance(payload.get("rows"), list) else []
        if not extra:
            page_token = ""
            break
        rows.extend(extra)
        page_token = str(payload.get("pageToken") or "")
    if len(rows) > settings["max_rows"]:
        rows = rows[: settings["max_rows"]]
    if page_token and len(rows) >= settings["max_rows"] and warnings is not None:
        warnings.append(
            f"BigQuery returned more than {settings['max_rows']:,} rows. "
            f"Read the first {settings['max_rows']:,} rows; increase Max rows to read more."
        )
    return bigquery_to_table(schema, rows)


def fetch_api_table(
    connection: Any,
    config: dict[str, Any],
    base_dir: str | None = None,
    warnings: list[str] | None = None,
    *,
    resume_state: dict[str, Any] | None = None,
    sleep: Any = time.sleep,
) -> Table:
    """Send the configured API request and turn the response into a Table.

    When pagination is on, fetch pages until a short/empty page or the
    max_pages limit. ``warnings`` collects notes such as hitting that limit.

    Request controls come from the step config: ``timeout`` (1-120 seconds),
    ``retries`` (0-5), and ``retry_backoff`` (0-10 seconds). Retries apply to
    HTTP 429/500/502/503/504 and to connection or timeout errors. A numeric
    ``Retry-After`` response header is honored (up to 30 seconds).

    Resume state: when ``resume`` is on and ``resume_state`` is a dict, saved
    progress has the shape ``{"signature": str, "next_page": int}`` for page
    mode or ``{"signature": str, "next_offset": int}`` for offset mode. The
    signature comes from :func:`resume_signature`. A cursor is used only when
    its signature matches the current request; a mismatch starts fresh. The
    dict is updated after every full page and cleared on normal completion.
    """
    if not isinstance(connection, dict):
        raise StepError("The saved API connection was not found. Choose a connection in the step settings.")
    provider = api_provider(connection)
    if provider == "google_sheets":
        return _fetch_google_sheets(connection, config, base_dir, sleep=sleep)
    if provider == "bigquery":
        return _fetch_bigquery(connection, config, base_dir, warnings, sleep=sleep)
    if provider == "airtable":
        return _fetch_airtable(connection, config, base_dir, warnings, sleep=sleep)
    method, safe_url = plan_api_request(connection, config, base_dir)
    paging = pagination_settings(config)
    controls = request_settings(connection, config)
    timeout = controls["timeout"]
    retries = controls["retries"]
    retry_backoff = controls["retry_backoff"]
    body, body_type, has_body = _request_body(config, method, base_dir)
    headers = _build_headers(connection, config, body_type=body_type, has_body=has_body, base_dir=base_dir)
    context = ssl.create_default_context() if _verify_tls(connection) else ssl._create_unverified_context()
    if paging["pagination"] == "none":
        url, _ = _build_request_url(connection, config, base_dir)
        raw, content_type = _fetch_bytes(
            url, headers, method, body, timeout, context, safe_url, retries=retries, retry_backoff=retry_backoff, sleep=sleep
        )
        return _parse_api_response(raw, content_type, config)

    mode = paging["pagination"]
    page_size = paging["page_size"]
    max_pages = paging["max_pages"]
    resume_on = bool(paging["resume"]) and isinstance(resume_state, dict)
    signature = resume_signature(connection, config, base_dir) if resume_on else ""
    start_cursor = _resume_start(resume_state, signature, paging) if resume_on else None
    collected_columns: list[str] = []
    pages: list[tuple[list[str], list[list[Any]]]] = []
    hit_limit = False
    for page_index in range(max_pages):
        if mode == "page":
            page_number = (start_cursor if start_cursor is not None else paging["page_start"]) + page_index
            extra = [(paging["page_param"], str(page_number)), (paging["page_size_param"], str(page_size))]
            label = f"page {page_number}"
        else:
            offset = (start_cursor if start_cursor is not None else 0) + page_index * page_size
            extra = [(paging["offset_param"], str(offset)), (paging["page_size_param"], str(page_size))]
            label = f"offset {offset}"
        page_config = _paged_config(config, extra)
        url, page_safe_url = _build_request_url(connection, page_config, base_dir)
        raw, content_type = _fetch_bytes(
            url,
            headers,
            method,
            body,
            timeout,
            context,
            page_safe_url,
            retries=retries,
            retry_backoff=retry_backoff,
            sleep=sleep,
        )
        try:
            table = _parse_api_response(raw, content_type, page_config)
        except StepError as exc:
            raise StepError(f"{exc} ({label})") from None
        for name in table.columns:
            if name not in collected_columns:
                collected_columns.append(name)
        pages.append((list(table.columns), [list(row) for row in table.rows]))
        completed = len(table.rows) == 0 or len(table.rows) < page_size
        if resume_on:
            assert isinstance(resume_state, dict)
            if completed:
                _clear_resume_state(resume_state)
            else:
                _clear_resume_state(resume_state)
                resume_state["signature"] = signature
                if mode == "page":
                    resume_state["next_page"] = page_number + 1
                else:
                    resume_state["next_offset"] = offset + page_size
        if completed:
            break
        if page_index == max_pages - 1:
            hit_limit = True
    if hit_limit and warnings is not None:
        warnings.append(
            f"Read the first {max_pages} pages and stopped at the max_pages limit. The result may be incomplete."
        )
    if not collected_columns:
        return Table([], [])
    rows: list[list[Any]] = []
    for columns, page_rows in pages:
        index = {name: position for position, name in enumerate(columns)}
        for row in page_rows:
            rows.append([row[index[name]] if name in index else None for name in collected_columns])
    return Table(collected_columns, rows)


def _plan_google_export(connection: dict[str, Any], config: dict[str, Any], base_dir: str | None) -> tuple[str, str]:
    provider = api_provider(connection)
    if not bool(connection.get("allow_writes")):
        raise StepError(
            f"Turn on Allow writes for the {GOOGLE_LABELS[provider]} connection before you send data."
        )
    request_settings(connection, config)
    account = load_service_account(connection, base_dir)
    base = google_base_url(connection, provider)
    if provider == "google_sheets":
        sheet = spreadsheet_id(config.get("spreadsheet_id"))
        raw_range = str(config.get("range") or "").strip()
        if not raw_range:
            raise StepError("Enter the Google Sheet range in the step settings (for example Sheet2!A:D).")
        value_range = sheet_range(raw_range)
        mode = sheet_write_mode(config.get("write_mode"))
        sheet_value_input(config.get("value_input"))
        sheet_include_header(config.get("include_header"))
        safe_url = f"{base}/v4/spreadsheets/{quote(sheet, safe='')}/values/{quote(value_range, safe='')}"
        if mode == "append":
            return "POST", safe_url + ":append"
        return "PUT", safe_url
    target = bigquery_write_table(str(config.get("table") or "").strip(), config.get("project"), account.get("project_id"))
    safe_url = (
        f"{base}/bigquery/v2/projects/{quote(target['project'], safe='')}"
        f"/datasets/{quote(target['dataset'], safe='')}"
        f"/tables/{quote(target['table'], safe='')}/insertAll"
    )
    return "POST", safe_url


def plan_api_export(connection: Any, config: dict[str, Any], base_dir: str | None = None) -> tuple[str, str]:
    """Validate an API export step without network access. Returns (method, safe URL)."""
    if not isinstance(connection, dict):
        raise StepError("The saved API connection was not found. Choose a connection in the step settings.")
    provider = api_provider(connection)
    if provider in GOOGLE_PROVIDERS:
        return _plan_google_export(connection, config, base_dir)
    if provider != "rest":
        raise StepError(
            "Send to API needs a REST API or Google connection. Choose one in the step settings."
        )
    method = str(config.get("method") or "POST").strip().upper()
    if method not in API_EXPORT_METHODS:
        raise StepError("Choose an API method: POST, PUT, or PATCH.")
    request_settings(connection, config)
    _auth_settings(connection)
    for item in connection.get("headers") or []:
        if isinstance(item, dict):
            header_name = str(item.get("name") or "").strip()
            if header_name:
                _validate_header(header_name, str(item.get("value") or ""))
    body_key = str(config.get("body_key") or "").strip()
    if len(body_key) > 100:
        raise StepError("The JSON field name must be 100 characters or fewer.")
    _, safe_url = _build_request_url(connection, config, base_dir)
    return method, safe_url


def _export_payload(table: Table, body_key: str) -> bytes:
    records = [
        {str(column): json_safe(value) for column, value in zip(table.columns, row)}
        for row in table.rows
    ]
    payload: Any = {body_key: records} if body_key else records
    try:
        return json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise StepError(f"The table could not be converted to JSON: {exc}") from None


def _send_google_table(
    connection: dict[str, Any],
    config: dict[str, Any],
    table: Table,
    base_dir: str | None,
    *,
    sleep: Any = time.sleep,
) -> tuple[str, str, int]:
    provider = api_provider(connection)
    method, safe_url = plan_api_export(connection, config, base_dir)
    controls = request_settings(connection, config)
    account = load_service_account(connection, base_dir)
    token = google_access_token(
        account,
        provider,
        timeout=controls["timeout"],
        verify_tls=_verify_tls(connection),
        write=True,
    )
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "PyMorph Studio/1.0",
    }
    context = ssl.create_default_context() if _verify_tls(connection) else ssl._create_unverified_context()
    if provider == "google_sheets":
        mode = sheet_write_mode(config.get("write_mode"))
        value_input = sheet_value_input(config.get("value_input"))
        include_header = mode == "append" and sheet_include_header(config.get("include_header"))
        values = [["" if cell is None else json_safe(cell) for cell in row] for row in table.rows]
        if mode == "update" or include_header:
            values = [list(table.columns)] + values
        if not values:
            raise StepError("There are no rows to send to Google Sheets.")
        try:
            body = json.dumps(
                {"majorDimension": "ROWS", "values": values},
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            ).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise StepError(f"The table could not be converted to JSON: {exc}") from None
        params: dict[str, str] = {"valueInputOption": value_input}
        if mode == "append":
            params["insertDataOption"] = "INSERT_ROWS"
        actual_url = f"{safe_url}?{urlencode(params)}"
        raw, _content_type = _google_fetch(
            actual_url, headers, method, body, controls["timeout"], context, safe_url, controls, "Google Sheets", sleep
        )
        payload = _google_json(raw, "Google Sheets")
        _raise_google_error(payload, "Google Sheets")
        return method, safe_url, len(table.rows)
    if not table.rows:
        raise StepError("There are no rows to send to BigQuery.")
    target = bigquery_write_table(str(config.get("table") or "").strip(), config.get("project"), account.get("project_id"))
    table_path = f"{target['project']}.{target['dataset']}.{target['table']}"
    records = []
    for index, row in enumerate(table.rows):
        record = {str(column): json_safe(value) for column, value in zip(table.columns, row)}
        records.append({"insertId": bigquery_insert_id(table_path, index, record), "json": record})
    try:
        body = json.dumps(
            {"rows": records}, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise StepError(f"The table could not be converted to JSON: {exc}") from None
    raw, _content_type = _google_fetch(
        safe_url, headers, "POST", body, controls["timeout"], context, safe_url, controls, "BigQuery", sleep
    )
    payload = _google_json(raw, "BigQuery")
    _raise_google_error(payload, "BigQuery")
    insert_error = bigquery_insert_error_message(payload)
    if insert_error:
        raise StepError(f"BigQuery insert failed: {insert_error}")
    return "POST", safe_url, len(table.rows)


def send_api_table(
    connection: Any,
    config: dict[str, Any],
    table: Table,
    base_dir: str | None = None,
    *,
    sleep: Any = time.sleep,
) -> tuple[str, str, int]:
    """Send a table to a saved API connection. Returns (method, safe URL, rows sent).

    REST connections send JSON. Google connections with Allow writes send rows
    to a Google Sheets range or a BigQuery table. The step config also accepts
    the request controls ``timeout``, ``retries``, and ``retry_backoff`` (see
    :func:`request_settings`).
    """
    if not isinstance(connection, dict):
        raise StepError("The saved API connection was not found. Choose a connection in the step settings.")
    if api_provider(connection) in GOOGLE_PROVIDERS:
        return _send_google_table(connection, config, table, base_dir, sleep=sleep)
    method, safe_url = plan_api_export(connection, config, base_dir)
    controls = request_settings(connection, config)
    url, _ = _build_request_url(connection, config, base_dir)
    body_key = str(config.get("body_key") or "").strip()
    body = _export_payload(table, body_key)
    headers = _build_headers(connection, config, body_type="json", has_body=True, base_dir=base_dir)
    timeout = controls["timeout"]
    context = ssl.create_default_context() if _verify_tls(connection) else ssl._create_unverified_context()
    with _open_response(
        url,
        headers,
        method,
        body,
        timeout,
        context,
        safe_url,
        retries=controls["retries"],
        retry_backoff=controls["retry_backoff"],
        sleep=sleep,
    ) as response:
        status = getattr(response, "status", None) or response.getcode()
        try:
            response.read(0)
        except Exception:
            pass
    if not (200 <= int(status) < 400):
        raise StepError(f"The API server answered HTTP {status} at {safe_url}.")
    return method, safe_url, len(table.rows)
