"""Configuration: one JSON file, validated on load, safe defaults."""
from __future__ import annotations

import copy
import json
import os
import tempfile
from pathlib import Path

DEFAULTS: dict = {
    "device": {
        "driver": "sim",
        "name": "Simulated panel",
        "width": 1920,
        "height": 462,
        "out": "sim-out",
    },
    "theme": "matrix",
    "profile": "diag",
    "profiles": {
        "diag": {"label": "Diagnostyka", "screens": ["status", "server", "network", "containers"]},
        "cinema": {"label": "Filmowy", "screens": ["cinema"]},
    },
    "providers": [
        {"type": "system", "name": "system", "interval": 2},
        {"type": "docker", "name": "docker", "interval": 10, "socket": "/var/run/docker.sock"},
    ],
    "alarms": [
        {"id": "disk", "path": "system.disk.percent", "op": ">=", "value": 80,
         "severity": "warning", "message": "Dysk prawie pełny"},
        {"id": "mem", "path": "system.mem.percent", "op": ">=", "value": 92,
         "severity": "critical", "message": "Brak wolnej pamięci"},
        {"id": "gpu-temp", "path": "system.gpu.temp", "op": ">=", "value": 78,
         "severity": "critical", "message": "Grafika za gorąca"},
        {"id": "docker", "path": "docker.unhealthy", "op": ">", "value": 0,
         "severity": "warning", "message": "Kontener niezdrowy"},
    ],
    "active_hours": ["07:00", "23:30"],
    "brightness": {"day": 100, "night": 45, "off": 8},
    "web": {"bind": "127.0.0.1", "port": 8087, "pin": None},
    "fps": 1.0,
    "dwell": 15,
    "screen_dwell": {},
    "alarm_screen": "status",
    "alarm_dwell": 15,
}


class ConfigError(ValueError):
    """User-facing configuration problem."""


def deep_merge(base: dict, patch: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (patch or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


class Config:
    def __init__(self, data: dict, path: str | Path | None = None) -> None:
        self.data = data
        self.path = Path(path).expanduser() if path else None
        self.validate()

    # -- mapping sugar -------------------------------------------------
    def __getitem__(self, key):
        return self.data[key]

    def get(self, key, default=None):
        return self.data.get(key, default)

    # -- io ------------------------------------------------------------
    @classmethod
    def load(cls, path: str | Path | None = None) -> Config:
        if path is None:
            return cls(copy.deepcopy(DEFAULTS))
        path = Path(path).expanduser()
        if not path.exists():
            return cls(copy.deepcopy(DEFAULTS), path)
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ConfigError(f"{path}: {exc}") from exc
        return cls(deep_merge(DEFAULTS, raw), path)

    def save(self, path: str | Path | None = None) -> Path:
        target = Path(path).expanduser() if path else self.path
        if target is None:
            raise ConfigError("no config path")
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".config-", suffix=".json")
        os.close(fd)
        try:
            Path(tmp).write_text(json.dumps(self.data, indent=2, ensure_ascii=False) + "\n",
                                 encoding="utf-8")
            os.replace(tmp, target)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        self.path = target
        return target

    # -- validation ----------------------------------------------------
    def validate(self) -> None:
        data = self.data
        device = data.get("device")
        if not isinstance(device, dict):
            raise ConfigError("device must be an object")
        if not str(device.get("driver", "")).strip():
            raise ConfigError("device.driver is required")
        for key in ("width", "height"):
            try:
                value = int(device.get(key, 0))
            except (TypeError, ValueError) as exc:
                raise ConfigError(f"device.{key} must be a number") from exc
            if not 32 <= value <= 4096:
                raise ConfigError(f"device.{key} must be between 32 and 4096 px")
        if not isinstance(data.get("profiles"), dict) or not data["profiles"]:
            raise ConfigError("profiles must be a non-empty object")
        if len(data["profiles"]) > 20:
            raise ConfigError("at most 20 profiles")
        for name, profile in data["profiles"].items():
            screens = (profile or {}).get("screens") or []
            if not isinstance(screens, list) or len(screens) > 32:
                raise ConfigError(f"profile {name}: screens must be a list of at most 32 ids")
        if data.get("profile") not in data["profiles"]:
            raise ConfigError(f"profile '{data.get('profile')}' is not defined")
        if not isinstance(data.get("providers"), list) or len(data["providers"]) > 20:
            raise ConfigError("providers must be a list of at most 20 items")
        for item in data["providers"]:
            if not isinstance(item, dict) or not item.get("type"):
                raise ConfigError("each provider needs a type")
        if len(data.get("alarms") or []) > 100:
            raise ConfigError("at most 100 alarm rules")
        for key, low, high in (("fps", 0.1, 30), ("dwell", 1, 3600)):
            try:
                value = float(data.get(key, 0))
            except (TypeError, ValueError) as exc:
                raise ConfigError(f"{key} must be a number") from exc
            if not low <= value <= high:
                raise ConfigError(f"{key} must be between {low} and {high}")
        web = data.get("web") or {}
        if not isinstance(web, dict):
            raise ConfigError("web must be an object")
        pin = web.get("pin")
        if pin is not None and not (isinstance(pin, str) and len(pin) >= 4):
            raise ConfigError("web.pin must be null or at least 4 characters")
        bind = str(web.get("bind", "127.0.0.1"))
        if bind not in ("127.0.0.1", "localhost", "::1") and not pin:
            raise ConfigError("set web.pin before binding the web UI beyond loopback")

    # -- derived -------------------------------------------------------
    def profile(self) -> dict:
        return self.data["profiles"][self.data["profile"]]

    def device(self) -> dict:
        return self.data["device"]

    def dwell_for(self, screen_id: str, theme_dwell: float | None = None) -> float:
        value = (self.data.get("screen_dwell") or {}).get(screen_id)
        if value is not None:
            return float(value)
        return float(theme_dwell or self.data.get("dwell", 15))
