from datetime import datetime

from screendeck.engine import brightness_at, in_window
from screendeck.health import evaluate, summary

DATA = {"system": {"disk": {"percent": 85.0}, "gpu": None, "mem": {"percent": 50.0}}}


def test_threshold_rule_matches():
    rules = [{"id": "disk", "path": "system.disk.percent", "op": ">=", "value": 80,
              "severity": "warning", "message": "Disk almost full"}]
    active = evaluate(rules, DATA)
    assert len(active) == 1
    assert active[0]["state"] == "warn"
    assert summary(active)["state"] == "warn"


def test_missing_value_is_ignored():
    rules = [{"id": "gpu", "path": "system.gpu.temp", "op": ">=", "value": 70}]
    assert evaluate(rules, DATA) == []


def test_critical_wins():
    rules = [
        {"id": "a", "path": "system.disk.percent", "op": ">", "value": 1, "severity": "warning"},
        {"id": "b", "path": "system.mem.percent", "op": ">", "value": 1, "severity": "critical"},
    ]
    active = evaluate(rules, DATA)
    assert summary(active)["state"] == "bad"
    assert summary(active)["count"] == 2


def test_no_alarms_is_good():
    assert summary([])["state"] == "good"


def test_window_crosses_midnight():
    assert in_window(datetime(2026, 1, 1, 23, 45), "22:00", "07:00")
    assert in_window(datetime(2026, 1, 1, 2, 0), "22:00", "07:00")
    assert not in_window(datetime(2026, 1, 1, 12, 0), "22:00", "07:00")


def test_brightness_day_night_off():
    cfg = {"day": 100, "night": 40, "off": 5, "off_hours": ["23:00", "06:00"]}
    assert brightness_at(cfg, datetime(2026, 1, 1, 12, 0), ["07:00", "23:00"]) == 1.0
    assert brightness_at(cfg, datetime(2026, 1, 1, 7, 30), ["07:00", "23:00"]) == 1.0
    assert brightness_at(cfg, datetime(2026, 1, 1, 6, 30), ["07:00", "23:00"]) == 0.4
    assert brightness_at(cfg, datetime(2026, 1, 1, 23, 30), ["07:00", "23:00"]) == 0.05


def test_missing_value_can_raise_alarm():
    rules = [{"id": "gpu", "path": "system.gpu.temp", "op": ">=", "value": 70,
              "severity": "warning", "missing": "critical",
              "missing_message": "GPU sensor missing"}]
    active = evaluate(rules, {"system": {"gpu": None}})
    assert len(active) == 1
    assert active[0]["severity"] == "critical"
    assert "sensor" in active[0]["message"]
