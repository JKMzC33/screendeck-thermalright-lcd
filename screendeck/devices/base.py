"""Device layer: one small driver per panel family.

A driver turns a finished PIL image into whatever bytes the panel expects.
Everything above this layer is resolution independent, so a new panel never
needs changes in the renderer or the web UI.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from PIL import Image


@dataclass(frozen=True)
class DeviceInfo:
    driver: str
    name: str
    width: int
    height: int
    vid: int | None = None
    pid: int | None = None
    bus: int | None = None
    address: int | None = None
    path: str | None = None
    verified: bool = False

    @property
    def size(self) -> tuple[int, int]:
        return self.width, self.height

    @property
    def usb_id(self) -> str:
        if self.vid is None or self.pid is None:
            return "-"
        return f"{self.vid:04x}:{self.pid:04x}"

    def as_dict(self) -> dict:
        return {
            "driver": self.driver,
            "name": self.name,
            "width": self.width,
            "height": self.height,
            "vid": self.vid,
            "pid": self.pid,
            "usb_id": self.usb_id,
            "bus": self.bus,
            "address": self.address,
            "path": self.path,
            "verified": self.verified,
        }


@dataclass
class DeviceStats:
    frames: int = 0
    errors: int = 0
    reconnects: int = 0
    last_error: str | None = None
    opened_at: float | None = None
    extra: dict = field(default_factory=dict)


class DeviceError(RuntimeError):
    """Raised when a panel cannot be opened or refuses a frame."""


class Device(ABC):
    """Base class for every panel driver."""

    info: DeviceInfo
    stats: DeviceStats

    def __init__(self, info: DeviceInfo) -> None:
        self.info = info
        self.stats = DeviceStats()

    @abstractmethod
    def open(self) -> None:
        """Open the device. Must be safe to call twice."""

    @abstractmethod
    def send(self, image: Image.Image) -> bool:
        """Push one finished frame. Return False when the frame was not shown."""

    def close(self) -> None:  # noqa: B027
        """Release the device. Drivers override when they hold handles."""

    def __enter__(self) -> Device:
        self.open()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()


def fit_coords(cfg: dict) -> tuple[int, int]:
    return int(cfg.get("width", 0)), int(cfg.get("height", 0))
