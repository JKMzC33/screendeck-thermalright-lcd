"""Local machine metrics via psutil, plus NVIDIA data when a GPU is present."""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import time

import psutil

from .base import Provider


class SystemProvider(Provider):
    type = "system"

    def __init__(self, name: str = "system", cfg: dict | None = None) -> None:
        super().__init__(name, cfg)
        self.disk_path = self.cfg.get("disk", "/")
        self._last_net = None
        self._last_net_at = None
        self._gpu_cache: tuple[float, dict | None] | None = None
        self._gpu_every = float(self.cfg.get("gpu_interval", 10))

    def setup(self) -> None:
        if not os.path.exists(self.disk_path):
            raise FileNotFoundError(self.disk_path)

    def collect(self) -> dict:
        vm = psutil.virtual_memory()
        sw = psutil.swap_memory()
        disk = shutil.disk_usage(self.disk_path)
        total = disk.total or 0
        used_percent = round(disk.used / total * 100, 1) if total else None
        load = list(os.getloadavg()) if hasattr(os, "getloadavg") else [0.0, 0.0, 0.0]
        net = self._network()
        return {
            "host": socket.gethostname(),
            "uptime": time.time() - psutil.boot_time(),
            "cpu": {
                "percent": round(psutil.cpu_percent(interval=None), 1),
                "cores": psutil.cpu_count(logical=True) or 1,
            },
            "load": {"1": round(load[0], 2), "5": round(load[1], 2), "15": round(load[2], 2)},
            "mem": {
                "percent": round(vm.percent, 1),
                "used_gb": round(vm.used / 1e9, 1),
                "total_gb": round(vm.total / 1e9, 1),
                "available_gb": round(vm.available / 1e9, 1),
            },
            "swap": {
                "percent": round(sw.percent, 1),
                "used_gb": round(sw.used / 1e9, 1),
                "total_gb": round(sw.total / 1e9, 1),
            },
            "disk": {
                "path": self.disk_path,
                "percent": used_percent,
                "used_gb": round(disk.used / 1e9, 1) if total else None,
                "free_gb": round(disk.free / 1e9, 1) if total else None,
                "total_gb": round(total / 1e9, 1) if total else 0.0,
            },
            "net": net,
            "temp": self._temperature(),
            "gpu": self._gpu(),
        }

    def _network(self) -> dict:
        io = psutil.net_io_counters()
        now = time.time()
        rate = {"rx_mbps": 0.0, "tx_mbps": 0.0}
        if self._last_net is not None and self._last_net_at is not None:
            span = max(now - self._last_net_at, 0.001)
            rate = {
                "rx_mbps": round((io.bytes_recv - self._last_net.bytes_recv) * 8 / span / 1e6, 2),
                "tx_mbps": round((io.bytes_sent - self._last_net.bytes_sent) * 8 / span / 1e6, 2),
            }
        self._last_net = io
        self._last_net_at = now
        return rate

    def _temperature(self) -> float | None:
        try:
            temps = psutil.sensors_temperatures() if hasattr(psutil, "sensors_temperatures") else {}
        except Exception:
            return None
        for entries in (temps or {}).values():
            for entry in entries:
                if entry.current and entry.current > 0:
                    return round(float(entry.current), 1)
        return None

    def _gpu(self) -> dict | None:
        now = time.time()
        if self._gpu_cache and now - self._gpu_cache[0] < self._gpu_every:
            return self._gpu_cache[1]
        gpu = None
        exe = shutil.which("nvidia-smi")
        if exe:
            try:
                out = subprocess.run(
                    [exe, "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total",
                     "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, timeout=4, check=False,
                )
                line = (out.stdout or "").strip().splitlines()
                if out.returncode == 0 and line:
                    name, temp, util, used, total = [p.strip() for p in line[0].split(",")]
                    gpu = {
                        "name": name,
                        "temp": float(temp),
                        "util": float(util),
                        "vram_percent": round(float(used) / max(float(total), 1) * 100, 1),
                    }
            except Exception:
                gpu = None
        self._gpu_cache = (now, gpu)
        return gpu
