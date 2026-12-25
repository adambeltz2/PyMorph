"""A small, safe expression language for calculated columns."""

from __future__ import annotations

import ast
import difflib
import keyword
import math
import re
from typing import Any, Callable


class ExpressionError(Exception):
    """A calculated-column expression is invalid or cannot be evaluated."""


_BRACKET_RE = re.compile(r"\[([^\[\]\n]+)\]")
_NUMERIC_LITERAL_RE = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)$")


def _looks_like_list_literal(raw: str) -> bool:
    """Tell [Column] references apart from Python list literals like ['a', 'b']."""
    text = raw.strip()
    if not text:
        return False
    if text[0] in ("'", '"') or "," in text:
        return True
    if _NUMERIC_LITERAL_RE.match(text) or text in ("True", "False", "None"):
        return True
    return False


def _format_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return str(value)


def _as_text(value: Any) -> str:
    return _format_value(value)


def _to_number(value: Any, name: str = "value") -> float | int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        text = value.strip()
        if text == "":
            raise ExpressionError(f"{name} is empty and cannot be used as a number.")
        try:
            if re.fullmatch(r"[+-]?\d+", text):
                return int(text)
            number = float(text)
        except ValueError:
            raise ExpressionError(f"'{text}' is not a number.") from None
        if not math.isfinite(number):
            raise ExpressionError("The number is not finite.")
        return number
    raise ExpressionError(f"{name} is not a number.")


def _fn_round(value: Any, digits: Any = None) -> Any:
    if value is None:
        return None
    number = _to_number(value)
    if digits is None:
        return round(number)
    places = int(_to_number(digits, "digits"))
    return round(number, places)


def _fn_abs(value: Any) -> Any:
    return None if value is None else abs(_to_number(value))


def _fn_int(value: Any) -> Any:
    if value is None:
        return None
    return int(_to_number(value))


def _fn_float(value: Any) -> Any:
    if value is None:
        return None
    return float(_to_number(value))


def _fn_str(value: Any) -> Any:
    return None if value is None else _format_value(value)


def _fn_upper(value: Any) -> Any:
    return None if value is None else _as_text(value).upper()


def _fn_lower(value: Any) -> Any:
    return None if value is None else _as_text(value).lower()


def _fn_trim(value: Any) -> Any:
    return None if value is None else _as_text(value).strip()


def _fn_len(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, (str, list, tuple)):
        return len(value)
    return len(_as_text(value))


def _fn_concat(*values: Any) -> str:
    return "".join(_as_text(value) for value in values)


def _fn_coalesce(*values: Any) -> Any:
    for value in values:
        if value is not None:
            return value
    return None


def _fn_ifelse(condition: Any, when_true: Any, when_false: Any) -> Any:
    return when_true if condition else when_false


def _fn_replace(value: Any, old: Any, new: Any) -> Any:
    if value is None:
        return None
    old_text = _as_text(old)
    if old_text == "":
        raise ExpressionError("replace() needs a non-empty search text.")
    return _as_text(value).replace(old_text, _as_text(new))


def _fn_left(value: Any, count: Any) -> Any:
    if value is None:
        return None
    return _as_text(value)[: int(_to_number(count, "count"))]


def _fn_right(value: Any, count: Any) -> Any:
    if value is None:
        return None
    length = int(_to_number(count, "count"))
    if length <= 0:
        return ""
    return _as_text(value)[-length:]


FUNCTIONS: dict[str, Callable[..., Any]] = {
    "round": _fn_round,
    "abs": _fn_abs,
    "int": _fn_int,
    "float": _fn_float,
    "str": _fn_str,
    "upper": _fn_upper,
    "lower": _fn_lower,
    "trim": _fn_trim,
    "len": _fn_len,
    "concat": _fn_concat,
    "coalesce": _fn_coalesce,
    "ifelse": _fn_ifelse,
    "replace": _fn_replace,
    "left": _fn_left,
    "right": _fn_right,
}

FUNCTION_REFERENCE = [
    ("round(x, digits)", "Round a number. The number of digits is optional."),
    ("abs(x)", "Absolute value."),
    ("int(x)", "Cut decimals to make a whole number."),
    ("float(x)", "Convert to a decimal number."),
    ("str(x)", "Convert to text."),
    ("upper(x)", "UPPER CASE text."),
    ("lower(x)", "lower case text."),
    ("trim(x)", "Remove spaces at both ends."),
    ("len(x)", "Number of characters."),
    ("concat(a, b, ...)", "Join values as text."),
    ("coalesce(a, b, ...)", "First value that is not empty."),
    ("ifelse(cond, yes, no)", "Pick one value based on a condition."),
    ("replace(x, old, new)", "Replace part of a text."),
    ("left(x, n)", "First n characters."),
    ("right(x, n)", "Last n characters."),
]

_BIN_SYMBOLS = {
    ast.Add: "+",
    ast.Sub: "-",
    ast.Mult: "*",
    ast.Div: "/",
    ast.FloorDiv: "//",
    ast.Mod: "%",
    ast.Pow: "**",
}

_BIN_OPS: dict[type, Callable[[Any, Any], Any]] = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.FloorDiv: lambda a, b: a // b,
    ast.Mod: lambda a, b: a % b,
    ast.Pow: lambda a, b: a**b,
}

_CMP_OPS: dict[type, Callable[[Any, Any], bool]] = {
    ast.Eq: lambda a, b: a == b,
    ast.NotEq: lambda a, b: a != b,
    ast.Lt: lambda a, b: a < b,
    ast.LtE: lambda a, b: a <= b,
    ast.Gt: lambda a, b: a > b,
    ast.GtE: lambda a, b: a >= b,
    ast.Is: lambda a, b: a is b,
    ast.IsNot: lambda a, b: a is not b,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
}

_CMP_SYMBOLS = {
    ast.Eq: "=",
    ast.NotEq: "!=",
    ast.Lt: "<",
    ast.LtE: "<=",
    ast.Gt: ">",
    ast.GtE: ">=",
    ast.Is: "is",
    ast.IsNot: "is not",
    ast.In: "in",
    ast.NotIn: "not in",
}

_ALLOWED_NODES = (
    ast.Expression,
    ast.Constant,
    ast.Name,
    ast.Load,
    ast.BinOp,
    ast.UnaryOp,
    ast.BoolOp,
    ast.Compare,
    ast.IfExp,
    ast.Call,
    ast.List,
    ast.Tuple,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Pow,
    ast.UAdd,
    ast.USub,
    ast.Not,
    ast.And,
    ast.Or,
    ast.Eq,
    ast.NotEq,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.Is,
    ast.IsNot,
    ast.In,
    ast.NotIn,
)


def _type_name(value: Any) -> str:
    if value is None:
        return "empty"
    if isinstance(value, bool):
        return "true/false"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "text"
    if isinstance(value, (list, tuple)):
        return "list"
    return type(value).__name__


class CompiledExpression:
    """A parsed, checked expression that can be evaluated against rows."""

    def __init__(self, expression: str, columns: list[str]) -> None:
        self.expression = expression
        self.columns = list(columns)
        column_set = set(columns)
        token_refs: dict[str, int] = {}

        def replace_ref(match: re.Match[str]) -> str:
            raw_name = match.group(1)
            name = raw_name if raw_name in column_set else raw_name.strip()
            if name not in column_set:
                if raw_name not in column_set and _looks_like_list_literal(raw_name):
                    return match.group(0)  # A list literal, not a column reference.
                suggestion = difflib.get_close_matches(name, columns, n=1, cutoff=0.5)
                extra = f" Did you mean [{suggestion[0]}]?" if suggestion else ""
                raise ExpressionError(f"Unknown column '{name}' in the expression.{extra}")
            token = f"__col_{columns.index(name)}"
            token_refs[token] = columns.index(name)
            return token

        prepared = _BRACKET_RE.sub(replace_ref, expression)
        try:
            tree = ast.parse(prepared, mode="eval")
        except SyntaxError as exc:
            detail = exc.msg or "invalid syntax"
            raise ExpressionError(f"Invalid expression: {detail}.") from None
        self.refs: dict[str, int] = dict(token_refs)
        self._check(tree, column_set)
        self.tree = tree

    def _check(self, tree: ast.Expression, column_set: set[str]) -> None:
        call_function_nodes = {
            id(node.func)
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        for node in ast.walk(tree):
            if not isinstance(node, _ALLOWED_NODES):
                friendly = type(node).__name__
                if isinstance(node, ast.Attribute):
                    friendly = "attribute access (a dot after a value)"
                elif isinstance(node, ast.Subscript):
                    friendly = "square brackets after a value"
                elif isinstance(node, ast.Lambda):
                    friendly = "lambda"
                elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
                    friendly = "a comprehension"
                raise ExpressionError(f"This expression uses unsupported syntax: {friendly}.")
            if isinstance(node, ast.Constant) and not isinstance(node.value, (int, float, str, bool, type(None))):
                raise ExpressionError("Only numbers, text, true/false, and empty values can be used in an expression.")
            if isinstance(node, ast.Call):
                if not isinstance(node.func, ast.Name):
                    raise ExpressionError("Only built-in functions can be called.")
                if node.keywords:
                    raise ExpressionError("Functions do not take named arguments.")
                if node.func.id not in FUNCTIONS:
                    available = ", ".join(sorted(FUNCTIONS))
                    raise ExpressionError(f"Unknown function '{node.func.id}'. Available functions: {available}.")
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                if id(node) in call_function_nodes:
                    continue
                name = node.id
                if name in self.refs:
                    continue
                if name.startswith("__col_"):
                    continue
                if name in column_set:
                    if keyword.iskeyword(name) or name in FUNCTIONS:
                        raise ExpressionError(f"Use [{name}] to refer to the column named '{name}'.")
                    if name.isidentifier():
                        self.refs[name] = self.columns.index(name)
                        continue
                if name in FUNCTIONS:
                    # It must be the function part of a Call. A bare name is an error.
                    raise ExpressionError(f"Function '{name}' must be called with parentheses, for example {name}(...).")
                suggestion = difflib.get_close_matches(name, self.columns, n=1, cutoff=0.5)
                extra = f" Did you mean [{suggestion[0]}]?" if suggestion else ""
                raise ExpressionError(f"Unknown column or name '{name}'. Use [Column name] for columns.{extra}")

    def __call__(self, row: list[Any]) -> Any:
        env = {name: row[index] for name, index in self.refs.items()}
        return self._eval(self.tree.body, env)

    def _eval(self, node: ast.AST, env: dict[str, Any]) -> Any:
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            if node.id not in env:
                raise ExpressionError(f"Unknown name '{node.id}'.")
            return env[node.id]
        if isinstance(node, ast.List):
            return [self._eval(item, env) for item in node.elts]
        if isinstance(node, ast.Tuple):
            return tuple(self._eval(item, env) for item in node.elts)
        if isinstance(node, ast.UnaryOp):
            operand = self._eval(node.operand, env)
            if isinstance(node.op, ast.Not):
                return not operand
            if operand is None:
                return None
            try:
                result = +operand if isinstance(node.op, ast.UAdd) else -operand
            except TypeError:
                raise ExpressionError(f"Cannot use a minus or plus sign with {_type_name(operand)}.") from None
            return result
        if isinstance(node, ast.BinOp):
            left = self._eval(node.left, env)
            right = self._eval(node.right, env)
            if left is None or right is None:
                return None
            symbol = _BIN_SYMBOLS.get(type(node.op), "?")
            if isinstance(left, str) and isinstance(right, str) and isinstance(node.op, ast.Add):
                return left + right
            if not (isinstance(left, (int, float)) and isinstance(right, (int, float))):
                raise ExpressionError(f"Cannot use '{symbol}' with {_type_name(left)} and {_type_name(right)}.")
            try:
                result = _BIN_OPS[type(node.op)](left, right)
            except ZeroDivisionError:
                raise ExpressionError("Division by zero.") from None
            except (TypeError, ValueError, OverflowError):
                raise ExpressionError(
                    f"Cannot use '{symbol}' with {_type_name(left)} and {_type_name(right)}."
                ) from None
            except Exception:
                raise ExpressionError("The math operation could not be completed.") from None
            if isinstance(result, complex):
                raise ExpressionError("The result is a complex number, which is not supported.")
            if isinstance(result, float) and not math.isfinite(result):
                raise ExpressionError("The result is not a finite number.")
            return result
        if isinstance(node, ast.BoolOp):
            if isinstance(node.op, ast.And):
                result: Any = True
                for value_node in node.values:
                    result = self._eval(value_node, env)
                    if not result:
                        return result
                return result
            result = False
            for value_node in node.values:
                result = self._eval(value_node, env)
                if result:
                    return result
            return result
        if isinstance(node, ast.Compare):
            left = self._eval(node.left, env)
            for op, comparator in zip(node.ops, node.comparators):
                right = self._eval(comparator, env)
                if isinstance(op, (ast.In, ast.NotIn)) and right is None:
                    raise ExpressionError("Cannot use 'in' with an empty value on the right side.")
                if isinstance(op, (ast.Lt, ast.LtE, ast.Gt, ast.GtE)) and (left is None or right is None):
                    matched = False
                else:
                    try:
                        matched = _CMP_OPS[type(op)](left, right)
                    except TypeError:
                        raise ExpressionError(
                            f"Cannot compare {_type_name(left)} with {_type_name(right)} using '{_CMP_SYMBOLS[type(op)]}'."
                        ) from None
                if not matched:
                    return False
                left = right
            return True
        if isinstance(node, ast.IfExp):
            return self._eval(node.body, env) if self._eval(node.test, env) else self._eval(node.orelse, env)
        if isinstance(node, ast.Call):
            assert isinstance(node.func, ast.Name)
            function_name = node.func.id
            function = FUNCTIONS[function_name]
            arguments = [self._eval(argument, env) for argument in node.args]
            try:
                return function(*arguments)
            except ExpressionError:
                raise
            except ZeroDivisionError:
                raise ExpressionError("Division by zero.") from None
            except (TypeError, ValueError, OverflowError):
                raise ExpressionError(f"Could not call {function_name}() with these arguments.") from None
        raise ExpressionError("This expression is not supported.")


def compile_expression(expression: str, columns: list[str]) -> CompiledExpression:
    text = str(expression or "").strip()
    if not text:
        raise ExpressionError("Enter an expression for the new column.")
    return CompiledExpression(text, columns)
