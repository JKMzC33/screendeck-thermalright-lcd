# Roadmap

Legend: ✅ done and tested on hardware · 🧪 done, tested in simulator/CI only ·
🚧 in progress · 📋 planned. Nothing here is a promise of a date.

## v0.1: first public preview

| Item | State |
|---|---|
| LY driver, Thermalright TROFEO VISION 9.16" (1920x462) | ✅ frames confirmed on the physical panel; JPEG path and 180° rotation verified |
| Missing panel at start: service keeps running and retries | 🧪 |
| VID/PID as decimal or `0x` hex in config | 🧪 |
| `doctor` checks Docker socket access | 🧪 |
| Reconnect after USB re-enumeration | 🧪 unit tests; needs a hardware unplug test |
| Simulator device, `simulate` / `preview` commands | 🧪 |
| Resolution-independent renderer, themes `matrix`, `aurora`, `amber`, `square` | 🧪 (`square` never shown on a real square panel) |
| Theme lint (`screendeck themes --check`) | 🧪 |
| Providers `system`, `docker`, `http`, `images` | 🧪 |
| Alarm rules, including "data missing" alarms | 🧪 |
| Profiles, screen rotation, day/night software dimming | 🧪 |
| Web UI with optional PIN (required beyond localhost), CSP, no `innerHTML`, 64 KiB limit, origin check, rate limit | 🧪 |
| Third-party drivers via `screendeck.drivers` entry points | 🧪 (no external driver exists yet) |
| systemd unit, udev rule, `install.sh` | 🧪 reviewed, not yet run on a clean machine |
| Docker image and `compose.yaml` | 📋 not yet tested with a panel in a container |
| CI: ruff + pytest on Python 3.10-3.12, package build | 🧪 defined, not yet run on GitHub |

## v0.2: more data, more panels

| Item | State |
|---|---|
| Immich provider (album counters, last photo age) | 🧪 |
| Jellyfin provider (library counters, now playing) | 🧪 |
| Weather provider (open-meteo) | 🧪 |
| Second verified panel from a community tester | 📋 needs hardware |
| `detect` recognising other LY-family VID/PIDs | 📋 needs hardware reports |
| First run of a release on the physical TROFEO VISION 9.16 | 🧪 test frames sent and drawn on the panel; full `screendeck run` session still pending |
| Unambiguous hex parsing for digit-only IDs like `"5408"` | 📋 |

## v1.0: stable

| Item | State |
|---|---|
| Stable config and theme format with versioning and migration | 📋 |
| At least 3 verified panel models in `KNOWN_PANELS` | 📋 needs hardware |
| Hardware backlight control where the protocol supports it | 📋 needs protocol research |
| Theme editor or live theme reload in the web UI | 📋 |
| Packaged releases (PyPI and/or container registry) | 📋 owner decision |
| Documented upgrade path between versions | 📋 |

Want to help? Panel testers are the biggest need, see [docs/PANELS.md](docs/PANELS.md).
