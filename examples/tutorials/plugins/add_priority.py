"""Tutorial plugin: add a priority label from the revenue column.

The plugin step calls ``transform(table, params)``. ``table`` is a copy of the
table from the previous step. ``params`` holds the text values from the step's
Params list. Return a Table, or a (columns, rows) pair.
"""

from pymorph.table import Table


def transform(table, params):
    """Add a priority column: 'High' when revenue is at least the threshold."""
    threshold_text = str(params.get("high_threshold") or "500").strip()
    try:
        threshold = float(threshold_text)
    except ValueError:
        threshold = 500.0
    label = str(params.get("label") or "High").strip() or "High"
    if "revenue" in table.columns:
        revenue_index = table.columns.index("revenue")
    else:
        revenue_index = None
    rows = []
    for row in table.rows:
        new_row = list(row)
        value = 0.0
        if revenue_index is not None:
            try:
                value = float(row[revenue_index])
            except (TypeError, ValueError):
                value = 0.0
        new_row.append(label if value >= threshold else "Standard")
        rows.append(new_row)
    return Table(table.columns + ["priority"], rows)
