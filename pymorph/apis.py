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
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from typing import Any

from .env_refs import resolve_env_refs
from .sources import infer_scalar
from .structured import json_to_table, unique_headers, xml_to_table
from .table import ProjectError, StepError, Table, json_safe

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
_HEADER_NAME_RE = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")


def clean_api_connection(raw: dict[str, Any]) -> dict[str, Any]:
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
    return {
        "id": str(raw.get("id") or "").strip(),
        "name": str(raw.get("name") or "").strip() or "API connection",
        "base_url": base_url,
        "auth_type": auth_type,
        "token": str(raw.get("token") or ""),
        "username": str(raw.get("username") or "").strip(),
        "password": str(raw.get("password") or ""),
        "header_name": str(raw.get("header_name") or "").strip(),
        "header_value": str(raw.get("header_value") or ""),
        "headers": headers,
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


def plan_api_request(connection: Any, config: dict[str, Any], base_dir: str | None = None) -> tuple[str, str]:
    """Validate an API step without network access. Returns (method, safe URL)."""
    if not isinstance(connection, dict):
        raise StepError("The saved API connection was not found. Choose a connection in the step settings.")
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
    """Send a GET request to the base URL to check the address, TLS, and sign-in settings."""
    if not isinstance(connection, dict):
        raise StepError("The API connection is not valid.")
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


def plan_api_export(connection: Any, config: dict[str, Any], base_dir: str | None = None) -> tuple[str, str]:
    """Validate an API export step without network access. Returns (method, safe URL)."""
    if not isinstance(connection, dict):
        raise StepError("The saved API connection was not found. Choose a connection in the step settings.")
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


def send_api_table(
    connection: Any,
    config: dict[str, Any],
    table: Table,
    base_dir: str | None = None,
    *,
    sleep: Any = time.sleep,
) -> tuple[str, str, int]:
    """Send a table as JSON to a saved API connection. Returns (method, safe URL, rows sent).

    The step config also accepts the request controls ``timeout``, ``retries``,
    and ``retry_backoff`` (see :func:`request_settings`).
    """
    if not isinstance(connection, dict):
        raise StepError("The saved API connection was not found. Choose a connection in the step settings.")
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
