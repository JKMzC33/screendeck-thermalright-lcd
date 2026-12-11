"""Jellyfin library counters and live sessions, read with an API key.

The key comes from the environment (``api_key_env``, default
``JELLYFIN_API_KEY``) and is sent in two request headers: ``X-Emby-Token``,
the classic one, and ``Authorization`` in the MediaBrowser format, which is
the one Jellyfin 12 still trusts when legacy authorization is switched off.
"""
from __future__ import annotations

import hashlib
import json
import os
import socket
import urllib.error
import urllib.parse
import urllib.request

from .. import __version__
from .base import Provider

MAX_TITLES = 3


def _int(value: object) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _title(item: dict) -> str:
    """One readable line for what a session plays: show and episode, artist and track."""
    name = str(item.get("Name") or "").strip()
    if item.get("Type") == "Episode":
        return " - ".join(part for part in (item.get("SeriesName"), name) if part) or "Episode"
    if item.get("Type") == "Audio":
        artists = item.get("Artists") or [item.get("AlbumArtist")]
        artist = ", ".join(str(artist) for artist in artists if artist)
        return " - ".join(part for part in (artist, name) if part) or "Audio"
    return name or "Unknown"


class JellyfinProvider(Provider):
    type = "jellyfin"

    def __init__(self, name: str = "jellyfin", cfg: dict | None = None) -> None:
        super().__init__(name, cfg)
        self.base_url = str(self.cfg.get("base_url") or "").strip().rstrip("/")
        self.api_key_env = str(self.cfg.get("api_key_env") or "JELLYFIN_API_KEY").strip()
        # Jellyfin lists every client by device id; a fixed one keeps our entry single.
        host = socket.gethostname() or "screendeck"
        self._device = host[:60].replace('"', "")
        self._device_id = hashlib.sha256(host.encode()).hexdigest()[:16]
        self.interval = float(self.cfg.get("interval", 30))

    def setup(self) -> None:
        if not self.base_url.startswith(("http://", "https://")):
            raise ValueError("jellyfin: base_url must start with http:// or https://")
        if not self.api_key_env:
            raise ValueError("jellyfin: api_key_env must name an environment variable")

    # -- helpers -------------------------------------------------------
    def _api_key(self) -> str:
        key = os.environ.get(self.api_key_env, "").strip()
        if not key:
            raise RuntimeError(
                f"jellyfin: api key missing, set the {self.api_key_env} environment variable"
            )
        return key

    def _headers(self) -> dict[str, str]:
        key = self._api_key()
        return {
            "X-Emby-Token": key,
            "Authorization": (
                f'MediaBrowser Token="{key}", Client="ScreenDeck", Device="{self._device}", '
                f'DeviceId="{self._device_id}", Version="{__version__}"'
            ),
            "Accept": "application/json",
        }

    def _get(self, path: str) -> object:
        request = urllib.request.Request(self.base_url + path, headers=self._headers())
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise RuntimeError(
                    f"jellyfin: api key rejected (http {exc.code}), check {self.api_key_env}"
                ) from None
            raise RuntimeError(f"jellyfin: http {exc.code} for {path}") from None
        except (OSError, ValueError) as exc:  # ValueError: malformed URL
            reason = getattr(exc, "reason", None) or exc
            raise RuntimeError(f"jellyfin: cannot reach {self.base_url} ({reason})") from None
        try:
            return json.loads(body)
        except ValueError:
            raise RuntimeError(
                f"jellyfin: {path} did not return JSON, check base_url ({self.base_url})"
            ) from None

    # -- provider contract ---------------------------------------------
    def collect(self) -> dict:
        self.setup()  # keeps a config problem visible on every refresh
        info = self._get("/System/Info")
        counts = self._get("/Items/Counts")
        sessions = self._get("/Sessions")
        if not (isinstance(info, dict) and isinstance(counts, dict) and isinstance(sessions, list)):
            raise RuntimeError("jellyfin: unexpected data from the server, check base_url")

        active = 0
        titles: list[str] = []
        for session in sessions:
            if not isinstance(session, dict) or not session.get("IsActive"):
                continue
            active += 1
            item = session.get("NowPlayingItem")
            if isinstance(item, dict) and len(titles) < MAX_TITLES:
                titles.append(_title(item))

        server = info.get("ServerName") or urllib.parse.urlsplit(self.base_url).hostname
        return {
            "server_name": str(server or self.base_url),
            "version": str(info.get("Version") or "") or None,
            "movies": _int(counts.get("MovieCount")),
            "series": _int(counts.get("SeriesCount")),
            "episodes": _int(counts.get("EpisodeCount")),
            "songs": _int(counts.get("SongCount")),
            "active_sessions": active,
            "now_playing": titles,
        }
