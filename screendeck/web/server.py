"""Phone-friendly web UI and JSON API."""
from __future__ import annotations

import io
import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ..config import Config
from ..engine import Engine
from ..render.theme import list_themes

log = logging.getLogger(__name__)
INDEX = Path(__file__).with_name("index.html")
APP_JS = Path(__file__).with_name("app.js")
MAX_BODY = 64 * 1024
MAX_WRITES_PER_MINUTE = 60


class Api:
    def __init__(self, engine: Engine, cfg: Config) -> None:
        self.engine = engine
        self.cfg = cfg
        self.lock = threading.Lock()
        self._writes: dict[str, list[float]] = {}

    def rate_ok(self, ip: str) -> bool:
        now = time.time()
        with self.lock:
            hits = [t for t in self._writes.get(ip, []) if now - t < 60]
            if len(hits) >= MAX_WRITES_PER_MINUTE:
                self._writes[ip] = hits
                return False
            hits.append(now)
            self._writes[ip] = hits
            return True

    def state(self) -> dict:
        state = self.engine.status()
        state["config"] = {
            "theme": self.cfg.get("theme"),
            "profile": self.cfg.get("profile"),
            "alarms": self.cfg.get("alarms"),
            "active_hours": self.cfg.get("active_hours"),
            "pin_required": bool((self.cfg.get("web") or {}).get("pin")),
        }
        state["themes"] = list_themes()
        return state

    def check_pin(self, pin: str | None) -> bool:
        required = (self.cfg.get("web") or {}).get("pin")
        return not required or (pin or "") == required

    def set_profile(self, profile_id: str) -> dict:
        self.engine.set_profile(profile_id)
        self.cfg.save()
        return {"profile": profile_id}

    def set_theme(self, theme_id: str) -> dict:
        self.engine.set_theme(theme_id)
        self.cfg.save()
        return {"theme": theme_id}

    def update_config(self, patch: dict) -> dict:
        if not isinstance(patch, dict):
            raise ValueError("patch must be an object")
        data = json.loads(json.dumps(self.cfg.data))
        data.update(patch)
        candidate = Config(data, self.cfg.path)
        self.cfg.data = candidate.data
        self.cfg.save()
        restart = any(key in patch for key in ("providers", "device", "web"))
        if not restart:
            if "theme" in patch:
                self.engine.set_theme(patch["theme"])
            if "profile" in patch:
                self.engine.set_profile(patch["profile"])
        return {"saved": True, "restart_required": restart}

    def add_provider(self, item: dict) -> dict:
        from ..providers import TYPES
        kind = item.get("type")
        if kind not in TYPES:
            raise ValueError(f"type must be one of: {', '.join(sorted(TYPES))}")
        entry = {"type": kind, "name": item.get("name") or kind, "interval": float(item.get("interval", 10))}
        if kind == "http":
            entry["url"] = item.get("url")
            if not str(entry["url"]).startswith("http"):
                raise ValueError("http provider needs a url")
            if item.get("path"):
                entry["path"] = item["path"]
        if kind == "images":
            entry["dirs"] = [item.get("dir") or item.get("dirs")]
            if not entry["dirs"][0]:
                raise ValueError("images provider needs a folder")
        if kind == "docker" and item.get("socket"):
            entry["socket"] = item["socket"]
        if kind in ("immich", "jellyfin"):
            entry["base_url"] = item.get("base_url") or item.get("url")
            if not str(entry["base_url"]).startswith("http"):
                raise ValueError(f"{kind} provider needs a base_url")
            if item.get("api_key_env"):
                entry["api_key_env"] = item["api_key_env"]
        if kind == "immich":
            entry["album"] = item.get("album")
            if not entry["album"]:
                raise ValueError("immich provider needs an album name or id")
        if kind == "weather":
            try:
                entry["latitude"] = float(item.get("latitude"))
                entry["longitude"] = float(item.get("longitude"))
            except (TypeError, ValueError) as exc:
                raise ValueError("weather provider needs latitude and longitude") from exc
            if item.get("city"):
                entry["city"] = item["city"]
        providers = list(self.cfg.get("providers") or [])
        providers.append(entry)
        self.cfg.data["providers"] = providers
        self.cfg.validate()
        self.cfg.save()
        return {"added": entry, "restart_required": True}


def make_handler(api: Api):
    class Handler(BaseHTTPRequestHandler):
        server_version = "ScreenDeck"

        def log_message(self, fmt, *args):  # quieter access log
            log.debug("%s - %s", self.address_string(), fmt % args)

        # -- helpers ---------------------------------------------------
        def _send(self, code: int, body: bytes, content_type: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                             "script-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; "
                             "frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, payload: dict) -> None:
            self._send(code, json.dumps(payload, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def _body(self) -> dict:
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError as exc:
                raise ValueError("invalid Content-Length") from exc
            if length <= 0:
                return {}
            if length > MAX_BODY:
                raise ValueError(f"body too large (max {MAX_BODY} bytes)")
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError("short body")
            try:
                return json.loads(raw or b"{}")
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON: {exc}") from exc

        def _origin_ok(self) -> bool:
            origin = self.headers.get("Origin")
            if not origin:
                return True
            return urlparse(origin).netloc == (self.headers.get("Host") or "")

        def _pin(self, query: dict | None = None) -> str | None:
            return self.headers.get("X-Pin") or ((query or {}).get("pin") or [None])[0]

        def _guard(self, query=None) -> bool:
            if api.check_pin(self._pin(query)):
                return True
            self._json(403, {"error": "pin required"})
            return False

        # -- routes ----------------------------------------------------
        def do_GET(self):  # noqa: N802
            parsed = urlparse(self.path)
            query = parse_qs(parsed.query)
            path = parsed.path
            try:
                if path in ("/", "/index.html"):
                    self._send(200, INDEX.read_bytes(), "text/html; charset=utf-8")
                elif path == "/app.js":
                    self._send(200, APP_JS.read_bytes(), "text/javascript; charset=utf-8")
                elif path == "/api/state":
                    self._json(200, api.state())
                elif path == "/api/config":
                    if not self._guard(query):
                        return
                    self._json(200, {"config": api.cfg.data})
                elif path == "/api/themes":
                    self._json(200, {"themes": list_themes(), "active": api.cfg.get("theme")})
                elif path == "/api/preview.jpg":
                    self._preview(query)
                elif path == "/healthz":
                    self._json(200, {"ok": True})
                else:
                    self._json(404, {"error": "not found"})
            except Exception:  # noqa: BLE001
                log.exception("GET %s", path)
                self._json(500, {"error": "internal error"})

        def _preview(self, query: dict) -> None:
            screen = (query.get("screen") or [None])[0]
            if screen and screen not in api.engine.theme.screens:
                self._json(404, {"error": f"unknown screen: {screen}"})
                return
            size = api.engine.device.info.size
            if query.get("w"):
                try:
                    width = min(1920, max(64, int(query["w"][0])))
                    height = max(32, round(width / (size[0] / size[1])))
                    if width * height > 2_200_000:
                        ratio = (2_200_000 / (width * height)) ** 0.5
                        width, height = max(64, int(width * ratio)), max(32, int(height * ratio))
                    size = (width, height)
                except (ValueError, ZeroDivisionError):
                    pass
            image = api.engine.preview(screen, size)
            buf = io.BytesIO()
            image.convert("RGB").save(buf, "JPEG", quality=88)
            self._send(200, buf.getvalue(), "image/jpeg")

        def do_POST(self):  # noqa: N802
            parsed = urlparse(self.path)
            query = parse_qs(parsed.query)
            path = parsed.path
            if not self._origin_ok():
                self._json(403, {"error": "cross-origin write blocked"})
                return
            if not api.rate_ok(self.client_address[0]):
                self._json(429, {"error": "too many writes, slow down"})
                return
            try:
                if path == "/api/profile":
                    if not self._guard(query):
                        return
                    body = self._body()
                    self._json(200, api.set_profile(str(body.get("id"))))
                elif path == "/api/theme":
                    if not self._guard(query):
                        return
                    body = self._body()
                    self._json(200, api.set_theme(str(body.get("id"))))
                elif path == "/api/config":
                    if not self._guard(query):
                        return
                    body = self._body()
                    self._json(200, api.update_config(body))
                elif path == "/api/provider":
                    if not self._guard(query):
                        return
                    body = self._body()
                    self._json(200, api.add_provider(body))
                else:
                    self._json(404, {"error": "not found"})
            except ValueError as exc:
                code = 413 if "too large" in str(exc) else 400
                self._json(code, {"error": str(exc)})
            except Exception:  # noqa: BLE001
                log.exception("POST %s", path)
                self._json(500, {"error": "internal error"})

    return Handler


def serve(engine: Engine, cfg: Config, bind: str | None = None, port: int | None = None) -> ThreadingHTTPServer:
    web = cfg.get("web") or {}
    host = bind or web.get("bind", "127.0.0.1")
    number = int(port or web.get("port", 8087))
    api = Api(engine, cfg)
    server = ThreadingHTTPServer((host, number), make_handler(api))
    thread = threading.Thread(target=server.serve_forever, name="screendeck-web", daemon=True)
    thread.start()
    log.info("web ui on http://%s:%s", host, number)
    return server
