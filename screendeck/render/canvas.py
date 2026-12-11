"""Resolution-independent renderer.

Themes describe screens in fractions of the panel (0..1), so the same theme
works on a 1920x462 strip and on a 480x480 square. Everything is drawn at 2x
and downscaled, because Pillow primitives have no antialiasing.
"""
from __future__ import annotations

import math
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from .theme import Theme
from .util import fmt, interpolate, resolve, truthy


def blend(a, b, t: float):
    t = max(0.0, min(1.0, t))
    return tuple(int(a[i] * (1 - t) + b[i] * t) for i in range(3))


@lru_cache(maxsize=64)
def _font(path: str | None, size: int) -> ImageFont.FreeTypeFont:
    if path:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


@lru_cache(maxsize=6)
def _image(path: str, mtime: float) -> Image.Image:
    img = Image.open(path)
    img.load()
    img = img.convert("RGBA")
    # A 12 MP photo at full size costs ~50 MB; cap the long side for the panel.
    limit = 2000
    if max(img.size) > limit:
        ratio = limit / max(img.size)
        img = img.resize((max(1, int(img.width * ratio)), max(1, int(img.height * ratio))), Image.LANCZOS)
    return img


class Renderer:
    def __init__(self, theme: Theme) -> None:
        self.theme = theme

    # -- public --------------------------------------------------------
    def render(self, screen: dict, data: dict, size: tuple[int, int], brightness: float = 1.0) -> Image.Image:
        width, height = size
        scale = 2 if max(width, height) <= 2200 and width * height * 4 <= 3_500_000 else 1
        canvas = (width * scale, height * scale)
        bg = self.theme.color(screen.get("background", "bg"))
        image = Image.new("RGB", canvas, bg)
        draw = ImageDraw.Draw(image)
        self._size = canvas
        self._data = data
        self._scale = scale
        for widget in screen.get("widgets") or []:
            if widget.get("visible") is not None and not truthy(interpolate(str(widget["visible"]), data)):
                continue
            self._draw_widget(draw, image, widget)
        image = image.resize((width, height), Image.LANCZOS)
        if brightness < 0.999:
            image = ImageEnhance.Brightness(image).enhance(max(0.02, brightness))
        return image

    # -- geometry ------------------------------------------------------
    def _box(self, widget: dict) -> tuple[int, int, int, int]:
        cw, ch = self._size
        x = float(widget.get("x", 0))
        y = float(widget.get("y", 0))
        w = float(widget.get("w", 0))
        h = float(widget.get("h", 0))
        left, top = int(x * cw), int(y * ch)
        return left, top, left + int(w * cw), top + int(h * ch)

    def _px(self, fraction: float, base: int | None = None) -> int:
        base = base if base is not None else self._size[1]
        return max(1, int(round(float(fraction) * base)))

    def _radius(self, value=None, default: float = 0.02) -> int:
        """Accept a radius as a fraction of the canvas height (<=1) or as pixels."""
        raw = default if value is None else value
        try:
            number = float(raw)
        except (TypeError, ValueError):
            number = float(default)
        if number <= 1.0:
            return self._px(number)
        return max(1, int(round(number)))

    def _fill(self, value, default="bg"):
        return self.theme.color(value, default)

    def _draw_widget(self, draw, image, widget: dict) -> None:
        kind = widget.get("type", "text")
        handler = getattr(self, f"_w_{kind}", None)
        if handler is None:
            self._w_text(draw, image, widget)
        else:
            handler(draw, image, widget)

    # -- primitives ----------------------------------------------------
    def _rounded(self, draw, box, radius, fill=None, outline=None, width=1) -> None:
        if radius:
            draw.rounded_rectangle(box, radius=max(1, int(radius)), fill=fill, outline=outline, width=width)
        else:
            draw.rectangle(box, fill=fill, outline=outline, width=width)

    def _text(self, draw, box, text, *, size=0.12, font="sans", weight="regular", color_name="text",
              align="left", valign="middle", fit=True, max_lines=1, line_gap=1.15) -> None:
        if text is None or text == "":
            return
        if isinstance(color_name, str) and "{{" in color_name:
            color_name = interpolate(color_name, self._data).strip() or "text"
        left, top, right, bottom = box
        style = f"{font}_bold" if weight == "bold" or weight == "semibold" else font
        path = self.theme.font_path(style) or self.theme.font_path("sans")
        px = max(6, self._px(size))
        text = str(text)
        lines = text.splitlines() if "\n" in text else [text]
        if len(lines) > max_lines:
            lines = lines[:max_lines]
        fnt = _font(path, px)
        if fit:
            widest = max((_text_width(draw, line, fnt) for line in lines), default=0)
            limit = max(1, right - left)
            guard = 0
            while widest > limit and px > 7 and guard < 40:
                px = int(px * 0.93)
                fnt = _font(path, px)
                widest = max((_text_width(draw, line, fnt) for line in lines), default=0)
                guard += 1
        fill = self.theme.color(color_name)
        line_h = px * line_gap
        total = line_h * len(lines)
        if valign == "top":
            y = top
        elif valign == "bottom":
            y = bottom - total
        else:
            y = top + (bottom - top - total) / 2
        anchor_h = {"left": "l", "center": "m", "right": "r"}.get(align, "l")
        x = {"left": left, "center": (left + right) / 2, "right": right}.get(align, left)
        for i, line in enumerate(lines):
            draw.text((x, y + i * line_h), line, font=fnt, fill=fill, anchor=anchor_h + "a")

    # -- widgets -------------------------------------------------------
    def _w_rect(self, draw, image, w) -> None:
        box = self._box(w)
        fill = self._fill(w.get("fill", "card")) if w.get("fill", "card") != "none" else None
        outline = self._fill(w["outline"]) if w.get("outline") else None
        radius = self._radius(w.get("radius"))
        self._rounded(draw, box, radius, fill, outline, max(1, self._px(w.get("width", 0.002))))

    def _w_line(self, draw, image, w) -> None:
        box = self._box(w)
        draw.line(box, fill=self._fill(w.get("color", "edge")), width=max(1, self._px(w.get("width", 0.003))))

    def _w_text(self, draw, image, w) -> None:
        box = self._box(w)
        text = interpolate(str(w.get("text", "")), self._data)
        self._text(draw, box, text,
                   size=w.get("size", 0.1), font=w.get("font", "sans"), weight=w.get("weight", "regular"),
                   color_name=w.get("color", "text"), align=w.get("align", "left"),
                   valign=w.get("valign", "middle"), fit=w.get("fit", True),
                   max_lines=int(w.get("max_lines", 1)))

    def _w_metric(self, draw, image, w) -> None:
        box = self._box(w)
        value = resolve(self._data, w.get("value"))
        text = fmt(value, w.get("format"))
        if text == "" and w.get("empty"):
            text = interpolate(str(w["empty"]), self._data)
        unit = w.get("unit", "")
        name = self.theme.color(w.get("color", "text"))
        thresholds = w.get("thresholds") or []
        severity = w.get("severity")  # optional template path, e.g. health.state
        state = resolve(self._data, severity) if isinstance(severity, str) and severity else None
        if isinstance(value, (int, float)):
            for rule in thresholds:
                limit = rule.get("value")
                above = rule.get("above", True)
                if limit is None:
                    continue
                if (above and value >= limit) or (not above and value <= limit):
                    state = rule.get("state")
                    break
        if state:
            name = self.theme.color(str(state))
        left, top, right, bottom = box
        label = interpolate(str(w.get("label", "")), self._data)
        split = w.get("label_size", 0.035)
        if label:
            label_box = (left, top, right, top + (bottom - top) * 0.32)
            self._text(draw, label_box, label, size=split, font=w.get("font", "sans"),
                       color_name=w.get("label_color", "faint"), align=w.get("align", "left"),
                       valign="top")
            top = top + int((bottom - top) * 0.3)
        if unit:
            font_name = w.get("font", "sans")
            weight = w.get("weight", "bold")
            style = f"{font_name}_bold" if weight in ("bold", "semibold") else font_name
            path = self.theme.font_path(style) or self.theme.font_path("sans")
            text_px = self._px(w.get("size", 0.14))
            unit_px = self._px(w.get("unit_size", w.get("size", 0.14) * 0.38))
            gap = self._px(0.006)
            fnt = _font(path, text_px)
            fnt_u = _font(path, unit_px)
            total_w = _text_width(draw, text, fnt) + gap + _text_width(draw, unit, fnt_u)
            limit = max(1, right - left)
            guard = 0
            if w.get("fit", True):
                while total_w > limit and text_px > 8 and guard < 40:
                    text_px = int(text_px * 0.93)
                    unit_px = max(6, int(unit_px * 0.93))
                    fnt = _font(path, text_px)
                    fnt_u = _font(path, unit_px)
                    total_w = _text_width(draw, text, fnt) + gap + _text_width(draw, unit, fnt_u)
                    guard += 1
            align = w.get("align", "left")
            if align == "center":
                start = (left + right - total_w) / 2
            elif align == "right":
                start = right - total_w
            else:
                start = left
            baseline = (top + bottom) / 2
            draw.text((start, baseline), text, font=fnt, fill=name, anchor="lm")
            draw.text((start + _text_width(draw, text, fnt) + gap, baseline + text_px * 0.18),
                      unit, font=fnt_u, fill=self.theme.color("dim"), anchor="lm")
        else:
            self._text(draw, (left, top, right, bottom), text, size=w.get("size", 0.14),
                       font=w.get("font", "sans"), weight=w.get("weight", "bold"),
                       color_name=w.get("color", "text"), align=w.get("align", "left"),
                       valign=w.get("valign", "middle"))

    def _w_bar(self, draw, image, w) -> None:
        box = self._box(w)
        left, top, right, bottom = box
        value = resolve(self._data, w.get("value")) or 0
        try:
            value = float(value)
        except (TypeError, ValueError):
            value = 0.0
        maximum = float(w.get("max", 100) or 100)
        ratio = max(0.0, min(1.0, value / maximum if maximum else 0))
        label = interpolate(str(w.get("label", "")), self._data)
        show = w.get("show_value", True)
        track = self.theme.color(w.get("track", "edge"))
        name = w.get("color", "accent")
        for rule in w.get("thresholds") or []:
            if value >= float(rule.get("value", 1e9)):
                name = rule.get("state", "warn")
        fill = self.theme.color(name)
        thickness = self._px(w.get("thickness", 0.035))
        bar_top = top
        if label or show:
            self._text(draw, (left, top, right, top + thickness * 2.1), label, size=w.get("label_size", 0.045),
                       color_name="dim", valign="top")
            if show:
                shown = fmt(value, w.get("format", ".0f"))
                self._text(draw, (left, top, right, top + thickness * 2.1), shown + str(w.get("unit", "")),
                           size=w.get("label_size", 0.045), color_name="text", align="right", valign="top")
            bar_top = top + int(thickness * 2.4)
        radius = thickness / 2
        draw.rounded_rectangle((left, bar_top, right, bar_top + thickness), radius=int(radius), fill=track)
        if ratio > 0:
            end = left + max(int(thickness), int((right - left) * ratio))
            draw.rounded_rectangle((left, bar_top, end, bar_top + thickness), radius=int(radius), fill=fill)

    def _w_ring(self, draw, image, w) -> None:
        box = self._box(w)
        left, top, right, bottom = box
        value = resolve(self._data, w.get("value")) or 0
        try:
            value = float(value)
        except (TypeError, ValueError):
            value = 0.0
        maximum = float(w.get("max", 100) or 100)
        ratio = max(0.0, min(1.0, value / maximum if maximum else 0))
        thickness = self._px(w.get("thickness", 0.018))
        pad = thickness / 2 + 1
        bounds = (left + pad, top + pad, right - pad, bottom - pad)
        draw.arc(bounds, 0, 360, fill=self.theme.color(w.get("track", "edge")), width=int(thickness))
        name = w.get("color", "accent")
        for rule in w.get("thresholds") or []:
            if value >= float(rule.get("value", 1e9)):
                name = rule.get("state", "warn")
        if ratio > 0:
            draw.arc(bounds, -90, -90 + ratio * 360, fill=self.theme.color(name), width=int(thickness))
        label = interpolate(str(w.get("label", "")), self._data)
        inner_top = top + (bottom - top) * 0.16
        if label:
            self._text(draw, (left + pad, top + (bottom - top) * 0.55, right - pad, bottom - (bottom - top) * 0.12),
                       label, size=w.get("label_size", 0.032), color_name="faint",
                       align="center", valign="top")
        self._text(draw, (left + pad, inner_top, right - pad, top + (bottom - top) * 0.62),
                   fmt(value, w.get("format", ".0f")) + str(w.get("unit", "")),
                   size=w.get("size", 0.09), weight="bold", align="center", valign="middle")

    def _w_badge(self, draw, image, w) -> None:
        box = self._box(w)
        text = interpolate(str(w.get("text", "")), self._data)
        state = resolve(self._data, w.get("state")) if w.get("state") else w.get("value")
        if not state:
            state = "good"
        ink = self.theme.color(str(state))
        bg = blend(self.theme.color(w.get("background", "bg")), ink, 0.18)
        radius = self._radius(w.get("radius"), default=0.012)
        draw.rounded_rectangle(box, radius=radius, fill=bg, outline=ink, width=max(1, self._px(0.0022)))
        box = (box[0] + self._px(0.012), box[1], box[2] - self._px(0.012), box[3])
        self._text(draw, box, text, size=w.get("size", 0.045), color_name=w.get("color", "text"),
                   align=w.get("align", "center"), weight=w.get("weight", "semibold"))

    def _w_rows(self, draw, image, w) -> None:
        box = self._box(w)
        left, top, right, bottom = box
        items = resolve(self._data, w.get("items")) or []
        if isinstance(items, dict):
            items = list(items.values())
        if not isinstance(items, list):
            items = []
        columns = w.get("columns") or [{"key": "name", "label": "", "width": 1.0}]
        max_rows = int(w.get("max_rows", len(items) or 1))
        items = items[:max_rows]
        header = bool(w.get("header", False))
        size = w.get("size", 0.045)
        row_h = self._px(w.get("row_height", 0.085))
        total_w = right - left
        header_h = row_h if header else 0
        if header:
            x = left
            for col in columns:
                cw = int(total_w * float(col.get("width", 1)))
                self._text(draw, (x, top, x + cw, top + row_h), str(col.get("label", "")),
                           size=size * 0.8, color_name="faint", align=col.get("align", "left"), valign="top")
                x += cw
        empty = w.get("empty")
        if not items and empty:
            self._text(draw, (left, top + header_h, right, bottom), interpolate(str(empty), self._data),
                       size=size, color_name="dim", valign="top")
            return
        for i, item in enumerate(items):
            y = top + header_h + i * row_h
            x = left
            for col in columns:
                cw = int(total_w * float(col.get("width", 1)))
                if isinstance(item, dict):
                    value = item.get(col.get("key"))
                    if col.get("format"):
                        value = fmt(value, col["format"])
                else:
                    value = item
                name = col.get("color", "text")
                state_key = col.get("state")
                if state_key and isinstance(item, dict):
                    name = item.get(state_key) or name
                self._text(draw, (x, y, x + cw, y + row_h), value, size=col.get("size", size),
                           color_name=name, align=col.get("align", "left"), valign="top")
                x += cw

    def _w_clock(self, draw, image, w) -> None:
        box = self._box(w)
        now = self._data.get("now")
        if not isinstance(now, datetime):
            now = datetime.now()
        text = now.strftime(w.get("format", "%H:%M"))
        if w.get("seconds"):
            text = now.strftime("%H:%M:%S")
        self._text(draw, box, text, size=w.get("size", 0.3), font=w.get("font", "sans"),
                   weight=w.get("weight", "regular"), color_name=w.get("color", "text"),
                   align=w.get("align", "left"), valign=w.get("valign", "middle"))
        if w.get("date"):
            date_box = (box[0], box[1] + (box[3] - box[1]) * 0.62, box[2], box[3])
            self._text(draw, date_box, now.strftime(w.get("date_format", "%A, %d %B")),
                       size=w.get("date_size", 0.05), color_name=w.get("date_color", "dim"),
                       align=w.get("align", "left"), valign="middle")

    def _w_sparkline(self, draw, image, w) -> None:
        box = self._box(w)
        left, top, right, bottom = box
        values = resolve(self._data, w.get("values")) or []
        values = [float(v) for v in values if isinstance(v, (int, float)) and math.isfinite(float(v))]
        if len(values) < 2:
            return
        low = min(values)
        high = max(max(values), low + 1e-9)
        pts = []
        for i, value in enumerate(values):
            x = left + (right - left) * i / (len(values) - 1)
            y = bottom - (bottom - top) * (value - low) / (high - low)
            pts.append((x, y))
        draw.line(pts, fill=self.theme.color(w.get("color", "accent")), width=max(1, self._px(w.get("width", 0.005))), joint="curve")

    def _w_image(self, draw, image, w) -> None:
        box = self._box(w)
        left, top, right, bottom = box
        target = (max(1, right - left), max(1, bottom - top))
        path = interpolate(str(w.get("path", "")), self._data) if w.get("path") else resolve(self._data, w.get("source", "images.path"))
        if not path:
            fill = self._fill(w.get("placeholder", "card"))
            draw.rectangle(box, fill=fill)
            return
        try:
            mtime = Path(path).stat().st_mtime
            source = _image(str(path), mtime)
        except Exception:
            draw.rectangle(box, fill=self._fill("card"))
            return
        mode = w.get("fit", "cover")
        frame = fit_image(source, target, mode, self._fill(w.get("pad", "bg")))
        if w.get("dim"):
            frame = ImageEnhance.Brightness(frame).enhance(max(0.05, 1 - float(w["dim"]) / 100))
        image.paste(frame, (left, top))
        caption = w.get("caption")
        if caption:
            text = interpolate(str(caption), self._data)
            if text:
                strip_h = int((bottom - top) * 0.16)
                overlay = Image.new("RGB", (target[0], strip_h), (0, 0, 0))
                image.paste(Image.blend(image.crop((left, bottom - strip_h, right, bottom)), overlay, 0.55),
                            (left, bottom - strip_h))
                self._text(draw, (left + self._px(0.012), bottom - strip_h, right - self._px(0.012), bottom),
                           text, size=w.get("caption_size", 0.05), color_name=w.get("caption_color", "text"),
                           align=w.get("caption_align", "left"), valign="middle")


def _font_path(theme: Theme, widget: dict) -> str | None:
    return theme.font_path(widget.get("font", "sans"))


def _text_width(draw, text, font) -> float:
    try:
        return draw.textlength(text, font=font)
    except Exception:
        box = font.getbbox(text)
        return box[2] - box[0]


def fit_image(source: Image.Image, target: tuple[int, int], mode: str, pad_color) -> Image.Image:
    tw, th = target
    sw, sh = source.size
    if mode == "cover":
        scale = max(tw / sw, th / sh)
        nw, nh = max(tw, int(sw * scale + 0.5)), max(th, int(sh * scale + 0.5))
        resized = source.resize((nw, nh), Image.LANCZOS)
        x = (nw - tw) // 2
        y = int((nh - th) * 0.42)
        y = max(0, min(y, nh - th))
        return resized.crop((x, y, x + tw, y + th)).convert("RGB")
    # contain: sharp photo in the middle, blurred copy behind (no black bars)
    scale = min(tw / sw, th / sh)
    nw, nh = max(1, int(sw * scale)), max(1, int(sh * scale))
    sharp = source.resize((nw, nh), Image.LANCZOS).convert("RGB")
    background = source.resize((max(tw, 1), max(th, 1)), Image.LANCZOS).convert("RGB")
    background = background.filter(ImageFilter.GaussianBlur(max(2, int(min(tw, th) * 0.03))))
    background = ImageEnhance.Brightness(background).enhance(0.26)
    frames = Image.new("RGB", target, pad_color)
    frames.paste(background, (0, 0))
    frames.paste(sharp, ((tw - nw) // 2, (th - nh) // 2))
    return frames
