"""Alarm rules and the single health verdict shown on the panel."""
from __future__ import annotations

import operator
from datetime import datetime

OPS = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt,
       "==": operator.eq, "!=": operator.ne}

SEVERITY_RANK = {"good": 0, "info": 0, "warning": 1, "warn": 1, "critical": 2, "bad": 2}
STATE_FOR = {"warning": "warn", "critical": "bad", "info": "good"}


def _compare(value, op: str, limit) -> bool:
    fn = OPS.get(op)
    if fn is None:
        raise ValueError(f"unknown operator: {op}")
    try:
        return bool(fn(value, limit))
    except TypeError:
        return False


def evaluate(rules: list[dict] | None, data: dict) -> list[dict]:
    active = []
    for rule in rules or []:
        value = _dig(data, rule.get("path", ""))
        if value is None:
            missing = rule.get("missing")
            if missing:
                severity = str(missing)
                active.append({
                    "id": rule.get("id", rule.get("path", "alarm")),
                    "severity": severity,
                    "state": STATE_FOR.get(severity, "warn"),
                    "message": rule.get("missing_message") or f"{rule.get('path')} is unavailable",
                    "value": None,
                    "limit": rule.get("value"),
                })
            continue
        limit = rule.get("value")
        try:
            if not _compare(value, str(rule.get("op", ">=")), limit):
                continue
        except (TypeError, ValueError):
            continue
        severity = str(rule.get("severity", "warning"))
        active.append({
            "id": rule.get("id", rule.get("path", "alarm")),
            "severity": severity,
            "state": STATE_FOR.get(severity, "warn"),
            "message": rule.get("message") or f"{rule.get('path')} {rule.get('op', '>=')} {limit}",
            "value": value,
            "limit": limit,
        })
    active.sort(key=lambda a: SEVERITY_RANK.get(a["severity"], 1), reverse=True)
    return active


def summary(active: list[dict], now: datetime | None = None) -> dict:
    if not active:
        return {"state": "good", "verdict": "All systems normal", "count": 0,
                "active": [], "checked_at": (now or datetime.now()).isoformat(timespec="seconds")}
    worst = "bad" if any(SEVERITY_RANK.get(a["severity"]) == 2 for a in active) else "warn"
    first = active[0]["message"]
    verdict = first if len(active) == 1 else f"{first} (+{len(active) - 1})"
    return {
        "state": worst,
        "verdict": verdict,
        "count": len(active),
        "active": active,
        "checked_at": (now or datetime.now()).isoformat(timespec="seconds"),
    }


def _dig(data, path: str):
    node = data
    for part in str(path).split("."):
        if not part:
            continue
        if isinstance(node, dict):
            node = node.get(part)
        elif isinstance(node, list):
            try:
                node = node[int(part)]
            except (IndexError, ValueError):
                return None
        else:
            return None
    return node
