"""Core table type and shared value helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class MorphError(Exception):
    """Base class for errors that are safe to show to a user."""


class StepError(MorphError):
    """A workflow step could not run."""


class ProjectError(MorphError):
    """A project file could not be read or written."""


@dataclass
class Table:
    columns: list[str]
    rows: list[list[Any]]

    def __post_init__(self) -> None:
        self.columns = list(self.columns)
        cleaned: list[list[Any]] = []
        width = len(self.columns)
        for row in self.rows:
            values = list(row)
            if len(values) != width:
                raise ValueError("Every row must have the same number of cells as there are columns.")
            cleaned.append(values)
        self.rows = cleaned


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def cell_text(value: Any) -> str:
    """Convert a cell to text for display, expressions, and CSV output."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return str(value)


def json_safe(value: Any) -> Any:
    """Return a value that JSON can encode without losing table structure."""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return None
        return value
    return str(value)
