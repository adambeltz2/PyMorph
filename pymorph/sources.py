"""Read data files into tables and write tables to files."""

from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import shutil
import tempfile
from contextlib import contextmanager
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit, urlunsplit

from .env_refs import lookup_env
from .redact import redact_text
from .structured import json_to_table, unique_headers, xml_to_table
from .table import StepError, Table, cell_text

DATA_EXTENSIONS = (".csv", ".tsv", ".txt", ".json", ".xml", ".parquet", ".xlsx", ".xlsm")

_INT_RE = re.compile(r"^[+-]?(0|[1-9]\d{0,14})$")
_FLOAT_RE = re.compile(r"^[+-]?(?:(?:0|[1-9]\d*)(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?$")
_NUMBERISH_RE = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$")


def resolve_path(path: str, base_dir: str | None) -> str:
    """Resolve a possibly relative path against the project folder."""
    raw = os.path.expandvars(os.path.expanduser(str(path).strip()))
    if not os.path.isabs(raw):
        raw = os.path.join(base_dir or os.getcwd(), raw)
    return os.path.normpath(os.path.abspath(raw))


def display_path(path: str, base_dir: str | None) -> str:
    """Show a path relative to the project folder when it lives inside it."""
    if not path:
        return ""
    if is_remote_path(path):
        return str(path).strip()
    absolute = os.path.abspath(path)
    if base_dir:
        base = os.path.abspath(base_dir)
        try:
            rel = os.path.relpath(absolute, base)
        except ValueError:
            rel = ""
        if rel and not rel.startswith("..") and not os.path.isabs(rel):
            return Path(rel).as_posix()
    return Path(absolute).as_posix()


def infer_scalar(text: str) -> Any:
    """Infer a number from CSV text, keeping leading-zero codes as text."""
    if text is None:
        return None
    stripped = text.strip()
    if stripped == "":
        return None
    if _INT_RE.match(stripped):
        digits = stripped.lstrip("+-")
        if len(digits) > 1 and digits.startswith("0"):
            return text
        return int(stripped)
    if _FLOAT_RE.match(stripped) and ("." in stripped or "e" in stripped or "E" in stripped):
        digits = stripped.lstrip("+-")
        if len(digits) > 1 and digits.startswith("0") and not digits.startswith("0."):
            return text
        value = float(stripped)
        if math.isfinite(value):
            return value
    return text


_unique_headers = unique_headers


def _decode_bytes(data: bytes, encoding: str | None) -> str:
    if encoding:
        try:
            return data.decode(encoding)
        except LookupError:
            raise StepError(f"Unknown text encoding '{encoding}'.") from None
        except UnicodeDecodeError:
            raise StepError(f"The file is not valid {encoding} text. Try another encoding.") from None
    for candidate in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(candidate)
        except UnicodeDecodeError:
            continue
    raise StepError("Could not read the file as text. Try a UTF-8 or Windows-1252 encoding.")


def _read_csv(full: Path, cfg: dict, delimiter: str, max_rows: int | None = None) -> tuple[Table, int]:
    try:
        data = full.read_bytes()
    except OSError as exc:
        raise StepError(f"Could not read '{full.name}': {exc.strerror or exc}") from None
    text = _decode_bytes(data, (cfg.get("encoding") or "").strip() or None)
    try:
        rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))
    except csv.Error as exc:
        raise StepError(f"Could not parse '{full.name}' as delimited text: {exc}") from None
    while rows and all(str(cell).strip() == "" for cell in rows[0]):
        rows.pop(0)
    if not rows:
        raise StepError(f"'{full.name}' is empty. It needs a header row.")
    headers = unique_headers(rows[0])
    width = len(headers)
    data_rows: list[list[Any]] = []
    total = 0
    for raw in rows[1:]:
        if not raw or all(str(cell).strip() == "" for cell in raw):
            continue
        total += 1
        if max_rows is not None and len(data_rows) >= max_rows:
            continue
        values = [infer_scalar(str(cell)) for cell in raw[:width]]
        if len(values) < width:
            values.extend([None] * (width - len(values)))
        data_rows.append(values)
    return Table(headers, data_rows), total


def _norm_excel(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    return str(value)


def _read_xlsx(full: Path, cfg: dict) -> Table:
    try:
        from openpyxl import load_workbook
    except ImportError:
        raise StepError("Excel files need the openpyxl package. Install it with: pip install openpyxl") from None
    sheet_name = str(cfg.get("sheet") or "").strip()
    try:
        workbook = load_workbook(full, read_only=True, data_only=True)
    except Exception as exc:
        raise StepError(f"Could not open Excel file '{full.name}': {exc}") from None
    try:
        if sheet_name:
            if sheet_name not in workbook.sheetnames:
                raise StepError(
                    f"Sheet '{sheet_name}' was not found. Available sheets: {', '.join(workbook.sheetnames)}."
                )
            sheet = workbook[sheet_name]
        else:
            sheet = workbook[workbook.sheetnames[0]]
        raw_rows = [list(row) for row in sheet.iter_rows(values_only=True)]
    finally:
        workbook.close()
    while raw_rows and all(cell is None or str(cell).strip() == "" for cell in raw_rows[0]):
        raw_rows.pop(0)
    if not raw_rows:
        raise StepError(f"Sheet '{sheet.title}' is empty. It needs a header row.")
    header_cells = [_norm_excel(cell) for cell in raw_rows[0]]
    headers = unique_headers(header_cells)
    width = len(headers)
    data_rows: list[list[Any]] = []
    for raw in raw_rows[1:]:
        if not raw or all(cell is None or str(cell).strip() == "" for cell in raw):
            continue
        values = [_norm_excel(cell) for cell in raw[:width]]
        if len(values) < width:
            values.extend([None] * (width - len(values)))
        data_rows.append(values)
    return Table(headers, data_rows)


def _read_json(full: Path, cfg: dict) -> Table:
    try:
        data = full.read_bytes()
    except OSError as exc:
        raise StepError(f"Could not read '{full.name}': {exc.strerror or exc}") from None
    text = _decode_bytes(data, (cfg.get("encoding") or "").strip() or None)
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise StepError(f"Invalid JSON in '{full.name}' at line {exc.lineno}, column {exc.colno}: {exc.msg}") from None
    return json_to_table(
        payload,
        record_path=str(cfg.get("record_path") or ""),
        flatten=bool(cfg.get("flatten", False)),
    )


def _read_xml(full: Path, cfg: dict) -> Table:
    try:
        data = full.read_bytes()
    except OSError as exc:
        raise StepError(f"Could not read '{full.name}': {exc.strerror or exc}") from None
    try:
        return xml_to_table(data, row_path=str(cfg.get("row_path") or ""))
    except StepError as exc:
        raise StepError(f"{exc} ({full.name})") from None


def _require_pyarrow():
    try:
        import pyarrow as pa  # type: ignore
        import pyarrow.parquet as pq  # type: ignore
    except ImportError:
        raise StepError("Parquet files need the pyarrow package. Install it with: pip install pyarrow") from None
    return pa, pq


def _parquet_value(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Decimal):
        if not value.is_finite():
            return None
        if value == value.to_integral_value():
            try:
                return int(value)
            except (ValueError, OverflowError):
                return float(value)
        return float(value)
    if isinstance(value, (datetime, date, time)):
        return _norm_excel(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return "\\x" + raw.hex()
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)
    return str(value)


def _column_list(headers: list[str]) -> str:
    shown = ", ".join(f"'{name}'" for name in headers[:10])
    more = f" and {len(headers) - 10} more" if len(headers) > 10 else ""
    return f"Available columns: {shown}{more}."


def _parse_columns(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        return [part.strip() for part in raw.split(",") if part.strip()]
    if isinstance(raw, (list, tuple)):
        columns: list[str] = []
        for item in raw:
            text = str(item if item is not None else "").strip()
            if text and text not in columns:
                columns.append(text)
        return columns
    raise StepError("Columns to read must be a list of column names.")


def _row_limit(cfg: dict) -> int | None:
    raw = cfg.get("limit")
    if raw is None or (isinstance(raw, str) and raw.strip() == ""):
        return None
    if isinstance(raw, bool):
        raise StepError("Row limit must be a whole number of 1 or more.")
    try:
        limit = int(str(raw).strip())
    except (TypeError, ValueError):
        raise StepError("Row limit must be a whole number of 1 or more.") from None
    if limit < 1:
        raise StepError("Row limit must be a whole number of 1 or more.")
    return limit


def _parquet_describe(full: Path):
    _pa, pq = _require_pyarrow()
    try:
        pf = pq.ParquetFile(full)
        raw_names = list(pf.schema_arrow.names)
        total = int(pf.metadata.num_rows)
    except OSError as exc:
        raise StepError(f"Could not read Parquet file '{full.name}': {exc.strerror or exc}") from None
    except Exception as exc:
        raise StepError(f"Could not read Parquet file '{full.name}': {exc}") from None
    headers = unique_headers(raw_names)
    if not headers:
        raise StepError(f"Parquet file '{full.name}' has no columns.")
    return pf, raw_names, headers, total


def _read_parquet_file(
    full: Path,
    wanted: list[str] | None,
    max_rows: int | None,
    described: tuple[Any, list[str], list[str], int] | None = None,
) -> tuple[list[str], list[list[Any]], int]:
    """Read one Parquet file. Returns (selected columns, rows, total rows in the file).

    Only the requested columns are read in small batches, and at most max_rows
    rows are returned. Requested columns must exist in this file. Pass None for
    every column.
    """
    pf, raw_names, headers, total = described if described is not None else _parquet_describe(full)
    selected = list(wanted) if wanted else list(headers)
    if not selected:
        return [], [], total
    take = total if max_rows is None else min(total, max(0, max_rows))
    if take <= 0:
        return selected, [], total
    unique_raw = len(set(raw_names)) == len(raw_names)
    columns_data: dict[str, list[Any]] = {name: [] for name in selected}
    try:
        if unique_raw:
            remaining = take
            batches = pf.iter_batches(batch_size=max(1, min(4096, remaining)), columns=selected)
            for batch in batches:
                if remaining <= 0:
                    break
                count = min(batch.num_rows, remaining)
                if count <= 0:
                    continue
                for name in selected:
                    values = batch.column(name).to_pylist()[:count]
                    columns_data[name].extend(_parquet_value(value) for value in values)
                remaining -= count
        else:
            arrow_table = pf.read()
            for name in selected:
                index = headers.index(name)
                values = arrow_table.column(index).to_pylist()[:take]
                columns_data[name] = [_parquet_value(value) for value in values]
    except OSError as exc:
        raise StepError(f"Could not read Parquet file '{full.name}': {exc.strerror or exc}") from None
    except Exception as exc:
        raise StepError(f"Could not read Parquet file '{full.name}': {exc}") from None
    row_count = min(take, len(columns_data[selected[0]]))
    data_rows = [
        [columns_data[name][row_index] for name in selected]
        for row_index in range(row_count)
    ]
    return selected, data_rows, total


def _read_parquet(full: Path, cfg: dict, max_rows: int | None) -> tuple[Table, int]:
    """Read a single Parquet file. Returns (table, total rows in the file)."""
    described = _parquet_describe(full)
    _pf, _raw, headers, _total = described
    wanted = _parse_columns(cfg.get("columns"))
    if wanted:
        missing = [name for name in wanted if name not in headers]
        if missing:
            raise StepError(
                f"Column '{missing[0]}' was not found in Parquet file '{full.name}'. {_column_list(headers)}"
            )
    selected, rows, total = _read_parquet_file(full, wanted or None, max_rows, described)
    if not selected:
        raise StepError(f"Parquet file '{full.name}' has no columns.")
    return Table(selected, rows), total


def _parquet_folder_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in sorted(root.rglob("*.parquet")):
        try:
            if not path.is_file():
                continue
            parts = path.relative_to(root).parts
        except OSError:
            continue
        if any(part.startswith(".") for part in parts):
            continue
        files.append(path)
    return files


def _hive_partitions(root: Path, file_path: Path) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    try:
        parts = file_path.relative_to(root).parent.parts
    except ValueError:
        return pairs
    for part in parts:
        if "=" not in part:
            continue
        key, _, value = part.partition("=")
        key = key.strip()
        if not key:
            continue
        pairs.append((key, unquote(value)))
    return pairs


def _read_parquet_folder(root: Path, cfg: dict, max_rows: int | None) -> tuple[Table, int]:
    """Read every .parquet file in a folder. Folder segments like key=value become columns."""
    files = _parquet_folder_files(root)
    if not files:
        raise StepError(f"No .parquet files were found in '{root}'.")
    wanted = _parse_columns(cfg.get("columns"))
    described: list[tuple[Path, list[str], list[tuple[str, str]], int]] = []
    metadata: dict[Path, tuple[Any, list[str], list[str], int]] = {}
    seen_headers: list[str] = []
    hive_columns: list[str] = []
    total = 0
    for file_path in files:
        info = _parquet_describe(file_path)
        _pf, _raw, headers, file_total = info
        metadata[file_path] = info
        hive_pairs = _hive_partitions(root, file_path)
        described.append((file_path, headers, hive_pairs, file_total))
        for name in headers:
            if name not in seen_headers:
                seen_headers.append(name)
        for key, _value in hive_pairs:
            if key not in hive_columns:
                hive_columns.append(key)
        total += file_total
    if wanted:
        missing = [name for name in wanted if name not in seen_headers]
        if missing:
            raise StepError(
                f"Column '{missing[0]}' was not found in the Parquet folder '{root.name}'. {_column_list(seen_headers)}"
            )
        base_columns = list(wanted)
    else:
        base_columns = list(seen_headers)
    hive_columns = [name for name in hive_columns if name not in base_columns]
    out_columns = base_columns + hive_columns
    if not out_columns:
        raise StepError(f"The Parquet folder '{root.name}' has no columns.")
    rows: list[list[Any]] = []
    for file_path, headers, hive_pairs, file_total in described:
        if max_rows is not None and len(rows) >= max_rows:
            break
        if file_total == 0:
            continue
        present = [name for name in base_columns if name in headers]
        if not present and base_columns:
            continue
        remaining = None if max_rows is None else max_rows - len(rows)
        selected, file_rows, _file_total = _read_parquet_file(
            file_path, present or None, remaining, metadata.get(file_path)
        )
        if not selected:
            continue
        index = {name: position for position, name in enumerate(selected)}
        hive_values = dict(hive_pairs)
        for row in file_rows:
            values = [None if name not in index else row[index[name]] for name in base_columns]
            values.extend(hive_values.get(name) for name in hive_columns)
            rows.append(values)
    return Table(out_columns, rows), total


def is_remote_path(path: str) -> bool:
    """Return True for supported remote file paths (S3 and SFTP)."""
    return str(path or "").strip().lower().startswith(("s3://", "sftp://"))


def _remote_basename(remote_path: str, fallback: str = "file") -> str:
    name = Path(unquote(remote_path)).name.strip()
    if not name or name in (".", ".."):
        return fallback
    return name


def _read_s3_bytes(path: str) -> tuple[bytes, str]:
    parsed = urlsplit(path)
    bucket = parsed.netloc.strip()
    key = parsed.path.lstrip("/")
    if not bucket or not key:
        raise StepError("Enter an S3 file path like s3://bucket/folder/file.csv.")
    try:
        import boto3  # type: ignore
    except ImportError:
        raise StepError(
            "S3 files need the 'boto3' package. Run: python -m pip install boto3"
        ) from None
    try:
        client = boto3.client("s3")
        response = client.get_object(Bucket=bucket, Key=key)
        raw = response["Body"].read()
    except StepError:
        raise
    except Exception as exc:
        raise StepError(f"Could not read S3 file '{path}': {exc}") from None
    if not isinstance(raw, (bytes, bytearray)):
        raise StepError(f"Could not read S3 file '{path}': the response had no file data.")
    return bytes(raw), _remote_basename(key)


@contextmanager
def _sftp_ssh(path: str, base_dir: str | None = None) -> Any:
    """Validate an SFTP URL, connect, and yield (SSHClient, remote path)."""
    parsed = urlsplit(path)
    host = (parsed.hostname or "").strip()
    remote_path = unquote(parsed.path or "")
    username = unquote(parsed.username or "")
    if not host or not remote_path or remote_path == "/":
        raise StepError("Enter an SFTP file path like sftp://user@host/folder/file.csv.")
    try:
        port = parsed.port or 22
    except ValueError:
        raise StepError("The SFTP port must be a whole number between 1 and 65535.") from None
    try:
        import paramiko  # type: ignore
    except ImportError:
        raise StepError(
            "SFTP files need the 'paramiko' package. Run: python -m pip install paramiko"
        ) from None
    password = lookup_env("PYMORPH_SFTP_PASSWORD", base_dir) or ""
    key_file = (lookup_env("PYMORPH_SFTP_KEY", base_dir) or "").strip()
    ssh = paramiko.SSHClient()
    try:
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        connect_args: dict[str, Any] = {
            "hostname": host,
            "port": port,
            "username": username or None,
            "timeout": 15,
        }
        if key_file:
            connect_args["key_filename"] = key_file
        elif password:
            connect_args["password"] = password
        try:
            ssh.connect(**connect_args)
        except Exception as exc:
            raise StepError(f"Could not connect to SFTP server '{host}': {exc}") from None
        yield ssh, remote_path
    finally:
        try:
            ssh.close()
        except Exception:
            pass


def _read_sftp_bytes(path: str, base_dir: str | None = None) -> tuple[bytes, str]:
    safe_path = redact_text(path)
    with _sftp_ssh(path, base_dir) as (ssh, remote_path):
        sftp = None
        try:
            sftp = ssh.open_sftp()
            with sftp.open(remote_path, "rb") as handle:
                raw = handle.read()
        except StepError:
            raise
        except Exception as exc:
            raise StepError(f"Could not read SFTP file '{safe_path}': {exc}") from None
        finally:
            if sftp is not None:
                try:
                    sftp.close()
                except Exception:
                    pass
    if not isinstance(raw, (bytes, bytearray)):
        raise StepError(f"Could not read SFTP file '{safe_path}': the response had no file data.")
    return bytes(raw), _remote_basename(remote_path)


def _read_remote_bytes(path: str, base_dir: str | None = None) -> tuple[bytes, str]:
    text = str(path).strip()
    if text.lower().startswith("s3://"):
        return _read_s3_bytes(text)
    return _read_sftp_bytes(text, base_dir)


def load_table_info(
    path: str, cfg: dict | None, base_dir: str | None, *, preview_rows: int | None = None
) -> tuple[Table, list[str]]:
    """Load a file or Parquet folder. Returns (table, warnings).

    Sources can be local paths, ``s3://bucket/key`` objects, or
    ``sftp://user@host/path`` files. Remote files need the optional boto3 or
    paramiko package. preview_rows caps the rows read from Parquet sources in
    preview. Run passes None, so every row is read.
    """
    cfg = cfg or {}
    if not str(path or "").strip():
        raise StepError("Choose a data file.")
    if is_remote_path(path):
        data, basename = _read_remote_bytes(path, base_dir)
        temp_dir = tempfile.mkdtemp(prefix="pymorph-remote-")
        temp_path = Path(temp_dir) / basename
        try:
            temp_path.write_bytes(data)
            return _load_local_table_info(temp_path, cfg, preview_rows)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)
    full = Path(resolve_path(path, base_dir))
    if not full.exists():
        raise StepError(f"File not found: {full}")
    return _load_local_table_info(full, cfg, preview_rows)


def _load_local_table_info(full: Path, cfg: dict, preview_rows: int | None) -> tuple[Table, list[str]]:
    """Load a local file or Parquet folder. Returns (table, warnings)."""
    fmt = str(cfg.get("format") or "auto").lower()
    ext = full.suffix.lower()
    if fmt == "auto":
        if full.is_dir():
            fmt = "parquet"
        elif ext in (".csv", ".txt"):
            fmt = "csv"
        elif ext == ".tsv":
            fmt = "tsv"
        elif ext == ".json":
            fmt = "json"
        elif ext == ".xml":
            fmt = "xml"
        elif ext == ".parquet":
            fmt = "parquet"
        elif ext in (".xlsx", ".xlsm"):
            fmt = "xlsx"
        else:
            raise StepError(
                f"Cannot detect the format of '{full.name}'. Choose CSV, TSV, JSON, XML, Parquet, or Excel in the step settings."
            )
    if fmt not in ("csv", "tsv", "json", "xml", "parquet", "xlsx"):
        raise StepError(f"Unsupported input format '{fmt}'.")
    warnings: list[str] = []
    if fmt == "parquet":
        limit = _row_limit(cfg)
        effective_limit = limit if limit is not None else preview_rows
        if full.is_dir():
            table, total = _read_parquet_folder(full, cfg, effective_limit)
        else:
            table, total = _read_parquet(full, cfg, effective_limit)
        if effective_limit is not None and total > effective_limit:
            if limit is not None:
                warnings.append(
                    f"Row limit kept the first {effective_limit:,} rows of this Parquet source ({total:,} rows in total)."
                )
            else:
                warnings.append(
                    f"Preview read the first {effective_limit:,} rows of this Parquet source. "
                    f"Press Run to use all {total:,} rows."
                )
        return table, warnings
    if full.is_dir():
        raise StepError(
            f"'{full}' is a folder. Choose a data file inside it, or choose Parquet format to read a folder of Parquet files."
        )
    if fmt in ("csv", "tsv"):
        if fmt == "csv":
            delimiter = str(cfg.get("delimiter") or ",")
            if len(delimiter) != 1:
                raise StepError("Delimiter must be a single character.")
        else:
            delimiter = "\t"
        table, total = _read_csv(full, cfg, delimiter, preview_rows)
        if preview_rows is not None and total > preview_rows:
            label = "CSV" if fmt == "csv" else "TSV"
            warnings.append(
                f"Preview read the first {preview_rows:,} rows of this {label} source. "
                f"Press Run to use all {total:,} rows."
            )
        return table, warnings
    if fmt == "json":
        return _read_json(full, cfg), warnings
    if fmt == "xml":
        return _read_xml(full, cfg), warnings
    return _read_xlsx(full, cfg), warnings


def load_table(path: str, cfg: dict | None, base_dir: str | None) -> Table:
    """Load a CSV, TSV, JSON, XML, Parquet file or folder, or Excel file into a Table."""
    table, _warnings = load_table_info(path, cfg, base_dir)
    return table


def _output_format(fmt: str, full: Path) -> str:
    fmt = (fmt or "auto").lower()
    ext = full.suffix.lower()
    if fmt == "auto":
        if ext == ".csv":
            return "csv"
        if ext == ".tsv":
            return "tsv"
        if ext == ".json":
            return "json"
        if ext == ".parquet":
            return "parquet"
        if ext in (".xlsx", ".xlsm"):
            return "xlsx"
        raise StepError("Cannot detect the export format from the file extension. Choose a format.")
    if fmt not in ("csv", "tsv", "json", "parquet", "xlsx"):
        raise StepError(f"Unsupported export format '{fmt}'.")
    return fmt


def _unique_path(path: Path) -> Path:
    candidate = path
    counter = 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}_{counter}{path.suffix}")
        counter += 1
    return candidate


def _clean_output_value(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, (datetime, date, time)):
        return _norm_excel(value)
    return str(value)


def _atomic_target(full: Path, suffix: str) -> Path:
    fd, tmp = tempfile.mkstemp(prefix=".pymorph-", suffix=suffix, dir=str(full.parent))
    os.close(fd)
    return Path(tmp)


def _parquet_array(pa, values: list[Any]):
    non_null = [value for value in values if value is not None]
    try:
        if non_null and all(isinstance(value, bool) for value in non_null):
            return pa.array(values, type=pa.bool_())
        if non_null and all(isinstance(value, int) and not isinstance(value, bool) for value in non_null):
            return pa.array(values, type=pa.int64())
        if non_null and all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in non_null):
            cleaned = [
                None if value is None else (float(value) if math.isfinite(float(value)) else None)
                for value in values
            ]
            return pa.array(cleaned, type=pa.float64())
    except Exception:
        pass
    cleaned = [None if value is None else cell_text(_clean_output_value(value)) for value in values]
    return pa.array(cleaned, type=pa.string())


def _write_parquet_file(columns: list[str], rows: list[list[Any]], target: Path) -> None:
    pa, pq = _require_pyarrow()
    if not columns:
        raise StepError("The table has no columns to export.")
    arrays = [_parquet_array(pa, [row[index] for row in rows]) for index in range(len(columns))]
    arrow_table = pa.Table.from_arrays(arrays, names=[str(column) for column in columns])
    pq.write_table(arrow_table, str(target))


def _partition_key(value: Any) -> tuple[Any, ...]:
    if value is None:
        return ("none",)
    if isinstance(value, bool):
        return ("bool", value)
    if isinstance(value, (int, float)):
        number = float(value)
        if math.isfinite(number):
            return ("num", number)
        return ("str", cell_text(value))
    if isinstance(value, str):
        return ("str", value)
    return ("str", cell_text(value))


def _write_parquet_partitions(table: Table, partition_by: str, full: Path) -> tuple[str, int, str]:
    """Write one folder per value of partition_by, each with part-0001.parquet.

    The split column is stored in the folder name (column=value), like a Hive
    partition. Loading the folder with `load_table` adds that column back.
    """
    _require_pyarrow()
    if len(table.columns) < 2:
        raise StepError("Split into folders needs at least one column besides the split column.")
    if full.exists() and not full.is_dir():
        raise StepError(f"'{full}' is a file. Enter a folder path for the split Parquet export.")
    index = table.columns.index(partition_by)
    groups: dict[tuple[Any, ...], list[list[Any]]] = {}
    labels: dict[tuple[Any, ...], Any] = {}
    for row in table.rows:
        value = row[index]
        key = _partition_key(value)
        if key not in groups:
            groups[key] = []
            labels[key] = value
        groups[key].append(row)
    safe_column = re.sub(r"[^A-Za-z0-9_.-]+", "_", partition_by).strip("_") or "part"
    used_names: set[str] = set()
    parts: list[tuple[str, list[list[Any]]]] = []
    for key, rows_in_part in groups.items():
        value = labels[key]
        text = cell_text(value)
        if value is None:
            part_value = "__HIVE_DEFAULT_PARTITION__"
        elif text == "":
            part_value = "__EMPTY__"
        else:
            part_value = re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("._")[:64] or "value"
        base_name = part_value
        counter = 2
        while part_value.lower() in used_names:
            part_value = f"{base_name}_{counter}"
            counter += 1
        used_names.add(part_value.lower())
        parts.append((f"{safe_column}={part_value}", rows_in_part))
    try:
        full.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise StepError(f"Could not create the export folder: {exc.strerror or exc}") from None
    tmp = Path(tempfile.mkdtemp(prefix=".pymorph-", suffix=".parts", dir=str(full.parent)))
    backup: Path | None = None
    try:
        keep_indexes = [position for position in range(len(table.columns)) if position != index]
        part_columns = [table.columns[position] for position in keep_indexes]
        for folder_name, rows_in_part in parts:
            sub = tmp / folder_name
            sub.mkdir(parents=True, exist_ok=True)
            part_rows = [[row[position] for position in keep_indexes] for row in rows_in_part]
            _write_parquet_file(part_columns, part_rows, sub / "part-0001.parquet")
        if full.exists():
            backup = Path(tempfile.mkdtemp(prefix=".pymorph-old-", dir=str(full.parent)))
            os.rmdir(backup)
            os.replace(full, backup)
        try:
            os.replace(tmp, full)
            tmp = None
        except OSError:
            if backup is not None and not full.exists():
                try:
                    os.replace(backup, full)
                    backup = None
                except OSError:
                    pass
            raise
        if backup is not None:
            shutil.rmtree(backup, ignore_errors=True)
            backup = None
    except StepError:
        raise
    except OSError as exc:
        raise StepError(f"Could not write the Parquet folder '{full}': {exc.strerror or exc}") from None
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)
        if backup is not None and backup.exists() and not full.exists():
            try:
                os.replace(backup, full)
            except OSError:
                shutil.rmtree(backup, ignore_errors=True)
    return str(full), len(table.rows), "parquet"


def _remote_target_with_suffix(path: str, suffix: str) -> str:
    parsed = urlsplit(path)
    if Path(unquote(parsed.path)).suffix:
        return path
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path + suffix, parsed.query, parsed.fragment))


def _write_s3_bytes(path: str, data: bytes) -> None:
    parsed = urlsplit(path)
    bucket = parsed.netloc.strip()
    key = parsed.path.lstrip("/")
    if not bucket or not key:
        raise StepError("Enter an S3 file path like s3://bucket/folder/file.csv.")
    try:
        import boto3  # type: ignore
    except ImportError:
        raise StepError("S3 files need the 'boto3' package. Run: python -m pip install boto3") from None
    try:
        client = boto3.client("s3")
        client.put_object(Bucket=bucket, Key=key, Body=data)
    except Exception as exc:
        raise StepError(f"Could not write S3 file '{path}': {exc}") from None


def _sftp_ensure_parent(sftp: Any, remote_path: str) -> None:
    parent = remote_path.rsplit("/", 1)[0]
    if not parent or parent == "/":
        return
    current = ""
    for part in [item for item in parent.split("/") if item]:
        current += "/" + part
        try:
            sftp.stat(current)
        except Exception:
            try:
                sftp.mkdir(current)
            except Exception:
                continue


def _write_sftp_bytes(path: str, data: bytes, base_dir: str | None = None) -> None:
    safe_path = redact_text(path)
    with _sftp_ssh(path, base_dir) as (ssh, remote_path):
        sftp = None
        try:
            sftp = ssh.open_sftp()
            _sftp_ensure_parent(sftp, remote_path)
            with sftp.open(remote_path, "wb") as handle:
                handle.write(data)
        except StepError:
            raise
        except Exception as exc:
            raise StepError(f"Could not write SFTP file '{safe_path}': {exc}") from None
        finally:
            if sftp is not None:
                try:
                    sftp.close()
                except Exception:
                    pass


def _write_remote_table(
    table: Table, path: str, cfg: dict[str, Any], base_dir: str | None = None
) -> tuple[str, int, str]:
    if str(cfg.get("partition_by") or "").strip():
        raise StepError("Split into folders by column is only available for local Parquet exports.")
    parsed = urlsplit(path)
    basename = unquote(parsed.path or "").rstrip("/").rsplit("/", 1)[-1]
    if not basename:
        if parsed.scheme.lower() == "s3":
            raise StepError("Enter an S3 file path like s3://bucket/folder/file.csv.")
        raise StepError("Enter an SFTP file path like sftp://user@host/folder/file.csv.")
    fmt = _output_format(str(cfg.get("format") or "auto"), Path(basename))
    suffix = {"csv": ".csv", "tsv": ".tsv", "json": ".json", "parquet": ".parquet", "xlsx": ".xlsx"}[fmt]
    target = path if Path(basename).suffix else _remote_target_with_suffix(path, suffix)
    remote_name = Path(unquote(urlsplit(target).path)).name or f"export{suffix}"
    temp_dir = tempfile.mkdtemp(prefix="pymorph-remote-out-")
    try:
        local_cfg = {key: value for key, value in cfg.items() if key != "partition_by"}
        written, row_count, written_fmt = write_table(table, str(Path(temp_dir) / remote_name), local_cfg, None)
        data = Path(written).read_bytes()
    except StepError:
        raise
    except OSError as exc:
        raise StepError(f"Could not prepare the export file: {exc.strerror or exc}") from None
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
    if target.lower().startswith("s3://"):
        _write_s3_bytes(target, data)
    else:
        _write_sftp_bytes(target, data, base_dir)
    return target, row_count, written_fmt


def write_table(table: Table, path: str, cfg: dict | None, base_dir: str | None) -> tuple[str, int, str]:
    """Write a table to CSV, TSV, JSON, Parquet, XLSX, S3, or SFTP.

    Remote targets use ``s3://bucket/key`` or ``sftp://user@host[:port]/path``.
    Returns (path, rows, format). The path is the remote URL for remote writes.
    """
    cfg = cfg or {}
    raw_path = str(path or "").strip()
    if not raw_path:
        raise StepError("Choose where to save the exported file.")
    if is_remote_path(raw_path):
        return _write_remote_table(table, raw_path, cfg, base_dir)
    clean_cfg = dict(cfg)
    full = Path(resolve_path(path, base_dir))
    fmt = _output_format(str(cfg.get("format") or "auto"), full)
    partition_by = str(cfg.get("partition_by") or "").strip()
    if partition_by:
        if fmt != "parquet":
            raise StepError("Split into folders by column is only available for Parquet exports.")
        if partition_by not in table.columns:
            raise StepError(
                f"Column '{partition_by}' was not found in the current data. {_column_list(table.columns)}"
            )
        return _write_parquet_partitions(table, partition_by, full)
    if full.exists() and full.is_dir():
        raise StepError(f"'{full}' is a folder. Enter a file name for the export.")
    if full.suffix == "":
        full = full.with_suffix({"csv": ".csv", "tsv": ".tsv", "json": ".json", "parquet": ".parquet", "xlsx": ".xlsx"}[fmt])
    try:
        full.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise StepError(f"Could not create the export folder: {exc.strerror or exc}") from None
    tmp: Path | None = None
    try:
        if fmt in ("csv", "tsv"):
            delimiter = "\t" if fmt == "tsv" else str(clean_cfg.get("delimiter") or ",")
            if len(delimiter) != 1:
                raise StepError("Delimiter must be a single character.")
            tmp = _atomic_target(full, ".tmp")
            with open(tmp, "w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle, delimiter=delimiter, lineterminator="\n")
                writer.writerow(table.columns)
                for row in table.rows:
                    writer.writerow([cell_text(_clean_output_value(value)) for value in row])
        elif fmt == "json":
            tmp = _atomic_target(full, ".tmp")
            records = [
                {column: _clean_output_value(value) for column, value in zip(table.columns, row)}
                for row in table.rows
            ]
            with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2, allow_nan=False)
                handle.write("\n")
        elif fmt == "parquet":
            tmp = _atomic_target(full, ".parquet")
            _write_parquet_file(table.columns, table.rows, tmp)
        else:
            try:
                from openpyxl import Workbook
                from openpyxl.styles import Alignment, Font, PatternFill
                from openpyxl.utils import get_column_letter
            except ImportError:
                raise StepError("Excel export needs openpyxl. Install it with: pip install openpyxl") from None
            if len(table.columns) > 16384:
                raise StepError("Excel supports at most 16,384 columns. Export as CSV instead.")
            if len(table.rows) > 1048575:
                raise StepError("Excel supports at most 1,048,575 data rows. Export as CSV instead.")
            workbook = Workbook(write_only=False)
            sheet = workbook.active
            sheet.title = "Data"
            sheet.append(list(table.columns))
            header_fill = PatternFill("solid", fgColor="4F46E5")
            header_font = Font(bold=True, color="FFFFFF")
            for cell in sheet[1]:
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(vertical="center")
            sheet.freeze_panes = "A2"
            widths = [min(max(len(str(column)), 10), 40) for column in table.columns]
            for row in table.rows:
                values = [_clean_output_value(value) for value in row]
                sheet.append(values)
                for index, value in enumerate(values[: len(widths)]):
                    size = len(cell_text(value))
                    if size > widths[index] and widths[index] < 40:
                        widths[index] = min(size, 40)
            for index, width in enumerate(widths, start=1):
                sheet.column_dimensions[get_column_letter(index)].width = width
            sheet.auto_filter.ref = sheet.dimensions
            tmp = _atomic_target(full, ".xlsx")
            workbook.save(tmp)
            workbook.close()
        try:
            os.chmod(tmp, 0o644)
        except OSError:
            pass
        os.replace(tmp, full)
        tmp = None
    except StepError:
        raise
    except OSError as exc:
        raise StepError(f"Could not write '{full}': {exc.strerror or exc}") from None
    finally:
        if tmp is not None:
            try:
                tmp.unlink()
            except OSError:
                pass
    return str(full), len(table.rows), fmt
