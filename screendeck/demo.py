"""Believable sample data for themes, screenshots and tests."""
from __future__ import annotations

from datetime import datetime


def demo_data(image: str | None = None) -> dict:
    now = datetime.now()
    data = {
        "system": {
            "host": "homelab",
            "uptime": 812345,
            "cpu": {"percent": 23.4, "cores": 8},
            "load": {"1": 0.84, "5": 1.12, "15": 0.96},
            "mem": {"percent": 61.2, "used_gb": 9.8, "total_gb": 16.0, "available_gb": 6.2},
            "swap": {"percent": 4.1, "used_gb": 0.3, "total_gb": 8.0},
            "disk": {"path": "/", "percent": 41.5, "used_gb": 193.2, "free_gb": 272.4, "total_gb": 465.6},
            "net": {"rx_mbps": 12.4, "tx_mbps": 3.1},
            "temp": 46.0,
            "gpu": {"name": "Demo GPU", "temp": 52.0, "util": 17.0, "vram_percent": 31.0},
        },
        "docker": {
            "running": 9,
            "total": 11,
            "unhealthy": 0,
            "stopped": 2,
            "containers": [
                {"name": "photo-library", "image": "immich", "state": "running", "status": "Up 6 days (healthy)", "unhealthy": False},
                {"name": "photo-ai", "image": "immich-ml", "state": "running", "status": "Up 6 days", "unhealthy": False},
                {"name": "media-server", "image": "jellyfin", "state": "running", "status": "Up 6 days", "unhealthy": False},
                {"name": "dashboard", "image": "homepage", "state": "running", "status": "Up 6 days", "unhealthy": False},
                {"name": "dns-filter", "image": "adguard", "state": "running", "status": "Up 6 days", "unhealthy": False},
                {"name": "stack-manager", "image": "dockge", "state": "running", "status": "Up 6 days", "unhealthy": False},
                {"name": "backup-sync", "image": "syncthing", "state": "running", "status": "Up 6 days", "unhealthy": False},
            ],
        },
        "now": now,
        "time": now.strftime("%H:%M"),
        "date": now.strftime("%Y-%m-%d"),
        "date_text": now.strftime("%A, %d %B %Y"),
        "alarm": {"state": "good", "verdict": "All systems normal", "count": 0, "active": []},
        "profile": {"id": "diag", "label": "Diagnostics"},
        "screen": {"id": "status"},
        "screendeck": {"version": "0.1.0", "uptime": 3600},
    }
    if image:
        data["images"] = {"path": image, "name": "sample.jpg", "count": 16, "index": 0,
                          "width": 1920, "height": 1080, "ratio": 1.778, "portrait": False}
    else:
        data["images"] = {"path": None, "name": None, "count": 0, "index": 0}
    return data
