import io
import json
import urllib.error
import urllib.request

import pytest

from screendeck.config import DEFAULTS, Config
from screendeck.devices.base import DeviceInfo
from screendeck.devices.sim import SimDevice
from screendeck.engine import Engine
from screendeck.providers.docker import DockerProvider
from screendeck.providers.http import HttpProvider
from screendeck.providers.images import ImagesProvider
from screendeck.providers.system import SystemProvider
from screendeck.render.theme import load_theme
from screendeck.web import serve


def make_engine(tmp_path, pin=None):
    data = json.loads(json.dumps(DEFAULTS))
    data["device"].update({"driver": "sim", "width": 640, "height": 200, "out": str(tmp_path / "sim")})
    data["providers"] = []
    data["web"] = {"bind": "127.0.0.1", "port": 0, "pin": pin}
    cfg = Config(data, tmp_path / "config.json")
    cfg.save()
    from screendeck.providers.base import ProviderHub as Hub
    engine = Engine(cfg, hub=Hub([]), theme=load_theme("matrix"), sim_dir=str(tmp_path / "sim"))
    return engine, cfg


def test_sim_device_writes_frames(tmp_path):
    info = DeviceInfo(driver="sim", name="test", width=32, height=16)
    device = SimDevice(info, out_dir=tmp_path)
    device.open()
    assert device.send(__import__("PIL").Image.new("RGB", (32, 16), (255, 0, 0)))
    assert device.stats.frames == 1
    assert (tmp_path / "frame.jpg").is_file()


def test_engine_rotates_screens(tmp_path):
    engine, cfg = make_engine(tmp_path)
    cfg.data["screen_dwell"] = {"status": 0, "server": 0}
    engine.cfg = cfg
    first = engine.pick_screen()["id"]
    second = engine.pick_screen()["id"]
    assert first != second


def test_alarm_forces_status(tmp_path):
    engine, cfg = make_engine(tmp_path)
    engine._active_alarms = lambda: [{"severity": "warning"}]
    assert engine.pick_screen()["id"] == "status"


def test_provider_http(monkeypatch):
    payload = {"cpu": 12.5, "nested": {"value": 3}}

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: Response(json.dumps(payload).encode()))
    provider = HttpProvider("ha", {"url": "http://example.test/data"})
    assert provider.collect()["cpu"] == 12.5
    provider2 = HttpProvider("ha", {"url": "http://example.test/data", "path": "nested.value", "field": "temp"})
    assert provider2.collect()["temp"] == 3


def test_provider_images(tmp_path):
    from PIL import Image
    Image.new("RGB", (10, 20), (1, 2, 3)).save(tmp_path / "a.jpg")
    Image.new("RGB", (20, 10), (1, 2, 3)).save(tmp_path / "b.png")
    (tmp_path / "note.txt").write_text("ignore me")
    provider = ImagesProvider("photos", {"dirs": [str(tmp_path)]})
    provider.setup()
    first = provider.collect()
    second = provider.collect()
    assert first["count"] == 2
    assert first["path"] != second["path"]
    assert first["portrait"] is True


def test_provider_docker_parsing():
    provider = DockerProvider("docker", {})

    def fake_get(path):
        return [
            {"Names": ["/ok"], "State": "running", "Status": "Up 2 days", "Image": "x"},
            {"Names": ["/sick"], "State": "running", "Status": "Up 1 hour (unhealthy)", "Image": "y"},
            {"Names": ["/gone"], "State": "exited", "Status": "Exited (0)", "Image": "z"},
        ]

    provider._get = fake_get
    data = provider.collect()
    assert data["running"] == 2
    assert data["unhealthy"] == 1
    assert data["stopped"] == 1


def test_provider_system():
    provider = SystemProvider("system", {"disk": "/"})
    provider.setup()
    data = provider.collect()
    assert 0 <= data["cpu"]["percent"] <= 100
    assert data["disk"]["total_gb"] > 0
    assert "rx_mbps" in data["net"]


def test_web_api(tmp_path):
    engine, cfg = make_engine(tmp_path, pin="1234")
    server = serve(engine, cfg, port=0)
    host, port = server.server_address
    base = f"http://{host}:{port}"
    try:
        with urllib.request.urlopen(base + "/api/state") as response:
            state = json.loads(response.read())
        assert state["device"]["driver"] == "sim"
        with urllib.request.urlopen(base + "/api/preview.jpg") as response:
            assert response.headers["Content-Type"] == "image/jpeg"
            assert response.read(2) == b"\xff\xd8"
        request = urllib.request.Request(base + "/api/profile", data=json.dumps({"id": "cinema"}).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(request)
        assert exc.value.code == 403
        request.add_header("X-Pin", "1234")
        with urllib.request.urlopen(request) as response:
            assert json.loads(response.read())["profile"] == "cinema"
    finally:
        server.shutdown()
        server.server_close()


def test_web_preview_rejects_unknown_screen_and_caps_size(tmp_path):
    engine, cfg = make_engine(tmp_path)
    server = serve(engine, cfg, port=0)
    host, port = server.server_address
    base = f"http://{host}:{port}"
    try:
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(base + "/api/preview.jpg?screen=nope")
        assert exc.value.code == 404
        with urllib.request.urlopen(base + "/api/preview.jpg?w=99999") as response:
            body = response.read()
        assert body[:2] == b"\xff\xd8"
        assert len(body) < 3_000_000
    finally:
        server.shutdown()
        server.server_close()


def test_ly_retries_once_after_disconnect():
    from PIL import Image as PilImage

    from screendeck.devices.ly import LyDevice

    info = DeviceInfo(driver="ly", name="fake", width=8, height=8)
    device = LyDevice(info)
    device.dev = object()
    calls = []

    def fake_write(jpg):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("No such device")

    device.open = lambda: setattr(device, "dev", object())
    device._write_frame = fake_write
    assert device.send(PilImage.new("RGB", (8, 8))) is True
    assert device.stats.reconnects == 1
    assert len(calls) == 2


def test_web_rejects_huge_body(tmp_path):
    engine, cfg = make_engine(tmp_path)
    server = serve(engine, cfg, port=0)
    host, port = server.server_address
    try:
        payload = json.dumps({"id": "x" * 70000}).encode()
        request = urllib.request.Request(f"http://{host}:{port}/api/profile", data=payload,
                                         headers={"Content-Type": "application/json"}, method="POST")
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(request)
        assert exc.value.code == 413
    finally:
        server.shutdown()
        server.server_close()


def test_web_rejects_cross_origin_write(tmp_path):
    engine, cfg = make_engine(tmp_path)
    server = serve(engine, cfg, port=0)
    host, port = server.server_address
    try:
        request = urllib.request.Request(f"http://{host}:{port}/api/profile",
                                         data=b'{"id":"cinema"}',
                                         headers={"Content-Type": "application/json",
                                                  "Origin": "http://evil.example"}, method="POST")
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(request)
        assert exc.value.code == 403
    finally:
        server.shutdown()
        server.server_close()


def test_system_provider_survives_zero_disk(monkeypatch):
    import screendeck.providers.system as system_module

    class Zero:
        total = 0
        used = 0
        free = 0

    monkeypatch.setattr(system_module.shutil, "disk_usage", lambda path: Zero())
    provider = SystemProvider("system", {"disk": "/"})
    provider.setup()
    data = provider.collect()
    assert data["disk"]["percent"] is None


def test_engine_starts_when_panel_is_missing(tmp_path):
    engine, cfg = make_engine(tmp_path)
    from screendeck.devices.base import DeviceError

    def broken_open():
        raise DeviceError("no panel")

    engine.device.open = broken_open
    engine.start()
    assert engine.status()["running"] is True
    assert "not ready" in (engine.status()["last_error"] or "")
    engine.stop()


def test_run_survives_one_bad_frame(tmp_path):
    engine, cfg = make_engine(tmp_path)
    calls = []

    def step():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")
        engine.stop_soon()

    engine.step = step
    engine.run()
    assert len(calls) >= 2
    assert "boom" in (engine.status()["last_error"] or "")


def test_state_hides_provider_secrets_and_config_needs_pin(tmp_path):
    engine, cfg = make_engine(tmp_path, pin="1234")
    cfg.data["providers"] = [{"type": "http", "name": "ha", "url": "http://x/api",
                              "headers": {"Authorization": "Bearer topsecret"}}]
    server = serve(engine, cfg, port=0)
    host, port = server.server_address
    base = f"http://{host}:{port}"
    try:
        with urllib.request.urlopen(base + "/api/state") as response:
            state = json.loads(response.read())
        assert "providers" not in state["config"]
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(base + "/api/config")
        assert exc.value.code == 403
        request = urllib.request.Request(base + "/api/config", headers={"X-Pin": "1234"})
        with urllib.request.urlopen(request) as response:
            full = json.loads(response.read())["config"]
        assert full["providers"][0]["headers"]["Authorization"] == "Bearer topsecret"
    finally:
        server.shutdown()
        server.server_close()


def test_web_adds_weather_provider(tmp_path):
    engine, cfg = make_engine(tmp_path)
    server = serve(engine, cfg, port=0)
    host, port = server.server_address
    try:
        body = json.dumps({"type": "weather", "latitude": 52.2, "longitude": 21.0}).encode()
        request = urllib.request.Request(f"http://{host}:{port}/api/provider", data=body,
                                         headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(request) as response:
            assert json.loads(response.read())["added"]["latitude"] == 52.2
        providers = json.loads((tmp_path / "config.json").read_text())["providers"]
        assert providers[-1]["type"] == "weather"
    finally:
        server.shutdown()
        server.server_close()


def test_web_rejects_incomplete_immich_provider(tmp_path):
    engine, cfg = make_engine(tmp_path)
    server = serve(engine, cfg, port=0)
    host, port = server.server_address
    try:
        body = json.dumps({"type": "immich", "base_url": "http://127.0.0.1:2283"}).encode()
        request = urllib.request.Request(f"http://{host}:{port}/api/provider", data=body,
                                         headers={"Content-Type": "application/json"}, method="POST")
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(request)
        assert exc.value.code == 400
    finally:
        server.shutdown()
        server.server_close()


def test_web_serves_the_ui_and_script(tmp_path):
    engine, cfg = make_engine(tmp_path)
    server = serve(engine, cfg, port=0)
    host, port = server.server_address
    base = f"http://{host}:{port}"
    try:
        with urllib.request.urlopen(base + "/") as response:
            page = response.read().decode()
        assert '<script src="/app.js" defer></script>' in page
        with urllib.request.urlopen(base + "/app.js") as response:
            script = response.read().decode()
        assert response.headers["Content-Type"].startswith("text/javascript")
        assert "function refresh" in script
    finally:
        server.shutdown()
        server.server_close()
