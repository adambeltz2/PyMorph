"""Shared secret masking for bundles, workflow docs, and backup compare.

Secret-like keys are masked by name. URLs are also checked, because a
password in ``scheme://user:password@host`` or a secret query value such as
``?api_key=...`` is a credential even when the key name is harmless.
Placeholders such as ``${NAME}`` and ``${secret:NAME}`` stay in the text.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import unquote, urlsplit, urlunsplit

MASK = "***"
SECRET_KEY_RE = re.compile(
    r"(password|passwd|pwd|token|secret|api[_-]?key|apikey|access[_-]?key|private[_-]?key|credential|authorization|header_value)",
    re.I,
)
HEADER_SECRET_RE = re.compile(r"(authorization|api[_-]?key|token|secret|password|cookie)", re.I)
URL_QUERY_SECRET_RE = re.compile(
    r"(password|passwd|pwd|token|secret|api[_-]?key|apikey|access[_-]?key|private[_-]?key|credential|auth|key|sig|signature)",
    re.I,
)
_ENV_PLACEHOLDER_RE = re.compile(r"\$\{[^}]+\}")
_URL_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://[^\s<>\"'`)\]]+")


def is_secret_key(key: Any) -> bool:
    """Return True when a field name looks like it holds a secret."""
    return isinstance(key, str) and bool(SECRET_KEY_RE.search(key))


def _masked_url(url: str) -> str:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return url
    netloc = parsed.netloc
    if parsed.password is not None and not _ENV_PLACEHOLDER_RE.match(parsed.password):
        host = parsed.hostname or ""
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        try:
            port = parsed.port
        except ValueError:
            port = None
        host_part = f"{host}:{port}" if port else host
        userinfo = f"{parsed.username}:" if parsed.username else ""
        netloc = f"{userinfo}{MASK}@{host_part}"
    query = parsed.query
    if query:
        pairs: list[str] = []
        for part in query.split("&"):
            name, sep, value = part.partition("=")
            if (
                sep
                and value
                and URL_QUERY_SECRET_RE.search(unquote(name))
                and not _ENV_PLACEHOLDER_RE.match(unquote(value))
            ):
                pairs.append(f"{name}={MASK}")
            else:
                pairs.append(part)
        query = "&".join(pairs)
    if netloc == parsed.netloc and query == parsed.query:
        return url
    return urlunsplit((parsed.scheme, netloc, parsed.path, query, parsed.fragment))


def redact_text(text: Any) -> Any:
    """Mask credentials in URLs inside a string. Other text is unchanged."""
    if not isinstance(text, str) or "://" not in text:
        return text
    return _URL_RE.sub(lambda match: _masked_url(match.group(0)), text)


def mask_secrets(value: Any) -> Any:
    """Return a deep copy with secret values replaced by ``***``."""
    if isinstance(value, dict):
        header_secret = isinstance(value.get("name"), str) and bool(HEADER_SECRET_RE.search(value["name"]))
        masked: dict[str, Any] = {}
        for key, item in value.items():
            if is_secret_key(key) or (header_secret and key == "value"):
                masked[str(key)] = MASK
            else:
                masked[str(key)] = mask_secrets(item)
        return masked
    if isinstance(value, (list, tuple)):
        return [mask_secrets(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def blank_secrets(value: Any) -> Any:
    """Return a deep copy with literal secret values removed for bundles.

    A secret field that holds a placeholder such as ``${NAME}`` keeps the
    placeholder. URL passwords and secret query values are masked.
    """
    if isinstance(value, dict):
        header_secret = isinstance(value.get("name"), str) and bool(HEADER_SECRET_RE.search(value["name"]))
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            if is_secret_key(key) or (header_secret and key == "value"):
                if isinstance(item, str) and _ENV_PLACEHOLDER_RE.search(item):
                    cleaned[str(key)] = item
                else:
                    cleaned[str(key)] = ""
            else:
                cleaned[str(key)] = blank_secrets(item)
        return cleaned
    if isinstance(value, (list, tuple)):
        return [blank_secrets(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value
