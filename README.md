# ScreenDeck: Linux software for Thermalright LCD screens and other USB LCD panels

**Open-source Linux app for the Thermalright TROFEO VISION 9.16" LCD and other
USB LCD panels.** Turn the small screen in your PC case, homelab or desk into a
live system monitor: CPU, RAM, disks, GPU temperature, Docker containers, any
JSON API, a clock or a photo frame. ScreenDeck draws the picture with a theme,
pushes it to the panel over USB and gives you a small web page to switch
screens from your phone. No Windows, no vendor app (TRCC) needed.

![ScreenDeck system monitor on a Thermalright TROFEO VISION 9.16 inch 1920x462 LCD strip, Matrix theme](docs/screens/matrix-status.png)

> **Status: early preview (0.1.0).** The reference panel is the Thermalright
> TROFEO VISION 9.16" (USB `0416:5408`, 1920x462). Frames are confirmed on the
> physical panel; a full `screendeck run` session on it is still pending, and
> everything else is tested in the built-in simulator and unit tests.
> See [ROADMAP.md](ROADMAP.md) for what is and is not tested.

## Who it is for

- You have a USB LCD panel and the vendor app is Windows-only or closed.
- You run Linux (a home server, NAS, mini PC or desktop).
- You want to show *your* data, not only CPU temperature, without writing code.

## Quick start: simulator (no hardware, 3 commands)

Needs Python 3.10+ and [uv](https://docs.astral.sh/uv/) (or plain `pip`).

```bash
git clone https://github.com/JKMzC33/screendeck-thermalright-lcd && cd screendeck
uv venv && source .venv/bin/activate && uv pip install -e ".[dev]"
screendeck simulate -o previews        # writes previews/00_status.png ...
```

Run the live service against the simulator and open the web page:

```bash
screendeck run --sim-out sim-out       # newest frame in sim-out/frame.png
# open http://127.0.0.1:8087
```

## Quick start: real panel

```bash
screendeck detect                      # is the panel visible on USB?
screendeck init -o config.json         # then set "driver": "ly" in config.json
screendeck run -c config.json
```

Without root you need the udev rule first (see [docs/QUICKSTART.md](docs/QUICKSTART.md)).
For a permanent install, `sudo ./install.sh` sets up a system service.
Full walkthrough with Docker and systemd: [docs/QUICKSTART.md](docs/QUICKSTART.md).

## Control page

![ScreenDeck web UI](docs/screens/web-ui.png)

From a phone: switch the profile, preview any screen, change the theme, add a
data source or edit the full config. Writes are protected by an optional PIN;
the page listens on `127.0.0.1` unless you bind it to a VPN address.

## Supported panels

| Panel | USB ID | Driver | Resolution | Status |
|---|---|---|---|---|
| Thermalright TROFEO VISION 9.16" | `0416:5408` | `ly` | 1920x462 | reference panel, frames confirmed on hardware (needs `rotate: true`) |
| Simulator | - | `sim` | any | built in |

Own a different panel? [docs/PANELS.md](docs/PANELS.md) explains what to
measure and how to add it. Reports from testers are very welcome.

## Data sources (providers)

| Type | Shows | Notes |
|---|---|---|
| `system` | CPU, RAM, swap, disk, network, temperature, NVIDIA GPU | GPU needs `nvidia-smi` |
| `docker` | running / stopped / unhealthy containers | reads the Docker socket, no CLI needed |
| `http` | any JSON URL: Home Assistant, exporters, your own scripts | `path` picks a field, `headers` for tokens |
| `images` | photos from folders (photo-frame screen) | jpg, png, webp, bmp, gif |
| `immich` | counters for one Immich album, age of the newest photo | API key from an environment variable |
| `jellyfin` | library counters and now playing | API key from an environment variable |
| `weather` | current conditions from open-meteo | latitude and longitude, no key |

Details, config keys and returned fields: [docs/providers.md](docs/providers.md).

Example: show a value from any JSON API.

```json
{"type": "http", "name": "solar", "url": "http://192.168.1.10/api/power", "path": "data.watts", "interval": 30}
```

The value is then available in themes as `{{ solar.value }}`.

## Themes

Four themes ship today: `matrix`, `aurora` and `amber` for wide strips
(1920x462) and `square` for 480x480 / 320x320 panels; `screendeck themes`
lists all installed ones. A theme is one JSON file;
positions are fractions of the screen, so the same theme works at any
resolution. Try one with
`screendeck preview --theme square --size 480x480 -o square.png`.
How to write your own: [docs/themes.md](docs/themes.md).

| Matrix (status) | Matrix (photo frame) |
|---|---|
| ![Matrix theme](docs/screens/matrix-status.png) | ![Matrix photo-frame screen](docs/screens/matrix-cinema.png) |
| **Aurora** | **Amber** |
| ![Aurora theme](docs/screens/aurora-status.png) | ![Amber theme](docs/screens/amber-status.png) |
| **Square (480x480)** | **Square photo frame (480x480)** |
| ![Square theme at 480x480](docs/screens/square-status.png) | ![Square photo-frame screen at 480x480](docs/screens/square-cinema.png) |

## Commands

| Command | What it does |
|---|---|
| `screendeck run -c config.json` | run the service (panel + web UI) |
| `screendeck run --sim-out DIR` | same, but write frames to `DIR` instead of USB |
| `screendeck simulate -o DIR` | render the current profile's screens to PNG |
| `screendeck preview --theme T --size WxH -o F` | render one screen |
| `screendeck detect` | list drivers, known panels and connected panels |
| `screendeck doctor` | check Python packages, USB, Docker socket access, themes |
| `screendeck init -o config.json` | write a starter config |
| `screendeck themes [--check]` | list installed themes, `--check` lints them |

## Security

- The web UI listens on **`127.0.0.1:8087` only** by default. Keep it that way
  unless you know who can reach the port.
- Set `"web": {"pin": "..."}` (4+ characters) to require a PIN for changes.
  A PIN is mandatory if you bind to anything other than localhost.
  The PIN protects changes only; the live preview and status (including your
  provider settings) stay readable to anyone who can reach the port.
- For remote access use an SSH tunnel or a VPN such as Tailscale, not an open LAN port.

Details and how to report a vulnerability: [SECURITY.md](SECURITY.md).

## Documentation

- [Quick start](docs/QUICKSTART.md): from zero to a working panel, Docker or systemd, troubleshooting
- [Panels](docs/PANELS.md): supported hardware, adding a new panel
- [Architecture](docs/ARCHITECTURE.md): how the parts fit together
- [Themes](docs/themes.md): theme format and widgets
- [Contributing](CONTRIBUTING.md), [Roadmap](ROADMAP.md), [Changelog](CHANGELOG.md)

## Searching for this?

You are in the right place if you looked for any of these:

- Thermalright LCD software for Linux, Thermalright LCD Control Center (TRCC)
  alternative for Linux
- Thermalright TROFEO VISION 9.16 Linux driver, TROFEO VISION 1920x462 /
  1920x480 secondary screen
- USB LCD system monitor for a home server, NAS or mini PC; homelab status
  display; Docker container dashboard on a small screen
- open-source "sensor panel" / PC case screen / AIDA64 sensor panel
  alternative on Linux
- USB ID `0416:5408` (Winbond `USBDISPLAY`)

Only the TROFEO VISION 9.16" is confirmed on hardware today. Other Thermalright
screens (TROFEO VISION 6.86", Frozen Warframe and other AIO coolers with an
LCD) use related USB protocols but are **not tested yet**; see
[docs/PANELS.md](docs/PANELS.md) and report your panel in an issue.

Related project: [thermalright-trcc-linux](https://github.com/Lexonight1/thermalright-trcc-linux)
(GPL-3) is a Linux port of the vendor app with a wide device list. ScreenDeck
is a separate MIT project focused on server and homelab dashboards.

## License

MIT, see [LICENSE](LICENSE) and [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
Protocol knowledge comes from public open-source projects; no GPL code is
copied into this repository. ScreenDeck is not
affiliated with Thermalright.
