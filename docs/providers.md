# Providers

A **provider** is one data source: CPU load, Docker, a photo server, the
weather. Each provider runs in its own thread, refreshes every `interval`
seconds and publishes one dictionary under its `name`. A theme reads it with
`{{ name.field }}`, for example `{{ weather.temp_c|one }}`.

A provider that fails keeps its last good data and shows the error in the web
UI and in the log. It never takes the panel down.

## Types

| Type | Shows | Needs | Default refresh |
|---|---|---|---|
| `system` | CPU, RAM, swap, disk, network, temperature, NVIDIA GPU | `nvidia-smi` for the GPU | 5 s |
| `docker` | running / stopped / unhealthy containers | read access to the Docker socket | 5 s |
| `http` | any JSON URL: Home Assistant, exporters, your own scripts | `url`, optional `headers` | 5 s |
| `images` | photos from local folders | `dirs` | 5 s |
| `immich` | counters of one album on an Immich server | an Immich API key | 60 s |
| `jellyfin` | library counters and now playing on a Jellyfin server | a Jellyfin API key | 30 s |
| `weather` | current weather from open-meteo | coordinates only, no key | 15 min |

Every provider accepts `interval` (seconds between refreshes) and `timeout`
(seconds per network request, default 5).

## Immich

`immich` reports numbers about one album. It never downloads photos, so it is
cheap enough to run next to a large library.

### Config

| Key | Required | Default | Meaning |
|---|---|---|---|
| `base_url` | yes | | Server address, for example `http://immich.local:2283`. A trailing `/api` is accepted. |
| `album` | yes | | Album id or exact album name. A name is matched again on every refresh; a changed name needs no restart. |
| `api_key_env` | no | `IMMICH_API_KEY` | Name of the environment variable that holds the key. |
| `count_types` | no | `false` | Split the album into photos and videos on Immich 3, see below. |
| `max_buckets` | no | `120` | With `count_types`: the most time buckets read in one refresh. |

```json
{"type": "immich", "name": "immich", "base_url": "http://immich.local:2283",
 "album": "Rodzina", "interval": 60}
```

With an album id the provider needs one request per refresh, with an album
name two.

### Returned fields

| Field | Meaning |
|---|---|
| `album` | Album name. |
| `album_id` | Album id. |
| `total` | Number of assets in the album. |
| `photos` | Number of images, or `null` when the server does not tell (see below). |
| `videos` | Number of videos, or `null` as above. |
| `bytes` | Total file size in bytes, or `null` when the server does not report it. |
| `cover_asset_id` | Id of the album cover asset, `null` for an empty album. |
| `first_photo_at` | Time of the oldest asset, ISO 8601 in UTC. |
| `last_photo_at` | Time of the newest asset, ISO 8601 in UTC. |
| `last_photo_age_hours` | Hours since `last_photo_at`, one decimal, never negative. |
| `last_modified_at` | Time of the last change to the album's assets, ISO 8601 in UTC. |
| `last_modified_age_hours` | Hours since `last_modified_at`. |

Fields without a value are `null` (an empty album has no cover and no times),
and a theme prints them as an empty string.

Example: an album on Immich 3 with `count_types` off, from the test fixture
with the clock set to 2026-12-11 06:00 UTC.

```json
{
  "album": "Rodzina",
  "album_id": "e6f1c2a7-3b4d-4e5f-8a9b-0c1d2e3f4a5b",
  "total": 1204,
  "photos": null,
  "videos": null,
  "bytes": null,
  "cover_asset_id": "asset-cover-1",
  "first_photo_at": "2024-03-01T00:00:00Z",
  "last_photo_at": "2026-12-10T00:00:00Z",
  "last_photo_age_hours": 30.0,
  "last_modified_at": "2026-12-10T18:00:00Z",
  "last_modified_age_hours": 12.0
}
```

With `count_types` on, `photos` and `videos` hold the counted numbers and
`last_photo_at` is the exact time of the newest asset.

### Immich 1, 2 and 3

- **Immich 1.x and 2.x** return the album's assets together with the album.
  The provider counts `photos` and `videos` from them, sums `bytes` and takes
  the exact time of the newest asset.
- **Immich 3.x** no longer returns the assets, only `total` and the day of the
  newest asset. By default `photos` and `videos` are then `null`, `bytes` is
  `null`, and `last_photo_at` is midnight of that day.
- With `"count_types": true` the provider also reads the album's timeline:
  `photos` and `videos` are exact and `last_photo_at` is the exact time. This
  costs one extra request per time bucket of the album (about one per month of
  photos), so keep `interval` at a minute or more. More than `max_buckets`
  buckets stop the count with an error instead of loading the server.
  `videos` then counts every asset that is not an image. Immich marks the
  timeline endpoints as internal, so they can change between versions; if the
  answer has an unknown shape, the provider stops with an error that says to
  turn `count_types` off. The default mode uses only stable endpoints.

### API key

The key is created in the user settings panel of the Immich web interface
(Immich's own documentation: "The API key can be obtained in the user setting
panel on the web interface"). The provider sees the albums of the user who
owns the key. On Immich versions that limit what a key may do, it needs the
`album.read` permission, plus `asset.read` when `count_types` is on.

## Jellyfin

`jellyfin` reports library sizes and what is being played right now.

### Config

| Key | Required | Default | Meaning |
|---|---|---|---|
| `base_url` | yes | | Server address, for example `http://jellyfin.local:8096`. Add the path prefix when the server sits behind a reverse proxy. |
| `api_key_env` | no | `JELLYFIN_API_KEY` | Name of the environment variable that holds the key. |

```json
{"type": "jellyfin", "name": "jellyfin", "base_url": "http://jellyfin.local:8096",
 "interval": 30}
```

### Returned fields

| Field | Meaning |
|---|---|
| `server_name` | Name of the server, or its host name when the server reports none. |
| `version` | Server version. |
| `movies` | Number of movies. |
| `series` | Number of TV series. |
| `episodes` | Number of TV episodes. |
| `songs` | Number of songs. |
| `active_sessions` | Number of connected clients that are active now. |
| `now_playing` | List with at most three titles: "Show - Episode" for an episode, "Artist - Track" for music, the name otherwise. |

Only active sessions count, so a client that has gone away does not stay on
the panel as "now playing". The payload carries titles only, no user names.

Example (values from the test fixture):

```json
{
  "server_name": "Dom",
  "version": "10.10.7",
  "movies": 812,
  "series": 57,
  "episodes": 6402,
  "songs": 3104,
  "active_sessions": 3,
  "now_playing": ["Breaking Bad - Ozymandias", "Prince - Purple Rain"]
}
```

### API key

In the Jellyfin web app, sign in as an administrator, open **Dashboard**, then
**API Keys**, press **New API Key**, give the key an app name such as
`screendeck` and copy it from the **API Key** column.

## Weather

`weather` reads the current conditions from
[open-meteo.com](https://open-meteo.com). It needs no key and sends only the
coordinates. Open-Meteo is free for non-commercial use, and its data is
licensed under CC BY 4.0, which asks you to credit Open-Meteo where the
weather is shown.

### Config

| Key | Required | Default | Meaning |
|---|---|---|---|
| `latitude` | yes | | Between -90 and 90. |
| `longitude` | yes | | Between -180 and 180. |
| `city` | no | `null` | A label passed through to the panel. |
| `lang` | no | `en` | Language of `label`: `en` or `pl`. |

```json
{"type": "weather", "name": "weather", "latitude": 52.23009, "longitude": 21.017075,
 "city": "Warszawa", "lang": "pl", "interval": 900}
```

Open-Meteo bases current conditions on 15-minute model data, so a shorter
`interval` brings no fresher data. The free service is limited to 10,000
calls a day.

### Returned fields

| Field | Meaning |
|---|---|
| `temp_c` | Air temperature in °C. |
| `feels_c` | Apparent temperature in °C. |
| `humidity` | Relative humidity in %. |
| `wind_kmh` | Wind speed at 10 m in km/h. |
| `code` | WMO weather code, see the table below. |
| `label` | The code as short text, in the language set by `lang`. A code without a text shows as `Unknown (code)`. |
| `city` | The configured label, or `null`. |

Example (a recorded answer for Warsaw):

```json
{
  "temp_c": 3.2,
  "feels_c": -1.5,
  "humidity": 93,
  "wind_kmh": 20.2,
  "code": 61,
  "label": "Light rain",
  "city": null
}
```

### Weather codes

| Code | `en` | `pl` |
|---|---|---|
| 0 | Clear sky | Bezchmurnie |
| 1 | Mainly clear | Przeważnie bezchmurnie |
| 2 | Partly cloudy | Częściowe zachmurzenie |
| 3 | Overcast | Pochmurno |
| 45 | Fog | Mgła |
| 48 | Rime fog | Mgła osadzająca szadź |
| 51 | Light drizzle | Lekka mżawka |
| 53 | Drizzle | Mżawka |
| 55 | Dense drizzle | Gęsta mżawka |
| 56, 57 | Freezing drizzle | Marznąca mżawka |
| 61 | Light rain | Lekki deszcz |
| 63 | Rain | Deszcz |
| 65 | Heavy rain | Ulewny deszcz |
| 66, 67 | Freezing rain | Marznący deszcz |
| 71 | Light snow | Lekki śnieg |
| 73 | Snow | Śnieg |
| 75 | Heavy snow | Obfity śnieg |
| 77 | Snow grains | Ziarna śniegu |
| 80 | Light showers | Lekkie przelotne opady |
| 81 | Showers | Przelotne opady |
| 82 | Violent showers | Ulewne przelotne opady |
| 85 | Snow showers | Przelotny śnieg |
| 86 | Heavy snow showers | Obfity przelotny śnieg |
| 95 | Thunderstorm | Burza |
| 96 | Thunderstorm with hail | Burza z gradem |
| 97 | Thunderstorm | Burza |
| 99 | Thunderstorm with heavy hail | Burza z silnym gradem |

## API keys

Immich and Jellyfin keys are read from the environment of the ScreenDeck
process. They are never written to `config.json`, which the web UI can show,
and they never appear in provider data, error messages or logs. The name of
the variable is set per provider with `api_key_env`.

The service file that ships with ScreenDeck loads no environment file, so add
one as a systemd drop-in:

```ini
# /etc/systemd/system/screendeck.service.d/keys.conf
[Service]
EnvironmentFile=/etc/screendeck/screendeck.env
```

```sh
# /etc/screendeck/screendeck.env, readable by the service user only
IMMICH_API_KEY=the-key-from-immich
JELLYFIN_API_KEY=the-key-from-jellyfin
```

```sh
chmod 600 /etc/screendeck/screendeck.env
chown screendeck /etc/screendeck/screendeck.env
systemctl daemon-reload
systemctl restart screendeck
```

When running ScreenDeck by hand, set the variables in the shell:

```sh
IMMICH_API_KEY=... JELLYFIN_API_KEY=... screendeck run -c config.json
```

Changing or adding a key needs a restart of the service.

## Using the data in a theme

```json
{"type": "text", "text": "{{ weather.temp_c|one }}°C  {{ weather.label }}",
 "x": 0.02, "y": 0.02, "w": 0.5, "h": 0.08, "size": 0.04}
{"type": "text", "text": "{{ immich.album }}: {{ immich.total }} photos, newest {{ immich.last_photo_age_hours|int }} h ago",
 "x": 0.02, "y": 0.12, "w": 0.9, "h": 0.08, "size": 0.04}
{"type": "text", "text": "{{ jellyfin.now_playing.0 }}",
 "x": 0.02, "y": 0.22, "w": 0.9, "h": 0.08, "size": 0.04}
```

Filters are `|one` (one decimal), `|int` (whole number), `|gb` (gigabytes)
and `|hms` (a duration); see [themes.md](themes.md). A field that is `null`
prints as an empty string.

## Errors

Each message shows in the web UI and in the log, prefixed with the exception
type.

| Message | Cause and fix |
|---|---|
| `api key missing, set the IMMICH_API_KEY environment variable` | The variable is empty. Set it and restart the service, see "API keys". |
| `api key rejected (http 401)` | The key is wrong or was revoked. Create a new one. |
| `api key rejected (http 403)` | The key is valid but may not read this. Check the key's permissions. |
| `album 'Kot' not found among the 2 albums visible to this api key` | The name matches no album of the key's user. Check the spelling or use the album id. |
| `cannot reach http://immich.local:2283 (...)` | No answer from the server: wrong address, server down or name not resolving. |
| `/api/albums did not return JSON, check base_url` | The address answers, but it is not an Immich server. |
| `album 'Rodzina' has 240 time buckets, more than max_buckets=120` | Only with `count_types`: raise `max_buckets` or turn `count_types` off. |
| `latitude must be between -90 and 90` | The coordinates in the config are out of range; they are checked before any request. |
| `open-meteo http 400: Latitude must be in range of -90 to 90°. Given: 999.0.` | Open-Meteo explains the rejected request in its own words. |

Immich and Jellyfin messages start with `immich:` and `jellyfin:`, weather
messages with `weather:`.
