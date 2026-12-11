import json
import struct

import pytest

from screendeck.config import DEFAULTS, Config, ConfigError, deep_merge
from screendeck.devices.ly import build_chunks


def test_defaults_validate():
    cfg = Config(dict(DEFAULTS))
    assert cfg.get("theme") == "matrix"
    assert cfg.profile()["screens"]


def test_merge_keeps_nested_defaults():
    merged = deep_merge(DEFAULTS, {"brightness": {"night": 20}})
    assert merged["brightness"]["night"] == 20
    assert merged["brightness"]["day"] == DEFAULTS["brightness"]["day"]


def test_unknown_profile_rejected():
    data = json.loads(json.dumps(DEFAULTS))
    data["profile"] = "nope"
    with pytest.raises(ConfigError):
        Config(data)


def test_small_device_rejected():
    data = json.loads(json.dumps(DEFAULTS))
    data["device"]["width"] = 8
    with pytest.raises(ConfigError):
        Config(data)


def test_short_pin_rejected():
    data = json.loads(json.dumps(DEFAULTS))
    data["web"]["pin"] = "12"
    with pytest.raises(ConfigError):
        Config(data)


def test_save_and_load(tmp_path):
    cfg = Config(dict(DEFAULTS), tmp_path / "config.json")
    cfg.data["dwell"] = 7
    path = cfg.save()
    again = Config.load(path)
    assert again.get("dwell") == 7


def test_chunk_layout():
    payload = bytes(range(256)) * 10  # 2560 bytes -> 6 chunks of 496
    frame = build_chunks(payload)
    chunk = frame[:512]
    assert chunk[0] == 0x01 and chunk[1] == 0xFF
    assert struct.unpack_from("<I", chunk, 2)[0] == len(payload)
    assert struct.unpack_from("<H", chunk, 6)[0] == 496
    assert struct.unpack_from("<H", chunk, 9)[0] == 6
    assert len(frame) == 8 * 512  # padded to a multiple of four chunks


def test_chunk_tail():
    frame = build_chunks(b"x" * 10)
    assert struct.unpack_from("<H", frame, 6)[0] == 10
    assert struct.unpack_from("<H", frame, 9)[0] == 1
    assert len(frame) == 4 * 512


def test_chunk_rejects_tiny_packet():
    with pytest.raises(ValueError):
        build_chunks(b"x", packet=8)


def test_unknown_driver_is_a_clear_error():
    from screendeck.devices.base import DeviceError
    from screendeck.devices.registry import create_device
    with pytest.raises(DeviceError):
        create_device({"driver": "does-not-exist"})


def test_config_accepts_plugin_driver_name():
    data = json.loads(json.dumps(DEFAULTS))
    data["device"]["driver"] = "some-future-panel"
    assert Config(data).device()["driver"] == "some-future-panel"


def test_panel_size_is_capped():
    data = json.loads(json.dumps(DEFAULTS))
    data["device"]["width"] = 100000
    with pytest.raises(ConfigError):
        Config(data)


def test_too_many_providers_rejected():
    data = json.loads(json.dumps(DEFAULTS))
    data["providers"] = [{"type": "system"}] * 21
    with pytest.raises(ConfigError):
        Config(data)


def test_remote_bind_requires_pin():
    data = json.loads(json.dumps(DEFAULTS))
    data["web"]["bind"] = "0.0.0.0"
    with pytest.raises(ConfigError):
        Config(data)
    data["web"]["pin"] = "1234"
    assert Config(data).get("web")["bind"] == "0.0.0.0"


def test_usb_ids_accept_hex_strings():
    from screendeck.devices.registry import _num
    assert _num("0416") == 0x0416
    assert _num("0x0416") == 0x0416
    assert _num("1a86") == 0x1A86
    assert _num("1046") == 1046
    assert _num(1046) == 1046


def test_ly_defaults_rotate_for_the_reference_panel():
    from screendeck.devices.registry import create_device
    device = create_device({"driver": "ly"})
    assert device.rotate is True
    assert device.info.size == (1920, 462)
