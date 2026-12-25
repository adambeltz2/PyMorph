"""Read and write the project folder's .env file.

The Secrets screen edits this file. Values are plain text in the project
folder and are separate from the secret store in ``pymorph.secrets``.
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import Any

from .env_refs import clear_dotenv_cache, parse_dotenv
from .table import ProjectError

ENV_FILE_NAME = ".env"
MAX_ENV_BYTES = 64 * 1024
_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_SAVE_MESSAGE = "Save the project before you edit its .env file."


def _project_folder(project_path: Any) -> Path:
    raw = str(project_path or "").strip()
    if not raw:
        raise ProjectError(_SAVE_MESSAGE)
    try:
        folder = Path(raw).expanduser().resolve().parent
    except (OSError, RuntimeError, ValueError):
        raise ProjectError(_SAVE_MESSAGE) from None
    if not folder.is_dir():
        raise ProjectError("The project folder was not found. Save the project again.")
    return folder


def validate_env_text(text: Any) -> str:
    """Return clean .env text, or raise ProjectError for a bad line."""
    if text is None:
        text = ""
    if not isinstance(text, str):
        raise ProjectError("The .env text must be a string.")
    if "\x00" in text:
        raise ProjectError(".env cannot contain null characters.")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if len(text.encode("utf-8")) > MAX_ENV_BYTES:
        raise ProjectError(".env is too large. Keep it under 64 KB.")
    lines: list[str] = []
    for number, raw_line in enumerate(text.split("\n"), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            lines.append(raw_line.rstrip())
            continue
        check = line[7:].lstrip() if line.startswith("export ") else line
        if "=" not in check:
            raise ProjectError(
                f"Line {number} of .env is not NAME=value. Use one NAME=value pair per line."
            )
        name = check.partition("=")[0].strip()
        if not _NAME_RE.match(name):
            raise ProjectError(
                f"Line {number} of .env has an invalid variable name. Names start with a letter "
                "or underscore and use only letters, numbers, and underscores."
            )
        lines.append(raw_line.rstrip())
    cleaned = "\n".join(lines).strip("\n")
    return cleaned + "\n" if cleaned else ""


def _load(path: Path) -> dict[str, Any]:
    exists = path.is_file()
    text = ""
    if exists:
        try:
            if path.stat().st_size > MAX_ENV_BYTES:
                raise ProjectError(".env is larger than 64 KB. Edit it in a text editor.")
            text = path.read_text(encoding="utf-8-sig")
        except ProjectError:
            raise
        except (OSError, UnicodeDecodeError) as exc:
            detail = exc.strerror if isinstance(exc, OSError) and exc.strerror else "it is not UTF-8 text"
            raise ProjectError(f"Could not read the .env file: {detail}") from None
    return {
        "path": str(path),
        "exists": exists,
        "text": text,
        "names": sorted(parse_dotenv(text)),
    }


def read_project_env(project_path: Any) -> dict[str, Any]:
    """Return the project's .env path, text, and variable names."""
    folder = _project_folder(project_path)
    return _load(folder / ENV_FILE_NAME)


def write_project_env(project_path: Any, text: Any) -> dict[str, Any]:
    """Validate and save the project's .env file. Returns the saved state."""
    cleaned = validate_env_text(text)
    folder = _project_folder(project_path)
    path = folder / ENV_FILE_NAME
    if path.is_symlink():
        raise ProjectError("The .env file is a link. Replace it with a normal file first.")
    try:
        fd, tmp_name = tempfile.mkstemp(prefix=".env-", suffix=".tmp", dir=str(folder))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(cleaned)
            if os.name != "nt":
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
        raise ProjectError(f"Could not write the .env file: {exc.strerror or exc}") from None
    clear_dotenv_cache()
    return _load(path)
