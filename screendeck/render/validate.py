"""Theme linting: catch broken themes before they reach a panel."""
from __future__ import annotations

from .theme import Theme

WIDGETS = {
    "rect", "line", "text", "metric", "bar", "ring", "badge",
    "rows", "clock", "sparkline", "image",
}
NEEDS_BOX = WIDGETS
NUMERIC_BOX = ("x", "y", "w", "h")


def validate_theme(theme: Theme) -> list[str]:
    issues: list[str] = []
    if not theme.screens:
        issues.append("theme has no screens")
    for screen_id, screen in theme.screens.items():
        if screen.get("id") != screen_id:
            issues.append(f"{screen_id}: screen id mismatch")
        widgets = screen.get("widgets")
        if not isinstance(widgets, list) or not widgets:
            issues.append(f"{screen_id}: no widgets")
            continue
        for index, widget in enumerate(widgets):
            where = f"{screen_id}[{index}]"
            if not isinstance(widget, dict):
                issues.append(f"{where}: widget is not an object")
                continue
            kind = widget.get("type", "text")
            if not isinstance(kind, str):
                issues.append(f"{where}: widget type must be a string")
                kind = "text"
            if kind not in WIDGETS:
                issues.append(f"{where}: unknown widget type '{kind}' (falls back to text)")
            for key in NUMERIC_BOX:
                if kind in NEEDS_BOX and key not in widget:
                    issues.append(f"{where}: missing '{key}'")
                    break
                value = widget.get(key)
                if key in widget and not isinstance(value, (int, float)):
                    issues.append(f"{where}: '{key}' is not a number")
            x, y = widget.get("x", 0), widget.get("y", 0)
            w, h = widget.get("w", 0), widget.get("h", 0)
            if isinstance(x, (int, float)) and isinstance(w, (int, float)) and x + w > 1.02:
                issues.append(f"{where}: box overflows horizontally ({x}+{w})")
            if isinstance(y, (int, float)) and isinstance(h, (int, float)) and y + h > 1.02:
                issues.append(f"{where}: box overflows vertically ({y}+{h})")
            size = widget.get("size")
            if size is not None and (not isinstance(size, (int, float)) or not 0 < size < 1.5):
                issues.append(f"{where}: size must be a fraction like 0.08")
            if kind == "rows" and not isinstance(widget.get("columns"), list):
                issues.append(f"{where}: rows needs a columns list")
    if not isinstance(theme.palette, dict):
        issues.append("palette must be an object")
    return issues
