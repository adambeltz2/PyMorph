"""Resolve ${ENV_VAR} and ${secret:NAME} references in connection secrets.

Plain ``${NAME}`` values come from the process environment first, then from a
`.env` file in the project folder, then from a `.env` file in the app folder.
A `.env` file is a plain text file with one NAME=VALUE per line. Lines that
start with # are ignored, and an optional leading "export " is allowed.

``${secret:NAME}`` (or the alias ``${keyring:NAME}``) reads the OS key store or
the local secret store from ``pymorph.secrets``. Secret references never read
environment variables.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from .table import ProjectError

_ENV_REF_RE = re.compile(r"\$\{(?:(?P<kind>secret|keyring):)?(?P<name>[A-Za-z_][A-Za-z0-9_]*)\}")
_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_DOTENV_CACHE: dict[str, tuple[int, int, dict[str, str]]] = {}
APP_ROOT = Path(__file__).resolve().parent.parent


def parse_dotenv(text: str) -> dict[str, str]:
    """Parse .env text into a dictionary. Bad lines are skipped."""
    values: dict[str, str] = {}
    for raw_line in str(text or "").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            continue
        name, _, value = line.partition("=")
        name = name.strip()
        if not _NAME_RE.match(name):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            quote = value[0]
            value = value[1:-1]
            if quote == '"':
                value = (
                    value.replace("\\n", "\n")
                    .replace("\\t", "\t")
                    .replace('\\"', '"')
                    .replace("\\\\", "\\")
                )
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        values[name] = value
    return values


def clear_dotenv_cache() -> None:
    """Forget parsed .env files so the next lookup reads them again."""
    _DOTENV_CACHE.clear()


def _read_dotenv(path: Path) -> dict[str, str]:
    try:
        info = path.stat()
    except OSError:
        return {}
    key = str(path)
    cached = _DOTENV_CACHE.get(key)
    if cached and cached[0] == info.st_mtime_ns and cached[1] == info.st_size:
        return cached[2]
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return {}
    parsed = parse_dotenv(text)
    _DOTENV_CACHE[key] = (info.st_mtime_ns, info.st_size, parsed)
    return parsed


def _dotenv_folders(base_dir: str | None) -> list[Path]:
    folders: list[Path] = []
    if base_dir:
        try:
            folders.append(Path(base_dir))
        except (TypeError, ValueError):
            pass
    try:
        if APP_ROOT not in folders:
            folders.append(APP_ROOT)
    except Exception:
        pass
    return folders


def lookup_env(name: str, base_dir: str | None = None) -> str | None:
    """Find one variable. The process environment wins over .env files."""
    if name in os.environ:
        return os.environ[name]
    for folder in _dotenv_folders(base_dir):
        values = _read_dotenv(folder / ".env")
        if name in values:
            return values[name]
    return None


def resolve_env_refs(text: str, *, what: str = "value", base_dir: str | None = None) -> str:
    """Replace ${NAME} and ${secret:NAME} references.

    Raises ValueError when an environment variable is missing and ProjectError
    when a secret is missing or the secret store cannot be read.
    """
    raw = str(text or "")
    matches = list(_ENV_REF_RE.finditer(raw))
    if not matches:
        return raw
    plain_names = sorted({match.group("name") for match in matches if not match.group("kind")})
    missing = [name for name in plain_names if lookup_env(name, base_dir) is None]
    if missing:
        raise ValueError(
            f"Environment variable {missing[0]} is not set. Set it in your environment or in a .env file "
            "in the project folder before this step runs."
        )
    replacements: dict[tuple[str, str], str] = {}
    for match in matches:
        kind = match.group("kind") or "env"
        name = match.group("name")
        key = (kind, name)
        if key in replacements:
            continue
        if kind == "env":
            replacements[key] = lookup_env(name, base_dir) or ""
            continue
        from . import secrets as secret_store

        value = secret_store.get_secret(name)
        if value is None:
            raise ProjectError(f"Secret {name} is not set. Add it in Secrets.")
        replacements[key] = value
    return _ENV_REF_RE.sub(lambda match: replacements[(match.group("kind") or "env", match.group("name"))], raw)
