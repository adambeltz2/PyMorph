"""Project parameters.

A project can define named parameters. Steps use them as ``${name}`` inside
paths, SQL, filters, API paths, and other text settings. Values come from the
Run prompt, the CLI ``--param`` option, or the parameter default.
"""

from __future__ import annotations

import re
from typing import Any

from .table import ProjectError

PARAM_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
PARAM_REF_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
MAX_PARAMS = 50
MAX_PARAM_LENGTH = 4000


def clean_params(raw: Any) -> list[dict[str, str]]:
    """Validate and normalize the project's params list."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ProjectError("The project's 'params' value must be a list.")
    params: list[dict[str, str]] = []
    seen: set[str] = set()
    for index, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise ProjectError(f"Parameter {index} is not valid.")
        name = str(item.get("name") or "").strip()
        if not name:
            raise ProjectError(f"Parameter {index} has no name.")
        if not PARAM_NAME_RE.match(name):
            raise ProjectError(
                f"Parameter name '{name}' can use only letters, numbers, and underscores, and cannot start with a number."
            )
        if name in seen:
            raise ProjectError(f"Parameter name '{name}' is used more than once.")
        seen.add(name)
        default = item.get("default", "")
        default = "" if default is None else str(default)
        description = str(item.get("description") or "").strip()
        if len(default) > MAX_PARAM_LENGTH:
            raise ProjectError(f"Parameter '{name}' has a default value that is too long.")
        params.append({"name": name, "default": default, "description": description})
    if len(params) > MAX_PARAMS:
        raise ProjectError(f"A project can have at most {MAX_PARAMS} parameters.")
    return params


def parse_param_overrides(raw: Any) -> dict[str, str]:
    """Accept a dict, a list of 'NAME=VALUE' strings, or None. Returns a dict."""
    if raw is None:
        return {}
    if isinstance(raw, dict):
        result: dict[str, str] = {}
        for key, value in raw.items():
            name = str(key or "").strip()
            if not PARAM_NAME_RE.match(name):
                raise ProjectError(
                    f"Parameter name '{name}' can use only letters, numbers, and underscores, and cannot start with a number."
                )
            result[name] = "" if value is None else str(value)
        return result
    if isinstance(raw, (list, tuple)):
        result = {}
        for item in raw:
            text = str(item if item is not None else "")
            if "=" not in text:
                raise ProjectError(f"Parameter value '{text}' must use the form NAME=VALUE.")
            name, _, value = text.partition("=")
            name = name.strip()
            if not PARAM_NAME_RE.match(name):
                raise ProjectError(
                    f"Parameter name '{name}' can use only letters, numbers, and underscores, and cannot start with a number."
                )
            result[name] = value
        return result
    raise ProjectError("Run parameter values must be a dictionary or a list of NAME=VALUE items.")


def resolve_param_values(project: dict[str, Any], overrides: Any = None) -> dict[str, str]:
    """Return a value for every project parameter, or raise ProjectError."""
    values = parse_param_overrides(overrides)
    definitions = clean_params(project.get("params"))
    known = {item["name"] for item in definitions}
    unknown = sorted(name for name in values if name not in known)
    if unknown:
        raise ProjectError(
            f"Unknown parameter '{unknown[0]}'. Add it to the project parameters first."
        )
    resolved: dict[str, str] = {}
    for item in definitions:
        name = item["name"]
        if name in values and (values[name] != "" or item["default"] != ""):
            resolved[name] = values[name]
        elif item["default"] != "":
            resolved[name] = item["default"]
        else:
            raise ProjectError(
                f"Parameter '{name}' has no value. Set a default in the project, or pass a value before you run."
            )
    return resolved


def _substitute_value(value: Any, values: dict[str, str]) -> Any:
    if isinstance(value, str):
        if "${" not in value:
            return value

        def replace(match: re.Match[str]) -> str:
            name = match.group(1)
            if name in values:
                return values[name]
            return match.group(0)

        return PARAM_REF_RE.sub(replace, value)
    if isinstance(value, list):
        return [_substitute_value(item, values) for item in value]
    if isinstance(value, dict):
        return {key: _substitute_value(item, values) for key, item in value.items()}
    return value


def apply_params(project: dict[str, Any], overrides: Any = None) -> tuple[dict[str, Any], dict[str, str]]:
    """Return a copy of the project with parameter references replaced.

    Only names defined in the project's ``params`` list are replaced. Other
    ``${NAME}`` references stay as they are, so ``.env`` secrets keep working.
    """
    values = resolve_param_values(project, overrides)
    if not values:
        return project, values
    updated = dict(project)
    updated["connections"] = _substitute_value(project.get("connections") or [], values)
    updated["api_connections"] = _substitute_value(project.get("api_connections") or [], values)
    updated["steps"] = _substitute_value(project.get("steps") or [], values)
    return updated, values
