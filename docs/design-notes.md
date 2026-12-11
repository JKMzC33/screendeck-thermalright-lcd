# ScreenDeck Design Notes

Visual design decisions for the bundled themes (`matrix`, `aurora`, `amber`, `square`) and the mobile-first web UI (`screendeck/web/index.html`).

## 1. Grid & Spatial Hierarchy

### Wide Strip (`1920x462`, aspect `4.156`)
Designed to be read across a room (2–4 m away) without squinting:

| Band | Fraction (`y`) | Pixels (`462px` tall) | Purpose |
|---|---|---|---|
| Header | `0.015 – 0.100` | `~7 – 46 px` | Host / screen title, single-line verdict pill, live clock |
| Primary body | `0.135 – 0.770` | `~62 – 356 px` | 3–4 hero cards (`CPU`, `RAM`, `DISK`, `CONTAINERS`) or 2-column split (`server`) |
| Divider | `0.815` | `376 px` | Subtle `edge` rule separating secondary telemetry |
| Footer | `0.840 – 0.940` | `~388 – 434 px` | Secondary strip (`UP`, `LOAD`, `NET`, `GPU`) |

Key fix from the initial `matrix` layout: the original `status` and `network` cards ended at `y=0.54`, leaving ~120 px of empty black space at the bottom and shrinking hero figures to ~67 px. Expanding cards to `h=0.635` and numbers to `size=0.22` (~102 px at 462p) eliminates dead space and keeps numbers readable from across the room.

### Square (`480x480`, aspect `1.0`)
- Header (`0.035 – 0.125`), full-width compact verdict pill (`0.140 – 0.225`), two equal metric cards (`0.255 – 0.715`), storage bar (`0.755 – 0.855`), and footer (`0.890 – 0.960`).
- **Ring label overlap fix:** `Renderer._w_ring` draws an internal `label` at the exact top edge of the ring circle, which collides with the arc stroke on `480x480`. Leaving `"label": ""` inside `ring` and placing an explicit `text` label above each ring inside a card (`y=0.275`) removes the collision cleanly.

## 2. Typography & Viewing Distance

- **Hero metrics (`size: 0.20 – 0.22`, `~92 – 102 px` on `1920x462`):** Primary diagnostic figures (`CPU %`, `RAM %`, `DISK %`, `CONTAINERS`, `DOWNLOAD`/`UPLOAD`).
- **Clock (`size: 0.44`, `~203 px` on `clock` screen; `0.078`, `~36 px` in headers):** Legible at a glance.
- **Labels & footers (`size: 0.036 – 0.044`, `~17 – 20 px` on `1920x462`):** Secondary context for closer desk viewing.
- **Font strategy:** `"fonts": {}` in all bundled themes delegates to `theme.py`'s built-in `"sans"` and `"mono"` system font stacks (`DejaVuSans` / `LiberationSans` / `DejaVuSansMono`). This guarantees every theme renders identically in minimal Docker containers (`python:3.12-slim`) without shipping binary `.ttf` files in the repository. Users who install custom fonts (e.g. Barlow Semi Condensed, JetBrains Mono) can map them per-theme in `"fonts"`.

## 3. Palette & Contrast (WCAG AA)

Every text and status token was tuned to clear **WCAG AA (>= 4.5:1)** on both `card` and `bg` surfaces, including `faint` labels (which previously dropped below AA on dark backgrounds):

| Theme | Style | `card` | `text` / `card` | `dim` / `card` | `faint` / `card` | `accent` / `card` | `bad` / `card` |
|---|---|---|---|---|---|---|---|
| `matrix` | Phosphor terminal (`mono`) | `#07110b` | `17.65:1` | `8.64:1` | `6.62:1` | `14.51:1` (`#3cff8c`) | `6.39:1` (`#ff5c6a`) |
| `aurora` | Calm navy/cyan (`sans`) | `#0e1626` | `16.38:1` | `8.20:1` | `5.57:1` | `8.44:1` (`#38bdf8`) | `6.54:1` (`#f87171`) |
| `amber` | Retro low-glare CRT (`mono`) | `#140f08` | `16.50:1` | `8.61:1` | `5.83:1` | `10.24:1` (`#ff9e2c`) | `6.52:1` (`#ff6358`) |
| `square` | Crisp slate (`sans`) | `#0d1220` | `16.91:1` | `7.96:1` | `5.55:1` | `7.56:1` (`#54a9ff`) | `6.50:1` (`#ff6470`) |

### Calm Healthy State vs. Alarm State
- When `alarm.state == "good"`, `good` is deliberately calmer than `accent` (e.g. `#2eb86a` in `matrix`, `#2bb67d` in `aurora`, `#2fb872` in `square`), and the header `badge` stays compact (`w=0.32–0.34, h=0.072`). Healthy operation stays quiet instead of competing with the metrics; `warn` and `bad` states immediately break that calm with warm amber or red.

## 4. Missing Hardware & Empty States

- **Docker missing:** `CONTAINERS` `metric` sets `"empty": "n/a"`, and secondary status lines (`running / stopped`, `unhealthy`) are gated behind `"visible": "{{ docker.total }}"` over a muted `"docker not configured"` hint.
- **GPU / CPU temperature missing:** `GPU` metrics (`server` screen) and the `status` footer GPU slot gate behind `"visible": "{{ system.gpu.name }}"` (or `"{{ system.temp }}"`) over an `"n/a"` fallback. Using `visible` avoids `metric` appending `%` or `°C` units next to `"n/a"`.
- **Clock date bug fix:** `matrix`'s `clock` screen previously used `{{ now.strftime }}` (which resolved to an empty string). Updated to `{{ date_text }}` across all wide themes.

## 5. Mobile-First Web UI (`screendeck/web/index.html`)

- **Preview first, thumb-sized controls:** Live preview stays pinned at the top; screen chips (`min-height: 44px`), profile buttons (`flex: 1`, `min-height: 48px`), and form inputs (`font-size: 16px`, `min-height: 48px`) prevent mobile pinch-zoom and mis-taps.
- **Progressive disclosure:** Raw JSON `Advanced config` sits inside a collapsed `<details>` card by default so the phone view stays clean while keeping `#configbox`, `saveConfig()`, and `loadConfig()` intact.
- **XSS-safe DOM rendering:** All dynamic strings from `/api/state` (screen IDs, profile labels, theme names/descriptions, provider names/errors, stats) are mounted via `document.createElement` + `textContent` + `addEventListener`, with zero `innerHTML` interpolation.

## 6. Intentional Omissions & Engine Observations

- **No Python renderer changes:** Themes stay compatible with the unmodified `Renderer` (`canvas.py`). Two minor engine quirks were worked around in JSON rather than Python:
  1. `rect.radius` is evaluated directly in 2x canvas pixels (unlike `badge.radius`, which scales by height), so theme cards use integer pixel radii (`10`–`24`) instead of `0.02`.
  2. `metric` with `unit` uses regular weight and skips `fit` shrinking; margins inside cards were sized with extra headroom for 3-digit values (`100%`).
- **No history sparklines yet:** `network` and `server` omit `sparkline` widgets because `SystemProvider` currently emits instantaneous values rather than rolling time-series arrays.
- **Language:** Theme labels and `design-notes.md` remain in English to match `README.md` and `docs/themes.md` for open-source release.
