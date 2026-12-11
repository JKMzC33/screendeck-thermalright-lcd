"""Theme loading, palettes and fonts."""
from __future__ import annotations

import glob
import json
import os
import re
from pathlib import Path

from .util import resolve


def themes_dir() -> Path:
    env = os.environ.get("SCREENDECK_THEMES")
    if env:
        return Path(env).expanduser()
    package = Path(__file__).resolve().parent.parent
    for candidate in (package.parent / "themes", package / "themes"):
        if candidate.is_dir() and any(candidate.glob("*.json")):
            return candidate
    user = Path.home() / ".config" / "screendeck" / "themes"
    user.mkdir(parents=True, exist_ok=True)
    return user


def list_themes() -> list[dict]:
    themes = []
    for path in sorted(themes_dir().glob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        themes.append({
            "id": raw.get("id", path.stem),
            "name": raw.get("name", path.stem),
            "description": raw.get("description", ""),
            "aspect": raw.get("aspect"),
            "screen_count": len(raw.get("screens") or []),
            "path": str(path),
        })
    return themes


class ThemeError(ValueError):
    pass


class Theme:
    def __init__(self, raw: dict, path: Path | None = None) -> None:
        self.raw = raw
        self.path = path
        self.id = raw.get("id") or (path.stem if path else "theme")
        self.name = raw.get("name") or self.id
        self.description = raw.get("description", "")
        self.palette = _palette(raw.get("palette") or {})
        self.fonts = raw.get("fonts") or {}
        self.screens = {s["id"]: s for s in raw.get("screens") or [] if s.get("id")}
        if not self.screens:
            raise ThemeError(f"theme {self.id} has no screens")

    def screen(self, screen_id: str) -> dict:
        return self.screens[screen_id]

    def color(self, name, default: str = "#FFFFFF") -> tuple[int, int, int]:
        return color(name, self.palette, default)

    def font_path(self, name: str) -> str | None:
        """Resolve a font name; "*_bold" styles fall back to the matching bold face."""
        base = name[:-5] if str(name).endswith("_bold") else name
        explicit = self.fonts.get(name) or self.fonts.get(base)
        style = name if name in SYSTEM_FONTS else base
        if style not in SYSTEM_FONTS:
            style = "sans"
        return find_font(explicit, style)


BASE = {
    "bg": "#05070a",
    "card": "#0b1116",
    "edge": "#1d2b33",
    "text": "#e8f4f0",
    "dim": "#8fa6a0",
    "faint": "#6c807b",
    "accent": "#3cff8c",
    "good": "#5ee08a",
    "warn": "#ffbe46",
    "bad": "#ff5c6a",
}


def _palette(raw: dict) -> dict:
    palette = dict(BASE)
    for key, value in raw.items():
        palette[key] = value
    return palette


def color(value, palette: dict | None = None, default="#FFFFFF") -> tuple[int, int, int]:
    palette = palette or BASE
    if value is None:
        value = default
    if isinstance(value, (tuple, list)) and len(value) >= 3:
        return int(value[0]), int(value[1]), int(value[2])
    text = str(value).strip()
    if text in palette:
        return color(palette[text], palette, default)
    text = text.lstrip("#")
    if len(text) == 3:
        text = "".join(c * 2 for c in text)
    try:
        return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)
    except (ValueError, IndexError):
        return color(default, palette, "#FFFFFF")


SYSTEM_FONTS = {
    "sans": [
        "DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "LiberationSans-Regular.ttf",
    ],
    "sans_bold": [
        "DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "LiberationSans-Bold.ttf",
    ],
    "mono": [
        "DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ],
    "mono_bold": [
        "DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    ],
}


def asset_dirs() -> list[Path]:
    root = Path(__file__).resolve().parent.parent.parent
    return [root / "assets" / "fonts", Path.home() / ".config" / "screendeck" / "fonts"]


def find_font(name: str | None, style: str = "sans") -> str | None:
    candidates: list[str] = []
    if name:
        candidates.append(str(name))
    candidates.extend(SYSTEM_FONTS.get(style, SYSTEM_FONTS["sans"]))
    for candidate in candidates:
        path = Path(candidate).expanduser()
        if path.is_file():
            return str(path)
        for directory in asset_dirs():
            local = directory / path.name
            if local.is_file():
                return str(local)
        matches = glob.glob(f"/usr/share/fonts/**/{path.name}", recursive=True)
        if matches:
            return matches[0]
    return None


def load_theme(theme_id: str) -> Theme:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", str(theme_id or "")):
        raise ThemeError(f"invalid theme id: {theme_id!r}")
    path = themes_dir() / f"{theme_id}.json"
    if path.is_file():
        return Theme(json.loads(path.read_text(encoding="utf-8")), path)
    raise ThemeError(f"theme not found: {theme_id}")


def theme_screen_ids(theme_id: str) -> list[str]:
    return list(load_theme(theme_id).screens)


__all__ = ["Theme", "ThemeError", "color", "find_font", "list_themes", "load_theme", "resolve", "theme_screen_ids", "themes_dir"]
