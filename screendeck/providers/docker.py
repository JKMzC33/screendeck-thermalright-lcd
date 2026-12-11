"""Docker container health over the socket API (no docker CLI, no group needed)."""
from __future__ import annotations

import http.client
import json
import socket

from .base import Provider


class _UnixConnection(http.client.HTTPConnection):
    def __init__(self, socket_path: str, timeout: float = 5) -> None:
        super().__init__("localhost", timeout=timeout)
        self.socket_path = socket_path

    def connect(self) -> None:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self.socket_path)
        self.sock = sock


class DockerProvider(Provider):
    type = "docker"

    def __init__(self, name: str = "docker", cfg: dict | None = None) -> None:
        super().__init__(name, cfg)
        self.socket_path = str(self.cfg.get("socket", "/var/run/docker.sock")).replace("unix://", "")
        self.show = int(self.cfg.get("show", 6))

    def _get(self, path: str):
        conn = _UnixConnection(self.socket_path, timeout=self.timeout)
        try:
            conn.request("GET", path)
            response = conn.getresponse()
            raw = response.read()
            if response.status != 200:
                raise RuntimeError(f"docker api {response.status}")
            return json.loads(raw)
        finally:
            conn.close()

    def collect(self) -> dict:
        containers = self._get("/containers/json?all=1")
        running = [c for c in containers if c.get("State") == "running"]
        unhealthy = [c for c in running if "(unhealthy)" in (c.get("Status") or "")]
        stopped = [c for c in containers if c.get("State") not in ("running", "paused")]
        rows = []
        for c in containers:
            names = c.get("Names") or []
            rows.append({
                "name": (names[0] if names else c.get("Id", ""))[:40].lstrip("/"),
                "image": (c.get("Image") or "")[:48],
                "state": c.get("State"),
                "status": (c.get("Status") or "")[:60],
                "unhealthy": "(unhealthy)" in (c.get("Status") or ""),
            })
        return {
            "running": len(running),
            "total": len(containers),
            "unhealthy": len(unhealthy),
            "stopped": len(stopped),
            "health_state": "bad" if unhealthy else "good",
            "containers": rows,
        }
