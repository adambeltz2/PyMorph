"""Generate the tutorial projects and their data under examples/tutorials/.

Usage:
    .venv/bin/python tutorial_build/build_tutorial_projects.py

The projects are plain .pymorph files. This script only builds the sample
data files (CSV, JSON, XML, XLSX, Parquet, SQLite) and writes each project.
Run it again after you change a tutorial project definition.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EXAMPLES = ROOT / "examples"
OUT = EXAMPLES / "tutorials"
DATA = OUT / "data"

GUIDE = "Full instructions: open tutorial/Tutorial-Projects.md in the Tutorials guide."


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_project(filename: str, project: dict) -> None:
    text = json.dumps(project, ensure_ascii=False, indent=2) + "\n"
    write_text(OUT / filename, text)


def write_csv(path: Path, columns: list[str], rows: list[list]) -> None:
    lines = [",".join(columns)]
    for row in rows:
        lines.append(",".join("" if value is None else str(value) for value in row))
    write_text(path, "\n".join(lines) + "\n")


def step(step_id: str, step_type: str, name: str, config: dict) -> dict:
    return {"id": step_id, "type": step_type, "name": name, "config": config}


def source(step_id: str, name: str, path: str, **extra) -> dict:
    config = {
        "path": path,
        "format": "auto",
        "delimiter": ",",
        "encoding": "",
        "sheet": "",
        "record_path": "",
        "row_path": "",
        "flatten": False,
        "columns": "",
        "limit": "",
        "incremental_column": "",
        "incremental_initial": "",
    }
    config.update(extra)
    return step(step_id, "source", name, config)


def export(step_id: str, name: str, path: str, fmt: str = "csv", **extra) -> dict:
    config = {"path": path, "format": fmt, "delimiter": ",", "auto_export": True}
    config.update(extra)
    return step(step_id, "export", name, config)


# ---------------------------------------------------------------------------
# Shared data: orders.csv and regions.csv (same data as the main example)


def build_shared_data() -> None:
    shutil.copyfile(EXAMPLES / "data" / "orders.csv", DATA / "orders.csv")
    shutil.copyfile(EXAMPLES / "data" / "regions.csv", DATA / "regions.csv")


# ---------------------------------------------------------------------------
# Tutorial 01: Sales report basics


def build_t01() -> None:
    project = {
        "version": 1,
        "name": "Tutorial 01 - Sales Report Basics",
        "description": (
            "Connect two CSV files, join orders with regions, keep paid orders, calculate revenue, "
            "summarize by region, choose and rename columns, sort, and export a CSV file. " + GUIDE
        ),
        "steps": [
            source("t01_regions", "Load regions.csv", "data/regions.csv"),
            source("t01_orders", "Load orders.csv", "data/orders.csv"),
            step("t01_join", "join", "Join orders with regions", {
                "right_step": "t01_regions", "how": "left",
                "left_on": ["region"], "right_on": ["region"], "suffix": "_regions",
            }),
            step("t01_filter", "filter", "Keep paid orders", {
                "match": "all", "case_sensitive": False,
                "conditions": [{"column": "status", "op": "eq", "value": "Paid"}],
            }),
            step("t01_revenue", "derive", "Calculate revenue", {
                "column": "revenue", "expression": "round([units] * [unit_price], 2)", "type": "number",
            }),
            step("t01_summary", "aggregate", "Summarize by region", {
                "group_by": ["region", "manager"],
                "aggregations": [
                    {"column": "revenue", "op": "sum", "as": "revenue"},
                    {"column": "units", "op": "sum", "as": "units_sold"},
                    {"column": "order_id", "op": "count", "as": "orders"},
                ],
            }),
            step("t01_select", "select", "Choose report columns", {
                "columns": ["region", "manager", "orders", "units_sold", "revenue"],
            }),
            step("t01_rename", "rename", "Rename manager column", {
                "renames": [{"from": "manager", "to": "manager_name"}],
            }),
            step("t01_sort", "sort", "Sort by revenue", {
                "keys": [{"column": "revenue", "direction": "desc"}],
            }),
            export("t01_export", "Export 01_region_summary.csv", "exports/01_region_summary.csv"),
        ],
    }
    write_project("01_sales_report.pymorph", project)


# ---------------------------------------------------------------------------
# Tutorial 02: Clean, shape, and check (Excel input, split, merge, rename, date,
# derive, dedupe, top N, check, CSV export)

T02_PRODUCTS = [
    ("Atlas|Desk|Lamp", 48),
    ("Cedar|Standing|Desk", 389),
    ("Drift|Office|Chair", 219.5),
    ("Lumen|Monitor|Arm", 74),
    ("Nook|Storage|Cabinet", 156),
    ("Orbit|Keyboard|Compact", 89),
]


def build_t02() -> None:
    # 28 unique orders (7 per region) plus 2 repeated rows at the end.
    units_by_order = {
        "ORD-2001": 2, "ORD-2002": 1, "ORD-2003": 4, "ORD-2004": 1, "ORD-2005": 3, "ORD-2006": 2, "ORD-2007": 5,
        "ORD-2008": 2, "ORD-2009": 4, "ORD-2010": 2, "ORD-2011": 3, "ORD-2012": 1, "ORD-2013": 3, "ORD-2014": 1,
        "ORD-2015": 3, "ORD-2016": 2, "ORD-2017": 3, "ORD-2018": 5, "ORD-2019": 2, "ORD-2020": 1, "ORD-2021": 2,
        "ORD-2022": 5, "ORD-2023": 2, "ORD-2024": 1, "ORD-2025": 4, "ORD-2026": 3, "ORD-2027": 4, "ORD-2028": 5,
    }
    regions = ["North"] * 7 + ["South"] * 7 + ["East"] * 7 + ["West"] * 7
    statuses = ["Paid", "Pending", "Cancelled", "Refunded"]
    rows = []
    for index in range(28):
        order_id = f"ORD-{2001 + index}"
        region = regions[index]
        product, price = T02_PRODUCTS[index % 6]
        status = statuses[index % 4]
        month = (index % 3) + 1
        day = (index % 27) + 1
        rows.append([order_id, f"2026-{month:02d}-{day:02d}", region, product, status, units_by_order[order_id], price])
    rows.append(list(rows[4]))   # duplicate of ORD-2005
    rows.append(list(rows[17]))  # duplicate of ORD-2018
    columns = ["order_id", "order_date", "region", "product", "status", "units", "unit_price"]

    # Write the source as an Excel workbook so the project shows Excel input.
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Orders"
    sheet.append(columns)
    for row in rows:
        sheet.append(row)
    DATA.mkdir(parents=True, exist_ok=True)
    workbook.save(DATA / "messy_orders.xlsx")

    project = {
        "version": 1,
        "name": "Tutorial 02 - Clean, Shape, and Check",
        "description": (
            "Load an Excel workbook, split a packed product label into parts, merge columns, rename them, "
            "format dates, remove duplicate orders, keep the top 2 orders per region, and stop the workflow "
            "with gap checks when the data is wrong. " + GUIDE
        ),
        "steps": [
            source(
                "t02_source", "Load messy_orders.xlsx", "data/messy_orders.xlsx",
                format="xlsx", sheet="Orders",
            ),
            step("t02_split", "split", "Split product label", {
                "column": "product", "delimiter": "|", "keep_original": False, "trim": True,
            }),
            step("t02_merge", "merge", "Merge product name", {
                "columns": ["product_2", "product_3"], "separator": " ", "target": "product_name", "keep_original": False,
            }),
            step("t02_rename", "rename", "Rename category and product", {
                "renames": [{"from": "product_1", "to": "category"}, {"from": "product_name", "to": "product"}],
            }),
            step("t02_date", "date", "Format order_date", {
                "column": "order_date", "input_format": "", "output_format": "dd/MM/yyyy", "target": "",
            }),
            step("t02_revenue", "derive", "Calculate revenue", {
                "column": "revenue", "expression": "round([units] * [unit_price], 2)", "type": "number",
            }),
            step("t02_dedupe", "dedupe", "Remove duplicate orders", {
                "keep": "last", "subset": ["order_id"],
            }),
            step("t02_top", "top_n", "Top 2 orders per region", {
                "count": 2, "column": "revenue", "direction": "desc", "group_by": ["region"],
            }),
            step("t02_check", "check", "Check top orders", {
                "checks": [
                    {"type": "row_count", "op": "gte", "value": 8},
                    {"type": "no_empty", "column": "order_id"},
                    {"type": "unique", "columns": ["order_id"]},
                    {"type": "allowed", "column": "region", "values": "North, South, East, West"},
                    {"type": "allowed", "column": "status", "values": "Paid, Refunded, Pending, Cancelled"},
                ],
            }),
            export("t02_export", "Export 02_top_orders.csv", "exports/02_top_orders.csv"),
        ],
    }
    write_project("02_clean_and_check.pymorph", project)


# ---------------------------------------------------------------------------
# Tutorial 03: Project parameters, filter, derive, pivot, unpivot, select, sort,
# check, and a parameter in the export path


def build_t03() -> None:
    project = {
        "version": 1,
        "name": "Tutorial 03 - Parameters and Pivot",
        "description": (
            "Use project parameters in a filter and in an export path, then reshape rows with Pivot columns "
            "and Unpivot columns. Press Run to enter the parameter values. " + GUIDE
        ),
        "params": [
            {"name": "region", "default": "West", "description": "Region to report: North, South, East, or West."},
            {"name": "min_units", "default": "1", "description": "Keep orders with at least this many units."},
        ],
        "steps": [
            source("t03_source", "Load orders.csv", "data/orders.csv"),
            step("t03_filter", "filter", "Filter by parameters", {
                "match": "all", "case_sensitive": False,
                "conditions": [
                    {"column": "region", "op": "eq", "value": "${region}"},
                    {"column": "units", "op": "gte", "value": "${min_units}"},
                ],
            }),
            step("t03_revenue", "derive", "Calculate revenue", {
                "column": "revenue", "expression": "round([units] * [unit_price], 2)", "type": "number",
            }),
            step("t03_pivot", "pivot", "Pivot status into columns", {
                "row_keys": ["product"], "column": "status", "value_column": "revenue", "agg": "sum",
            }),
            step("t03_unpivot", "unpivot", "Unpivot status columns", {
                "keep": ["product"],
                "value_columns": ["Paid", "Pending", "Cancelled", "Refunded"],
                "variable_name": "status", "value_name": "revenue",
            }),
            step("t03_drop_empty", "filter", "Drop empty combinations", {
                "match": "all", "case_sensitive": False,
                "conditions": [{"column": "revenue", "op": "not_empty", "value": ""}],
            }),
            step("t03_select", "select", "Choose output columns", {
                "columns": ["product", "status", "revenue"],
            }),
            step("t03_sort", "sort", "Sort by revenue", {
                "keys": [
                    {"column": "revenue", "direction": "desc"},
                    {"column": "product", "direction": "asc"},
                    {"column": "status", "direction": "asc"},
                ],
            }),
            step("t03_check", "check", "Check product status rows", {
                "checks": [
                    {"type": "row_count", "op": "gte", "value": 1},
                    {"type": "no_empty", "column": "product"},
                    {"type": "no_empty", "column": "revenue"},
                    {"type": "unique", "columns": ["product", "status"]},
                    {"type": "allowed", "column": "status", "values": "Paid, Pending, Cancelled, Refunded"},
                ],
            }),
            export("t03_export", "Export ${region}_product_status.csv", "exports/${region}_product_status.csv"),
        ],
    }
    write_project("03_parameters_and_pivot.pymorph", project)


# ---------------------------------------------------------------------------
# Tutorial 04: Two batches, append rows, dedupe, SQL step, join with Parquet
# regions, CSV + Parquet + folder export


BATCH_COLUMNS = ["order_id", "order_date", "region", "product", "status", "units", "unit_price"]


def build_t04() -> None:
    # Older batch (B-2001..B-2012). The last four rows are replaced in batch 2.
    old_rows = [
        ["B-2001", "2026-01-02", "North", "Atlas Desk Lamp", "Paid", 2, 48],
        ["B-2002", "2026-01-04", "North", "Cedar Standing Desk", "Paid", 1, 389],
        ["B-2003", "2026-01-05", "North", "Drift Office Chair", "Pending", 4, 219.5],
        ["B-2004", "2026-01-07", "North", "Lumen Monitor Arm", "Paid", 1, 74],
        ["B-2005", "2026-01-08", "North", "Nook Storage Cabinet", "Cancelled", 3, 156],
        ["B-2006", "2026-01-10", "South", "Drift Office Chair", "Paid", 1, 219.5],
        ["B-2007", "2026-01-11", "South", "Nook Storage Cabinet", "Paid", 2, 156],
        ["B-2008", "2026-01-13", "South", "Lumen Monitor Arm", "Pending", 3, 74],
        ["B-2009", "2026-01-14", "South", "Orbit Keyboard", "Pending", 4, 89],
        ["B-2010", "2026-01-16", "South", "Nook Storage Cabinet", "Cancelled", 2, 156],
        ["B-2011", "2026-01-17", "East", "Cedar Standing Desk", "Pending", 3, 389],
        ["B-2012", "2026-01-19", "East", "Drift Office Chair", "Refunded", 2, 219.5],
    ]
    # Newer batch (B-2009..B-2020): the first four rows update B-2009..B-2012.
    new_rows = [
        ["B-2009", "2026-02-03", "South", "Orbit Keyboard", "Paid", 4, 89],
        ["B-2010", "2026-02-05", "South", "Nook Storage Cabinet", "Paid", 3, 156],
        ["B-2011", "2026-02-07", "East", "Cedar Standing Desk", "Cancelled", 3, 389],
        ["B-2012", "2026-02-09", "East", "Drift Office Chair", "Paid", 2, 219.5],
        ["B-2013", "2026-02-10", "East", "Orbit Keyboard", "Paid", 1, 89],
        ["B-2014", "2026-02-12", "East", "Atlas Desk Lamp", "Paid", 3, 48],
        ["B-2015", "2026-02-14", "East", "Drift Office Chair", "Pending", 2, 219.5],
        ["B-2016", "2026-02-16", "West", "Cedar Standing Desk", "Paid", 1, 389],
        ["B-2017", "2026-02-18", "West", "Atlas Desk Lamp", "Paid", 2, 48],
        ["B-2018", "2026-02-20", "West", "Nook Storage Cabinet", "Refunded", 2, 156],
        ["B-2019", "2026-02-22", "West", "Lumen Monitor Arm", "Paid", 1, 74],
        ["B-2020", "2026-02-24", "West", "Drift Office Chair", "Pending", 3, 219.5],
    ]
    write_csv(DATA / "orders_batch1.csv", BATCH_COLUMNS, old_rows)
    write_csv(DATA / "orders_batch2.csv", BATCH_COLUMNS, new_rows)

    # regions.parquet gives the project a Parquet file source.
    import pyarrow as pa
    import pyarrow.parquet as pq

    regions_table = pa.table({
        "region": ["North", "South", "East", "West"],
        "manager": ["Amara Okafor", "Diego Alvarez", "Priya Nair", "Mei Tanaka"],
        "target": [42000, 36000, 39000, 33000],
    })
    pq.write_table(regions_table, DATA / "regions.parquet")

    sql = (
        "SELECT region,\n"
        "       count(*) AS orders,\n"
        "       sum(units) AS units_sold,\n"
        "       sum(revenue) AS revenue\n"
        "FROM input\n"
        "WHERE status = 'Paid'\n"
        "GROUP BY region\n"
        "ORDER BY revenue DESC, region ASC"
    )
    project = {
        "version": 1,
        "name": "Tutorial 04 - Batches, SQL, and Parquet",
        "description": (
            "Load a Parquet lookup file and two CSV batches, append the batches, keep the latest copy of each "
            "order, calculate revenue, summarize with a SQL query, join the regions, and export CSV, Parquet, "
            "and a Parquet folder split by region. " + GUIDE
        ),
        "steps": [
            source("t04_regions", "Load regions.parquet", "data/regions.parquet", format="parquet"),
            source("t04_batch1", "Load older batch.csv", "data/orders_batch1.csv"),
            source("t04_batch2", "Load newer batch.csv", "data/orders_batch2.csv"),
            step("t04_union", "union", "Append older batch", {
                "other_step": "t04_batch1", "strategy": "by_name",
            }),
            step("t04_dedupe", "dedupe", "Keep newest copy of each order", {
                "keep": "first", "subset": ["order_id"],
            }),
            step("t04_revenue", "derive", "Calculate revenue", {
                "column": "revenue", "expression": "round([units] * [unit_price], 2)", "type": "number",
            }),
            step("t04_sql", "sql", "Summarize paid orders with SQL", {"query": sql}),
            step("t04_join", "join", "Join region managers", {
                "right_step": "t04_regions", "how": "left",
                "left_on": ["region"], "right_on": ["region"], "suffix": "_regions",
            }),
            step("t04_select", "select", "Choose report columns", {
                "columns": ["region", "manager", "orders", "units_sold", "revenue"],
            }),
            step("t04_sort", "sort", "Sort by revenue and region", {
                "keys": [
                    {"column": "revenue", "direction": "desc"},
                    {"column": "region", "direction": "asc"},
                ],
            }),
            step("t04_check", "check", "Check region summary", {
                "checks": [
                    {"type": "row_count", "op": "eq", "value": 4},
                    {"type": "no_empty", "column": "manager"},
                    {"type": "unique", "columns": ["region"]},
                    {"type": "allowed", "column": "region", "values": "North, South, East, West"},
                ],
            }),
            export("t04_export_csv", "Export 04_paid_by_region.csv", "exports/04_paid_by_region.csv"),
            export("t04_export_parquet", "Export 04_paid_by_region.parquet", "exports/04_paid_by_region.parquet", fmt="parquet"),
            export(
                "t04_export_parts", "Export Parquet folder by region", "exports/04_by_region", fmt="parquet",
                partition_by="region",
            ),
        ],
    }
    write_project("04_batches_sql_parquet.pymorph", project)


# ---------------------------------------------------------------------------
# Tutorial 05: JSON, XML, SQLite, Excel, Parquet-free formats, database export


def build_t05() -> None:
    customers = {
        "customers": [
            {"customer_id": "C-01", "name": "Northwind Retail", "region": {"code": "North"}, "contact": "Nina Patel"},
            {"customer_id": "C-02", "name": "Summit Supply", "region": {"code": "North"}, "contact": "Owen Brooks"},
            {"customer_id": "C-03", "name": "Harbor Goods", "region": {"code": "South"}, "contact": "Sofia Reyes"},
            {"customer_id": "C-04", "name": "Pine & Co", "region": {"code": "East"}, "contact": "Ethan Kim"},
            {"customer_id": "C-05", "name": "Metro Mart", "region": {"code": "East"}, "contact": "Ava Chen"},
            {"customer_id": "C-06", "name": "Canyon Traders", "region": {"code": "West"}, "contact": "Liam Novak"},
        ]
    }
    write_text(DATA / "customers.json", json.dumps(customers, indent=2) + "\n")

    xml = """<?xml version="1.0" encoding="UTF-8"?>
<regions>
  <region>
    <code>North</code>
    <manager>Amara Okafor</manager>
    <target>42000</target>
  </region>
  <region>
    <code>South</code>
    <manager>Diego Alvarez</manager>
    <target>36000</target>
  </region>
  <region>
    <code>East</code>
    <manager>Priya Nair</manager>
    <target>39000</target>
  </region>
  <region>
    <code>West</code>
    <manager>Mei Tanaka</manager>
    <target>33000</target>
  </region>
</regions>
"""
    write_text(DATA / "regions.xml", xml)

    # SQLite source database (read only for the Load step).
    source_db = DATA / "tutorial.sqlite"
    if source_db.exists():
        source_db.unlink()
    connection = sqlite3.connect(source_db)
    try:
        connection.execute("CREATE TABLE credit_limits (customer_id TEXT, credit_limit INTEGER, tier TEXT)")
        connection.executemany(
            "INSERT INTO credit_limits VALUES (?, ?, ?)",
            [
                ("C-01", 50000, "Gold"),
                ("C-02", 20000, "Standard"),
                ("C-03", 35000, "Standard"),
                ("C-04", 60000, "Gold"),
                ("C-05", 45000, "Gold"),
                ("C-06", 25000, "Standard"),
            ],
        )
        connection.commit()
    finally:
        connection.close()

    # SQLite output database. It exists before Run; Replace table rewrites the table on Run.
    output_db = DATA / "tutorial_output.sqlite"
    if output_db.exists():
        output_db.unlink()
    connection = sqlite3.connect(output_db)
    try:
        connection.execute(
            "CREATE TABLE customer_report (customer_id TEXT, name TEXT, region TEXT, manager TEXT, "
            "tier TEXT, credit_limit INTEGER, credit_limit_k REAL)"
        )
        connection.execute(
            "INSERT INTO customer_report VALUES ('C-00', 'Old Sample Row', 'North', 'Amara Okafor', 'Standard', 10000, 10.0)"
        )
        connection.commit()
    finally:
        connection.close()

    project = {
        "version": 1,
        "name": "Tutorial 05 - Files, Formats, and SQLite",
        "description": (
            "Combine XML, JSON, and SQLite sources, join and reshape them, then export Excel, JSON, and TSV "
            "files and write a SQLite table. Press Run to write the exports and replace the table in "
            "data/tutorial_output.sqlite. " + GUIDE
        ),
        "connections": [
            {"id": "conn_tutorial_sqlite", "name": "Tutorial SQLite (read)", "kind": "sqlite", "path": "data/tutorial.sqlite"},
            {"id": "conn_tutorial_out", "name": "Tutorial SQLite (write)", "kind": "sqlite", "path": "data/tutorial_output.sqlite"},
        ],
        "steps": [
            source(
                "t05_region_xml", "Load regions.xml", "data/regions.xml",
                format="xml", row_path="regions/region",
            ),
            step("t05_credit_db", "database", "Load credit limits (SQLite)", {
                "connection": "conn_tutorial_sqlite", "mode": "table", "schema": "", "table": "credit_limits", "query": "",
            }),
            source(
                "t05_customers_json", "Load customers.json", "data/customers.json",
                format="json", record_path="customers", flatten=True,
            ),
            step("t05_join_region", "join", "Join customer region manager", {
                "right_step": "t05_region_xml", "how": "left",
                "left_on": ["region.code"], "right_on": ["code"], "suffix": "_regions",
            }),
            step("t05_join_credit", "join", "Join credit limits", {
                "right_step": "t05_credit_db", "how": "left",
                "left_on": ["customer_id"], "right_on": ["customer_id"], "suffix": "_limits",
            }),
            step("t05_derive", "derive", "Credit limit in thousands", {
                "column": "credit_limit_k", "expression": "round([credit_limit] / 1000, 1)", "type": "number",
            }),
            step("t05_rename", "rename", "Rename region column", {
                "renames": [{"from": "region.code", "to": "region"}],
            }),
            step("t05_select", "select", "Choose report columns", {
                "columns": ["customer_id", "name", "region", "manager", "tier", "credit_limit", "credit_limit_k"],
            }),
            step("t05_check", "check", "Check customer report", {
                "checks": [
                    {"type": "row_count", "op": "eq", "value": 6},
                    {"type": "no_empty", "column": "name"},
                    {"type": "no_empty", "column": "manager"},
                    {"type": "unique", "columns": ["customer_id"]},
                    {"type": "allowed", "column": "region", "values": "North, South, East, West"},
                    {"type": "allowed", "column": "tier", "values": "Gold, Standard"},
                ],
            }),
            export("t05_export_xlsx", "Export 05_customers.xlsx", "exports/05_customers.xlsx", fmt="xlsx"),
            export("t05_export_json", "Export 05_customers.json", "exports/05_customers.json", fmt="json"),
            export(
                "t05_export_tsv", "Export 05_customers.tsv", "exports/05_customers.tsv", fmt="tsv",
                delimiter="\t",
            ),
            step("t05_db_export", "db_export", "Save customer_report table", {
                "connection": "conn_tutorial_out", "mode": "replace", "schema": "",
                "table": "customer_report", "skip_existing": False, "key_columns": [],
            }),
        ],
    }
    write_project("05_files_formats_sqlite.pymorph", project)


# ---------------------------------------------------------------------------
# Tutorial 06: Incremental load with a watermark, dedupe, top N, check


UPDATE_COLUMNS = ["update_id", "updated_at", "order_id", "region", "product", "status", "units", "unit_price"]


def build_t06() -> None:
    rows = [
        # Before the first watermark value: skipped by the preview and the first Run.
        ["U-01", "2026-03-01", "ORD-3001", "North", "Atlas Desk Lamp", "Paid", 1, 48],
        ["U-02", "2026-03-02", "ORD-3002", "North", "Nook Storage Cabinet", "Paid", 2, 156],
        ["U-03", "2026-03-01", "ORD-3003", "South", "Lumen Monitor Arm", "Paid", 1, 74],
        ["U-04", "2026-03-02", "ORD-3004", "South", "Orbit Keyboard", "Paid", 1, 89],
        ["U-05", "2026-03-03", "ORD-3005", "East", "Drift Office Chair", "Paid", 1, 219.5],
        ["U-06", "2026-03-04", "ORD-3006", "East", "Atlas Desk Lamp", "Paid", 2, 48],
        ["U-07", "2026-03-04", "ORD-3007", "West", "Atlas Desk Lamp", "Paid", 3, 48],
        ["U-08", "2026-03-05", "ORD-3008", "West", "Cedar Standing Desk", "Paid", 1, 389],
        # After the first watermark value (2026-03-05): kept as new rows.
        ["U-09", "2026-03-08", "ORD-3001", "North", "Atlas Desk Lamp", "Paid", 3, 48],
        ["U-10", "2026-03-09", "ORD-3009", "North", "Cedar Standing Desk", "Paid", 2, 389],
        ["U-11", "2026-03-10", "ORD-3010", "South", "Drift Office Chair", "Paid", 1, 219.5],
        ["U-12", "2026-03-11", "ORD-3011", "South", "Orbit Keyboard", "Paid", 4, 89],
        ["U-13", "2026-03-12", "ORD-3012", "East", "Nook Storage Cabinet", "Paid", 2, 156],
        ["U-14", "2026-03-12", "ORD-3005", "East", "Lumen Monitor Arm", "Paid", 5, 74],
        ["U-15", "2026-03-13", "ORD-3013", "West", "Cedar Standing Desk", "Paid", 1, 389],
        ["U-16", "2026-03-13", "ORD-3014", "West", "Drift Office Chair", "Paid", 2, 219.5],
        ["U-17", "2026-03-15", "ORD-3009", "North", "Cedar Standing Desk", "Paid", 4, 389],
    ]
    write_csv(DATA / "order_updates.csv", UPDATE_COLUMNS, rows)

    project = {
        "version": 1,
        "name": "Tutorial 06 - Incremental Load and Top N",
        "description": (
            "Load only newer rows with an incremental watermark, keep the last update of each order, "
            "calculate revenue, keep the top order per region, check the data, and export a CSV file. "
            "Preview uses the first watermark but never saves it; Run saves it to .pymorph_state.json. " + GUIDE
        ),
        "steps": [
            source(
                "t06_source", "Load order updates.csv", "data/order_updates.csv",
                incremental_column="updated_at", incremental_initial="2026-03-05",
            ),
            step("t06_dedupe", "dedupe", "Keep last update per order", {
                "keep": "last", "subset": ["order_id"],
            }),
            step("t06_revenue", "derive", "Calculate revenue", {
                "column": "revenue", "expression": "round([units] * [unit_price], 2)", "type": "number",
            }),
            step("t06_top", "top_n", "Top order per region", {
                "count": 1, "column": "revenue", "direction": "desc", "group_by": ["region"],
            }),
            step("t06_check", "check", "Check new orders", {
                "checks": [
                    {"type": "row_count", "op": "gte", "value": 1},
                    {"type": "no_empty", "column": "order_id"},
                    {"type": "no_empty", "column": "revenue"},
                    {"type": "unique", "columns": ["order_id"]},
                    {"type": "allowed", "column": "region", "values": "North, South, East, West"},
                    {"type": "allowed", "column": "status", "values": "Paid, Refunded, Pending, Cancelled"},
                ],
            }),
            step("t06_sort", "sort", "Sort by revenue", {
                "keys": [{"column": "revenue", "direction": "desc"}],
            }),
            export("t06_export", "Export 06_new_orders_top.csv", "exports/06_new_orders_top.csv"),
        ],
    }
    write_project("06_incremental_topn.pymorph", project)


# ---------------------------------------------------------------------------
# Tutorial 07: API load and API send (uses mock_api.py on 127.0.0.1:8765)


def build_t07() -> None:
    project = {
        "version": 1,
        "name": "Tutorial 07 - API Load and Send",
        "description": (
            "Start mock_api.py first, then load orders from the local API with GET, filter and summarize them, "
            "and send the summary back with POST. Preview runs the GET step but never sends the POST. " + GUIDE
        ),
        "api_connections": [
            {
                "id": "api_tutorial",
                "name": "Tutorial local API",
                "base_url": "http://127.0.0.1:8765",
                "auth_type": "bearer",
                "token": "demo-token",
                "username": "",
                "password": "",
                "header_name": "",
                "header_value": "",
                "headers": [],
                "verify_tls": True,
                "timeout_seconds": 10,
            }
        ],
        "steps": [
            step("t07_load", "api", "Load orders from API", {
                "connection": "api_tutorial", "method": "GET", "path": "/orders", "params": [],
                "body_type": "json", "body": "", "response_format": "json",
                "record_path": "orders", "flatten": True,
            }),
            step("t07_filter", "filter", "Keep paid orders", {
                "match": "all", "case_sensitive": False,
                "conditions": [{"column": "status", "op": "eq", "value": "Paid"}],
            }),
            step("t07_revenue", "derive", "Calculate revenue", {
                "column": "revenue", "expression": "round([units] * [unit_price], 2)", "type": "number",
            }),
            step("t07_summary", "aggregate", "Summarize by region", {
                "group_by": ["region"],
                "aggregations": [
                    {"column": "revenue", "op": "sum", "as": "revenue"},
                    {"column": "order_id", "op": "count", "as": "orders"},
                ],
            }),
            step("t07_sort", "sort", "Sort by revenue", {
                "keys": [{"column": "revenue", "direction": "desc"}],
            }),
            step("t07_check", "check", "Check API summary", {
                "checks": [
                    {"type": "row_count", "op": "gte", "value": 1},
                    {"type": "no_empty", "column": "region"},
                    {"type": "unique", "columns": ["region"]},
                    {"type": "no_empty", "column": "revenue"},
                ],
            }),
            step("t07_send", "api_export", "Send summary to API", {
                "connection": "api_tutorial", "method": "POST", "path": "/received",
                "params": [], "body_key": "rows",
            }),
            export("t07_export", "Export 07_api_summary.csv", "exports/07_api_summary.csv"),
        ],
    }
    write_project("07_api_load_send.pymorph", project)


def build_t08() -> None:
    columns = ["order_id", "order_date", "region", "product", "status", "units", "unit_price", "support_rep"]
    rows = [
        ["ORD-8001", "2026-04-01", " north ", "atlas  desk lamp", " Paid ", 2, 48.0, "mei tanaka"],
        ["ORD-8002", "2026-04-03", " north ", "cedar standing desk", "", 1, 389.0, ""],
        ["ORD-8003", "2026-04-05", "North", "drift office chair", "pending", 4, 219.5, "Mei Tanaka"],
        ["ORD-8004", "2026-04-07", "North", "atlas desk lamp", "Paid", 2, 48.0, "mei tanaka"],
        ["ORD-8005", "2026-04-02", "SOUTH", "lumen monitor arm", "Paid", 1, 74.0, "diego alvarez"],
        ["ORD-8006", "2026-04-04", "south", "orbit  keyboard", "  paid ", 3, 89.0, ""],
        ["ORD-8007", "2026-04-06", " south ", "nook storage cabinet", "", 2, 156.0, "Diego Alvarez"],
        ["ORD-8008", "2026-04-08", "South", "atlas desk lamp", "Pending", 1, 48.0, "diego alvarez"],
        ["ORD-8009", "2026-04-02", " east ", "drift office chair", "Paid", 3, 219.5, "priya nair"],
        ["ORD-8010", "2026-04-04", "East", "atlas  desk lamp", "Pending", 2, 48.0, ""],
        ["ORD-8011", "2026-04-06", "east", "cedar standing desk", "Paid", 1, 389.0, "Priya Nair"],
        ["ORD-8012", "2026-04-08", "East", "lumen monitor arm", "Paid", 4, 74.0, "priya nair"],
    ]
    write_csv(DATA / "dirty_orders.csv", columns, rows)
    project = {
        "version": 1,
        "name": "Tutorial 08 - Text, Dates, Fill, Rank, and Running Totals",
        "description": (
            "Clean messy text, extract an order number with a regular expression, add or subtract dates, "
            "fill empty cells, rank rows, add running totals, and add a column with a small Python "
            "plugin. Preview shows every result without writing exports; Run writes "
            "exports/08_orders_enriched.csv. " + GUIDE
        ),
        "steps": [
            source("t08_source", "Load dirty_orders.csv", "data/dirty_orders.csv"),
            step("t08_clean", "clean_text", "Clean region, product, status, and rep text", {
                "columns": ["region", "product", "status", "support_rep"],
                "trim": True, "collapse_spaces": True, "case": "title", "find": "", "replace": "",
            }),
            step("t08_order_number", "regex_extract", "Extract the order number", {
                "column": "order_id", "pattern": "^ORD-(\\d+)$", "group": 1,
                "ignore_case": False, "target": "order_number",
            }),
            step("t08_ship_date", "date_math", "Ship date: add 3 days", {
                "column": "order_date", "mode": "shift", "unit": "days", "amount": 3,
                "other_column": "", "target": "ship_date",
            }),
            step("t08_shipping_days", "date_math", "Days from order to ship", {
                "column": "ship_date", "mode": "diff", "unit": "days", "amount": 0,
                "other_column": "order_date", "target": "shipping_days",
            }),
            step("t08_fill_status", "fill_empty", "Fill empty status with Pending", {
                "columns": ["status"], "method": "value", "value": "Pending", "source_column": "",
            }),
            step("t08_fill_rep", "fill_empty", "Fill empty rep from the row above", {
                "columns": ["support_rep"], "method": "forward", "value": "", "source_column": "",
            }),
            step("t08_revenue", "derive", "Calculate revenue", {
                "column": "revenue", "expression": "round([units] * [unit_price], 2)", "type": "number",
            }),
            step("t08_sort", "sort", "Sort by region and revenue", {
                "keys": [{"column": "region", "direction": "asc"}, {"column": "revenue", "direction": "desc"}],
            }),
            step("t08_rank", "rank", "Rank orders by revenue in each region", {
                "mode": "rank", "column": "revenue", "direction": "desc",
                "group_by": ["region"], "target": "region_rank",
            }),
            step("t08_running", "running_total", "Running revenue by region", {
                "column": "revenue", "group_by": ["region"], "target": "running_revenue",
            }),
            step("t08_check", "check", "Check enriched orders", {
                "checks": [
                    {"type": "row_count", "op": "eq", "value": 12},
                    {"type": "no_empty", "column": "order_number"},
                    {"type": "no_empty", "column": "region"},
                    {"type": "no_empty", "column": "status"},
                    {"type": "unique", "columns": ["order_id"]},
                    {"type": "allowed", "column": "region", "values": "North, South, East, West"},
                ],
            }),
            export("t08_export", "Export 08_orders_enriched.csv", "exports/08_orders_enriched.csv"),
            step("t08_priority", "plugin", "Add priority label with a plugin", {
                "path": "plugins/add_priority.py", "function": "transform",
                "params": {"high_threshold": "500", "label": "High"},
            }),
        ],
    }
    write_project("08_text_dates_ranking.pymorph", project)


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    build_shared_data()
    build_t01()
    build_t02()
    build_t03()
    build_t04()
    build_t05()
    build_t06()
    build_t07()
    build_t08()
    print(f"Wrote tutorial projects to {OUT}")
    for path in sorted(OUT.glob("*.pymorph")):
        print(" -", path.name)


if __name__ == "__main__":
    main()
