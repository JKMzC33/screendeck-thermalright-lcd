"""Current weather from open-meteo: no API key, no dependencies.

Field names follow the request so a theme reads them directly:
``temp_c``, ``feels_c``, ``humidity``, ``wind_kmh``, ``code`` (WMO weather
code), ``label`` (its text) and the optional ``city`` from the config.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from .base import Provider

API_URL = "https://api.open-meteo.com/v1/forecast"
CURRENT = "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m"

# WMO weather interpretation codes (WW) as listed by open-meteo, English and Polish.
WMO_LABELS: dict[int, tuple[str, str]] = {
    0: ("Clear sky", "Bezchmurnie"),
    1: ("Mainly clear", "Przeważnie bezchmurnie"),
    2: ("Partly cloudy", "Częściowe zachmurzenie"),
    3: ("Overcast", "Pochmurno"),
    45: ("Fog", "Mgła"),
    48: ("Rime fog", "Mgła osadzająca szadź"),
    51: ("Light drizzle", "Lekka mżawka"),
    53: ("Drizzle", "Mżawka"),
    55: ("Dense drizzle", "Gęsta mżawka"),
    56: ("Freezing drizzle", "Marznąca mżawka"),
    57: ("Freezing drizzle", "Marznąca mżawka"),
    61: ("Light rain", "Lekki deszcz"),
    63: ("Rain", "Deszcz"),
    65: ("Heavy rain", "Ulewny deszcz"),
    66: ("Freezing rain", "Marznący deszcz"),
    67: ("Freezing rain", "Marznący deszcz"),
    71: ("Light snow", "Lekki śnieg"),
    73: ("Snow", "Śnieg"),
    75: ("Heavy snow", "Obfity śnieg"),
    77: ("Snow grains", "Ziarna śniegu"),
    80: ("Light showers", "Lekkie przelotne opady"),
    81: ("Showers", "Przelotne opady"),
    82: ("Violent showers", "Ulewne przelotne opady"),
    85: ("Snow showers", "Przelotny śnieg"),
    86: ("Heavy snow showers", "Obfity przelotny śnieg"),
    95: ("Thunderstorm", "Burza"),
    96: ("Thunderstorm with hail", "Burza z gradem"),
    97: ("Thunderstorm", "Burza"),
    99: ("Thunderstorm with heavy hail", "Burza z silnym gradem"),
}


def wmo_label(code: object, lang: str = "en") -> str:
    """Short text for a WMO weather code; a code without a text stays visible as its number."""
    text = WMO_LABELS.get(code) if isinstance(code, int) else None
    if text is None:
        return "Unknown" if code is None else f"Unknown ({code})"
    return text[1] if str(lang).lower().startswith("pl") else text[0]


def _int(value: object) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _number(value: object) -> int | float | None:
    """Read a JSON number; whole values stay integers so themes print 93, not 93.0."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not (-1e15 < number < 1e15):  # also drops NaN and infinity
        return None
    return int(number) if number.is_integer() else number


def _coordinate(cfg: dict, key: str, limit: int) -> float:
    try:
        value = float(cfg.get(key))
    except (TypeError, ValueError):
        raise ValueError(f"weather: {key} must be a number") from None
    if not -limit <= value <= limit:
        raise ValueError(f"weather: {key} must be between -{limit} and {limit}")
    return value


def _reason(exc: urllib.error.HTTPError) -> str:
    """The explanation open-meteo sends with an error, e.g. a latitude out of range."""
    try:
        payload = json.loads(exc.read(4096))
    except (OSError, ValueError):
        return ""
    reason = payload.get("reason") if isinstance(payload, dict) else None
    return f": {str(reason)[:160]}" if reason else ""


class WeatherProvider(Provider):
    type = "weather"

    def __init__(self, name: str = "weather", cfg: dict | None = None) -> None:
        super().__init__(name, cfg)
        self.lang = str(self.cfg.get("lang") or "en").lower()
        self.city = self.cfg.get("city")
        self.latitude: float | None = None
        self.longitude: float | None = None
        # Current conditions change every 15 minutes on open-meteo's side.
        self.interval = float(self.cfg.get("interval", 900))

    def setup(self) -> None:
        self.latitude = _coordinate(self.cfg, "latitude", 90)
        self.longitude = _coordinate(self.cfg, "longitude", 180)

    def collect(self) -> dict:
        self.setup()  # keeps a config problem visible on every refresh
        query = urllib.parse.urlencode(
            {
                "latitude": f"{self.latitude:.4f}",
                "longitude": f"{self.longitude:.4f}",
                "current": CURRENT,
                "temperature_unit": "celsius",
                "wind_speed_unit": "kmh",
            },
            safe=",",
        )
        request = urllib.request.Request(
            f"{API_URL}?{query}", headers={"Accept": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"weather: open-meteo http {exc.code}{_reason(exc)}") from None
        except OSError as exc:
            reason = getattr(exc, "reason", None) or exc
            raise RuntimeError(f"weather: cannot reach open-meteo ({reason})") from None
        try:
            payload = json.loads(body)
        except ValueError:
            raise RuntimeError("weather: open-meteo did not return JSON") from None
        current = payload.get("current") if isinstance(payload, dict) else None
        if not isinstance(current, dict):
            raise RuntimeError("weather: open-meteo returned no current conditions")

        code = _int(current.get("weather_code"))
        return {
            "temp_c": _number(current.get("temperature_2m")),
            "feels_c": _number(current.get("apparent_temperature")),
            "humidity": _number(current.get("relative_humidity_2m")),
            "wind_kmh": _number(current.get("wind_speed_10m")),
            "code": code,
            "label": wmo_label(code, self.lang),
            "city": str(self.city) if self.city not in (None, "") else None,
        }
