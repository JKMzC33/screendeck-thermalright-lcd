"""Simulated panel.

Writes the newest frame to disk (JPEG and PNG) and keeps it in memory for the
web preview. This is how the project is developed and tested without hardware,
and how contributors can try a theme in a browser.
"""
from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

from PIL import Image

from .base import Device, DeviceInfo


class SimDevice(Device):
    def __init__(self, info: DeviceInfo, out_dir: str | Path = "sim-out", keep_png: bool = True) -> None:
        super().__init__(info)
        self.out_dir = Path(out_dir)
        self.keep_png = keep_png
        self.last_image: Image.Image | None = None
        self.frames_path = self.out_dir / "frames"
        self.frames_path.mkdir(parents=True, exist_ok=True)

    def open(self) -> None:
        self.stats.opened_at = time.time()

    def send(self, image: Image.Image) -> bool:
        if image.size != self.info.size:
            raise ValueError(f"frame {image.size} does not match panel {self.info.size}")
        self.last_image = image.copy()
        self.stats.frames += 1
        jpg = self.out_dir / "frame.jpg"
        _atomic_write(jpg, lambda f: image.convert("RGB").save(f, "JPEG", quality=92))
        if self.keep_png:
            _atomic_write(self.out_dir / "frame.png", lambda f: image.save(f, "PNG"))
        return True

    def snapshot(self) -> Image.Image | None:
        return self.last_image


def _atomic_write(path: Path, writer) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=path.suffix)
    os.close(fd)
    try:
        with open(tmp, "wb") as fh:
            writer(fh)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
