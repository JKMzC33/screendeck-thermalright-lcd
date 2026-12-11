"""Data providers.

Every provider exposes one namespaced dictionary, refreshed in its own
background thread, so a slow API (Immich, Jellyfin, weather) never freezes
the panel. A broken provider reports its error instead of taking the app down.
"""
from __future__ import annotations

import logging
import threading
import time
from abc import ABC, abstractmethod

log = logging.getLogger(__name__)


class Provider(ABC):
    type = "base"

    def __init__(self, name: str, cfg: dict | None = None) -> None:
        self.name = name
        self.cfg = cfg or {}
        self.interval = float(self.cfg.get("interval", 5))
        self.timeout = float(self.cfg.get("timeout", 5))
        self.enabled = bool(self.cfg.get("enabled", True))
        self.data: dict = {}
        self.error: str | None = None
        self.updated_at: float | None = None
        self.started_at = time.time()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @abstractmethod
    def collect(self) -> dict:
        """Return this provider's fresh payload."""

    # -- optional hook ------------------------------------------------
    def setup(self) -> None:  # noqa: B027
        """Validate configuration; may raise."""

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self.data)

    def status(self) -> dict:
        return {
            "name": self.name,
            "type": self.type,
            "enabled": self.enabled,
            "interval": self.interval,
            "updated_at": self.updated_at,
            "age": (time.time() - self.updated_at) if self.updated_at else None,
            "error": self.error,
        }

    def _refresh(self) -> None:
        try:
            payload = self.collect() or {}
            with self._lock:
                self.data = payload
                self.error = None
                self.updated_at = time.time()
        except Exception as exc:  # noqa: BLE001 - one provider must not kill the app
            message = f"{type(exc).__name__}: {exc}"[:240]
            if message != self.error:
                log.warning("provider %s: %s", self.name, message)
            self.error = message

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._refresh()
            self._stop.wait(max(self.interval, 0.5))

    def start(self) -> None:
        if not self.enabled:
            return
        try:
            self.setup()
        except Exception as exc:  # noqa: BLE001
            self.error = f"setup failed: {exc}"[:240]
            log.warning("provider %s setup: %s", self.name, self.error)
        self._thread = threading.Thread(target=self._loop, name=f"provider-{self.name}", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)


class ProviderHub:
    """Owns providers and merges their snapshots into one data tree."""

    def __init__(self, providers: list[Provider]) -> None:
        self.providers = providers

    def start(self) -> None:
        for provider in self.providers:
            provider.start()

    def stop(self) -> None:
        for provider in self.providers:
            provider.stop()

    def snapshot(self) -> dict:
        data: dict = {}
        for provider in self.providers:
            if not provider.enabled:
                continue
            payload = provider.snapshot()
            if payload:
                data[provider.name] = payload
        return data

    def status(self) -> list[dict]:
        return [p.status() for p in self.providers]
