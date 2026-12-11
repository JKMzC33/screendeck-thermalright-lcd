"""Immich album counters: two small API calls per refresh, no photo downloads.

The API key comes from the environment (``api_key_env``, default
``IMMICH_API_KEY``) and is sent only in the ``x-api-key`` request header.

Immich 1.x and 2.x list the assets of an album in the album response, so the
photo and video counts come for free. Immich 3.x no longer does: by default the
provider then reports ``total`` and day-precise timestamps, and with
``count_types: true`` it also reads the album timeline (one request per time
bucket) for exact photo and video counts.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from .base import Provider

UUID = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE
)
_FRACTION = re.compile(r"\.\d+")


def parse_iso(value: object) -> datetime | None:
    """Parse an ISO 8601 timestamp; a value without a time zone is read as UTC."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = _FRACTION.sub("", value.strip(), count=1)
    if text[-1:] in {"Z", "z"}:
        text = text[:-1] + "+00:00"
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def age_hours(stamp: datetime | None, now: datetime | None = None) -> float | None:
    """Hours between `stamp` and `now` (one decimal, never negative); None without a stamp."""
    if stamp is None:
        return None
    now = now or datetime.now(timezone.utc)
    return round(max((now - stamp).total_seconds(), 0.0) / 3600, 1)


def _int(value: object) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _iso(stamp: datetime | None) -> str | None:
    return None if stamp is None else stamp.isoformat(timespec="seconds").replace("+00:00", "Z")


def _newest(stamps: list[datetime | None]) -> datetime | None:
    known = [stamp for stamp in stamps if stamp is not None]
    return max(known) if known else None


def _summarize_assets(assets: list) -> tuple[int, int, int | None, datetime | None]:
    """Count images and videos, sum file sizes and find the newest capture time."""
    photos = videos = size_bytes = sized = 0
    stamps: list[datetime | None] = []
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        kind = str(asset.get("type") or "").upper()
        if kind == "IMAGE":
            photos += 1
        elif kind == "VIDEO":
            videos += 1
        exif = asset.get("exifInfo")
        size = _int(exif.get("fileSizeInByte")) if isinstance(exif, dict) else None
        if size:
            size_bytes += size
            sized += 1
        stamps.append(parse_iso(asset.get("fileCreatedAt")) or parse_iso(asset.get("localDateTime")))
    return photos, videos, (size_bytes if sized else None), _newest(stamps)


class ImmichProvider(Provider):
    type = "immich"

    def __init__(self, name: str = "immich", cfg: dict | None = None) -> None:
        super().__init__(name, cfg)
        base = str(self.cfg.get("base_url") or "").strip().rstrip("/")
        # The API lives under /api; accept both spellings of the server address.
        self.base_url = base[: -len("/api")] if base.endswith("/api") else base
        self.album = str(self.cfg.get("album") or "").strip()
        self.api_key_env = str(self.cfg.get("api_key_env") or "IMMICH_API_KEY").strip()
        self.count_types = bool(self.cfg.get("count_types", False))
        self.max_buckets = _int(self.cfg.get("max_buckets")) or 120
        self.interval = float(self.cfg.get("interval", 60))

    def setup(self) -> None:
        if not self.base_url.startswith(("http://", "https://")):
            raise ValueError("immich: base_url must start with http:// or https://")
        if not self.album:
            raise ValueError("immich: album is required (album id or album name)")
        if not self.api_key_env:
            raise ValueError("immich: api_key_env must name an environment variable")

    # -- helpers -------------------------------------------------------
    def _api_key(self) -> str:
        key = os.environ.get(self.api_key_env, "").strip()
        if not key:
            raise RuntimeError(
                f"immich: api key missing, set the {self.api_key_env} environment variable"
            )
        return key

    def _get(self, path: str, **params: str) -> object:
        url = self.base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        request = urllib.request.Request(
            url, headers={"x-api-key": self._api_key(), "Accept": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            raise self._http_error(exc, path) from None
        except (OSError, ValueError) as exc:  # ValueError: malformed URL
            reason = getattr(exc, "reason", None) or exc
            raise RuntimeError(f"immich: cannot reach {self.base_url} ({reason})") from None
        try:
            return json.loads(body)
        except ValueError:
            raise RuntimeError(
                f"immich: {path} did not return JSON, check base_url ({self.base_url})"
            ) from None

    def _http_error(self, exc: urllib.error.HTTPError, path: str) -> RuntimeError:
        if exc.code in (401, 403):
            return RuntimeError(
                f"immich: api key rejected (http {exc.code}), check {self.api_key_env} "
                "and the key's permissions"
            )
        return RuntimeError(f"immich: http {exc.code} for {path}")

    def _find_album(self, albums: list) -> str:
        """Return the id of the album named in the config."""
        wanted = self.album
        entries = [
            (str(album.get("id") or ""), str(album.get("albumName") or ""))
            for album in albums
            if isinstance(album, dict)
        ]
        for album_id, title in entries:
            if title == wanted and album_id:
                return album_id
        for album_id, title in entries:
            if title.lower() == wanted.lower() and album_id:
                return album_id
        raise LookupError(
            f"immich: album '{wanted}' not found among the {len(entries)} albums "
            "visible to this api key"
        )

    def _count_by_type(self, album_id: str) -> tuple[int, int, datetime | None]:
        """Split the album's assets into photos and videos by reading its timeline."""
        buckets = self._get("/api/timeline/buckets", albumId=album_id)
        if not isinstance(buckets, list):
            raise RuntimeError("immich: /api/timeline/buckets did not return a list")
        if len(buckets) > self.max_buckets:
            raise RuntimeError(
                f"immich: album '{self.album}' has {len(buckets)} time buckets, more than "
                f"max_buckets={self.max_buckets}; raise max_buckets or turn count_types off"
            )
        photos = videos = 0
        stamps: list[datetime | None] = []
        for bucket in buckets:
            key = bucket.get("timeBucket") if isinstance(bucket, dict) else None
            if not key:
                continue
            chunk = self._get("/api/timeline/bucket", albumId=album_id, timeBucket=str(key))
            flags = chunk.get("isImage") if isinstance(chunk, dict) else None
            if not isinstance(flags, list):
                raise RuntimeError(
                    "immich: /api/timeline/bucket returned an unknown format, "
                    "turn count_types off"
                )
            photos += sum(1 for flag in flags if flag)
            videos += sum(1 for flag in flags if not flag)
            stamps.extend(parse_iso(stamp) for stamp in chunk.get("fileCreatedAt") or [])
        return photos, videos, _newest(stamps)

    # -- provider contract ---------------------------------------------
    def collect(self) -> dict:
        self.setup()  # keeps a config problem visible on every refresh
        if UUID.fullmatch(self.album):
            # An id needs no lookup: one request per refresh instead of two.
            album_id = self.album.lower()
        else:
            albums = self._get("/api/albums")
            if not isinstance(albums, list):
                raise RuntimeError("immich: /api/albums did not return a list, check base_url")
            album_id = self._find_album(albums)
        album = self._get(f"/api/albums/{urllib.parse.quote(album_id, safe='')}")
        if not isinstance(album, dict):
            raise RuntimeError("immich: album details are not a JSON object")

        assets = album.get("assets")
        total = _int(album.get("assetCount"))
        photos = videos = size_bytes = None
        newest = None
        if isinstance(assets, list):
            # Immich 1.x / 2.x: the album response carries its assets.
            photos, videos, size_bytes, newest = _summarize_assets(assets)
            if total is None:
                total = photos + videos
        elif self.count_types and total:
            photos, videos, newest = self._count_by_type(album_id)

        last_photo = newest or parse_iso(album.get("endDate"))
        return {
            "album": str(album.get("albumName") or self.album),
            "album_id": str(album.get("id") or album_id),
            "total": total,
            "photos": photos,
            "videos": videos,
            "bytes": size_bytes,
            "cover_asset_id": album.get("albumThumbnailAssetId") or None,
            "first_photo_at": _iso(parse_iso(album.get("startDate"))),
            "last_photo_at": _iso(last_photo),
            "last_photo_age_hours": age_hours(last_photo),
            "last_modified_at": _iso(parse_iso(album.get("lastModifiedAssetTimestamp"))),
            "last_modified_age_hours": age_hours(parse_iso(album.get("lastModifiedAssetTimestamp"))),
        }
