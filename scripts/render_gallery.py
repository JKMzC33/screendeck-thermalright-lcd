#!/usr/bin/env python3
"""Render every bundled theme/screen into docs/screens for the README."""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from screendeck.demo import demo_data  # noqa: E402
from screendeck.render.canvas import Renderer  # noqa: E402
from screendeck.render.theme import list_themes, load_theme  # noqa: E402

OUT = ROOT / "docs" / "screens"
DEFAULT_PHOTO = OUT / "sample-photo.jpg"
ONLY = {"status", "server", "containers", "cinema", "clock"}

NEUTRAL_CONTAINERS = [
    {"name": "reverse-proxy", "image": "caddy", "state": "running", "status": "Up 6 days (healthy)", "unhealthy": False},
    {"name": "media-server", "image": "media", "state": "running", "status": "Up 6 days", "unhealthy": False},
    {"name": "photo-library", "image": "photos", "state": "running", "status": "Up 6 days", "unhealthy": False},
    {"name": "dns-filter", "image": "dns", "state": "running", "status": "Up 6 days", "unhealthy": False},
    {"name": "dashboard", "image": "dash", "state": "running", "status": "Up 6 days", "unhealthy": False},
    {"name": "backup-sync", "image": "sync", "state": "running", "status": "Up 6 days", "unhealthy": False},
    {"name": "metrics", "image": "metrics", "state": "running", "status": "Up 6 days", "unhealthy": False},
]


def sample_photo() -> Path:
    path = Path("/tmp/screendeck-gallery.jpg")
    image = Image.new("RGB", (1600, 1000), (12, 20, 28))
    draw = ImageDraw.Draw(image)
    for y in range(1000):
        t = y / 1000
        draw.line([(0, y), (1600, y)], fill=(int(10 + 90 * t), int(30 + 120 * t), int(60 + 140 * t)))
    draw.ellipse((520, 180, 1080, 740), fill=(240, 190, 90))
    draw.rectangle((0, 760, 1600, 1000), fill=(8, 30, 34))
    image.save(path, quality=90)
    return path


def neutral_demo_data(photo_path: Path) -> dict:
    data = demo_data(str(photo_path))
    fixed = datetime(2026, 1, 1, 9, 41)
    data["system"]["host"] = "homelab"
    if isinstance(data["system"].get("gpu"), dict):
        data["system"]["gpu"]["name"] = "Demo GPU"
    data["docker"]["containers"] = [dict(item) for item in NEUTRAL_CONTAINERS]
    data["images"]["name"] = photo_path.name
    data.update({
        "now": fixed,
        "time": fixed.strftime("%H:%M"),
        "date": fixed.strftime("%Y-%m-%d"),
        "date_text": fixed.strftime("%A, %d %B %Y"),
    })
    return data


def size_for(theme) -> tuple[int, int]:
    aspect = float(theme.raw.get("aspect") or 4.156)
    if aspect < 1.4:
        return 480, 480
    if aspect < 3.2:
        return 800, 480
    return 1920, 462


def main() -> int:
    parser = argparse.ArgumentParser(description="Render README preview screenshots.")
    parser.add_argument("--photo", type=Path, help="Optional path to a CC0/public-domain sample photo")
    args = parser.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    photo = args.photo if args.photo else (DEFAULT_PHOTO if DEFAULT_PHOTO.exists() else sample_photo())
    data = neutral_demo_data(photo)
    count = 0
    for entry in list_themes():
        theme = load_theme(entry["id"])
        size = size_for(theme)
        renderer = Renderer(theme)
        for screen_id, screen in theme.screens.items():
            if screen_id not in ONLY:
                continue
            image = renderer.render(screen, data, size)
            target = OUT / f"{theme.id}-{screen_id}.png"
            image.save(target)
            count += 1
            print(f"{target.relative_to(ROOT)} {size[0]}x{size[1]}")
    print(f"{count} screenshots")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
