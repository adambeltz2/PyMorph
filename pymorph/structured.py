"""Shared JSON and XML parsing for files, API responses, and future steps.

Both parsers turn nested documents into the flat Table used by the engine.
JSON record paths are dot or bracket paths such as ``data.items`` or ``$.data.items[0]``.
XML row paths are slash paths such as ``orders/order`` or ``//order``.
"""

from __future__ import annotations

import json
import math
import re
import xml.etree.ElementTree as ET
from typing import Any

from .table import StepError, Table


def unique_headers(raw: list[Any]) -> list[str]:
    headers: list[str] = []
    used: set[str] = set()
    for index, value in enumerate(raw):
        base = str(value).strip() if value is not None else ""
        if not base:
            base = f"Column {index + 1}"
        name = base
        counter = 2
        while name in used:
            name = f"{base}_{counter}"
            counter += 1
        used.add(name)
        headers.append(name)
    return headers


def _json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _json_scalar(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _select_json_path(payload: Any, record_path: str) -> Any:
    text = str(record_path or "").strip()
    if not text or text == "$":
        return payload
    if text.startswith("$"):
        text = text[1:]
    tokens = [token for token in re.split(r"[.\[\]]+", text) if token]
    current = payload
    for token in tokens:
        if isinstance(current, list):
            try:
                index = int(token)
            except ValueError:
                raise StepError(f"Records path '{record_path}' expects a list index, not '{token}'.") from None
            if index < 0 or index >= len(current):
                raise StepError(f"Records path '{record_path}' points past the end of the JSON list.") from None
            current = current[index]
        elif isinstance(current, dict):
            if token not in current:
                raise StepError(f"Records path '{record_path}' was not found in the JSON data (missing '{token}').") from None
            current = current[token]
        else:
            raise StepError(f"Records path '{record_path}' cannot go into a plain value at '{token}'.") from None
    return current


def _flatten_json_record(record: dict[str, Any], flatten: bool, prefix: str = "") -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for raw_key, value in record.items():
        key = str(raw_key)
        name = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            if flatten:
                if value:
                    flat.update(_flatten_json_record(value, True, name))
                else:
                    flat[name] = "{}"
            else:
                flat[name] = _json_text(value)
        elif isinstance(value, list):
            flat[name] = _json_text(value)
        else:
            flat[name] = _json_scalar(value)
    return flat


def _table_from_records(records: list[dict[str, Any]], empty_message: str) -> Table:
    raw_columns: list[str] = []
    seen: set[str] = set()
    for record in records:
        for key in record.keys():
            if key not in seen:
                seen.add(key)
                raw_columns.append(key)
    if not raw_columns:
        raise StepError(empty_message)
    clean_columns = unique_headers(raw_columns)
    key_for_column = dict(zip(clean_columns, raw_columns))
    rows = [[record.get(key_for_column[column]) for column in clean_columns] for record in records]
    return Table(clean_columns, rows)


def json_to_table(payload: Any, record_path: str = "", flatten: bool = False) -> Table:
    """Turn a decoded JSON value into a Table.

    A blank record path uses the root. If the root is an object with exactly one
    list value, that list is used (the common {"rows": [...]} shape). Nested
    objects become dotted columns when flatten is True; lists stay JSON text.
    """
    selected = _select_json_path(payload, record_path)
    if not str(record_path or "").strip() and isinstance(selected, dict):
        list_values = [value for value in selected.values() if isinstance(value, list)]
        if len(list_values) == 1:
            selected = list_values[0]

    if isinstance(selected, dict):
        records = [selected]
    elif isinstance(selected, list):
        if not selected:
            raise StepError("The JSON data has no records at this path.")
        if all(isinstance(item, dict) for item in selected):
            records = selected
        elif any(isinstance(item, (dict, list)) for item in selected):
            raise StepError("JSON records must be objects, or all plain values. Check the records path.")
        else:
            return Table(["value"], [[_json_scalar(item)] for item in selected])
    else:
        raise StepError("JSON data at this path is not a list or object of records.")

    flat_records = [_flatten_json_record(record, flatten) for record in records]
    return _table_from_records(flat_records, "The JSON records have no fields.")


def _local_name(tag: Any) -> str:
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]


def _xml_is_leaf(element: ET.Element) -> bool:
    return len(element) == 0 and not element.attrib


def _xml_text(element: ET.Element) -> str | None:
    text = (element.text or "").strip()
    return text if text else None


def _xml_fields(element: ET.Element) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for attribute, value in element.attrib.items():
        name = _local_name(attribute)
        if name:
            fields[f"@{name}"] = value
    grouped: dict[str, list[ET.Element]] = {}
    for child in list(element):
        name = _local_name(child.tag)
        if name:
            grouped.setdefault(name, []).append(child)
    if len(element) == 0:
        text = _xml_text(element)
        if text is not None:
            fields["value"] = text
    for name, group in grouped.items():
        if len(group) == 1:
            child = group[0]
            if _xml_is_leaf(child):
                fields[name] = _xml_text(child)
            else:
                for key, value in _xml_fields(child).items():
                    fields[f"{name}.{key}"] = value
        else:
            values = [_xml_text(child) if _xml_is_leaf(child) else _xml_fields(child) for child in group]
            fields[name] = _json_text(values)
    return fields


def _xml_row_path_parts(row_path: str) -> list[str]:
    return [part for part in str(row_path or "").strip().split("/") if part and part != "."]


def _xml_path_matches(chain: list[str], parts: list[str]) -> bool:
    if len(chain) < len(parts):
        return False
    tail = chain[-len(parts):]
    return all(wanted == "*" or wanted == name for wanted, name in zip(parts, tail))


def _find_xml_rows(root: ET.Element, row_path: str) -> list[ET.Element]:
    parts = _xml_row_path_parts(row_path)
    if parts:
        matches: list[ET.Element] = []

        def walk(element: ET.Element, chain: list[str]) -> None:
            current = chain + [_local_name(element.tag)]
            if _xml_path_matches(current, parts):
                matches.append(element)
            for child in list(element):
                if _local_name(child.tag):
                    walk(child, current)

        walk(root, [])
        if not matches:
            raise StepError(f"No XML elements match the row path '{row_path}'.")
        return matches

    def first_repeated(element: ET.Element) -> list[ET.Element] | None:
        grouped: dict[str, list[ET.Element]] = {}
        for child in list(element):
            name = _local_name(child.tag)
            if name:
                grouped.setdefault(name, []).append(child)
        for group in grouped.values():
            if len(group) >= 2:
                return group
        for child in list(element):
            found = first_repeated(child)
            if found is not None:
                return found
        return None

    repeated = first_repeated(root)
    return repeated if repeated is not None else [root]


def xml_to_table(data: bytes | str, row_path: str = "") -> Table:
    """Turn XML bytes or text into a Table.

    The row path matches slash-separated element names against the end of each
    element's path; a leading "/" or "//" is allowed and "*" matches any one
    element name. Leave row_path blank to use the first repeated sibling element,
    or the root element when nothing repeats. XML namespaces use local names.
    Attributes become @name columns. Nested single elements become dotted columns.
    Repeated sibling elements stay together as JSON list text.
    """
    raw = data.encode("utf-8") if isinstance(data, str) else bytes(data)
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise StepError(f"Invalid XML: {exc}") from None
    rows = _find_xml_rows(root, row_path)
    records: list[dict[str, Any]] = []
    for row in rows:
        fields = _xml_fields(row)
        if not fields:
            fields = {"value": _xml_text(row)}
        records.append(fields)
    return _table_from_records(records, "The XML rows have no fields to use as columns.")
