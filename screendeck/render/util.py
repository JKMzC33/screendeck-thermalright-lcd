"""Small template helpers shared by widgets."""
from __future__ import annotations

import re

TOKEN = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")


def resolve(data, path: str | None):
    """Read `a.b.0.c` from a nested dict/list. Missing keys give None."""
    if path is None or path == "":
        return data
    node = data
    for part in str(path).split("."):
        if part == "":
            continue
        try:
            if isinstance(node, dict):
                node = node[part]
            elif isinstance(node, (list, tuple)):
                node = node[int(part)]
            else:
                return None
        except (KeyError, IndexError, ValueError, TypeError):
            return None
    return node


def fmt(value, spec: str | None) -> str:
    if value is None:
        return ""
    if not spec:
        if isinstance(value, float):
            return f"{value:g}"
        return str(value)
    try:
        return format(value, spec)
    except (ValueError, TypeError):
        return str(value)


def hms(seconds) -> str:
    try:
        seconds = int(float(seconds))
    except (TypeError, ValueError):
        return "-"
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def gb(value) -> str:
    try:
        return f"{float(value):.0f} GB"
    except (TypeError, ValueError):
        return "-"


FILTERS = {"hms": hms, "gb": gb, "int": lambda v: fmt(v, ".0f"), "one": lambda v: fmt(v, ".1f")}


def interpolate(text, data) -> str:
    """Replace {{ path }} and {{ path|filter }} tokens."""
    if not isinstance(text, str):
        return text

    def repl(match: re.Match) -> str:
        expr = match.group(1).strip()
        path, _, filter_name = expr.partition("|")
        value = resolve(data, path.strip())
        if filter_name:
            fn = FILTERS.get(filter_name.strip())
            if fn:
                return fn(value)
        return fmt(value, None)

    return TOKEN.sub(repl, text)


def truthy(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() not in ("", "0", "false", "none", "null", "no")
    return bool(value)
