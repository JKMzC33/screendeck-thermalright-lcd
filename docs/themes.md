# Themes

A theme is one JSON file in `themes/`. For your own themes without editing the
package, put the files in `~/.config/screendeck/themes/` and point
`SCREENDECK_THEMES` at that directory, or copy them into the bundled `themes/`
folder.
It contains every screen, a palette, and optional font overrides. It renders
at any resolution, because positions and sizes are fractions of the panel.

## Anatomy

```json
{
  "id": "matrix",
  "name": "Matrix",
  "description": "Phosphor-green terminal look",
  "aspect": 4.156,
  "default_dwell": 15,
  "palette": {"bg": "#030705", "text": "#d6ffe6", "accent": "#3cff8c"},
  "fonts": {"sans": "Barlow-Regular.ttf", "mono": "DejaVuSansMono.ttf"},
  "screens": [
    {
      "id": "status",
      "name": "Status",
      "dwell": 15,
      "widgets": [
        {"type": "text", "text": "{{ system.host }}", "x": 0.02, "y": 0.02, "w": 0.4, "h": 0.08, "size": 0.04}
      ]
    }
  ]
}
```

- `aspect` is width / height. `screendeck preview` uses it to pick a default size.
- `x, y, w, h` are 0..1 of the panel. `size` is a fraction of the panel height.
- Colours are `#rrggbb` or a palette key (`bg`, `card`, `edge`, `text`, `dim`,
  `faint`, `accent`, `good`, `warn`, `bad`).
- `{{ path }}` reads live data, e.g. `{{ system.cpu.percent }}`. Missing values
  render as an empty string instead of an error. `color` accepts a template
  too, e.g. `"color": "{{ docker.health_state }}"`.
- Filters: `{{ system.uptime|hms }}`, `{{ system.disk.free_gb|gb }}`,
  `{{ x|int }}`, `{{ x|one }}`.

## Widgets

| type | fields | notes |
|---|---|---|
| `text` | `text`, `size`, `font`, `weight`, `align`, `valign`, `color`, `max_lines` | shrinks to fit the box |
| `metric` | `label`, `value`, `unit`, `size`, `unit_size`, `weight`, `thresholds` | big number, optional threshold colours; value and unit shrink to fit |
| `bar` | `value`, `max`, `label`, `unit`, `thickness`, `thresholds` | horizontal gauge |
| `ring` | `value`, `max`, `label`, `unit`, `thickness` | circular gauge for square panels |
| `badge` | `text`, `state`, `radius` | `state` maps to good/warn/bad colour; same `radius` rules as `rect` |
| `rows` | `items`, `columns`, `max_rows`, `row_height`, `empty` | tables, e.g. containers |
| `image` | `source`, `fit` (`cover` or `contain`), `caption`, `dim` | photos, `contain` adds a blurred backdrop |
| `clock` | `format`, `seconds`, `date` | server time |
| `sparkline` | `values` | history line |
| `rect` | `fill`, `outline`, `radius` | cards and panels; `radius` is a height fraction (<= 1) or pixels |
| `line` | `color`, `width` | separators |

`thresholds` is a list such as
`[{"value": 80, "state": "warn"}, {"value": 92, "state": "bad"}]`.

Rows columns:

```json
{"items": "docker.containers", "columns": [
  {"key": "name", "label": "NAME", "width": 0.45},
  {"key": "state", "label": "STATE", "width": 0.15, "color": "dim"}
]}
```

## Check your theme

```bash
screendeck preview --theme mytheme --size 1920x462 -o preview.png
screendeck simulate -c config.json -o previews --theme mytheme
```

A theme with an unknown widget type falls back to plain text, so a typo never
takes the panel down.
