"""Run alerts sent by webhook (JSON, Slack, Teams) or email.

``send_webhook`` is the original single-shot JSON POST helper. ``send_alert``
adds delivery formats and retries with backoff. ``send_email_alert`` sends a
plain-text message through SMTP settings in environment variables.
"""

from __future__ import annotations

import json
import os
import re
import smtplib
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import timezone
from email.message import EmailMessage
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Mapping

from .table import ProjectError

DEFAULT_TIMEOUT = 8.0
DEFAULT_RETRIES = 2
RETRY_DELAY = 0.5
MAX_RETRY_DELAY = 30.0
ALERT_FORMATS = ("json", "slack", "teams", "email")
WEBHOOK_FORMATS = ("json", "slack", "teams")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_webhook_url(url: Any) -> str:
    """Return a clean webhook URL, or raise ProjectError when it is not valid."""
    text = str(url or "").strip()
    if not text:
        return ""
    try:
        parsed = urllib.parse.urlparse(text)
    except ValueError:
        parsed = None
    if parsed is None or parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ProjectError("Enter a valid http:// or https:// webhook URL.")
    return text


def validate_email(value: Any) -> str:
    """Return a clean email address, or raise ProjectError when it is not valid."""
    text = str(value or "").strip()
    if not text:
        return ""
    if not EMAIL_PATTERN.fullmatch(text):
        raise ProjectError("Enter a valid email address for the alert.")
    return text


def alert_summary(payload: Mapping[str, Any]) -> str:
    """Build one short readable line from an alert payload."""
    event = str(payload.get("event") or "run-failed")
    project = str(payload.get("project_name") or payload.get("project") or "project")
    error = payload.get("error")
    if event == "test":
        return f"PyMorph Studio test alert: {project}. Your alert target works."
    if event == "run-succeeded":
        text = f"PyMorph Studio scheduled run succeeded: {project}."
    elif event == "run-failed":
        text = f"PyMorph Studio scheduled run failed: {project}."
        if error:
            text += f" Error: {error}"
    else:
        text = f"PyMorph Studio event {event}: {project}."
        if error:
            text += f" Error: {error}"
    finished = payload.get("finished_at")
    if finished:
        text += f" ({finished})"
    return text


def _alert_body(payload: Mapping[str, Any], fmt: str) -> dict[str, Any]:
    if fmt == "slack":
        return {"text": alert_summary(payload)}
    if fmt == "teams":
        summary = alert_summary(payload)
        return {
            "@type": "MessageCard",
            "@context": "https://schema.org/extensions",
            "summary": summary,
            "sections": [{"text": summary}],
        }
    return dict(payload)


def _retry_after_seconds(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        seconds = float(text)
    except (TypeError, ValueError):
        try:
            when = parsedate_to_datetime(text)
        except (TypeError, ValueError, IndexError):
            return None
        if when is None:
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        seconds = (when.timestamp() - time.time())
    if seconds != seconds:  # NaN
        return None
    return max(0.0, min(seconds, MAX_RETRY_DELAY))


def _post_once(
    target: str, body: dict[str, Any], event: str, timeout: float
) -> dict[str, Any]:
    """POST one JSON body. Returns ok/status/error plus retry facts."""
    try:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            target,
            data=data,
            headers={
                "Content-Type": "application/json",
                "X-PyMorph-Event": event,
                "User-Agent": "PyMorph-Studio",
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=float(timeout)) as response:
            status = int(getattr(response, "status", 0) or 0)
            try:
                response.read()
            except OSError:
                pass
        if 200 <= status < 300:
            return {"ok": True, "status": status, "error": None, "retryable": False, "retry_after": None}
        return {
            "ok": False,
            "status": status,
            "error": f"Webhook returned HTTP {status}.",
            "retryable": status == 429 or 500 <= status < 600,
            "retry_after": None,
        }
    except urllib.error.HTTPError as exc:
        status = int(exc.code) if exc.code is not None else None
        retry_after = None
        try:
            retry_after = _retry_after_seconds(exc.headers.get("Retry-After") if exc.headers else None)
        except Exception:
            retry_after = None
        return {
            "ok": False,
            "status": status,
            "error": f"Webhook returned HTTP {status}.",
            "retryable": status == 429 or (status is not None and 500 <= status < 600),
            "retry_after": retry_after,
        }
    except (urllib.error.URLError, socket.timeout, TimeoutError) as exc:
        reason = getattr(exc, "reason", exc)
        text = str(reason) or "Could not reach the webhook."
        return {"ok": False, "status": None, "error": text[:300], "retryable": True, "retry_after": None}
    except (OSError, ValueError) as exc:
        return {
            "ok": False,
            "status": None,
            "error": (str(exc) or "Could not reach the webhook.")[:300],
            "retryable": False,
            "retry_after": None,
        }


def send_webhook(url: Any, payload: dict[str, Any], timeout: float = DEFAULT_TIMEOUT) -> dict[str, Any]:
    """POST JSON to the webhook once. Never raises; returns {ok, status, error}."""
    target = str(url or "").strip()
    if not target:
        return {"ok": False, "status": None, "error": "No webhook URL is set."}
    body = payload if isinstance(payload, dict) else {}
    event = str(body.get("event") or "run-failed")
    result = _post_once(target, body, event, timeout)
    return {"ok": result["ok"], "status": result["status"], "error": result["error"]}


def send_alert(
    url: Any,
    payload: Mapping[str, Any],
    *,
    format: str = "json",
    retries: int = DEFAULT_RETRIES,
    timeout: float = DEFAULT_TIMEOUT,
    sleep: Callable[[float], Any] = time.sleep,
) -> dict[str, Any]:
    """POST an alert in the chosen webhook format, retrying transient failures.

    Retries happen on network errors, HTTP 429, and HTTP 5xx. Backoff starts at
    ``RETRY_DELAY`` and doubles; a valid ``Retry-After`` header overrides it
    (both capped at ``MAX_RETRY_DELAY``). Never raises. Returns
    ``{ok, status, error, attempts}``.
    """
    fmt = str(format or "json").strip().lower()
    if fmt not in WEBHOOK_FORMATS:
        return {
            "ok": False,
            "status": None,
            "error": f"Unknown alert format '{fmt}'. Use json, slack, or teams.",
            "attempts": 0,
        }
    target = str(url or "").strip()
    if not target:
        return {"ok": False, "status": None, "error": "No webhook URL is set.", "attempts": 0}
    try:
        max_retries = max(0, min(int(retries), 10))
    except (TypeError, ValueError):
        max_retries = DEFAULT_RETRIES
    payload_dict = dict(payload) if isinstance(payload, Mapping) else {}
    body = _alert_body(payload_dict, fmt)
    event = str(payload_dict.get("event") or "run-failed")
    attempts = 0
    result: dict[str, Any] = {"ok": False, "status": None, "error": "No attempt was made.", "retryable": False, "retry_after": None}
    while attempts <= max_retries:
        attempts += 1
        result = _post_once(target, body, event, timeout)
        if result["ok"] or not result["retryable"] or attempts > max_retries:
            break
        delay = RETRY_DELAY * (2 ** (attempts - 1))
        if result.get("retry_after") is not None:
            delay = float(result["retry_after"])
        delay = max(0.0, min(delay, MAX_RETRY_DELAY))
        try:
            sleep(delay)
        except Exception:
            pass
    return {
        "ok": bool(result["ok"]),
        "status": result["status"],
        "error": result["error"],
        "attempts": attempts,
    }


def send_email_alert(
    to: Any,
    subject: str,
    text: str,
    *,
    env: Mapping[str, str] | None = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    """Send a plain-text email using SMTP settings from the environment.

    Reads PYMORPH_SMTP_HOST, PYMORPH_SMTP_PORT (default 587), PYMORPH_SMTP_USER,
    PYMORPH_SMTP_PASSWORD, PYMORPH_SMTP_FROM, and PYMORPH_SMTP_TLS ('starttls'
    default, 'ssl', or 'none'). Never raises; returns {ok, error}.
    """
    values: Mapping[str, str] = os.environ if env is None else env
    try:
        recipient = validate_email(to)
    except ProjectError as exc:
        return {"ok": False, "error": str(exc)}
    if not recipient:
        return {"ok": False, "error": "Enter a valid email address for the alert."}
    host = str(values.get("PYMORPH_SMTP_HOST") or "").strip()
    if not host:
        return {"ok": False, "error": "Email alerts need PYMORPH_SMTP_HOST."}
    try:
        port = int(str(values.get("PYMORPH_SMTP_PORT") or "587").strip())
    except (TypeError, ValueError):
        return {"ok": False, "error": "PYMORPH_SMTP_PORT must be a whole number between 1 and 65535."}
    if port < 1 or port > 65535:
        return {"ok": False, "error": "PYMORPH_SMTP_PORT must be a whole number between 1 and 65535."}
    user = str(values.get("PYMORPH_SMTP_USER") or "")
    password = str(values.get("PYMORPH_SMTP_PASSWORD") or "")
    sender = str(values.get("PYMORPH_SMTP_FROM") or "").strip() or user.strip()
    if not sender:
        return {"ok": False, "error": "Email alerts need PYMORPH_SMTP_FROM or PYMORPH_SMTP_USER."}
    tls = str(values.get("PYMORPH_SMTP_TLS") or "starttls").strip().lower()
    if tls not in ("starttls", "ssl", "none"):
        return {"ok": False, "error": "PYMORPH_SMTP_TLS must be starttls, ssl, or none."}
    message = EmailMessage()
    message["Subject"] = str(subject or "PyMorph Studio alert")
    message["From"] = sender
    message["To"] = recipient
    message.set_content(str(text or ""))
    try:
        client_cls = smtplib.SMTP_SSL if tls == "ssl" else smtplib.SMTP
        with client_cls(host, port, timeout=float(timeout)) as client:
            if tls == "starttls":
                if hasattr(client, "ehlo"):
                    client.ehlo()
                client.starttls()
                if hasattr(client, "ehlo"):
                    client.ehlo()
            if user and password:
                client.login(user, password)
            client.send_message(message)
    except Exception as exc:
        return {"ok": False, "error": f"Could not send the email: {exc}"[:300]}
    return {"ok": True, "error": None}
