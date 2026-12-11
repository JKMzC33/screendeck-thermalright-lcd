"""Immich, Jellyfin and weather providers, run against a fake urlopen: no network, no keys."""
from __future__ import annotations

import io
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import pytest

from screendeck.providers import TYPES, build_providers
from screendeck.providers.immich import ImmichProvider, age_hours, parse_iso
from screendeck.providers.jellyfin import JellyfinProvider
from screendeck.providers.weather import CURRENT, WMO_LABELS, WeatherProvider, wmo_label

IMMICH = "http://immich.local:2283"
JELLYFIN = "http://jellyfin.local:8096"
FAMILY = "e6f1c2a7-3b4d-4e5f-8a9b-0c1d2e3f4a5b"
TRIPS = "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"
COVER = "asset-cover-1"
NOW = datetime(2026, 12, 11, 6, 0, tzinfo=timezone.utc)


class FakeServer:
    """Answers urlopen() from {path: body}; a callable body receives the query.

    Every request is recorded as (path, query, lower-case headers). A `bytes`
    body is sent raw, anything else as JSON. Paths in `status` fail with that code.
    """

    def __init__(self, routes, status=None):
        self.routes = routes
        self.status = status or {}
        self.requests = []

    def __call__(self, request, timeout=None):
        url = request.full_url if isinstance(request, urllib.request.Request) else str(request)
        parts = urllib.parse.urlsplit(url)
        headers = {name.lower(): value for name, value in request.header_items()}
        self.requests.append((parts.path, urllib.parse.parse_qs(parts.query), headers))
        if parts.path in self.status:
            raise urllib.error.HTTPError(url, self.status[parts.path], "error", {}, io.BytesIO(b""))
        if parts.path not in self.routes:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, io.BytesIO(b""))
        body = self.routes[parts.path]
        if callable(body):
            body = body(urllib.parse.parse_qs(parts.query))
        return io.BytesIO(body if isinstance(body, bytes) else json.dumps(body).encode("utf-8"))

    def paths(self):
        return [path for path, _, _ in self.requests]


@pytest.fixture
def frozen_now(monkeypatch):
    """Pin the clock the Immich provider reads, so ages come out as fixed numbers."""
    import screendeck.providers.immich as module

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz) if tz else NOW.replace(tzinfo=None)

    monkeypatch.setattr(module, "datetime", Frozen)
    return NOW


# -- Immich fixtures: shapes of Immich 3.4 (no asset list) and 1.x/2.x (with one) ------
def v3_album(album_id, name, count, **extra):
    album = {
        "id": album_id,
        "albumName": name,
        "albumThumbnailAssetId": None,
        "assetCount": count,
        "createdAt": "2025-01-02T10:00:00.000Z",
        "updatedAt": "2026-12-10T18:00:00.000Z",
        "startDate": None,
        "endDate": None,
        "lastModifiedAssetTimestamp": None,
        "description": "",
        "shared": False,
        "hasSharedLink": False,
        "albumUsers": [],
        "isActivityEnabled": True,
    }
    album.update(extra)
    return album


FAMILY_ALBUM = v3_album(
    FAMILY,
    "Rodzina",
    1204,
    albumThumbnailAssetId=COVER,
    startDate="2024-03-01T00:00:00.000Z",
    endDate="2026-12-10T00:00:00.000Z",
    lastModifiedAssetTimestamp="2026-12-10T18:00:00.000Z",
)
TRIPS_ALBUM = v3_album(TRIPS, "Wyjazdy", 0)

LEGACY_ALBUM = {
    "id": FAMILY,
    "albumName": "Rodzina",
    "albumThumbnailAssetId": "old-cover",
    "assetCount": 4,
    "createdAt": "2025-01-02T10:00:00.000Z",
    "updatedAt": "2026-12-10T18:00:00.000Z",
    "startDate": "2024-03-01T08:00:00.000Z",
    "endDate": "2026-12-10T07:00:00.000Z",
    "assets": [
        {
            "id": "a1",
            "type": "IMAGE",
            "fileCreatedAt": "2024-03-01T08:00:00.000Z",
            "exifInfo": {"fileSizeInByte": 1024},
        },
        {"id": "a2", "type": "VIDEO", "fileCreatedAt": "2025-06-01T10:00:00.000Z",
         "exifInfo": {"fileSizeInByte": 4096}},
        {"id": "a3", "type": "IMAGE", "fileCreatedAt": "2026-12-09T22:30:00.000Z"},
        {"id": "a4", "type": "IMAGE", "localDateTime": "2026-12-10T07:00:00.000"},
    ],
}

TIMELINE_BUCKETS = [
    {"count": 3, "timeBucket": "2026-12-01"},
    {"count": 1, "timeBucket": "2026-09-01"},
]
TIMELINE_ASSETS = {
    "2026-12-01": {
        "id": ["p1", "v1", "p2"],
        "isImage": [True, False, True],
        "fileCreatedAt": ["2026-12-09T22:30:00.000", "2026-12-08T10:00:00.000", "2026-12-01T08:00:00.000"],
    },
    "2026-09-01": {"id": ["p3"], "isImage": [True], "fileCreatedAt": ["2026-09-15T14:00:00.000"]},
}


def timeline_bucket(query):
    return TIMELINE_ASSETS[query["timeBucket"][0]]


def immich(monkeypatch, server, **cfg):
    monkeypatch.setattr(urllib.request, "urlopen", server)
    monkeypatch.setenv("IMMICH_API_KEY", "immich-key")
    provider = ImmichProvider("immich", {"base_url": IMMICH, "album": "Rodzina", **cfg})
    provider.setup()
    return provider


# -- Immich -------------------------------------------------------------------------
def test_immich_album_by_name_on_v3(monkeypatch, frozen_now):
    server = FakeServer({"/api/albums": [FAMILY_ALBUM, TRIPS_ALBUM], f"/api/albums/{FAMILY}": FAMILY_ALBUM})
    data = immich(monkeypatch, server).collect()

    assert data == {
        "album": "Rodzina",
        "album_id": FAMILY,
        "total": 1204,
        "photos": None,  # Immich 3 no longer lists the album's assets
        "videos": None,
        "bytes": None,
        "cover_asset_id": COVER,
        "first_photo_at": "2024-03-01T00:00:00Z",
        "last_photo_at": "2026-12-10T00:00:00Z",
        "last_photo_age_hours": 30.0,
        "last_modified_at": "2026-12-10T18:00:00Z",
        "last_modified_age_hours": 12.0,
    }
    assert server.paths() == ["/api/albums", f"/api/albums/{FAMILY}"]


def test_immich_sends_the_key_only_in_the_header(monkeypatch):
    server = FakeServer({"/api/albums": [FAMILY_ALBUM], f"/api/albums/{FAMILY}": FAMILY_ALBUM})
    # A trailing slash and an explicit /api are both accepted.
    provider = immich(monkeypatch, server, base_url="http://immich.local:2283/api/", api_key_env="MY_KEY")
    monkeypatch.setenv("MY_KEY", " secret-key ")
    monkeypatch.delenv("IMMICH_API_KEY")
    data = provider.collect()

    assert server.paths() == ["/api/albums", f"/api/albums/{FAMILY}"]
    assert all(headers["x-api-key"] == "secret-key" for _, _, headers in server.requests)
    assert "secret-key" not in json.dumps([query for _, query, _ in server.requests])
    assert "secret-key" not in json.dumps(data)


@pytest.mark.parametrize("album", ["rodzina", "Rodzina"])
def test_immich_finds_the_album_by_name(monkeypatch, album):
    server = FakeServer({"/api/albums": [FAMILY_ALBUM, TRIPS_ALBUM], f"/api/albums/{FAMILY}": FAMILY_ALBUM})
    data = immich(monkeypatch, server, album=album).collect()
    assert data["album_id"] == FAMILY
    assert server.paths() == ["/api/albums", f"/api/albums/{FAMILY}"]


@pytest.mark.parametrize("album", [FAMILY, FAMILY.upper()])
def test_immich_album_id_skips_the_lookup(monkeypatch, album):
    server = FakeServer({f"/api/albums/{FAMILY}": FAMILY_ALBUM})
    data = immich(monkeypatch, server, album=album).collect()
    assert data["album_id"] == FAMILY
    assert server.paths() == [f"/api/albums/{FAMILY}"]


def test_immich_legacy_album_counts_its_assets(monkeypatch, frozen_now):
    server = FakeServer({"/api/albums": [LEGACY_ALBUM], f"/api/albums/{FAMILY}": LEGACY_ALBUM})
    data = immich(monkeypatch, server).collect()

    assert data["total"] == 4
    assert data["photos"] == 3
    assert data["videos"] == 1
    assert data["bytes"] == 5120
    assert data["last_photo_at"] == "2026-12-10T07:00:00Z"
    assert data["last_photo_age_hours"] == 23.0
    assert data["cover_asset_id"] == "old-cover"


def test_immich_count_types_reads_the_timeline(monkeypatch, frozen_now):
    server = FakeServer(
        {
            "/api/albums": [FAMILY_ALBUM],
            f"/api/albums/{FAMILY}": FAMILY_ALBUM,
            "/api/timeline/buckets": TIMELINE_BUCKETS,
            "/api/timeline/bucket": timeline_bucket,
        }
    )
    data = immich(monkeypatch, server, count_types=True).collect()

    assert data["photos"] == 3
    assert data["videos"] == 1
    assert data["total"] == 1204
    assert data["last_photo_at"] == "2026-12-09T22:30:00Z"  # exact, not just the day
    assert data["last_photo_age_hours"] == 31.5
    assert server.paths() == [
        "/api/albums",
        f"/api/albums/{FAMILY}",
        "/api/timeline/buckets",
        "/api/timeline/bucket",
        "/api/timeline/bucket",
    ]
    walked = [query["timeBucket"][0] for path, query, _ in server.requests if path.endswith("/bucket")]
    assert walked == ["2026-12-01", "2026-09-01"]
    assert all(query["albumId"] == [FAMILY] for path, query, _ in server.requests if "albumId" in query)


def test_immich_count_types_refuses_to_walk_a_huge_album(monkeypatch):
    server = FakeServer(
        {
            "/api/albums": [FAMILY_ALBUM],
            f"/api/albums/{FAMILY}": FAMILY_ALBUM,
            "/api/timeline/buckets": TIMELINE_BUCKETS,
        }
    )
    with pytest.raises(RuntimeError, match=r"2 time buckets, more than max_buckets=1"):
        immich(monkeypatch, server, count_types=True, max_buckets=1).collect()
    assert "/api/timeline/bucket" not in server.paths()


def test_immich_empty_album(monkeypatch, frozen_now):
    server = FakeServer({"/api/albums": [TRIPS_ALBUM], f"/api/albums/{TRIPS}": TRIPS_ALBUM})
    data = immich(monkeypatch, server, album="Wyjazdy", count_types=True).collect()

    assert data["total"] == 0
    assert data["photos"] is None
    assert data["cover_asset_id"] is None
    assert data["last_photo_at"] is None
    assert data["last_photo_age_hours"] is None
    assert "/api/timeline/buckets" not in server.paths()


def test_immich_album_not_found(monkeypatch):
    server = FakeServer({"/api/albums": [FAMILY_ALBUM, TRIPS_ALBUM]})
    with pytest.raises(LookupError, match=r"album 'Kot' not found among the 2 albums"):
        immich(monkeypatch, server, album="Kot").collect()
    assert server.paths() == ["/api/albums"]


def test_immich_missing_key(monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen", FakeServer({"/api/albums": []}))
    monkeypatch.delenv("IMMICH_API_KEY", raising=False)
    provider = ImmichProvider("immich", {"base_url": IMMICH, "album": "Rodzina"})
    provider.setup()
    with pytest.raises(RuntimeError, match="set the IMMICH_API_KEY environment variable"):
        provider.collect()


def test_immich_rejected_key(monkeypatch):
    server = FakeServer({}, status={"/api/albums": 401})
    with pytest.raises(RuntimeError, match=r"api key rejected \(http 401\)") as caught:
        immich(monkeypatch, server).collect()
    assert "immich-key" not in str(caught.value)


def test_immich_replies_that_are_not_immich(monkeypatch):
    server = FakeServer({"/api/albums": b"<html>Proxy error</html>"})
    with pytest.raises(RuntimeError, match="did not return JSON"):
        immich(monkeypatch, server).collect()

    server = FakeServer({"/api/albums": {"message": "not a list"}})
    with pytest.raises(RuntimeError, match="did not return a list"):
        immich(monkeypatch, server).collect()


def test_immich_unreachable(monkeypatch):
    def refuse(request, timeout=None):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setenv("IMMICH_API_KEY", "immich-key")
    provider = ImmichProvider("immich", {"base_url": IMMICH, "album": "Rodzina"})
    with pytest.raises(RuntimeError, match=r"cannot reach " + IMMICH + r" \(connection refused\)"):
        provider.collect()


@pytest.mark.parametrize(
    "cfg, message",
    [
        ({"album": "Rodzina"}, "base_url"),
        ({"base_url": "immich.local:2283", "album": "Rodzina"}, "base_url"),
        ({"base_url": IMMICH}, "album is required"),
    ],
)
def test_immich_setup_rejects_bad_config(cfg, message):
    with pytest.raises(ValueError, match=message):
        ImmichProvider("immich", cfg).setup()


@pytest.mark.parametrize(
    "text, expected",
    [
        ("2026-12-09T22:30:00.123Z", datetime(2026, 12, 9, 22, 30, tzinfo=timezone.utc)),
        ("2026-12-10T07:00:00", datetime(2026, 12, 10, 7, 0, tzinfo=timezone.utc)),  # naive = UTC
        ("2026-12-10T07:00:00+02:00", datetime(2026, 12, 10, 5, 0, tzinfo=timezone.utc)),
        ("  ", None),
        ("yesterday", None),
        (1736882400000, None),
        (None, None),
    ],
)
def test_parse_iso(text, expected):
    assert parse_iso(text) == expected


def test_age_hours():
    assert age_hours(None) is None
    stamp = datetime(2026, 12, 11, 0, 0, tzinfo=timezone.utc)
    assert age_hours(stamp, NOW) == 6.0
    assert age_hours(stamp, NOW + timedelta(minutes=30)) == 6.5
    # A clock skew on the server must not produce a negative age.
    assert age_hours(NOW + timedelta(hours=3), NOW) == 0.0


# -- Jellyfin ------------------------------------------------------------------------
JELLYFIN_INFO = {
    "LocalAddress": JELLYFIN,
    "ServerName": "Dom",
    "Version": "10.10.7",
    "ProductName": "Jellyfin Server",
    "OperatingSystem": "Linux",
    "Id": "b4b2c7d1e6f5a8901234567890abcdef",
    "StartupWizardCompleted": True,
}
JELLYFIN_COUNTS = {
    "MovieCount": 812,
    "SeriesCount": 57,
    "EpisodeCount": 6402,
    "SongCount": 3104,
    "AlbumCount": 212,
    "MusicVideoCount": 0,
    "BoxSetCount": 4,
    "BookCount": 0,
}
JELLYFIN_SESSIONS = [
    {
        "UserName": "alex",
        "Client": "Jellyfin Web",
        "DeviceName": "Firefox",
        "IsActive": True,
        "NowPlayingItem": {"Name": "Ozymandias", "SeriesName": "Breaking Bad", "Type": "Episode"},
        "PlayState": {"IsPaused": False},
    },
    {
        "UserName": "sam",
        "Client": "Finamp",
        "DeviceName": "Phone",
        "IsActive": True,
        "NowPlayingItem": {"Name": "Purple Rain", "Artists": ["Prince"], "Type": "Audio"},
        "PlayState": {"IsPaused": True},
    },
    {"UserName": "alex", "Client": "Android TV", "DeviceName": "TV", "IsActive": True, "NowPlayingItem": None},
    # A session that has gone away may still carry its last item: it must not count.
    {
        "UserName": "sam",
        "Client": "Jellyfin iOS",
        "DeviceName": "iPhone",
        "IsActive": False,
        "NowPlayingItem": {"Name": "Dune", "Type": "Movie"},
    },
]


def jellyfin(monkeypatch, routes=None, status=None, key="jf-key", **cfg):
    """A Jellyfin provider on a fake server; key=None leaves the environment without one."""
    server = FakeServer(
        routes
        or {
            "/System/Info": JELLYFIN_INFO,
            "/Items/Counts": JELLYFIN_COUNTS,
            "/Sessions": JELLYFIN_SESSIONS,
        },
        status,
    )
    monkeypatch.setattr(urllib.request, "urlopen", server)
    if key is None:
        monkeypatch.delenv("JELLYFIN_API_KEY", raising=False)
    else:
        monkeypatch.setenv("JELLYFIN_API_KEY", key)
    provider = JellyfinProvider("jellyfin", {"base_url": JELLYFIN + "/", **cfg})
    provider.setup()
    return provider, server


def test_jellyfin_payload(monkeypatch):
    provider, server = jellyfin(monkeypatch)
    assert provider.collect() == {
        "server_name": "Dom",
        "version": "10.10.7",
        "movies": 812,
        "series": 57,
        "episodes": 6402,
        "songs": 3104,
        "active_sessions": 3,
        "now_playing": ["Breaking Bad - Ozymandias", "Prince - Purple Rain"],
    }
    assert server.paths() == ["/System/Info", "/Items/Counts", "/Sessions"]


def test_jellyfin_sends_the_key_in_both_auth_headers(monkeypatch):
    provider, server = jellyfin(monkeypatch)
    provider.collect()
    assert len(server.requests) == 3
    for _, query, headers in server.requests:
        assert headers["x-emby-token"] == "jf-key"
        assert headers["authorization"].startswith('MediaBrowser Token="jf-key"')
        assert "jf-key" not in json.dumps(query)


def test_jellyfin_custom_key_name(monkeypatch):
    monkeypatch.setenv("MY_JF_KEY", "other-key")
    provider, server = jellyfin(monkeypatch, key=None, api_key_env="MY_JF_KEY")
    provider.collect()
    assert all(headers["x-emby-token"] == "other-key" for _, _, headers in server.requests)


def test_jellyfin_lists_at_most_three_titles(monkeypatch):
    sessions = [
        {"UserName": f"user{i}", "IsActive": True, "NowPlayingItem": {"Name": f"Movie {i}", "Type": "Movie"}}
        for i in range(5)
    ]
    provider, _ = jellyfin(monkeypatch, routes={"/System/Info": {}, "/Items/Counts": {}, "/Sessions": sessions})
    data = provider.collect()
    assert data["now_playing"] == ["Movie 0", "Movie 1", "Movie 2"]
    assert data["active_sessions"] == 5
    assert data["server_name"] == "jellyfin.local"  # no ServerName: fall back to the host
    assert data["version"] is None
    assert data["movies"] is None


def test_jellyfin_without_sessions(monkeypatch):
    provider, _ = jellyfin(monkeypatch, routes={"/System/Info": JELLYFIN_INFO, "/Items/Counts": {}, "/Sessions": []})
    data = provider.collect()
    assert data["active_sessions"] == 0
    assert data["now_playing"] == []
    assert data["movies"] is None


def test_jellyfin_missing_key(monkeypatch):
    provider, server = jellyfin(monkeypatch, key=None)
    with pytest.raises(RuntimeError, match="set the JELLYFIN_API_KEY environment variable"):
        provider.collect()
    assert server.requests == []  # nothing is sent without a key


def test_jellyfin_rejected_key(monkeypatch):
    provider, _ = jellyfin(monkeypatch, status={"/System/Info": 401})
    with pytest.raises(RuntimeError, match=r"api key rejected \(http 401\)") as caught:
        provider.collect()
    assert "jf-key" not in str(caught.value)


def test_jellyfin_replies_that_are_not_jellyfin(monkeypatch):
    provider, _ = jellyfin(monkeypatch, routes={"/System/Info": JELLYFIN_INFO, "/Items/Counts": [1, 2], "/Sessions": []})
    with pytest.raises(RuntimeError, match="unexpected data"):
        provider.collect()

    provider, _ = jellyfin(monkeypatch, status={"/System/Info": 404})
    with pytest.raises(RuntimeError, match=r"http 404 for /System/Info"):
        provider.collect()


@pytest.mark.parametrize(
    "cfg, message",
    [
        ({}, "base_url"),
        ({"base_url": "jellyfin.local:8096"}, "base_url"),
    ],
)
def test_jellyfin_setup_rejects_bad_config(cfg, message):
    with pytest.raises(ValueError, match=message):
        JellyfinProvider("jellyfin", cfg).setup()


# -- Weather -------------------------------------------------------------------------
# Recorded from https://api.open-meteo.com/v1/forecast for Warsaw (52.23009, 21.017075).
OPEN_METEO_WARSAW = {
    "latitude": 52.23009,
    "longitude": 21.017075,
    "generationtime_ms": 0.24044513702392578,
    "utc_offset_seconds": 0,
    "timezone": "GMT",
    "timezone_abbreviation": "GMT",
    "elevation": 113.0,
    "current_units": {
        "time": "iso8601",
        "interval": "seconds",
        "temperature_2m": "°C",
        "relative_humidity_2m": "%",
        "apparent_temperature": "°C",
        "weather_code": "wmo code",
        "wind_speed_10m": "km/h",
    },
    "current": {
        "time": "2026-12-11T01:15",
        "interval": 900,
        "temperature_2m": 3.2,
        "relative_humidity_2m": 93,
        "apparent_temperature": -1.5,
        "weather_code": 61,
        "wind_speed_10m": 20.2,
    },
}
# The 400 reply open-meteo sends for a latitude outside -90..90.
OPEN_METEO_ERROR = {"error": True, "reason": "Latitude must be in range of -90 to 90°. Given: 999.0."}


def weather(monkeypatch, routes=None, **cfg):
    server = FakeServer(routes or {"/v1/forecast": OPEN_METEO_WARSAW})
    monkeypatch.setattr(urllib.request, "urlopen", server)
    provider = WeatherProvider("weather", {"latitude": 52.23009, "longitude": 21.017075, **cfg})
    provider.setup()
    return provider, server


def test_weather_payload_from_a_recorded_answer(monkeypatch):
    provider, server = weather(monkeypatch)
    assert provider.collect() == {
        "temp_c": 3.2,
        "feels_c": -1.5,
        "humidity": 93,
        "wind_kmh": 20.2,
        "code": 61,
        "label": "Light rain",
        "city": None,
    }
    path, query, headers = server.requests[0]
    assert path == "/v1/forecast"
    assert query["latitude"] == ["52.2301"]
    assert query["longitude"] == ["21.0171"]
    assert query["current"] == [CURRENT]
    assert query["temperature_unit"] == ["celsius"]
    assert query["wind_speed_unit"] == ["kmh"]
    # Open-meteo needs no key, so no credential of any kind is sent.
    assert [name for name in headers if "key" in name or "token" in name or "auth" in name] == []


def test_weather_city_and_language(monkeypatch):
    provider, _ = weather(monkeypatch, city="Warszawa", lang="pl")
    data = provider.collect()
    assert data["city"] == "Warszawa"
    assert data["label"] == "Lekki deszcz"
    assert WeatherProvider("weather", {"lang": "PL"}).lang == "pl"


def test_weather_whole_numbers_stay_whole(monkeypatch):
    body = {**OPEN_METEO_WARSAW, "current": {**OPEN_METEO_WARSAW["current"], "temperature_2m": 4.0}}
    provider, _ = weather(monkeypatch, {"/v1/forecast": body})
    data = provider.collect()
    assert data["temp_c"] == 4
    assert data["humidity"] == 93


def test_weather_missing_values(monkeypatch):
    body = {"current": {"temperature_2m": None, "weather_code": None}}
    provider, _ = weather(monkeypatch, {"/v1/forecast": body})
    data = provider.collect()
    assert data["temp_c"] is None
    assert data["code"] is None
    assert data["label"] == "Unknown"
    assert wmo_label(1234) == "Unknown (1234)"
    assert wmo_label(1234, "pl") == "Unknown (1234)"


OFFICIAL_WMO_CODES = [0, 1, 2, 3, 45, 48, 51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 71, 73, 75, 77, 80, 81,
                      82, 85, 86, 95, 96, 97, 99]


def test_every_wmo_code_has_a_label():
    assert sorted(WMO_LABELS) == OFFICIAL_WMO_CODES
    for code in OFFICIAL_WMO_CODES:
        english, polish = WMO_LABELS[code]
        assert english and english == english.strip()
        assert polish and polish == polish.strip()
    assert wmo_label(0) == "Clear sky"
    assert wmo_label(0, "pl") == "Bezchmurnie"
    assert wmo_label(95) == "Thunderstorm"
    assert wmo_label(95, "pl") == "Burza"


@pytest.mark.parametrize(
    "cfg, message",
    [
        ({"longitude": 21}, "latitude must be a number"),
        ({"latitude": "north", "longitude": 21}, "latitude must be a number"),
        ({"latitude": 999, "longitude": 21}, "latitude must be between -90 and 90"),
        ({"latitude": 52.23, "longitude": 200}, "longitude must be between -180 and 180"),
        ({"latitude": 52.23, "longitude": None}, "longitude must be a number"),
    ],
)
def test_weather_setup_rejects_bad_coordinates(cfg, message):
    with pytest.raises(ValueError, match=message):
        WeatherProvider("weather", cfg).setup()


def test_weather_error_from_the_api(monkeypatch):
    def fail(request, timeout=None):
        raise urllib.error.HTTPError(
            request.full_url, 400, "Bad Request", {}, io.BytesIO(json.dumps(OPEN_METEO_ERROR).encode())
        )

    monkeypatch.setattr(urllib.request, "urlopen", fail)
    provider = WeatherProvider("weather", {"latitude": 52.23, "longitude": 21.01})
    provider.setup()
    with pytest.raises(RuntimeError, match="http 400: Latitude must be in range of -90 to 90"):
        provider.collect()


def test_weather_unreachable_or_unreadable(monkeypatch):
    def refuse(request, timeout=None):
        raise urllib.error.URLError("name resolution failed")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    provider = WeatherProvider("weather", {"latitude": 52.23, "longitude": 21.01})
    provider.setup()
    with pytest.raises(RuntimeError, match="cannot reach open-meteo"):
        provider.collect()

    monkeypatch.setattr(urllib.request, "urlopen", FakeServer({"/v1/forecast": b"<html>"}))
    with pytest.raises(RuntimeError, match="did not return JSON"):
        provider.collect()
    monkeypatch.setattr(urllib.request, "urlopen", FakeServer({"/v1/forecast": {"error": True}}))
    with pytest.raises(RuntimeError, match="no current conditions"):
        provider.collect()


# -- Factory and base class ----------------------------------------------------------
def test_factory_builds_the_new_providers():
    hub = build_providers(
        [
            {"type": "immich", "base_url": IMMICH, "album": "Rodzina"},
            {"type": "JellyFin", "base_url": JELLYFIN},
            {"type": "weather", "latitude": 52.23, "longitude": 21.01},
        ]
    )
    assert [type(item) for item in hub.providers] == [ImmichProvider, JellyfinProvider, WeatherProvider]
    assert [item.name for item in hub.providers] == ["immich", "jellyfin", "weather"]
    assert all(TYPES[kind].type == kind for kind in ("immich", "jellyfin", "weather"))


@pytest.mark.parametrize(
    "provider, variable",
    [
        (ImmichProvider("immich", {"base_url": IMMICH, "album": "Rodzina"}), "IMMICH_API_KEY"),
        (JellyfinProvider("jellyfin", {"base_url": JELLYFIN}), "JELLYFIN_API_KEY"),
    ],
)
def test_missing_key_reaches_the_panel_as_a_readable_error(monkeypatch, provider, variable):
    monkeypatch.delenv(variable, raising=False)
    provider.start()
    provider.stop()
    expected = f"RuntimeError: {provider.type}: api key missing, set the {variable} environment variable"
    assert provider.error == expected
    assert provider.status()["error"] == expected
    assert provider.data == {}


def test_bad_config_stays_visible_on_every_refresh():
    provider = WeatherProvider("weather", {"latitude": 52.23})
    provider.start()  # setup fails here
    provider.stop()  # the first refresh has run by now
    assert provider.error == "ValueError: weather: longitude must be a number"
    assert provider.status()["error"] == provider.error
    assert provider.data == {}
