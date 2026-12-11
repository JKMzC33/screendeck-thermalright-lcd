# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/) (0.x: the config and theme format may
still change).

## [Unreleased]

### Verified on hardware

- The LY driver now has a hardware run behind it: JPEG frames were pushed to a
  real Thermalright TROFEO VISION 9.16 (1920x462, `0416:5408`) and drawn
  correctly, including the 180° rotation the panel needs. Endpoints `0x09`/`0x81`
  and the 512 B bulk transfer matched the driver's defaults.
- The handshake reply carries the panel model in byte 32 (value 65 here, mapping
  to 1920x462), which is the basis for detecting resolution instead of
  hardcoding it.

### Fixed

- `rotate` from the known-panel list is now actually applied: a config that does
  not mention `rotate` gets the panel's own orientation, so switching `driver`
  to `ly` no longer leaves the picture upside down. `screendeck init` also stops
  writing an explicit `rotate: false` into the starter config.
- `screendeck preview` without `--theme` falls back to the first available theme
  when `SCREENDECK_THEMES` points at a folder without `matrix`. An explicit
  `--theme` that does not exist still fails with a clean error.
- Bold and semibold text now actually uses the bold font face: `Theme.font_path`
  dropped the `_bold` suffix, so every `weight: bold` widget fell back to the
  regular face. Metric values with a `unit` now honour the weight too and shrink
  to fit their box instead of overflowing.
- `radius` on `rect` and `badge` accepts both a fraction of canvas height (≤ 1)
  and plain pixels, so rounded corners scale with resolution. Previously a
  fractional radius was truncated to 0.
- Screenshot gallery names follow one scheme (`theme-screen.png`) and the README
  links match the files on disk.

## [0.1.0] - not yet released

First public preview.

### Added

- LY USB driver for the Thermalright TROFEO VISION 9.16" (`0416:5408`, 1920x462),
  with one automatic reconnect-and-resend after USB re-enumeration. A missing
  panel at start no longer stops the service; it keeps retrying.
- VID/PID in config as decimal numbers or `0x`-prefixed hex strings.
- Simulator device that writes `frame.jpg` / `frame.png`.
- Driver plugins through the `screendeck.drivers` entry point and a driver
  template (`screendeck/devices/template.py`).
- Resolution-independent renderer and JSON themes `matrix`, `aurora`, `amber`
  (1920x462) and `square` (480x480);
  widgets `text`, `metric`, `bar`, `ring`, `badge`, `rows`, `image`, `clock`,
  `sparkline`, `rect`, `line`.
- Theme lint: `screendeck themes --check`.
- Providers `system`, `docker`, `http`, `images`, `immich`, `jellyfin`, `weather`, each in its own thread.
- Alarm rules with `missing` severity for absent data; profiles; per-screen
  dwell; day/night software dimming.
- Web UI and JSON API on `127.0.0.1:8087` with optional PIN (required for any
  non-localhost bind), Content-Security-Policy, no `innerHTML` for config
  or theme names, 64 KiB body limit, 60 writes per minute and cross-origin
  write blocking.
- `screendeck doctor` checks that the Docker socket can actually be opened.
- CLI: `run`, `simulate`, `preview`, `themes`, `detect`, `doctor`, `init`.
- systemd unit, udev rule, `install.sh`, Dockerfile, `compose.yaml`, CI workflow.

### Known issues

- `/api/state` is readable without the PIN and includes provider settings.
- A VID/PID string of digits only and without a leading zero (`"5408"`) is
  read as decimal. Use `"0x5408"` or the decimal number 21512.
- This release has not yet been run on the physical panel.
- Docker deployment is not yet tested with a real panel.
