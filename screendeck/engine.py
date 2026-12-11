"""The engine: pick a screen, render it, push it to the panel, repeat.

The panel forgets a frame after ~2 seconds, so the loop keeps sending even when
nothing changes. Rotation, alarms, brightness and profiles all live here, which
keeps the web UI and the CLI thin.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime

from . import __version__
from .config import Config
from .devices import Device, create_device
from .health import evaluate, summary
from .providers import ProviderHub, build_providers
from .render.canvas import Renderer
from .render.theme import Theme, load_theme

log = logging.getLogger(__name__)


class Engine:
    def __init__(self, cfg: Config, *, device: Device | None = None,
                 hub: ProviderHub | None = None, theme: Theme | None = None,
                 sim_dir: str | None = None) -> None:
        self.cfg = cfg
        self.theme = theme or load_theme(cfg.get("theme", "matrix"))
        self.hub = hub or build_providers(cfg.get("providers") or [])
        self.device = device or create_device(cfg.device(), sim_dir=sim_dir)
        self.renderer = Renderer(self.theme)
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._started = False
        self._started_at = time.time()
        self._last_frame_at: float | None = None
        self._last_error: str | None = None
        self._screen = None
        self._screen_since = time.monotonic()
        self._profile = cfg.get("profile")
        self._screens = self._profile_screens()
        self._frame_times: list[float] = []

    # -- lifecycle -----------------------------------------------------
    def start(self) -> None:
        if self._started:
            return
        self.hub.start()
        try:
            self.device.open()
        except Exception as exc:  # noqa: BLE001 - the panel may be off at boot
            # Keep the service alive: the engine retries through device.send()
            # and the web UI still shows a live preview.
            self._last_error = f"panel not ready: {exc}"[:240]
            log.warning("panel not ready, will keep retrying: %s", exc)
        self._started = True
        log.info("engine started: %s %sx%s, theme %s", self.device.info.driver,
                 self.device.info.width, self.device.info.height, self.theme.id)

    def stop(self) -> None:
        self._stop.set()
        if self._started:
            self.hub.stop()
            self.device.close()
            self._started = False

    def run(self) -> None:
        self.start()
        try:
            while not self._stop.is_set():
                began = time.monotonic()
                try:
                    self.step()
                except Exception as exc:  # noqa: BLE001 - never kill the service on one bad frame
                    self._last_error = f"{type(exc).__name__}: {exc}"[:240]
                    log.exception("frame failed")
                    self._stop.wait(1.0)
                    continue
                delay = max(0.0, (1.0 / float(self.cfg.get("fps", 1))) - (time.monotonic() - began))
                if delay:
                    self._stop.wait(delay)
        finally:
            self.stop()

    def stop_soon(self) -> None:
        self._stop.set()

    # -- frames --------------------------------------------------------
    def step(self) -> object:
        screen = self.pick_screen()
        data = self.data()
        image = self.renderer.render(screen, data, self.device.info.size,
                                     brightness=self.brightness())
        ok = False
        try:
            ok = self.device.send(image)
        except Exception as exc:  # noqa: BLE001 - the loop must survive a bad frame
            self._last_error = f"{type(exc).__name__}: {exc}"[:240]
            log.warning("send failed: %s", self._last_error)
        if not ok:
            self._last_error = self.device.stats.last_error or "frame not sent"
        self._last_frame_at = time.time()
        now = time.monotonic()
        self._frame_times.append(now)
        self._frame_times = self._frame_times[-60:]
        return image

    def pick_screen(self) -> dict:
        """Alarm screen wins; otherwise rotate by dwell."""
        alarm_screen = self.cfg.get("alarm_screen")
        if alarm_screen in self.theme.screens and self._active_alarms():
            return self._switch_to(alarm_screen)
        screens = self._profile_screens()
        if not screens:
            screens = list(self.theme.screens.values())
        if not screens:
            raise RuntimeError("theme has no screens")
        current_id = self._screen.get("id") if self._screen else None
        ids = [s.get("id") for s in screens]
        if self._screen is None or current_id not in ids:
            return self._switch_to(screens[0])
        dwell = self.cfg.dwell_for(current_id, self.theme.screen(current_id).get("dwell"))
        if time.monotonic() - self._screen_since >= dwell:
            index = ids.index(current_id)
            return self._switch_to(screens[(index + 1) % len(screens)])
        return self._screen

    def _switch_to(self, screen_or_id) -> dict:
        screen = self.theme.screen(screen_or_id) if isinstance(screen_or_id, str) else screen_or_id
        if self._screen is None or screen.get("id") != self._screen.get("id"):
            self._screen = screen
            self._screen_since = time.monotonic()
        return screen

    def _profile_screens(self) -> list[dict]:
        profile = self.cfg.get("profiles", {}).get(self._profile) or {}
        ids = profile.get("screens") or list(self.theme.screens)
        return [self.theme.screen(sid) for sid in ids if sid in self.theme.screens] or [next(iter(self.theme.screens.values()))]

    # -- data ----------------------------------------------------------
    def data(self) -> dict:
        now = datetime.now()
        data = self.hub.snapshot()
        alarms = evaluate(self.cfg.get("alarms") or [], data)
        data["now"] = now
        data["time"] = now.strftime("%H:%M")
        data["date"] = now.strftime("%Y-%m-%d")
        data["date_text"] = now.strftime("%A, %d %B %Y")
        data["alarm"] = summary(alarms, now)
        data["profile"] = {"id": self._profile, "label": (self.cfg.get("profiles", {}).get(self._profile) or {}).get("label", self._profile)}
        data["screen"] = {"id": self._screen.get("id") if self._screen else None}
        data["screendeck"] = {"version": __version__, "uptime": int(time.time() - self._started_at)}
        return data

    def _active_alarms(self) -> list[dict]:
        try:
            return evaluate(self.cfg.get("alarms") or [], self.hub.snapshot())
        except Exception:
            return []

    # -- brightness ----------------------------------------------------
    def brightness(self) -> float:
        return brightness_at(self.cfg.get("brightness") or {}, datetime.now(),
                             self.cfg.get("active_hours"))

    # -- control -------------------------------------------------------
    def set_profile(self, profile_id: str) -> None:
        if profile_id not in (self.cfg.get("profiles") or {}):
            raise ValueError(f"unknown profile: {profile_id}")
        with self._lock:
            self._profile = profile_id
            self.cfg.data["profile"] = profile_id
            self._screen = None
            self._screens = self._profile_screens()
            self._screen_since = time.monotonic()

    def set_theme(self, theme_id: str) -> None:
        theme = load_theme(theme_id)
        with self._lock:
            self.theme = theme
            self.renderer = Renderer(theme)
            self.cfg.data["theme"] = theme_id
            self._screen = None
            self._screens = self._profile_screens()
            self._screen_since = time.monotonic()

    def preview(self, screen_id: str | None = None, size: tuple[int, int] | None = None,
                data: dict | None = None):
        screen = self.theme.screen(screen_id) if screen_id else (self._screen or None)
        if screen is None:
            screen = self._profile_screens()[0]
        data = data or self.data()
        size = size or self.device.info.size
        return self.renderer.render(screen, data, size, brightness=1.0)

    # -- introspection -------------------------------------------------
    def status(self) -> dict:
        now = time.time()
        fps = 0.0
        if len(self._frame_times) >= 2:
            span = self._frame_times[-1] - self._frame_times[0]
            fps = round((len(self._frame_times) - 1) / span, 2) if span > 0 else 0.0
        return {
            "running": self._started,
            "theme": {"id": self.theme.id, "name": self.theme.name},
            "device": self.device.info.as_dict(),
            "device_stats": {
                "frames": self.device.stats.frames,
                "errors": self.device.stats.errors,
                "reconnects": self.device.stats.reconnects,
                "last_error": self.device.stats.last_error,
            },
            "profiles": {key: value.get("label", key) for key, value in (self.cfg.get("profiles") or {}).items()},
            "profile": self._profile,
            "screens": [s.get("id") for s in self._screens],
            "screen": self._screen.get("id") if self._screen else None,
            "fps": fps,
            "uptime": int(now - self._started_at),
            "last_frame_at": self._last_frame_at,
            "last_error": self._last_error,
            "providers": self.hub.status(),
            "preview_url": "/api/preview.jpg",
            "version": __version__,
        }


def _minutes(value: str) -> int:
    hours, _, minutes = str(value).partition(":")
    return int(hours) * 60 + int(minutes or 0)


def in_window(now: datetime, start: str, end: str) -> bool:
    current = now.hour * 60 + now.minute
    a, b = _minutes(start), _minutes(end)
    if a == b:
        return True
    if a < b:
        return a <= current < b
    return current >= a or current < b


def brightness_at(cfg: dict, now: datetime, active_hours=None) -> float:
    day = float(cfg.get("day", 100)) / 100
    night = float(cfg.get("night", 45)) / 100
    off = float(cfg.get("off", 8)) / 100
    off_hours = cfg.get("off_hours")
    if off_hours and len(off_hours) == 2 and in_window(now, off_hours[0], off_hours[1]):
        return off
    if active_hours and len(active_hours) == 2 and in_window(now, active_hours[0], active_hours[1]):
        return day
    return night
