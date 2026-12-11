"""Thermalright LY protocol driver.

Reverse engineered from public open-source work (thermalright-trcc-linux,
Open Trofeo LCD and friends). The panel expects raw JPEG frames cut into
512-byte chunks, written in 4 KiB USB transfers, and it falls back to its
boot logo after roughly two seconds without a frame, so frames are pushed
continuously.

Verified on: Thermalright TROFEO VISION 9.16" (0416:5408, 1920x462).
Other panels of the same family can be described purely in configuration
(VID/PID, resolution, endpoints, rotation) without touching this file.
"""
from __future__ import annotations

import io
import struct
import time

import usb.core
import usb.util
from PIL import Image

from .base import Device, DeviceError, DeviceInfo

LY_VID = 0x0416
LY_PID = 0x5408
LY_WIDTH = 1920
LY_HEIGHT = 462
LY_EP_OUT = 0x09
LY_EP_IN = 0x81
LY_PACKET = 512
LY_HEADER = 16
LY_PAYLOAD = LY_PACKET - LY_HEADER
LY_TRANSFER = 4096


def build_handshake() -> bytes:
    return bytes([0x02, 0xFF, 0, 0, 0, 0, 0, 0, 0x01, 0, 0, 0, 0, 0, 0, 0]) + bytes(2032)


def encode_jpeg(img: Image.Image, quality: int = 92) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=quality, subsampling=0, optimize=False)
    return buf.getvalue()


def build_chunks(jpg: bytes, cmd: int = 0x01, packet: int = LY_PACKET) -> bytes:
    """Cut a JPEG into the panel's chunk format, padded to a 4-chunk boundary."""
    if packet <= LY_HEADER:
        raise ValueError("packet size must be larger than the 16-byte header")
    payload = packet - LY_HEADER
    total = len(jpg)
    count = total // payload + 1
    tail = total % payload
    out = bytearray(count * packet)
    for i in range(count):
        off = i * packet
        dlen = tail if i == count - 1 else payload
        out[off] = 0x01
        out[off + 1] = 0xFF
        struct.pack_into("<I", out, off + 2, total)
        struct.pack_into("<H", out, off + 6, dlen)
        out[off + 8] = cmd
        struct.pack_into("<H", out, off + 9, count)
        struct.pack_into("<H", out, off + 11, i)
        src = i * payload
        out[off + LY_HEADER:off + LY_HEADER + dlen] = jpg[src:src + dlen]
    pad = (4 - count % 4) % 4
    return bytes(out) + b"\x00" * (pad * packet)


def _disconnected(exc: Exception) -> bool:
    text = str(exc)
    return ("No such device" in text or "disconnected" in text
            or getattr(exc, "errno", None) == 19)


class LyDevice(Device):
    """USB panel speaking the LY protocol."""

    def __init__(self, info: DeviceInfo, *, rotate: bool = False, endpoints: tuple[int, int] | None = None,
                 packet: int = LY_PACKET, quality: int = 92) -> None:
        super().__init__(info)
        self.rotate = rotate
        self.ep_out = (endpoints or (LY_EP_OUT, LY_EP_IN))[0]
        self.ep_in = (endpoints or (LY_EP_OUT, LY_EP_IN))[1]
        self.packet = packet
        self.quality = quality
        self.dev = None

    # -- discovery -----------------------------------------------------
    @classmethod
    def discover(cls) -> list[DeviceInfo]:
        found: list[DeviceInfo] = []
        try:
            devices = usb.core.find(find_all=True)
        except Exception:
            return found
        for dev in devices:
            if dev.idVendor != LY_VID or dev.idProduct != LY_PID:
                continue
            found.append(DeviceInfo(
                driver="ly", name="Thermalright TROFEO VISION 9.16",
                width=LY_WIDTH, height=LY_HEIGHT,
                vid=dev.idVendor, pid=dev.idProduct,
                bus=getattr(dev, "bus", None), address=getattr(dev, "address", None),
                verified=True,
            ))
        return found

    # -- lifecycle -----------------------------------------------------
    def open(self) -> None:
        if self.dev is not None:
            return
        dev = None
        try:
            dev = usb.core.find(idVendor=self.info.vid, idProduct=self.info.pid)
            if dev is None:
                raise DeviceError("panel not found on USB")
            try:
                if dev.is_kernel_driver_active(0):
                    dev.detach_kernel_driver(0)
            except Exception:
                pass
            try:
                dev.set_configuration()
            except Exception:
                pass
            usb.util.claim_interface(dev, 0)
            if not self._handshake(dev):
                raise DeviceError("panel did not answer the handshake")
            self.dev = dev
            self.stats.opened_at = time.time()
        except Exception as exc:
            if dev is not None:
                try:
                    usb.util.dispose_resources(dev)
                except Exception:
                    pass
            self.stats.last_error = f"{type(exc).__name__}: {exc}"[:200]
            raise DeviceError(self.stats.last_error) from exc

    def _handshake(self, dev) -> bool:
        for _ in range(2):
            try:
                dev.write(self.ep_out, build_handshake(), 3000)
                reply = bytes(dev.read(self.ep_in, 512, 3000))
                if len(reply) >= 37 and reply[0] == 3 and reply[1] == 0xFF and reply[8] == 1:
                    return True
            except Exception:
                pass
            time.sleep(0.15)
        return False

    def _write_frame(self, jpg: bytes) -> None:
        frame = build_chunks(jpg, packet=self.packet)
        pos = 0
        while pos < len(frame):
            size = min(LY_TRANSFER, len(frame) - pos)
            self.dev.write(self.ep_out, frame[pos:pos + size], 5000)
            pos += size
        for _ in range(4):
            try:
                self.dev.read(self.ep_in, 512, 50)
            except Exception:
                break

    def send(self, image: Image.Image) -> bool:
        if image.size != self.info.size:
            raise ValueError(f"frame {image.size} does not match panel {self.info.size}")
        if self.rotate:
            image = image.rotate(180)
        jpg = encode_jpeg(image, self.quality)
        for attempt in (1, 2):
            was_open = self.dev is not None
            try:
                if self.dev is None:
                    self.open()
                self._write_frame(jpg)
                self.stats.frames += 1
                return True
            except Exception as exc:  # noqa: BLE001 - a lost panel is expected
                self.stats.last_error = f"{type(exc).__name__}: {exc}"[:200]
                self.close()
                if attempt == 1 and (was_open or _disconnected(exc)):
                    # The panel re-enumerates on USB: reconnect and resend once
                    # instead of waiting a full frame and flashing the logo.
                    self.stats.reconnects += 1
                    time.sleep(0.35)
                    continue
                self.stats.errors += 1
                return False
        return False

    def close(self) -> None:
        if self.dev is None:
            return
        for action in (
            lambda: usb.util.release_interface(self.dev, 0),
            lambda: usb.util.dispose_resources(self.dev),
        ):
            try:
                action()
            except Exception:
                pass
        self.dev = None
