"""Project bundles: one zip file with a project, its data, and its settings.

A bundle holds a cleaned copy of the project file (secret values removed,
``${ENV}`` references kept), the local data and plugin files in the project
folder, and a small ``manifest.json``. Bundles never include hidden files or
folders such as ``.env``, ``.pymorph_data``, ``.pymorph_backups``, ``.git``,
or ``__pycache__``, and they skip folders named ``exports``.
"""

from __future__ import annotations

import json
import os
import re
import stat
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
from .projects import PROJECT_SUFFIX, load_project_file, normalize_project
from .redact import blank_secrets
from .table import ProjectError

BUNDLE_FORMAT = "pymorph-bundle"
BUNDLE_FORMAT_VERSION = 1
MANIFEST_NAME = "manifest.json"
BUNDLE_PROJECT_NAME = "project.pymorph"
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_TOTAL_BYTES = 200 * 1024 * 1024
MAX_FILES = 500
_SKIP_DIR_NAMES = {"__pycache__", "exports", "node_modules"}
_ENV_PLACEHOLDER_RE = re.compile(r"\$\{[^}]+\}")
_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")
_DRIVE_RE = re.compile(r"^[A-Za-z]:")


# ---------------------------------------------------------------------------
# File collection


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _normalize_rel(text: str) -> str:
    return text.replace("\\", "/")


def _referenced_files(project: dict[str, Any]) -> list[tuple[str, str]]:
    """Return (label, raw path) pairs for local files the project references."""
    refs: list[tuple[str, str]] = []
    for index, step in enumerate(project.get("steps") or [], start=1):
        if not isinstance(step, dict):
            continue
        config = step.get("config") if isinstance(step.get("config"), dict) else {}
        step_type = str(step.get("type") or "")
        label = f"Step {index} ({step.get('name') or step_type or 'step'})"
        if step_type == "source" and isinstance(config.get("path"), str):
            refs.append((label, config["path"]))
        elif step_type == "plugin" and isinstance(config.get("path"), str):
            refs.append((label, config["path"]))
    for connection in project.get("connections") or []:
        if not isinstance(connection, dict):
            continue
        kind = str(connection.get("kind") or "").lower()
        path = connection.get("path")
        if kind in ("sqlite", "duckdb") and isinstance(path, str):
            refs.append((f"Connection '{connection.get('name') or connection.get('id') or kind}'", path))
    return refs


def _inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _collect_bundle_files(
    project: dict[str, Any],
    project_file: Path,
    dest_zip: Path,
    warnings: list[str],
) -> list[tuple[str, Path, int]]:
    """Collect (arcname, source path, size) for the files to bundle."""
    project_dir = project_file.resolve().parent
    chosen: dict[str, Path] = {}

    def add_file(candidate: Path, label: str | None = None) -> None:
        try:
            resolved = candidate.expanduser().resolve()
        except OSError:
            return
        if not _inside(resolved, project_dir) or resolved == project_file.resolve():
            return
        if not resolved.is_file():
            return
        rel = _normalize_rel(resolved.relative_to(project_dir).as_posix())
        if resolved == dest_zip:
            return
        try:
            size = resolved.stat().st_size
        except OSError:
            return
        if size > MAX_FILE_BYTES:
            if label:
                warnings.append(
                    f"{label}: file '{rel}' is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB and was not included."
                )
            return
        chosen[rel] = resolved

    # Files the project points to: include them even if their folder is skipped.
    for label, raw_path in _referenced_files(project):
        text = str(raw_path or "").strip()
        if not text or _SCHEME_RE.match(text) or _ENV_PLACEHOLDER_RE.search(text):
            continue
        normalized = _normalize_rel(text)
        raw = Path(normalized).expanduser()
        candidate = raw if raw.is_absolute() else project_dir / raw
        try:
            resolved = candidate.resolve()
        except OSError:
            warnings.append(f"{label}: referenced file '{text}' could not be resolved and was not included.")
            continue
        if not _inside(resolved, project_dir):
            warnings.append(
                f"{label}: referenced file '{text}' is outside the project folder and was not included."
            )
            continue
        if resolved.is_dir():
            # A folder source (for example Parquet parts) is collected by the folder walk.
            continue
        if not resolved.is_file():
            warnings.append(f"{label}: referenced file '{text}' was not found and was not included.")
            continue
        add_file(resolved, label)

    # Every other non-hidden data file in the project folder.
    for current, dir_names, file_names in os.walk(project_dir):
        dir_names[:] = sorted(
            name
            for name in dir_names
            if not name.startswith(".") and name not in _SKIP_DIR_NAMES
        )
        for file_name in sorted(file_names):
            if file_name.startswith("."):
                continue
            add_file(Path(current) / file_name)

    items = sorted(chosen.items(), key=lambda pair: pair[0])
    if len(items) > MAX_FILES:
        raise ProjectError(
            f"The project bundle would include more than {MAX_FILES} files. Remove large folders from the project folder first."
        )
    total = 0
    for rel, path in items:
        try:
            total += path.stat().st_size
        except OSError:
            continue
        if total > MAX_TOTAL_BYTES:
            raise ProjectError(
                f"The project bundle would be larger than {MAX_TOTAL_BYTES // (1024 * 1024)} MB. "
                "Remove large files from the project folder first."
            )
    return [(rel, path, path.stat().st_size) for rel, path in items]


# ---------------------------------------------------------------------------
# Export


def export_project_bundle(project_path, dest_zip=None, *, folder=None) -> Path:
    """Write one zip bundle for a saved project and return the zip path.

    ``dest_zip`` defaults to ``<project folder>/<project stem>-bundle.zip``.
    When ``folder`` is given, the default zip is written there instead.
    Literal secret values are removed; ``${ENV}`` placeholders are kept.
    """
    raw = str(project_path or "").strip()
    if not raw:
        raise ProjectError("Choose a saved project to export as a bundle.")
    project_file = Path(raw).expanduser().resolve()
    if not project_file.is_file():
        raise ProjectError(f"Project file not found: {project_file}")
    if project_file.suffix.lower() != PROJECT_SUFFIX:
        raise ProjectError("Choose a saved .pymorph project file.")
    project = load_project_file(str(project_file))
    cleaned = normalize_project(blank_secrets(project))
    project_dir = project_file.parent
    default_name = f"{project_file.stem}-bundle.zip"
    if dest_zip is not None and str(dest_zip).strip():
        dest = Path(str(dest_zip)).expanduser()
        if dest.exists() and dest.is_dir():
            dest = dest / default_name
        elif dest.suffix.lower() != ".zip":
            dest = dest.with_suffix(".zip")
    else:
        base = Path(folder).expanduser() if folder is not None and str(folder).strip() else project_dir
        dest = base / default_name
    try:
        dest = dest.resolve()
    except OSError:
        dest = dest.absolute()
    warnings: list[str] = []
    files = _collect_bundle_files(project, project_file, dest, warnings)
    manifest = {
        "format": BUNDLE_FORMAT,
        "format_version": BUNDLE_FORMAT_VERSION,
        "app_version": __version__,
        "project_name": cleaned.get("name") or project_file.stem,
        "created_at": _iso_now(),
        "project_file": BUNDLE_PROJECT_NAME,
        "files": [{"path": rel, "size": size} for rel, _path, size in files],
        "warnings": warnings,
    }
    project_text = json.dumps(cleaned, ensure_ascii=False, indent=2) + "\n"
    manifest_text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".bundle-", suffix=".tmp", dir=str(dest.parent))
        os.close(fd)
        try:
            with zipfile.ZipFile(tmp_name, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr(MANIFEST_NAME, manifest_text)
                archive.writestr(BUNDLE_PROJECT_NAME, project_text)
                for rel, path, _size in files:
                    archive.write(path, rel)
            os.replace(tmp_name, dest)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
    except ProjectError:
        raise
    except OSError as exc:
        raise ProjectError(f"Could not write the bundle: {exc.strerror or exc}") from None
    return dest


# ---------------------------------------------------------------------------
# Import


def _safe_stem(text: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", str(text or "").strip()).strip(".-_")
    return stem or "project"


def _bundle_stem(zip_path: Path) -> str:
    name = zip_path.name
    if name.lower().endswith(".zip"):
        name = name[:-4]
    if name.lower().endswith("-bundle"):
        name = name[: -len("-bundle")]
    return _safe_stem(name)


def _validate_member(name: str, *, directory: bool = False) -> None:
    if not name or "\x00" in name:
        raise ProjectError("The bundle has an invalid file name.")
    if "\\" in name:
        raise ProjectError(f"The bundle file name '{name}' is not allowed.")
    candidate = name[:-1] if directory and name.endswith("/") else name
    if candidate.startswith("/") or _DRIVE_RE.match(candidate):
        raise ProjectError(f"The bundle file name '{name}' is not allowed.")
    parts = candidate.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ProjectError(f"The bundle file name '{name}' is not allowed.")


def _read_json_member(archive: zipfile.ZipFile, info: zipfile.ZipInfo, limit: int) -> Any:
    with archive.open(info) as handle:
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise ProjectError(f"The bundle file '{info.filename}' is too large.")
    try:
        return json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ProjectError(f"The bundle file '{info.filename}' is not valid JSON.") from None


def import_project_bundle(zip_path, dest_folder, *, overwrite=False) -> dict:
    """Extract a project bundle into a folder and return its paths and manifest.

    A new or empty ``dest_folder`` is used directly. If ``dest_folder`` already
    has files, the bundle goes into ``dest_folder/<project stem>/``. Existing
    files are refused unless ``overwrite`` is true.
    """
    raw_zip = str(zip_path or "").strip()
    if not raw_zip:
        raise ProjectError("Choose a bundle zip file to import.")
    source = Path(raw_zip).expanduser()
    if not source.is_file():
        raise ProjectError(f"Bundle file not found: {source}")
    raw_dest = str(dest_folder or "").strip()
    if not raw_dest:
        raise ProjectError("Choose a folder to import the bundle into.")
    dest_base = Path(raw_dest).expanduser().resolve()
    if dest_base.exists() and not dest_base.is_dir():
        raise ProjectError("The destination is a file, not a folder.")
    try:
        archive = zipfile.ZipFile(source)
    except (zipfile.BadZipFile, OSError):
        raise ProjectError("This is not a valid bundle zip file.") from None
    with archive:
        infos = archive.infolist()
        file_infos: list[zipfile.ZipInfo] = []
        seen: set[str] = set()
        declared_total = 0
        for info in infos:
            directory = info.is_dir()
            _validate_member(info.filename, directory=directory)
            name = info.filename[:-1] if directory else info.filename
            if name in seen:
                raise ProjectError(f"The bundle contains the file '{name}' more than once.")
            seen.add(name)
            mode = (info.external_attr >> 16) & 0o170000
            if mode == stat.S_IFLNK:
                raise ProjectError(f"The bundle contains a symbolic link ('{name}'), which is not allowed.")
            if directory:
                continue
            if info.flag_bits & 0x1:
                raise ProjectError(f"The bundle file '{name}' is password-protected, which is not supported.")
            if info.file_size > MAX_FILE_BYTES:
                raise ProjectError(
                    f"The bundle file '{name}' is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB."
                )
            declared_total += info.file_size
            if declared_total > MAX_TOTAL_BYTES:
                raise ProjectError(
                    f"The bundle is larger than {MAX_TOTAL_BYTES // (1024 * 1024)} MB."
                )
            file_infos.append(info)
        if len(file_infos) > MAX_FILES + 2:
            raise ProjectError(f"The bundle contains more than {MAX_FILES} files.")
        by_name = {info.filename: info for info in file_infos}
        if MANIFEST_NAME not in by_name or BUNDLE_PROJECT_NAME not in by_name:
            raise ProjectError("This zip is not a PyMorph project bundle. It needs manifest.json and project.pymorph.")
        manifest = _read_json_member(archive, by_name[MANIFEST_NAME], 1024 * 1024)
        if not isinstance(manifest, dict) or manifest.get("format") != BUNDLE_FORMAT:
            raise ProjectError("This zip is not a PyMorph project bundle.")
        version = manifest.get("format_version")
        if version != BUNDLE_FORMAT_VERSION:
            raise ProjectError(f"Unsupported bundle format version '{version}'. Update PyMorph Studio and try again.")
        raw_project = _read_json_member(archive, by_name[BUNDLE_PROJECT_NAME], 16 * 1024 * 1024)
        project = normalize_project(raw_project)

        stem = _bundle_stem(source)
        if dest_base.exists() and any(dest_base.iterdir()):
            target_dir = dest_base / stem
        else:
            target_dir = dest_base
        if target_dir.exists() and not target_dir.is_dir():
            raise ProjectError("The destination is a file, not a folder.")
        project_target = target_dir / f"{stem}{PROJECT_SUFFIX}"

        planned: list[tuple[zipfile.ZipInfo, Path]] = []
        for info in file_infos:
            if info.filename == MANIFEST_NAME:
                continue
            rel = f"{stem}{PROJECT_SUFFIX}" if info.filename == BUNDLE_PROJECT_NAME else info.filename
            candidate = (target_dir / rel).resolve()
            if not _inside(candidate, target_dir.resolve()) or candidate == target_dir.resolve():
                raise ProjectError(f"The bundle file name '{info.filename}' is not allowed.")
            if not overwrite and candidate.exists():
                raise ProjectError(
                    f"The destination already has '{rel}'. Choose another folder or allow overwrite."
                )
            planned.append((info, candidate))

        created: list[str] = []
        total_written = 0
        try:
            target_dir.mkdir(parents=True, exist_ok=True)
            for info, candidate in planned:
                candidate.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as reader, open(candidate, "wb") as writer:
                    while True:
                        chunk = reader.read(1024 * 1024)
                        if not chunk:
                            break
                        total_written += len(chunk)
                        if total_written > MAX_TOTAL_BYTES + 16 * 1024 * 1024:
                            raise ProjectError(
                                f"The bundle is larger than {MAX_TOTAL_BYTES // (1024 * 1024)} MB."
                            )
                        writer.write(chunk)
                created.append(info.filename)
        except ProjectError:
            for name in created:
                rel = f"{stem}{PROJECT_SUFFIX}" if name == BUNDLE_PROJECT_NAME else name
                try:
                    (target_dir / rel).unlink()
                except OSError:
                    pass
            raise
        except (OSError, zipfile.BadZipFile) as exc:
            for name in created:
                rel = f"{stem}{PROJECT_SUFFIX}" if name == BUNDLE_PROJECT_NAME else name
                try:
                    (target_dir / rel).unlink()
                except OSError:
                    pass
            raise ProjectError(f"Could not extract the bundle: {exc}") from None
    data_files = sorted(
        info.filename for info in file_infos if info.filename not in (MANIFEST_NAME, BUNDLE_PROJECT_NAME)
    )
    return {
        "project_path": str(project_target),
        "project_dir": str(target_dir.resolve()),
        "name": project.get("name") or stem,
        "files": data_files,
        "manifest": manifest,
    }
