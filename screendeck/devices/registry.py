"""Driver registry and USB discovery."""
from __future__ import annotations

import os
from pathlib import Path

from .base import Device, DeviceError, DeviceInfo
from .ly import LyDevice
from .sim import SimDevice

DRIVERS = {"ly": LyDevice, "sim": SimDevice}


def _load_plugins() -> None:
    """Discover third-party drivers declared as `screendeck.drivers` entry points."""
    try:
        from importlib.metadata import entry_points
        found = entry_points(group="screendeck.drivers")
    except Exception:
        return
    for entry in found:
        if entry.name in DRIVERS:
            continue
        try:
            DRIVERS[entry.name] = entry.load()
        except Exception:
            continue


_load_plugins()

# Panels confirmed by contributors. `verified` means somebody ran it.
KNOWN_PANELS = [
    {
        "name": "Thermalright TROFEO VISION 9.16",
        "driver": "ly",
        "vid": 0x0416,
        "pid": 0x5408,
        "width": 1920,
        "height": 462,
        "rotate": True,
        "verified": True,
        "note": "Reference panel for this project",
    },
]


def find_known(vid: int | None, pid: int | None) -> dict | None:
    """Return the KNOWN_PANELS entry for these USB ids, if there is one."""
    for panel in KNOWN_PANELS:
        if panel["vid"] == vid and panel["pid"] == pid:
            return panel
    return None


def _num(value, default=None, base=10):
    if value is None:
        return default
    if isinstance(value, int):
        return value
    text = str(value).strip().lower()
    if text.startswith("0x"):
        return int(text, 16)
    # USB ids are usually written in hex: 0416, 0416:5408, 1a86.
    if any(c in "abcdef" for c in text) or (len(text) > 1 and text.startswith("0")):
        return int(text, 16)
    return int(text, base)


def create_device(cfg: dict, *, sim_dir: str | Path | None = None) -> Device:
    """Build a device from the `device` section of the config."""
    kind = str(cfg.get("driver", "sim")).lower()
    width = int(cfg.get("width") or 1920)
    height = int(cfg.get("height") or 462)
    vid = _num(cfg.get("vid"))
    pid = _num(cfg.get("pid"))

    if kind == "sim":
        info = DeviceInfo(
            driver="sim", name=str(cfg.get("name") or "Simulated panel"),
            width=width, height=height, path=str(sim_dir or cfg.get("out") or "sim-out"),
        )
        return SimDevice(info, out_dir=info.path or "sim-out", keep_png=bool(cfg.get("keep_png", True)))

    if kind == "ly":
        panel_vid = vid if vid is not None else 0x0416
        panel_pid = pid if pid is not None else 0x5408
        known = find_known(panel_vid, panel_pid) or {}
        info = DeviceInfo(
            driver="ly", name=str(cfg.get("name") or "Thermalright TROFEO VISION 9.16"),
            width=width, height=height,
            vid=panel_vid,
            pid=panel_pid,
            verified=bool(cfg.get("verified", True)),
        )
        endpoints = cfg.get("endpoints")
        eps = (int(endpoints[0]), int(endpoints[1])) if endpoints else None
        # A known panel carries its own orientation, so a config written for the
        # simulator does not leave the picture upside down on real hardware.
        rotate = bool(cfg["rotate"]) if "rotate" in cfg else bool(known.get("rotate", True))
        return LyDevice(
            info,
            rotate=rotate,
            endpoints=eps,
            packet=int(cfg.get("packet", 512)),
            quality=int(cfg.get("quality", 92)),
        )

    driver = DRIVERS.get(kind)
    if driver is None:
        raise DeviceError(f"unknown driver: {kind} (known: {', '.join(sorted(DRIVERS))})")
    if hasattr(driver, "from_config"):
        return driver.from_config(cfg, sim_dir=sim_dir)
    info = DeviceInfo(driver=kind, name=str(cfg.get("name") or kind), width=width, height=height)
    return driver(info)


def detect() -> list[DeviceInfo]:
    """Return every panel the installed drivers can see. Never raises."""
    found: list[DeviceInfo] = []
    for name, cls in DRIVERS.items():
        if name == "sim" or not hasattr(cls, "discover"):
            continue
        try:
            found.extend(cls.discover())
        except Exception:
            continue
    return found


def usb_devices() -> list[dict]:
    """Every USB device with its ids, for identifying an unknown panel."""
    try:
        import usb.core
        devices = usb.core.find(find_all=True)
    except Exception:
        return []
    out = []
    for dev in devices:
        try:
            out.append({
                "usb_id": f"{dev.idVendor:04x}:{dev.idProduct:04x}",
                "vid": dev.idVendor,
                "pid": dev.idProduct,
                "manufacturer": _safe(dev, "manufacturer"),
                "product": _safe(dev, "product"),
                "bus": getattr(dev, "bus", None),
                "address": getattr(dev, "address", None),
            })
        except Exception:
            continue
    return out


def _safe(dev, attr: str):
    try:
        return getattr(dev, attr, None)
    except Exception:
        return None


def describe(with_usb: bool = False) -> dict:
    known = [
        {**panel, "usb_id": f"{panel['vid']:04x}:{panel['pid']:04x}"}
        for panel in KNOWN_PANELS
    ]
    return {
        "drivers": sorted(DRIVERS),
        "known_panels": known,
        "detected": [d.as_dict() for d in detect()],
        "usb_available": os.path.exists("/dev/bus/usb"),
        **({"usb_devices": usb_devices()} if with_usb else {}),
    }
