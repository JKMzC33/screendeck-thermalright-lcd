"""Template for a new panel driver.

Copy this file, rename it, fill in the protocol, register the class in
`screendeck/devices/registry.py` (or publish it as a separate package with an
entry point, see below), and add a row to KNOWN_PANELS.

Entry point for a third-party driver package:

    [project.entry-points."screendeck.drivers"]
    mypanel = "my_package.driver:MyDevice"

ScreenDeck discovers such drivers automatically at start.
"""
from __future__ import annotations

from PIL import Image

from .base import Device, DeviceInfo


class TemplateDevice(Device):
    @classmethod
    def discover(cls) -> list[DeviceInfo]:
        """Return panels found on USB. Keep this read-only: never write here."""
        return []

    @classmethod
    def from_config(cls, cfg: dict, sim_dir=None) -> TemplateDevice:
        """Optional. DeviceInfo comes from the `device` section of config.json."""
        info = DeviceInfo(
            driver=str(cfg.get("driver", "template")),
            name=str(cfg.get("name", "My panel")),
            width=int(cfg.get("width", 480)),
            height=int(cfg.get("height", 480)),
        )
        return cls(info)

    def open(self) -> None:
        raise NotImplementedError

    def send(self, image: Image.Image) -> bool:
        # The engine hands over a finished RGB image at info.size.
        # Convert, chunk, write, and return True only when the panel accepted it.
        raise NotImplementedError

    def close(self) -> None:
        return
