# Architecture

One Python process, four layers, data flows one way. Each layer knows only the
contract of the next one, so a new data source, theme or panel is an
isolated change.

```mermaid
flowchart LR
    subgraph P[Providers, one thread each]
        S[system]
        D[docker]
        H[http]
        I[images]
    end
    P -->|snapshot: one dict per provider| HUB[ProviderHub]
    HUB --> E[Engine loop<br/>profiles, rotation, alarms, brightness]
    T[(Theme JSON)] --> R
    E -->|screen + data + size| R[Renderer<br/>Pillow]
    R -->|PIL image at panel size| DEV[Device driver<br/>ly / sim / plugin]
    DEV -->|USB frames| PANEL[[LCD panel]]
    W[Web UI + JSON API<br/>127.0.0.1:8087] <-->|status, preview,<br/>profile/theme/config| E
    C[(config.json)] --> E
    W -->|validated writes| C
```

## Layers and contracts

| Layer | Code | Input | Output |
|---|---|---|---|
| Provider | `screendeck/providers/` | its block in `config.json` `providers` | a dict, published under the provider's `name` |
| ProviderHub | `providers/base.py` | all providers | one merged data tree (`{name: payload}`) |
| Engine | `screendeck/engine.py` | config, theme, data tree | picks a screen, calls renderer and device at `fps` |
| Renderer | `screendeck/render/` | screen definition, data tree, `(width, height)`, brightness | one RGB PIL image of exactly that size |
| Device | `screendeck/devices/` | finished image | `True` if the panel accepted the frame |
| Web | `screendeck/web/` | HTTP requests | JSON state, JPEG preview, config changes |

### Provider contract

- Subclass `Provider`, set `type`, implement `collect() -> dict`.
  Optional `setup()` validates config and may raise.
- Common config keys: `name` (namespace in themes), `interval` (seconds),
  `timeout`, `enabled`.
- Each provider runs `collect()` in its own thread every `interval` seconds.
  The engine only reads the latest snapshot, so a slow API never delays a frame.
- An exception is caught and stored as `error` (visible in `/api/state` under
  `providers`); the last good data is kept.
- Register the class in `TYPES` in `providers/__init__.py`.

### Data tree seen by themes

```text
{
  "<provider name>": {...},          e.g. system.cpu.percent, docker.running
  "time": "14:05", "date": "2026-12-11", "date_text": "...",
  "alarm": {"state": "good|warn|bad", "verdict": "...", "count": 0, "active": [...]},
  "profile": {"id": "...", "label": "..."},
  "screen": {"id": "..."},
  "screendeck": {"version": "0.1.0", "uptime": 123}
}
```

Themes read it with `{{ system.cpu.percent }}`; a missing value renders as an
empty string. Field names per provider are in the provider source files.

### Alarm rules

`alarms` in config: `{"path": "system.disk.percent", "op": ">=", "value": 80,
"severity": "warning", "message": "..."}`. Operators: `>= > <= < == !=`.
Add `"missing": "warning"` to raise the alarm when the value is absent
(sensor gone, provider down). Active alarms switch to `alarm_screen` and fill
`alarm.verdict`.

### Device contract

`open()`, `send(image) -> bool`, `close()`, optional `discover()` and
`from_config()`. Details in [PANELS.md](PANELS.md).

### Web API

| Method | Path | PIN | Purpose |
|---|---|---|---|
| GET | `/` | no | control page |
| GET | `/api/state` | no | engine status, providers, part of config, themes |
| GET | `/api/themes` | no | installed themes |
| GET | `/api/preview.jpg?screen=&w=` | no | rendered preview |
| GET | `/healthz` | no | liveness check |
| POST | `/api/profile`, `/api/theme`, `/api/config`, `/api/provider` | yes, if set | change and save config |

Writes are limited to 64 KiB bodies and 60 per minute per client and are
refused for cross-origin requests. Changes to `providers`, `device` or `web`
need a service restart; the response says `restart_required`.

## Why it is built this way

- **Resolution independence.** Themes use fractions of the screen, the renderer
  draws at the device size. A new panel never touches themes or web code.
- **One thread per provider.** Network calls (Immich, Jellyfin, weather) can be
  slow; isolating them keeps the panel at a steady frame rate.
- **Frames are sent continuously.** The LY panel returns to its logo about 2 s
  after the last frame, so the engine sends even when nothing changed
  (default 1 fps).
- **Fail soft.** A broken provider shows an error, an unknown widget becomes
  text, a lost USB connection is retried. The panel should never go dark
  because of one bad input.
- **Few dependencies.** Pillow, psutil, pyusb and the standard library (the web
  server is `http.server`). Easy to audit, runs on small machines.
- **Local first.** The web UI binds to `127.0.0.1`; no cloud, no telemetry.
- **Simulator as a first-class device.** `sim` writes frames to disk, so themes,
  tests and CI work without hardware.

Brightness is applied in software (the image is darkened); no panel backlight
command is sent today.
