"""A folder of photos for the picture screen (cinema / photo frame mode)."""
from __future__ import annotations

import os
import time
from pathlib import Path

from PIL import Image

from .base import Provider

EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}


class ImagesProvider(Provider):
    type = "images"

    def __init__(self, name: str = "images", cfg: dict | None = None) -> None:
        super().__init__(name, cfg)
        dirs = self.cfg.get("dirs") or self.cfg.get("dir") or []
        self.dirs = [str(Path(d).expanduser()) for d in ([dirs] if isinstance(dirs, str) else dirs)]
        self.shuffle = bool(self.cfg.get("shuffle", False))
        self.rescan_every = float(self.cfg.get("rescan", 60))
        self.index = int(self.cfg.get("start", 0))
        self.files: list[Path] = []
        self._scanned_at = 0.0
        self._last: dict | None = None

    def setup(self) -> None:
        if not self.dirs:
            raise ValueError("images provider needs dirs")
        missing = [d for d in self.dirs if not os.path.isdir(d)]
        if missing:
            raise FileNotFoundError(", ".join(missing))
        self._scan()

    def _scan(self) -> None:
        files: list[Path] = []
        for directory in self.dirs:
            try:
                for entry in sorted(Path(directory).iterdir()):
                    if entry.is_file() and entry.suffix.lower() in EXTS and not entry.name.startswith("."):
                        files.append(entry)
            except OSError:
                continue
        if files != self.files:
            self.files = files
            self.index %= max(len(files), 1)
        self._scanned_at = time.time()

    def collect(self) -> dict:
        if not self.files or time.time() - self._scanned_at > self.rescan_every:
            self._scan()
        if not self.files:
            return {"count": 0, "path": None, "name": None}
        path = self.files[self.index % len(self.files)]
        self.index += 1
        width = height = None
        try:
            with Image.open(path) as img:
                width, height = img.size
        except Exception:
            pass
        payload = {
            "path": str(path),
            "name": path.name,
            "index": self.index - 1,
            "count": len(self.files),
            "width": width,
            "height": height,
            "ratio": round(width / height, 3) if width and height else None,
            "portrait": bool(width and height and width < height),
        }
        self._last = payload
        return payload
