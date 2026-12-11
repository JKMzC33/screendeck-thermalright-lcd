"""Generic JSON over HTTP: Home Assistant, Prometheus exporters, weather, anything."""
from __future__ import annotations

import json
import urllib.request

from .base import Provider


def pick(data, path: str | None):
    """Read `a.b.0.c` from nested dict/list data."""
    if not path:
        return data
    node = data
    for part in path.split("."):
        if part == "":
            continue
        if isinstance(node, list):
            node = node[int(part)]
        elif isinstance(node, dict):
            node = node[part]
        else:
            raise KeyError(f"cannot read '{part}' from {type(node).__name__}")
    return node


class HttpProvider(Provider):
    type = "http"

    def __init__(self, name: str, cfg: dict | None = None) -> None:
        super().__init__(name, cfg)
        self.url = str(self.cfg.get("url", ""))
        self.path = self.cfg.get("path")
        self.field = self.cfg.get("field", "value")
        self.headers = dict(self.cfg.get("headers") or {})

    def setup(self) -> None:
        if not self.url.startswith(("http://", "https://")):
            raise ValueError("http provider needs a full url")

    def collect(self) -> dict:
        request = urllib.request.Request(self.url, headers=self.headers)
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            body = response.read()
        payload = json.loads(body)
        value = pick(payload, self.path)
        if not isinstance(value, (dict, list)):
            return {self.field: value, "raw": payload if isinstance(payload, dict) else None}
        return value if isinstance(value, dict) else {self.field: value}
