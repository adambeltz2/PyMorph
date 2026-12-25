"""Database connections for SQLite, DuckDB, and PostgreSQL.

Database load steps only read data. SQLite and DuckDB files are opened in read-only
mode. PostgreSQL queries run in a read-only transaction, one statement at a time.
Database export steps open a write connection only when the workflow runs;
previews never call the write helpers.
"""

from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import time
from datetime import date, datetime, time as time_type
from decimal import Decimal
from pathlib import Path
from typing import Any

from .env_refs import resolve_env_refs
from .sources import resolve_path, unique_headers
from .table import StepError, Table, cell_text

DB_KINDS = ("sqlite", "postgres", "duckdb", "mysql", "sqlserver")
POSTGRES_SSL_MODES = ("prefer", "disable", "require", "verify-ca", "verify-full")
POSTGRES_DEFAULT_PORT = 5432
MYSQL_DEFAULT_PORT = 3306
SQLSERVER_DEFAULT_PORT = 1433
DEFAULT_POSTGRES_HOST = "localhost"
DEFAULT_DB_HOST = "localhost"
CONNECT_TIMEOUT_SECONDS = 8
QUERY_TIMEOUT_MS = 60_000
_SQLITE_DENIED_ACTIONS = {
    action
    for action in (
        getattr(sqlite3, name, None)
        for name in (
            "SQLITE_INSERT", "SQLITE_UPDATE", "SQLITE_DELETE",
            "SQLITE_CREATE_INDEX", "SQLITE_CREATE_TABLE", "SQLITE_CREATE_TEMP_TABLE",
            "SQLITE_CREATE_TEMP_TRIGGER", "SQLITE_CREATE_TEMP_VIEW", "SQLITE_CREATE_TRIGGER",
            "SQLITE_CREATE_VIEW", "SQLITE_CREATE_VTABLE",
            "SQLITE_DROP_INDEX", "SQLITE_DROP_TABLE", "SQLITE_DROP_TEMP_TABLE",
            "SQLITE_DROP_TEMP_TRIGGER", "SQLITE_DROP_TEMP_VIEW", "SQLITE_DROP_TRIGGER",
            "SQLITE_DROP_VIEW", "SQLITE_DROP_VTABLE",
            "SQLITE_ALTER_TABLE", "SQLITE_REINDEX", "SQLITE_ANALYZE", "SQLITE_ATTACH", "SQLITE_DETACH",
        )
    )
    if action is not None
}


def database_kind_label(kind: str) -> str:
    return {
        "sqlite": "SQLite",
        "postgres": "PostgreSQL",
        "duckdb": "DuckDB",
        "mysql": "MySQL",
        "sqlserver": "SQL Server",
    }.get(str(kind or "").lower(), str(kind or "Database"))


def clean_connection(raw: dict[str, Any]) -> dict[str, Any]:
    """Return a readable, consistent connection object for project storage."""
    kind = str(raw.get("kind") or "sqlite").strip().lower()
    name = str(raw.get("name") or "").strip()
    conn_id = str(raw.get("id") or "").strip()
    if kind == "sqlite":
        return {
            "id": conn_id,
            "name": name or "SQLite connection",
            "kind": "sqlite",
            "path": str(raw.get("path") or "").strip(),
        }
    if kind == "duckdb":
        return {
            "id": conn_id,
            "name": name or "DuckDB connection",
            "kind": "duckdb",
            "path": str(raw.get("path") or "").strip(),
        }
    if kind == "postgres":
        try:
            port = int(raw.get("port") or POSTGRES_DEFAULT_PORT)
        except (TypeError, ValueError):
            port = POSTGRES_DEFAULT_PORT
        if not 1 <= port <= 65535:
            port = POSTGRES_DEFAULT_PORT
        ssl_mode = str(raw.get("ssl_mode") or "prefer").strip().lower()
        if ssl_mode not in POSTGRES_SSL_MODES:
            ssl_mode = "prefer"
        password = raw.get("password")
        return {
            "id": conn_id,
            "name": name or "PostgreSQL connection",
            "kind": "postgres",
            "host": str(raw.get("host") or DEFAULT_POSTGRES_HOST).strip() or DEFAULT_POSTGRES_HOST,
            "port": port,
            "database": str(raw.get("database") or "").strip(),
            "user": str(raw.get("user") or "").strip(),
            "password": "" if password is None else str(password),
            "ssl_mode": ssl_mode,
        }
    if kind in ("mysql", "sqlserver"):
        default_port = MYSQL_DEFAULT_PORT if kind == "mysql" else SQLSERVER_DEFAULT_PORT
        try:
            port = int(raw.get("port") or default_port)
        except (TypeError, ValueError):
            port = default_port
        if not 1 <= port <= 65535:
            port = default_port
        password = raw.get("password")
        clean = {
            "id": conn_id,
            "name": name or ("MySQL connection" if kind == "mysql" else "SQL Server connection"),
            "kind": kind,
            "host": str(raw.get("host") or DEFAULT_DB_HOST).strip() or DEFAULT_DB_HOST,
            "port": port,
            "database": str(raw.get("database") or "").strip(),
            "user": str(raw.get("user") or "").strip(),
            "password": "" if password is None else str(password),
        }
        if kind == "sqlserver":
            clean["schema"] = str(raw.get("schema") or "dbo").strip() or "dbo"
            clean["driver"] = str(raw.get("driver") or "").strip()
        return clean
    return {"id": conn_id, "name": name or "Database connection", "kind": kind}


def _port_value(raw: Any) -> int:
    if isinstance(raw, bool):
        raise StepError("Port must be a whole number between 1 and 65535.")
    if isinstance(raw, int):
        port = raw
    else:
        text = str(raw if raw is not None else "").strip()
        if not re.fullmatch(r"\d+", text):
            raise StepError("Port must be a whole number between 1 and 65535.")
        port = int(text)
    if not 1 <= port <= 65535:
        raise StepError("Port must be a whole number between 1 and 65535.")
    return port


def _resolve_password(raw: str, base_dir: str | None = None) -> str:
    try:
        return resolve_env_refs(raw, base_dir=base_dir)
    except ValueError as exc:
        raise StepError(str(exc)) from None


def _normalize_value(value: Any) -> Any:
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
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, (date, time_type)):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return "\\x" + raw.hex()
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)
    return str(value)


def _rows_to_table(raw_columns: list[Any], rows: list[Any]) -> Table:
    headers = unique_headers(raw_columns)
    width = len(headers)
    data_rows: list[list[Any]] = []
    for row in rows:
        values = [_normalize_value(value) for value in list(row)[:width]]
        if len(values) < width:
            values.extend([None] * (width - len(values)))
        data_rows.append(values)
    return Table(headers, data_rows)


def _statement_error_hint(message: str) -> str:
    lower = message.lower()
    if "read-only" in lower or "readonly" in lower:
        return message.rstrip(".") + ". This step only reads data. Use a SELECT query."
    if "multiple commands" in lower or "more than one statement" in lower:
        return "The query has more than one SQL statement. Run one SELECT statement at a time."
    return message


# ---------------------------------------------------------------------------
# SQLite


def _sqlite_file(connection: dict[str, Any], base_dir: str | None) -> Path:
    raw = str(connection.get("path") or "").strip()
    if not raw:
        raise StepError("Choose a SQLite database file in the connection settings.")
    full = Path(resolve_path(raw, base_dir))
    if not full.exists():
        raise StepError(f"SQLite database not found: {full}. Check the path in the connection settings.")
    if full.is_dir():
        raise StepError(f"'{full}' is a folder, not a SQLite database file.")
    return full


def _sqlite_authorizer(action, arg1, arg2, db_name, trigger):
    if action in _SQLITE_DENIED_ACTIONS:
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def _open_sqlite(connection: dict[str, Any], base_dir: str | None) -> sqlite3.Connection:
    full = _sqlite_file(connection, base_dir)
    uri = full.resolve().as_uri() + "?mode=ro"
    try:
        db = sqlite3.connect(uri, uri=True, timeout=CONNECT_TIMEOUT_SECONDS)
        db.execute("PRAGMA query_only = ON")
        # mode=ro and query_only still let ATTACH or VACUUM INTO create files.
        db.set_authorizer(_sqlite_authorizer)
    except sqlite3.Error as exc:
        raise StepError(f"Could not open SQLite database '{full.name}': {exc}") from None
    return db


def _sqlite_quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _sqlite_tables(db: sqlite3.Connection) -> list[dict[str, str]]:
    try:
        rows = db.execute(
            "SELECT name, type FROM sqlite_master "
            "WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%' "
            "ORDER BY name COLLATE NOCASE"
        ).fetchall()
    except sqlite3.Error as exc:
        raise StepError(f"Could not list SQLite tables: {exc}") from None
    return [{"schema": "", "name": str(name), "type": str(kind).lower()} for name, kind in rows]


def _run_sqlite_query(db: sqlite3.Connection, sql: str) -> Table:
    deadline = time.monotonic() + QUERY_TIMEOUT_MS / 1000
    db.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 5000)
    try:
        cursor = db.execute(sql)
        if cursor.description is None:
            raise StepError("The query did not return rows. Use a SELECT query (or WITH ... SELECT).")
        raw_columns = [column[0] for column in cursor.description]
        rows = cursor.fetchall()
    except StepError:
        raise
    except sqlite3.OperationalError as exc:
        message = str(exc)
        if "interrupted" in message.lower():
            raise StepError(f"The query took longer than {QUERY_TIMEOUT_MS // 1000} seconds and was stopped.") from None
        if "not authorized" in message.lower():
            message = "This step only reads data. Use a SELECT query."
        raise StepError(f"SQLite query failed: {message}") from None
    except (sqlite3.Error, sqlite3.Warning) as exc:
        # Python 3.10 raises sqlite3.Warning (not an Error) for more than one statement.
        raise StepError(f"SQLite query failed: {exc}") from None
    finally:
        db.set_progress_handler(None, 0)
    return _rows_to_table(raw_columns, rows)


def _load_sqlite(connection: dict[str, Any], config: dict[str, Any], base_dir: str | None) -> Table:
    mode = str(config.get("mode") or "table").strip().lower()
    db = _open_sqlite(connection, base_dir)
    try:
        if mode == "table":
            table = str(config.get("table") or "").strip()
            if not table:
                raise StepError("Choose a table or view to load.")
            schema = str(config.get("schema") or "").strip()
            if schema:
                sql = f"SELECT * FROM {_sqlite_quote(schema)}.{_sqlite_quote(table)}"
            else:
                sql = f"SELECT * FROM {_sqlite_quote(table)}"
        else:
            sql = str(config.get("query") or "").strip()
            if not sql:
                raise StepError("Enter a SQL query, or switch to Pick a table or view.")
        return _run_sqlite_query(db, sql)
    finally:
        db.close()


def _test_sqlite(connection: dict[str, Any], base_dir: str | None) -> dict[str, Any]:
    full = _sqlite_file(connection, base_dir)
    db = _open_sqlite(connection, base_dir)
    try:
        version = db.execute("SELECT sqlite_version()").fetchone()[0]
        tables = _sqlite_tables(db)
    except sqlite3.Error as exc:
        raise StepError(f"Could not read SQLite database '{full.name}': {exc}") from None
    finally:
        db.close()
    return {
        "ok": True,
        "message": f"Connected to SQLite {version} ({full.name}). {len(tables)} tables and views available.",
        "tables": len(tables),
    }


# ---------------------------------------------------------------------------
# DuckDB


def _require_duckdb():
    try:
        import duckdb  # type: ignore
    except ImportError:
        raise StepError("DuckDB connections need the duckdb package. Install it with: pip install duckdb") from None
    return duckdb


def _duckdb_file(connection: dict[str, Any], base_dir: str | None) -> Path:
    raw = str(connection.get("path") or "").strip()
    if not raw:
        raise StepError("Choose a DuckDB database file in the connection settings.")
    full = Path(resolve_path(raw, base_dir))
    if not full.exists():
        raise StepError(f"DuckDB database not found: {full}. Check the path in the connection settings.")
    if full.is_dir():
        raise StepError(f"'{full}' is a folder, not a DuckDB database file.")
    return full


def _duckdb_quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _open_duckdb(duckdb, full: Path, read_only: bool):
    try:
        return duckdb.connect(str(full), read_only=read_only)
    except duckdb.Error as exc:
        raise StepError(f"Could not open DuckDB database '{full.name}': {exc}") from None


def _duckdb_tables(db, duckdb) -> list[dict[str, str]]:
    try:
        rows = db.execute(
            "SELECT table_schema, table_name, table_type FROM information_schema.tables "
            "WHERE table_schema NOT IN ('information_schema', 'pg_catalog') "
            "ORDER BY table_schema, table_name"
        ).fetchall()
    except duckdb.Error as exc:
        raise StepError(f"Could not list DuckDB tables: {exc}") from None
    tables: list[dict[str, str]] = []
    for schema, name, table_type in rows:
        raw_type = str(table_type or "").upper()
        kind = "view" if "VIEW" in raw_type else "table"
        tables.append({"schema": str(schema), "name": str(name), "type": kind})
    tables.sort(key=lambda item: (item["schema"] != "main", item["schema"].casefold(), item["name"].casefold()))
    return tables


def _ensure_duckdb_select(duckdb, sql: str) -> None:
    if not sql.strip():
        raise StepError("Enter a SQL query, or switch to Pick a table or view.")
    try:
        statements = duckdb.extract_statements(sql)
    except duckdb.Error as exc:
        raise StepError(f"DuckDB query failed: {exc}") from None
    if not statements:
        raise StepError("Enter a SQL query, or switch to Pick a table or view.")
    if len(statements) != 1:
        raise StepError("The query has more than one SQL statement. Run one SELECT statement at a time.")
    if statements[0].type != duckdb.StatementType.SELECT:
        raise StepError(
            "This step only reads data. Use a SELECT query. Write statements, COPY, ATTACH, and EXPORT are not allowed."
        )


def _run_duckdb_query(db, duckdb, sql: str, max_rows: int | None = None) -> tuple[Table, bool]:
    _ensure_duckdb_select(duckdb, sql)
    try:
        cursor = db.execute(sql)
        if cursor.description is None:
            raise StepError("The query did not return rows. Use a SELECT query (or WITH ... SELECT).")
        raw_columns = [column[0] for column in cursor.description]
        if max_rows is None:
            rows = cursor.fetchall()
            truncated = False
        else:
            fetched = cursor.fetchmany(max_rows + 1)
            truncated = len(fetched) > max_rows
            rows = fetched[:max_rows]
    except StepError:
        raise
    except duckdb.Error as exc:
        raise StepError(f"DuckDB query failed: {_statement_error_hint(str(exc))}") from None
    return _rows_to_table(raw_columns, rows), truncated


def _load_duckdb(
    connection: dict[str, Any], config: dict[str, Any], base_dir: str | None, max_rows: int | None = None
) -> tuple[Table, bool]:
    duckdb = _require_duckdb()
    full = _duckdb_file(connection, base_dir)
    mode = str(config.get("mode") or "table").strip().lower()
    db = _open_duckdb(duckdb, full, True)
    try:
        if base_dir:
            # Let read_parquet/read_csv style queries use paths relative to the project folder.
            db.execute("SET file_search_path = ?", [os.path.abspath(base_dir)])
        if mode == "table":
            table = str(config.get("table") or "").strip()
            if not table:
                raise StepError("Choose a table or view to load.")
            schema = str(config.get("schema") or "").strip()
            if schema:
                sql = f"SELECT * FROM {_duckdb_quote(schema)}.{_duckdb_quote(table)}"
            else:
                sql = f"SELECT * FROM {_duckdb_quote(table)}"
        else:
            sql = str(config.get("query") or "").strip()
        return _run_duckdb_query(db, duckdb, sql, max_rows)
    finally:
        db.close()


def _test_duckdb(connection: dict[str, Any], base_dir: str | None) -> dict[str, Any]:
    duckdb = _require_duckdb()
    full = _duckdb_file(connection, base_dir)
    db = _open_duckdb(duckdb, full, True)
    try:
        version = db.execute("SELECT version()").fetchone()[0]
        tables = _duckdb_tables(db, duckdb)
    except duckdb.Error as exc:
        raise StepError(f"Could not read DuckDB database '{full.name}': {exc}") from None
    finally:
        db.close()
    return {
        "ok": True,
        "message": f"Connected to DuckDB {version} ({full.name}). {len(tables)} tables and views available.",
        "tables": len(tables),
    }


# ---------------------------------------------------------------------------
# PostgreSQL


def _require_psycopg():
    try:
        import psycopg  # type: ignore
    except ImportError:
        raise StepError(
            'PostgreSQL connections need the psycopg package. Install it with: pip install "psycopg[binary]"'
        ) from None
    return psycopg


def _postgres_params(connection: dict[str, Any], base_dir: str | None = None) -> dict[str, Any]:
    host = str(connection.get("host") or "").strip() or DEFAULT_POSTGRES_HOST
    port = _port_value(connection.get("port") if connection.get("port") not in (None, "") else POSTGRES_DEFAULT_PORT)
    database = str(connection.get("database") or "").strip()
    if not database:
        raise StepError("Enter a PostgreSQL database name in the connection settings.")
    user = str(connection.get("user") or "").strip()
    if not user:
        raise StepError("Enter a PostgreSQL user name in the connection settings.")
    ssl_mode = str(connection.get("ssl_mode") or "prefer").strip().lower()
    if ssl_mode not in POSTGRES_SSL_MODES:
        raise StepError("SSL mode must be prefer, disable, require, verify-ca, or verify-full.")
    password = _resolve_password(str(connection.get("password") or ""), base_dir)
    params: dict[str, Any] = {
        "host": host,
        "port": port,
        "dbname": database,
        "user": user,
        "sslmode": ssl_mode,
        "connect_timeout": CONNECT_TIMEOUT_SECONDS,
        "application_name": "PyMorph Studio",
    }
    if password != "":
        params["password"] = password
    return params


def _pg_message(exc: BaseException) -> str:
    message = " ".join(str(exc).split())
    if not message:
        message = type(exc).__name__
    return message[:800]


def _pg_open_connection(pg, connection: dict[str, Any], base_dir: str | None = None) -> tuple[Any, dict[str, Any]]:
    params = _postgres_params(connection, base_dir)
    try:
        pgconn = pg.connect(**params)
    except pg.Error as exc:
        raise StepError(
            f"Could not connect to PostgreSQL at {params['host']}:{params['port']}: {_pg_message(exc)}"
        ) from None
    return pgconn, params


def _connect_postgres(pg, connection: dict[str, Any], base_dir: str | None = None):
    pgconn, _params = _pg_open_connection(pg, connection, base_dir)
    try:
        pgconn.autocommit = True
        # Make every transaction in this session read-only, not only the next one.
        pgconn.execute("SET default_transaction_read_only = on")
    except pg.Error as exc:
        try:
            pgconn.close()
        except Exception:
            pass
        raise StepError(f"Could not prepare the PostgreSQL session: {_pg_message(exc)}") from None
    return pgconn


def _connect_postgres_write(pg, connection: dict[str, Any], base_dir: str | None = None):
    pgconn, _params = _pg_open_connection(pg, connection, base_dir)
    pgconn.autocommit = True
    return pgconn


def _pg_tables(pgconn) -> list[dict[str, str]]:
    rows = pgconn.execute(
        """
        SELECT table_schema, table_name, table_type
        FROM information_schema.tables
        WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
        UNION ALL
        SELECT schemaname, matviewname, 'MATERIALIZED VIEW'
        FROM pg_catalog.pg_matviews
        WHERE schemaname NOT IN ('pg_catalog', 'information_schema')
        """
    ).fetchall()
    tables: list[dict[str, str]] = []
    for schema, name, table_type in rows:
        raw_type = str(table_type or "").upper()
        if raw_type == "BASE TABLE":
            kind = "table"
        elif raw_type == "MATERIALIZED VIEW":
            kind = "materialized view"
        else:
            kind = "view"
        tables.append({"schema": str(schema), "name": str(name), "type": kind})
    tables.sort(key=lambda item: (item["schema"] != "public", item["schema"].casefold(), item["name"].casefold()))
    return tables


def _load_postgres(connection: dict[str, Any], config: dict[str, Any], base_dir: str | None) -> Table:
    pg = _require_psycopg()
    pgconn = _connect_postgres(pg, connection, base_dir)
    mode = str(config.get("mode") or "table").strip().lower()
    try:
        with pgconn.transaction():
            pgconn.execute("SET TRANSACTION READ ONLY")
            pgconn.execute(f"SET LOCAL statement_timeout = {QUERY_TIMEOUT_MS}")
            if mode == "table":
                table = str(config.get("table") or "").strip()
                if not table:
                    raise StepError("Choose a table or view to load.")
                schema = str(config.get("schema") or "").strip()
                from psycopg import sql as pgsql  # type: ignore

                identifier = pgsql.Identifier(schema, table) if schema else pgsql.Identifier(table)
                statement = pgsql.SQL("SELECT * FROM {}").format(identifier).as_string(pgconn)
            else:
                statement = str(config.get("query") or "").strip()
                if not statement:
                    raise StepError("Enter a SQL query, or switch to Pick a table or view.")
            cursor = pgconn.cursor()
            # prepare=True uses the extended query protocol, which allows one statement only.
            cursor.execute(statement, prepare=True)
            if cursor.description is None:
                raise StepError("The query did not return rows. Use a SELECT query (or WITH ... SELECT).")
            raw_columns = [getattr(column, "name", None) or column[0] for column in cursor.description]
            rows = cursor.fetchall()
    except StepError:
        raise
    except pg.Error as exc:
        raise StepError(f"PostgreSQL query failed: {_statement_error_hint(_pg_message(exc))}") from None
    finally:
        pgconn.close()
    return _rows_to_table(raw_columns, rows)


def _test_postgres(connection: dict[str, Any], base_dir: str | None) -> dict[str, Any]:
    pg = _require_psycopg()
    params = _postgres_params(connection, base_dir)
    pgconn = _connect_postgres(pg, connection, base_dir)
    try:
        version = pgconn.execute("SELECT current_setting('server_version')").fetchone()[0]
        tables = _pg_tables(pgconn)
    except pg.Error as exc:
        raise StepError(f"Could not read PostgreSQL database: {_pg_message(exc)}") from None
    finally:
        pgconn.close()
    return {
        "ok": True,
        "message": (
            f"Connected to PostgreSQL {version} (database '{params['dbname']}' at {params['host']}:{params['port']}). "
            f"{len(tables)} tables and views available."
        ),
        "tables": len(tables),
    }


# ---------------------------------------------------------------------------
# MySQL and SQL Server (optional drivers)


def _require_mysql():
    try:
        import pymysql  # type: ignore
    except ImportError:
        raise StepError(
            "Unsupported database type 'mysql' without its driver. MySQL connections need the 'pymysql' package. "
            "Run: python -m pip install pymysql"
        ) from None
    return pymysql


def _require_pyodbc():
    try:
        import pyodbc  # type: ignore
    except ImportError:
        raise StepError(
            "Unsupported database type 'sqlserver' without its driver. SQL Server connections need the 'pyodbc' package. "
            "Run: python -m pip install pyodbc"
        ) from None
    return pyodbc


def _mysql_quote(identifier: str) -> str:
    return "`" + identifier.replace("`", "``") + "`"


def _sqlserver_quote(identifier: str) -> str:
    return "[" + identifier.replace("]", "]]") + "]"


def _server_connection_params(connection: dict[str, Any], kind: str, base_dir: str | None) -> dict[str, Any]:
    label = "MySQL" if kind == "mysql" else "SQL Server"
    default_port = MYSQL_DEFAULT_PORT if kind == "mysql" else SQLSERVER_DEFAULT_PORT
    host = str(connection.get("host") or "").strip() or DEFAULT_DB_HOST
    port = _port_value(connection.get("port") if connection.get("port") not in (None, "") else default_port)
    database = str(connection.get("database") or "").strip()
    if not database:
        raise StepError(f"Enter a {label} database name in the connection settings.")
    user = str(connection.get("user") or "").strip()
    if not user:
        raise StepError(f"Enter a {label} user name in the connection settings.")
    password = _resolve_password(str(connection.get("password") or ""), base_dir)
    return {"host": host, "port": port, "database": database, "user": user, "password": password}


def _mysql_connect(connection: dict[str, Any], base_dir: str | None):
    pymysql = _require_mysql()
    params = _server_connection_params(connection, "mysql", base_dir)
    try:
        db = pymysql.connect(
            host=params["host"],
            port=params["port"],
            user=params["user"],
            password=params["password"],
            database=params["database"],
            connect_timeout=CONNECT_TIMEOUT_SECONDS,
            charset="utf8mb4",
            autocommit=False,
        )
    except Exception as exc:
        raise StepError(
            f"Could not connect to MySQL at {params['host']}:{params['port']}: {_pg_message(exc)}"
        ) from None
    return db, params


def _mysql_columns(cursor: Any) -> list[Any]:
    description = cursor.description
    if description is None:
        raise StepError("The query did not return rows. Use a SELECT query (or WITH ... SELECT).")
    columns: list[Any] = []
    for column in description:
        name = getattr(column, "name", None)
        if name is None and isinstance(column, (tuple, list)) and column:
            name = column[0]
        columns.append(name)
    return columns


def _mysql_tables(db: Any, database: str) -> list[dict[str, str]]:
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT TABLE_SCHEMA, TABLE_NAME, TABLE_TYPE FROM information_schema.tables "
            "WHERE table_schema = %s ORDER BY TABLE_NAME",
            (database,),
        )
        rows = cursor.fetchall()
    except Exception as exc:
        raise StepError(f"Could not list MySQL tables: {exc}") from None
    finally:
        try:
            cursor.close()
        except Exception:
            pass
    tables: list[dict[str, str]] = []
    for schema, name, table_type in rows:
        kind = "view" if "VIEW" in str(table_type or "").upper() else "table"
        tables.append({"schema": str(schema or database), "name": str(name), "type": kind})
    tables.sort(key=lambda item: (item["schema"].casefold(), item["name"].casefold()))
    return tables


def _load_mysql(connection: dict[str, Any], config: dict[str, Any], base_dir: str | None) -> Table:
    db = None
    cursor = None
    try:
        db, params = _mysql_connect(connection, base_dir)
        cursor = db.cursor()
        mode = str(config.get("mode") or "table").strip().lower()
        if mode == "table":
            table = str(config.get("table") or "").strip()
            if not table:
                raise StepError("Choose a table or view to load.")
            schema = str(config.get("schema") or "").strip() or params["database"]
            sql = f"SELECT * FROM {_mysql_quote(schema)}.{_mysql_quote(table)}"
        else:
            sql = str(config.get("query") or "").strip()
            if not sql:
                raise StepError("Enter a SQL query, or switch to Pick a table or view.")
        cursor.execute("START TRANSACTION READ ONLY")
        cursor.execute(sql)
        columns = _mysql_columns(cursor)
        rows = cursor.fetchall()
        return _rows_to_table(columns, rows)
    except StepError:
        raise
    except Exception as exc:
        raise StepError(f"MySQL query failed: {_statement_error_hint(_pg_message(exc))}") from None
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if db is not None:
            try:
                db.rollback()
            except Exception:
                pass
            try:
                db.close()
            except Exception:
                pass


def _test_mysql(connection: dict[str, Any], base_dir: str | None) -> dict[str, Any]:
    db = None
    cursor = None
    try:
        db, params = _mysql_connect(connection, base_dir)
        cursor = db.cursor()
        cursor.execute("SELECT VERSION()")
        row = cursor.fetchone()
        version = row[0] if row else "unknown"
        cursor.close()
        cursor = None
        tables = _mysql_tables(db, params["database"])
    except StepError:
        raise
    except Exception as exc:
        raise StepError(f"Could not read MySQL database: {_pg_message(exc)}") from None
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if db is not None:
            try:
                db.close()
            except Exception:
                pass
    return {
        "ok": True,
        "message": (
            f"Connected to MySQL {version} (database '{params['database']}' at {params['host']}:{params['port']}). "
            f"{len(tables)} tables and views available."
        ),
        "tables": len(tables),
    }


def _sqlserver_driver(pyodbc: Any, connection: dict[str, Any]) -> str:
    chosen = str(connection.get("driver") or "").strip()
    if chosen:
        return chosen
    try:
        drivers = [str(item) for item in pyodbc.drivers()]
    except Exception:
        drivers = []
    for item in drivers:
        if "sql server" in item.lower():
            return item
    return "ODBC Driver 18 for SQL Server"


def _sqlserver_connect(connection: dict[str, Any], base_dir: str | None):
    pyodbc = _require_pyodbc()
    params = _server_connection_params(connection, "sqlserver", base_dir)
    driver = _sqlserver_driver(pyodbc, connection)
    conn_str = (
        f"DRIVER={{{driver}}};SERVER={params['host']},{params['port']};DATABASE={params['database']};"
        f"UID={params['user']};PWD={params['password']};TrustServerCertificate=yes"
    )
    try:
        db = pyodbc.connect(conn_str, timeout=CONNECT_TIMEOUT_SECONDS)
    except Exception as exc:
        raise StepError(
            f"Could not connect to SQL Server at {params['host']}:{params['port']}: {_pg_message(exc)}"
        ) from None
    return db, params


def _sqlserver_tables(db: Any) -> list[dict[str, str]]:
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT TABLE_SCHEMA, TABLE_NAME, TABLE_TYPE FROM INFORMATION_SCHEMA.TABLES "
            "ORDER BY TABLE_SCHEMA, TABLE_NAME"
        )
        rows = cursor.fetchall()
    except Exception as exc:
        raise StepError(f"Could not list SQL Server tables: {exc}") from None
    finally:
        try:
            cursor.close()
        except Exception:
            pass
    tables: list[dict[str, str]] = []
    for schema, name, table_type in rows:
        raw_type = str(table_type or "").upper()
        kind = "table" if "BASE TABLE" in raw_type else "view"
        tables.append({"schema": str(schema), "name": str(name), "type": kind})
    tables.sort(key=lambda item: (item["schema"] != "dbo", item["schema"].casefold(), item["name"].casefold()))
    return tables


def _load_sqlserver(connection: dict[str, Any], config: dict[str, Any], base_dir: str | None) -> Table:
    db = None
    cursor = None
    try:
        db, params = _sqlserver_connect(connection, base_dir)
        cursor = db.cursor()
        mode = str(config.get("mode") or "table").strip().lower()
        if mode == "table":
            table = str(config.get("table") or "").strip()
            if not table:
                raise StepError("Choose a table or view to load.")
            schema = str(config.get("schema") or connection.get("schema") or "dbo").strip() or "dbo"
            sql = f"SELECT * FROM {_sqlserver_quote(schema)}.{_sqlserver_quote(table)}"
        else:
            sql = str(config.get("query") or "").strip()
            if not sql:
                raise StepError("Enter a SQL query, or switch to Pick a table or view.")
        cursor.execute(sql)
        columns = _mysql_columns(cursor)
        rows = cursor.fetchall()
        return _rows_to_table(columns, rows)
    except StepError:
        raise
    except Exception as exc:
        raise StepError(f"SQL Server query failed: {_statement_error_hint(_pg_message(exc))}") from None
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if db is not None:
            try:
                db.close()
            except Exception:
                pass


def _test_sqlserver(connection: dict[str, Any], base_dir: str | None) -> dict[str, Any]:
    db = None
    cursor = None
    try:
        db, params = _sqlserver_connect(connection, base_dir)
        cursor = db.cursor()
        cursor.execute("SELECT @@VERSION")
        cursor.fetchone()
        cursor.close()
        cursor = None
        tables = _sqlserver_tables(db)
    except StepError:
        raise
    except Exception as exc:
        raise StepError(f"Could not read SQL Server database: {_pg_message(exc)}") from None
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if db is not None:
            try:
                db.close()
            except Exception:
                pass
    return {
        "ok": True,
        "message": (
            f"Connected to SQL Server ({params['database']} at {params['host']}:{params['port']}). "
            f"{len(tables)} tables and views available."
        ),
        "tables": len(tables),
    }


# ---------------------------------------------------------------------------
# Writing workflow results to a database table


def _connection_kind(connection: Any) -> str:
    if not isinstance(connection, dict):
        raise StepError("The connection is not valid.")
    kind = str(connection.get("kind") or "").strip().lower()
    if kind not in DB_KINDS:
        raise StepError(
            f"Unsupported database type '{kind or 'unknown'}'. Use SQLite, PostgreSQL, DuckDB, MySQL, or SQL Server."
        )
    return kind


def _infer_column_kind(values: list[Any]) -> str:
    non_null = [value for value in values if value is not None]
    if not non_null:
        return "text"
    if all(isinstance(value, bool) for value in non_null):
        return "boolean"
    if all(isinstance(value, int) and not isinstance(value, bool) for value in non_null):
        return "integer"
    if all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in non_null):
        return "number"
    return "text"


def _export_target(config: dict[str, Any], kind: str) -> tuple[str, str, str]:
    mode = str(config.get("mode") or "replace").strip().lower()
    if mode not in ("replace", "append", "upsert"):
        raise StepError("Choose Replace table or Append rows, or choose Update or insert rows, for the database export.")
    table_name = str(config.get("table") or "").strip()
    if not table_name:
        raise StepError("Enter a table name for the database export.")
    if "\x00" in table_name:
        raise StepError("Table names cannot contain a null character.")
    schema = str(config.get("schema") or "").strip() if kind in ("postgres", "duckdb", "mysql", "sqlserver") else ""
    if "\x00" in schema:
        raise StepError("Schema names cannot contain a null character.")
    return schema, table_name, mode


def _qualified_name(schema: str, table_name: str) -> str:
    return f"{schema}.{table_name}" if schema else table_name


def _write_text_value(value: Any) -> str | None:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return cell_text(value)


def _write_number_value(value: Any) -> float | None:
    number = float(value)
    return number if math.isfinite(number) else None


def _prepare_export(table: Table, dialect: str) -> tuple[list[dict[str, Any]], list[list[Any]]]:
    if not table.columns:
        raise StepError("The table has no columns to export.")
    type_maps = {
        "sqlite": {"boolean": "INTEGER", "integer": "INTEGER", "number": "REAL", "text": "TEXT"},
        "postgres": {"boolean": "BOOLEAN", "integer": "BIGINT", "number": "DOUBLE PRECISION", "text": "TEXT"},
        "duckdb": {"boolean": "BOOLEAN", "integer": "BIGINT", "number": "DOUBLE", "text": "VARCHAR"},
        "mysql": {"boolean": "TINYINT(1)", "integer": "BIGINT", "number": "DOUBLE", "text": "LONGTEXT"},
        "sqlserver": {"boolean": "BIT", "integer": "BIGINT", "number": "FLOAT", "text": "NVARCHAR(MAX)"},
    }
    type_map = type_maps[dialect]
    specs: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw_name in enumerate(table.columns):
        name = str(raw_name)
        if name == "":
            raise StepError(f"Column {index + 1} has no name. Give it a name before exporting.")
        if "\x00" in name:
            raise StepError("Column names cannot contain a null character.")
        if name in seen:
            raise StepError(f"Two columns are named '{name}'. Rename one before exporting.")
        seen.add(name)
        raw_values = [row[index] for row in table.rows]
        kind = _infer_column_kind(raw_values)
        if kind == "boolean":
            values = [None if value is None else (int(bool(value)) if dialect in ("sqlite", "mysql", "sqlserver") else bool(value)) for value in raw_values]
        elif kind == "integer":
            values = [None if value is None else int(value) for value in raw_values]
        elif kind == "number":
            values = [None if value is None else _write_number_value(value) for value in raw_values]
        else:
            values = [None if value is None else _write_text_value(value) for value in raw_values]
        specs.append({"name": name, "sql_type": type_map[kind], "values": values})
    data_rows = [[spec["values"][row_index] for spec in specs] for row_index in range(len(table.rows))]
    return specs, data_rows


def _rollback_sqlite(db: sqlite3.Connection | None) -> None:
    if db is None:
        return
    try:
        if db.in_transaction:
            db.execute("ROLLBACK")
    except sqlite3.Error:
        pass


def append_skip_settings(table: Table, config: dict[str, Any]) -> tuple[bool, list[str]]:
    """Validate the 'skip existing rows' append option. Returns (enabled, key columns)."""
    skip = bool(config.get("skip_existing", False))
    if not skip:
        return False, []
    mode = str(config.get("mode") or "replace").strip().lower()
    if mode != "append":
        raise StepError("Skip rows that already exist can be used only with Append rows.")
    raw = config.get("key_columns")
    if isinstance(raw, str):
        raw_keys = [part.strip() for part in raw.split(",") if part.strip()]
    elif isinstance(raw, (list, tuple)):
        raw_keys = [str(part).strip() for part in raw if part is not None and str(part).strip()]
    else:
        raw_keys = []
    keys: list[str] = []
    for key in raw_keys:
        if key not in table.columns:
            shown = ", ".join(f"'{name}'" for name in table.columns[:10])
            more = f" and {len(table.columns) - 10} more" if len(table.columns) > 10 else ""
            raise StepError(
                f"Key column '{key}' was not found in the current data. Available columns: {shown}{more}."
            )
        if key not in keys:
            keys.append(key)
    if not keys:
        raise StepError("Choose at least one key column, or turn off Skip rows that already exist.")
    return True, keys


def _column_list(raw: Any) -> list[str]:
    if isinstance(raw, str):
        parts = [part.strip() for part in raw.split(",")]
    elif isinstance(raw, (list, tuple)):
        parts = [str(part).strip() for part in raw if part is not None]
    else:
        parts = []
    result: list[str] = []
    for part in parts:
        if part and part not in result:
            result.append(part)
    return result


def _available_columns(table: Table) -> str:
    shown = ", ".join(f"'{name}'" for name in table.columns[:10])
    more = f" and {len(table.columns) - 10} more" if len(table.columns) > 10 else ""
    return f"{shown}{more}"


def upsert_settings(table: Table, config: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Validate the Update or insert rows option. Returns (key columns, update columns)."""
    mode = str(config.get("mode") or "replace").strip().lower()
    if mode != "upsert":
        raise StepError("Key columns and update columns can be used only with Update or insert rows.")
    available = _available_columns(table)
    key_columns = _column_list(config.get("key_columns"))
    for key in key_columns:
        if key not in table.columns:
            raise StepError(f"Key column '{key}' was not found in the current data. Available columns: {available}.")
    if not key_columns:
        raise StepError("Choose at least one key column for Update or insert rows.")
    update_columns = _column_list(config.get("update_columns"))
    if not update_columns:
        update_columns = [str(name) for name in table.columns if str(name) not in key_columns]
    for column in update_columns:
        if column not in table.columns:
            raise StepError(f"Update column '{column}' was not found in the current data. Available columns: {available}.")
        if column in key_columns:
            raise StepError(f"Key column '{column}' cannot be an update column. Remove it from Update columns.")
    return key_columns, update_columns


def _check_upsert_target(
    table_name: str,
    existing: set[str] | list[str],
    specs: list[dict[str, Any]],
    key_columns: list[str],
    *,
    ignore_case: bool,
) -> None:
    names = {str(name).casefold() for name in existing} if ignore_case else {str(name) for name in existing}

    def has(name: str) -> bool:
        return (name.casefold() if ignore_case else name) in names

    missing_keys = [name for name in key_columns if not has(name)]
    if missing_keys:
        label = "column" if len(missing_keys) == 1 else "columns"
        raise StepError(
            f"Table '{table_name}' is missing key {label}: {', '.join(missing_keys)}. "
            "Use Replace table to create it with these columns."
        )
    missing = [spec["name"] for spec in specs if not has(spec["name"])]
    if missing:
        raise StepError(
            f"Table '{table_name}' does not have these columns: {', '.join(missing)}. Add them, or use Replace table."
        )


def _upsert_sql(
    target_sql: str,
    quote: Any,
    placeholder: str,
    key_columns: list[str],
    update_columns: list[str],
    specs: list[dict[str, Any]],
    insert_sql: str | None = None,
) -> tuple[str, str | None, str]:
    """Build the SELECT, UPDATE, and INSERT statements for row-by-row upsert."""
    key_where = " AND ".join(f"{quote(name)} = {placeholder}" for name in key_columns)
    select_sql = f"SELECT 1 FROM {target_sql} WHERE {key_where}"
    update_sql: str | None = None
    if update_columns:
        set_sql = ", ".join(f"{quote(name)} = {placeholder}" for name in update_columns)
        update_sql = f"UPDATE {target_sql} SET {set_sql} WHERE {key_where}"
    if insert_sql is None:
        column_names = ", ".join(quote(spec["name"]) for spec in specs)
        placeholders = ", ".join(placeholder for _ in specs)
        insert_sql = f"INSERT INTO {target_sql} ({column_names}) VALUES ({placeholders})"
    return select_sql, update_sql, insert_sql


def _upsert_rows(
    cursor: Any,
    table: Table,
    data_rows: list[list[Any]],
    key_columns: list[str],
    update_columns: list[str],
    select_sql: str,
    update_sql: str | None,
    insert_sql: str,
) -> int:
    """Select each row by key, then update when found or insert when missing. Returns rows written.

    Rows written counts inserted rows plus updated rows. A matched row with no
    update columns counts as 0 because nothing changes.
    """
    key_indexes = [table.columns.index(name) for name in key_columns]
    update_indexes = [table.columns.index(name) for name in update_columns]
    written = 0
    for data_row in data_rows:
        key_values = tuple(data_row[index] for index in key_indexes)
        result = cursor.execute(select_sql, key_values)
        fetched = result.fetchone() if result is not None and hasattr(result, "fetchone") else cursor.fetchone()
        if fetched is not None:
            if update_sql is not None:
                update_values = tuple(data_row[index] for index in update_indexes)
                cursor.execute(update_sql, update_values + key_values)
                written += 1
        else:
            cursor.execute(insert_sql, tuple(data_row))
            written += 1
    return written


def _key_part(value: Any) -> tuple[Any, ...]:
    if value is None:
        return ("none",)
    if isinstance(value, bool):
        return ("bool", value)
    if isinstance(value, (int, float)):
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError):
            return ("str", cell_text(value))
        if math.isfinite(number):
            return ("num", number)
        return ("str", cell_text(value))
    if isinstance(value, str):
        return ("str", value)
    return ("str", cell_text(value))


def _filter_new_rows(
    table: Table, key_columns: list[str], existing_rows: list[Any], data_rows: list[list[Any]]
) -> list[list[Any]]:
    """Drop rows whose key already exists (or already appeared earlier in this batch)."""
    indexes = [table.columns.index(name) for name in key_columns]
    seen: set[tuple[Any, ...]] = set()
    for row in existing_rows:
        values = list(row)[: len(key_columns)]
        while len(values) < len(key_columns):
            values.append(None)
        seen.add(tuple(_key_part(_normalize_value(value)) for value in values))
    kept: list[list[Any]] = []
    for table_row, data_row in zip(table.rows, data_rows):
        key = tuple(_key_part(table_row[index]) for index in indexes)
        if key in seen:
            continue
        seen.add(key)
        kept.append(data_row)
    return kept


def _write_sqlite_database(table: Table, connection: dict[str, Any], config: dict[str, Any], base_dir: str | None) -> tuple[str, int]:
    full = _sqlite_file(connection, base_dir)
    _, table_name, mode = _export_target(config, "sqlite")
    skip, key_columns = append_skip_settings(table, config)
    upsert_keys, upsert_updates = upsert_settings(table, config) if mode == "upsert" else ([], [])
    specs, data_rows = _prepare_export(table, "sqlite")
    quoted_table = _sqlite_quote(table_name)
    column_names = ", ".join(_sqlite_quote(spec["name"]) for spec in specs)
    placeholders = ", ".join("?" for _ in specs)
    insert_sql = f"INSERT INTO {quoted_table} ({column_names}) VALUES ({placeholders})"
    definitions = ", ".join(f"{_sqlite_quote(spec['name'])} {spec['sql_type']}" for spec in specs)
    db: sqlite3.Connection | None = None
    written = 0
    try:
        db = sqlite3.connect(str(full), timeout=CONNECT_TIMEOUT_SECONDS, isolation_level=None)
        db.execute("BEGIN IMMEDIATE")
        if mode == "replace":
            db.execute(f"DROP TABLE IF EXISTS {quoted_table}")
            db.execute(f"CREATE TABLE {quoted_table} ({definitions})")
            written = len(data_rows)
        elif mode == "upsert":
            existing = {str(row[1]).casefold() for row in db.execute(f"PRAGMA table_info({quoted_table})").fetchall()}
            if not existing:
                db.execute(f"CREATE TABLE {quoted_table} ({definitions})")
                if data_rows:
                    db.executemany(insert_sql, data_rows)
                written = len(data_rows)
            else:
                _check_upsert_target(table_name, existing, specs, upsert_keys, ignore_case=True)
                select_sql, update_sql, upsert_insert_sql = _upsert_sql(
                    quoted_table, _sqlite_quote, "?", upsert_keys, upsert_updates, specs, insert_sql=insert_sql
                )
                written = _upsert_rows(
                    db, table, data_rows, upsert_keys, upsert_updates, select_sql, update_sql, upsert_insert_sql
                )
        else:
            existing = {str(row[1]).casefold() for row in db.execute(f"PRAGMA table_info({quoted_table})").fetchall()}
            if not existing:
                raise StepError(f"Table '{table_name}' was not found in the SQLite database. Use Replace table to create it.")
            missing = [spec["name"] for spec in specs if spec["name"].casefold() not in existing]
            if missing:
                raise StepError(
                    f"Table '{table_name}' does not have these columns: {', '.join(missing)}. Add them, or use Replace table."
                )
            if skip:
                key_sql = ", ".join(_sqlite_quote(name) for name in key_columns)
                existing_keys = db.execute(f"SELECT DISTINCT {key_sql} FROM {quoted_table}").fetchall()
                data_rows = _filter_new_rows(table, key_columns, existing_keys, data_rows)
            written = len(data_rows)
        if mode != "upsert" and data_rows:
            db.executemany(insert_sql, data_rows)
        db.execute("COMMIT")
    except StepError:
        _rollback_sqlite(db)
        raise
    except sqlite3.Error as exc:
        _rollback_sqlite(db)
        raise StepError(f"Could not write SQLite table '{table_name}' in '{full.name}': {exc}") from None
    finally:
        if db is not None:
            db.close()
    return _qualified_name("", table_name), written


def _rollback_duckdb(db: Any) -> None:
    if db is None:
        return
    try:
        db.execute("ROLLBACK")
    except Exception:
        pass


def _write_duckdb_database(table: Table, connection: dict[str, Any], config: dict[str, Any], base_dir: str | None) -> tuple[str, int]:
    duckdb = _require_duckdb()
    full = _duckdb_file(connection, base_dir)
    schema, table_name, mode = _export_target(config, "duckdb")
    skip, key_columns = append_skip_settings(table, config)
    upsert_keys, upsert_updates = upsert_settings(table, config) if mode == "upsert" else ([], [])
    specs, data_rows = _prepare_export(table, "duckdb")
    qualified = _qualified_name(schema, table_name)
    quoted_table = _duckdb_quote(table_name)
    target_sql = f"{_duckdb_quote(schema)}.{quoted_table}" if schema else quoted_table
    effective_schema = schema or "main"
    column_names = ", ".join(_duckdb_quote(spec["name"]) for spec in specs)
    placeholders = ", ".join("?" for _ in specs)
    insert_sql = f"INSERT INTO {target_sql} ({column_names}) VALUES ({placeholders})"
    definitions = ", ".join(f"{_duckdb_quote(spec['name'])} {spec['sql_type']}" for spec in specs)
    db = None
    written = 0
    try:
        db = _open_duckdb(duckdb, full, False)
        db.execute("BEGIN TRANSACTION")
        if mode == "replace":
            db.execute(f"DROP TABLE IF EXISTS {target_sql}")
            db.execute(f"CREATE TABLE {target_sql} ({definitions})")
            written = len(data_rows)
        elif mode == "upsert":
            existing_rows = db.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_schema = ? AND table_name = ?",
                [effective_schema, table_name],
            ).fetchall()
            existing = {str(row[0]).casefold() for row in existing_rows}
            if not existing:
                db.execute(f"CREATE TABLE {target_sql} ({definitions})")
                if data_rows:
                    db.executemany(insert_sql, data_rows)
                written = len(data_rows)
            else:
                _check_upsert_target(table_name, existing, specs, upsert_keys, ignore_case=True)
                select_sql, update_sql, upsert_insert_sql = _upsert_sql(
                    target_sql, _duckdb_quote, "?", upsert_keys, upsert_updates, specs, insert_sql=insert_sql
                )
                written = _upsert_rows(
                    db, table, data_rows, upsert_keys, upsert_updates, select_sql, update_sql, upsert_insert_sql
                )
        else:
            existing_rows = db.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_schema = ? AND table_name = ?",
                [effective_schema, table_name],
            ).fetchall()
            existing = {str(row[0]).casefold() for row in existing_rows}
            if not existing:
                raise StepError(
                    f"Table '{table_name}' was not found in the DuckDB database. Use Replace table to create it."
                )
            missing = [spec["name"] for spec in specs if spec["name"].casefold() not in existing]
            if missing:
                raise StepError(
                    f"Table '{table_name}' does not have these columns: {', '.join(missing)}. Add them, or use Replace table."
                )
            if skip:
                key_sql = ", ".join(_duckdb_quote(name) for name in key_columns)
                existing_keys = db.execute(f"SELECT DISTINCT {key_sql} FROM {target_sql}").fetchall()
                data_rows = _filter_new_rows(table, key_columns, existing_keys, data_rows)
            written = len(data_rows)
        if mode != "upsert" and data_rows:
            db.executemany(insert_sql, data_rows)
        db.execute("COMMIT")
    except StepError:
        _rollback_duckdb(db)
        raise
    except duckdb.Error as exc:
        _rollback_duckdb(db)
        raise StepError(f"Could not write DuckDB table '{qualified or table_name}' in '{full.name}': {exc}") from None
    finally:
        if db is not None:
            db.close()
    return qualified, written


def _write_postgres_database(table: Table, connection: dict[str, Any], config: dict[str, Any], base_dir: str | None) -> tuple[str, int]:
    pg = _require_psycopg()
    schema, table_name, mode = _export_target(config, "postgres")
    skip, key_columns = append_skip_settings(table, config)
    upsert_keys, upsert_updates = upsert_settings(table, config) if mode == "upsert" else ([], [])
    specs, data_rows = _prepare_export(table, "postgres")
    qualified = _qualified_name(schema, table_name)
    from psycopg import sql as pgsql  # type: ignore

    target_identifier = pgsql.Identifier(schema, table_name) if schema else pgsql.Identifier(table_name)
    column_names = pgsql.SQL(", ").join(pgsql.Identifier(spec["name"]) for spec in specs)
    placeholders = pgsql.SQL(", ").join(pgsql.Placeholder() for _ in specs)
    insert_statement = pgsql.SQL("INSERT INTO {} ({}) VALUES ({})").format(target_identifier, column_names, placeholders)
    definitions = pgsql.SQL(", ").join(
        pgsql.SQL("{} {}").format(pgsql.Identifier(spec["name"]), pgsql.SQL(spec["sql_type"])) for spec in specs
    )
    create_statement = pgsql.SQL("CREATE TABLE {} ({})").format(target_identifier, definitions)
    pgconn = _connect_postgres_write(pg, connection, base_dir)
    written = 0
    try:
        with pgconn.transaction():
            if mode == "replace":
                pgconn.execute(pgsql.SQL("DROP TABLE IF EXISTS {}").format(target_identifier))
                pgconn.execute(create_statement)
                written = len(data_rows)
            elif mode == "upsert":
                if schema:
                    effective_schema = schema
                else:
                    row = pgconn.execute("SELECT current_schema()").fetchone()
                    effective_schema = str(row[0]) if row and row[0] else "public"
                existing_rows = pgconn.execute(
                    "SELECT column_name FROM information_schema.columns WHERE table_schema = %s AND table_name = %s",
                    (effective_schema, table_name),
                ).fetchall()
                existing = [str(row[0]) for row in existing_rows]
                if not existing:
                    pgconn.execute(create_statement)
                    if data_rows:
                        with pgconn.cursor() as cursor:
                            cursor.executemany(insert_statement, data_rows)
                    written = len(data_rows)
                else:
                    _check_upsert_target(table_name, existing, specs, upsert_keys, ignore_case=False)
                    key_where = pgsql.SQL(" AND ").join(
                        pgsql.SQL("{} = %s").format(pgsql.Identifier(name)) for name in upsert_keys
                    )
                    select_statement = pgsql.SQL("SELECT 1 FROM {} WHERE {}").format(target_identifier, key_where)
                    update_statement = None
                    if upsert_updates:
                        set_clause = pgsql.SQL(", ").join(
                            pgsql.SQL("{} = %s").format(pgsql.Identifier(name)) for name in upsert_updates
                        )
                        update_statement = pgsql.SQL("UPDATE {} SET {} WHERE {}").format(
                            target_identifier, set_clause, key_where
                        )
                    key_indexes = [table.columns.index(name) for name in upsert_keys]
                    update_indexes = [table.columns.index(name) for name in upsert_updates]
                    for data_row in data_rows:
                        key_values = tuple(data_row[index] for index in key_indexes)
                        found = pgconn.execute(select_statement, key_values).fetchone() is not None
                        if found:
                            if update_statement is not None:
                                update_values = tuple(data_row[index] for index in update_indexes)
                                pgconn.execute(update_statement, update_values + key_values)
                                written += 1
                        else:
                            pgconn.execute(insert_statement, tuple(data_row))
                            written += 1
            else:
                if schema:
                    effective_schema = schema
                else:
                    row = pgconn.execute("SELECT current_schema()").fetchone()
                    effective_schema = str(row[0]) if row and row[0] else "public"
                existing_rows = pgconn.execute(
                    "SELECT column_name FROM information_schema.columns WHERE table_schema = %s AND table_name = %s",
                    (effective_schema, table_name),
                ).fetchall()
                existing = [str(row[0]) for row in existing_rows]
                if not existing:
                    raise StepError(
                        f"Table '{table_name}' was not found in schema '{effective_schema}'. Use Replace table to create it."
                    )
                missing = [spec["name"] for spec in specs if spec["name"] not in existing]
                if missing:
                    raise StepError(
                        f"Table '{table_name}' does not have these columns: {', '.join(missing)}. Add them, or use Replace table."
                    )
                if skip:
                    key_list = pgsql.SQL(", ").join(pgsql.Identifier(name) for name in key_columns)
                    key_statement = pgsql.SQL("SELECT DISTINCT {} FROM {}").format(key_list, target_identifier)
                    existing_keys = pgconn.execute(key_statement).fetchall()
                    data_rows = _filter_new_rows(table, key_columns, existing_keys, data_rows)
                written = len(data_rows)
            if mode != "upsert" and data_rows:
                with pgconn.cursor() as cursor:
                    cursor.executemany(insert_statement, data_rows)
    except StepError:
        raise
    except pg.Error as exc:
        raise StepError(f"Could not write PostgreSQL table '{qualified or table_name}': {_pg_message(exc)}") from None
    finally:
        pgconn.close()
    return qualified, written


def _write_mysql_database(table: Table, connection: dict[str, Any], config: dict[str, Any], base_dir: str | None) -> tuple[str, int]:
    schema, table_name, mode = _export_target(config, "mysql")
    skip, key_columns = append_skip_settings(table, config)
    upsert_keys, upsert_updates = upsert_settings(table, config) if mode == "upsert" else ([], [])
    specs, data_rows = _prepare_export(table, "mysql")
    qualified = _qualified_name(schema, table_name)
    db = None
    cursor = None
    database = schema
    written = 0
    try:
        db, params = _mysql_connect(connection, base_dir)
        database = schema or params["database"]
        cursor = db.cursor()
        target_sql = f"{_mysql_quote(database)}.{_mysql_quote(table_name)}"
        column_names = ", ".join(_mysql_quote(spec["name"]) for spec in specs)
        placeholders = ", ".join("%s" for _ in specs)
        insert_sql = f"INSERT INTO {target_sql} ({column_names}) VALUES ({placeholders})"
        definitions = ", ".join(f"{_mysql_quote(spec['name'])} {spec['sql_type']}" for spec in specs)
        if mode == "replace":
            cursor.execute(f"DROP TABLE IF EXISTS {target_sql}")
            cursor.execute(f"CREATE TABLE {target_sql} ({definitions})")
            written = len(data_rows)
        elif mode == "upsert":
            cursor.execute(
                "SELECT COLUMN_NAME FROM information_schema.columns WHERE table_schema = %s AND table_name = %s",
                (database, table_name),
            )
            existing = {str(row[0]).casefold() for row in cursor.fetchall()}
            if not existing:
                cursor.execute(f"CREATE TABLE {target_sql} ({definitions})")
                if data_rows:
                    cursor.executemany(insert_sql, data_rows)
                written = len(data_rows)
            else:
                _check_upsert_target(table_name, existing, specs, upsert_keys, ignore_case=True)
                select_sql, update_sql, upsert_insert_sql = _upsert_sql(
                    target_sql, _mysql_quote, "%s", upsert_keys, upsert_updates, specs, insert_sql=insert_sql
                )
                written = _upsert_rows(
                    cursor, table, data_rows, upsert_keys, upsert_updates, select_sql, update_sql, upsert_insert_sql
                )
        else:
            cursor.execute(
                "SELECT COLUMN_NAME FROM information_schema.columns WHERE table_schema = %s AND table_name = %s",
                (database, table_name),
            )
            existing = {str(row[0]).casefold() for row in cursor.fetchall()}
            if not existing:
                raise StepError(
                    f"Table '{table_name}' was not found in the MySQL database. Use Replace table to create it."
                )
            missing = [spec["name"] for spec in specs if spec["name"].casefold() not in existing]
            if missing:
                raise StepError(
                    f"Table '{table_name}' does not have these columns: {', '.join(missing)}. Add them, or use Replace table."
                )
            if skip:
                key_sql = ", ".join(_mysql_quote(name) for name in key_columns)
                cursor.execute(f"SELECT DISTINCT {key_sql} FROM {target_sql}")
                data_rows = _filter_new_rows(table, key_columns, cursor.fetchall(), data_rows)
            written = len(data_rows)
        if mode != "upsert" and data_rows:
            cursor.executemany(insert_sql, data_rows)
        db.commit()
    except StepError:
        if db is not None:
            try:
                db.rollback()
            except Exception:
                pass
        raise
    except Exception as exc:
        if db is not None:
            try:
                db.rollback()
            except Exception:
                pass
        raise StepError(
            f"Could not write MySQL table '{qualified or table_name}' in database '{database}': {_pg_message(exc)}"
        ) from None
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if db is not None:
            try:
                db.close()
            except Exception:
                pass
    return qualified or table_name, written


def _write_sqlserver_database(table: Table, connection: dict[str, Any], config: dict[str, Any], base_dir: str | None) -> tuple[str, int]:
    schema, table_name, mode = _export_target(config, "sqlserver")
    schema = schema or str(connection.get("schema") or "dbo").strip() or "dbo"
    skip, key_columns = append_skip_settings(table, config)
    upsert_keys, upsert_updates = upsert_settings(table, config) if mode == "upsert" else ([], [])
    specs, data_rows = _prepare_export(table, "sqlserver")
    qualified = _qualified_name(schema, table_name)
    db = None
    cursor = None
    written = 0
    try:
        db, _params = _sqlserver_connect(connection, base_dir)
        cursor = db.cursor()
        target_sql = f"{_sqlserver_quote(schema)}.{_sqlserver_quote(table_name)}"
        column_names = ", ".join(_sqlserver_quote(spec["name"]) for spec in specs)
        placeholders = ", ".join("?" for _ in specs)
        insert_sql = f"INSERT INTO {target_sql} ({column_names}) VALUES ({placeholders})"
        definitions = ", ".join(f"{_sqlserver_quote(spec['name'])} {spec['sql_type']}" for spec in specs)
        if mode == "replace":
            cursor.execute(f"DROP TABLE IF EXISTS {target_sql}")
            cursor.execute(f"CREATE TABLE {target_sql} ({definitions})")
            written = len(data_rows)
        elif mode == "upsert":
            cursor.execute(
                "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = ? AND TABLE_NAME = ?",
                (schema, table_name),
            )
            existing = {str(row[0]).casefold() for row in cursor.fetchall()}
            if not existing:
                cursor.execute(f"CREATE TABLE {target_sql} ({definitions})")
                if data_rows:
                    cursor.executemany(insert_sql, data_rows)
                written = len(data_rows)
            else:
                _check_upsert_target(table_name, existing, specs, upsert_keys, ignore_case=True)
                select_sql, update_sql, upsert_insert_sql = _upsert_sql(
                    target_sql, _sqlserver_quote, "?", upsert_keys, upsert_updates, specs, insert_sql=insert_sql
                )
                written = _upsert_rows(
                    cursor, table, data_rows, upsert_keys, upsert_updates, select_sql, update_sql, upsert_insert_sql
                )
        else:
            cursor.execute(
                "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = ? AND TABLE_NAME = ?",
                (schema, table_name),
            )
            existing = {str(row[0]).casefold() for row in cursor.fetchall()}
            if not existing:
                raise StepError(
                    f"Table '{table_name}' was not found in schema '{schema}'. Use Replace table to create it."
                )
            missing = [spec["name"] for spec in specs if spec["name"].casefold() not in existing]
            if missing:
                raise StepError(
                    f"Table '{table_name}' does not have these columns: {', '.join(missing)}. Add them, or use Replace table."
                )
            if skip:
                key_sql = ", ".join(_sqlserver_quote(name) for name in key_columns)
                cursor.execute(f"SELECT DISTINCT {key_sql} FROM {target_sql}")
                data_rows = _filter_new_rows(table, key_columns, cursor.fetchall(), data_rows)
            written = len(data_rows)
        if mode != "upsert" and data_rows:
            cursor.executemany(insert_sql, data_rows)
        db.commit()
    except StepError:
        if db is not None:
            try:
                db.rollback()
            except Exception:
                pass
        raise
    except Exception as exc:
        if db is not None:
            try:
                db.rollback()
            except Exception:
                pass
        raise StepError(
            f"Could not write SQL Server table '{qualified or table_name}': {_pg_message(exc)}"
        ) from None
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if db is not None:
            try:
                db.close()
            except Exception:
                pass
    return qualified or table_name, written


def plan_database_export(connection: dict[str, Any], config: dict[str, Any]) -> tuple[str, str]:
    """Validate export settings without connecting. Returns (mode, target name)."""
    kind = _connection_kind(connection)
    schema, table_name, mode = _export_target(config, kind)
    return mode, _qualified_name(schema, table_name)


def write_database_table(table: Table, connection: dict[str, Any], config: dict[str, Any], base_dir: str | None) -> tuple[str, int]:
    """Write a Table to a database table. Returns (target name, rows written).

    Modes: replace, append (with optional skip_existing), and upsert. Upsert
    returns inserted rows plus updated rows; a matched row with no non-key
    columns counts as 0 because nothing changes.
    """
    if not isinstance(table, Table):
        raise StepError("There is no table data to export. Add a step above this one.")
    kind = _connection_kind(connection)
    if kind == "sqlite":
        return _write_sqlite_database(table, connection, config, base_dir)
    if kind == "duckdb":
        return _write_duckdb_database(table, connection, config, base_dir)
    if kind == "mysql":
        return _write_mysql_database(table, connection, config, base_dir)
    if kind == "sqlserver":
        return _write_sqlserver_database(table, connection, config, base_dir)
    return _write_postgres_database(table, connection, config, base_dir)


# ---------------------------------------------------------------------------
# Public helpers used by steps, the server, and project files


def list_connection_tables(connection: dict[str, Any], base_dir: str | None) -> list[dict[str, str]]:
    """List tables and views for a connection. Raises StepError on failure."""
    kind = _connection_kind(connection)
    if kind == "sqlite":
        db = _open_sqlite(connection, base_dir)
        try:
            return _sqlite_tables(db)
        finally:
            db.close()
    if kind == "duckdb":
        duckdb = _require_duckdb()
        full = _duckdb_file(connection, base_dir)
        db = _open_duckdb(duckdb, full, True)
        try:
            return _duckdb_tables(db, duckdb)
        finally:
            db.close()
    if kind == "mysql":
        db, params = _mysql_connect(connection, base_dir)
        try:
            return _mysql_tables(db, params["database"])
        finally:
            try:
                db.close()
            except Exception:
                pass
    if kind == "sqlserver":
        db, _params = _sqlserver_connect(connection, base_dir)
        try:
            return _sqlserver_tables(db)
        finally:
            try:
                db.close()
            except Exception:
                pass
    pg = _require_psycopg()
    pgconn = _connect_postgres(pg, connection, base_dir)
    try:
        return _pg_tables(pgconn)
    except pg.Error as exc:
        raise StepError(f"Could not list PostgreSQL tables: {_pg_message(exc)}") from None
    finally:
        pgconn.close()


def test_connection(connection: dict[str, Any], base_dir: str | None) -> dict[str, Any]:
    """Open a connection and return a short status message. Raises StepError on failure."""
    kind = _connection_kind(connection)
    if kind == "sqlite":
        return _test_sqlite(connection, base_dir)
    if kind == "duckdb":
        return _test_duckdb(connection, base_dir)
    if kind == "mysql":
        return _test_mysql(connection, base_dir)
    if kind == "sqlserver":
        return _test_sqlserver(connection, base_dir)
    return _test_postgres(connection, base_dir)


def load_database_info(
    connection: dict[str, Any], config: dict[str, Any], base_dir: str | None, *, max_rows: int | None = None
) -> tuple[Table, list[str]]:
    """Load from a database and return (table, warnings).

    max_rows caps the rows read from a DuckDB source in preview. SQLite and
    PostgreSQL sources ignore it. Run passes None, so every row is read.
    """
    kind = _connection_kind(connection)
    mode = str(config.get("mode") or "table").strip().lower()
    if mode not in ("table", "query"):
        raise StepError("Choose whether to pick a table or run a SQL query.")
    if kind == "sqlite":
        return _load_sqlite(connection, config, base_dir), []
    if kind == "postgres":
        return _load_postgres(connection, config, base_dir), []
    if kind == "mysql":
        return _load_mysql(connection, config, base_dir), []
    if kind == "sqlserver":
        return _load_sqlserver(connection, config, base_dir), []
    table, truncated = _load_duckdb(connection, config, base_dir, max_rows=max_rows)
    warnings: list[str] = []
    if truncated and max_rows is not None:
        warnings.append(
            f"Preview read the first {max_rows:,} rows of this DuckDB source. Press Run to use all rows."
        )
    return table, warnings


def load_database(connection: dict[str, Any], config: dict[str, Any], base_dir: str | None) -> Table:
    """Run a table load or SQL query for a saved connection and return a Table."""
    table, _warnings = load_database_info(connection, config, base_dir)
    return table
