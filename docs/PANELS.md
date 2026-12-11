# Panels

ScreenDeck renders every frame at the panel's own resolution, so themes,
providers and the web UI never change for a new panel. Only a small **driver**
(how to send bytes over USB) and a few numbers (USB ID, size) are panel specific.

## Known panels

| Panel | USB ID | Driver | Resolution | Status | Tested by |
|---|---|---|---|---|---|
| Thermalright TROFEO VISION 9.16" | `0416:5408` | `ly` | 1920x462 | reference panel; frames confirmed on hardware, needs `rotate: true` | project owner |

"Verified" means somebody ran ScreenDeck on that exact panel and saw correct
frames. Everything else is unverified until a tester confirms it. The list in
code is `KNOWN_PANELS` in `screendeck/devices/registry.py`. `screendeck detect`
prints the known and connected panels; `screendeck detect --usb` also lists
every USB id, which helps identify an unknown panel. Numeric VID/PID fields in
that JSON are decimal (`1046:21512` is `0416:5408`).

## Case 1: your panel speaks the LY protocol (same family)

No code needed to try it. Put the numbers in the `device` block:

```json
"device": {
  "driver": "ly",
  "name": "My panel",
  "vid": "0x0416",
  "pid": "0x5408",
  "width": 1280,
  "height": 480,
  "endpoints": [9, 129],
  "rotate": true,
  "packet": 512,
  "quality": 92
}
```

| Key | Meaning | Default |
|---|---|---|
| `vid`, `pid` | USB IDs: `"0x0416"` (hex, safest) or decimal `1046`. A digit-only string without a leading zero such as `"5408"` is read as decimal, so write `"0x5408"` | `0x0416`, `0x5408` |
| `width`, `height` | native resolution in pixels | 1920, 462 |
| `endpoints` | `[OUT, IN]` bulk endpoints as decimal numbers (`0x09` = 9, `0x81` = 129) | `[9, 129]` |
| `rotate` | rotate frames by 180 degrees | `true`, unless the config overrides it; set `false` when your panel is mounted the right way up |
| `packet` | chunk size in bytes | 512 |
| `quality` | JPEG quality 1-100 | 92 |

The reference TROFEO VISION 9.16 is mounted upside down, so it needs
`"rotate": true`. With `false` the picture is upside down on the panel.

Limits today:

- `screendeck detect` only recognises `0416:5408`. Another ID will not be
  listed, but `screendeck run` still opens it with the IDs from your config.
- The udev rule covers `0416:5408` only. Add a line with your IDs to
  `/etc/udev/rules.d/99-screendeck.rules`.

If it works, please open a **New panel** issue so it can be added to the table.

## Case 2: a different protocol (new driver)

Start from `screendeck/devices/template.py`. A driver is one class based on
`Device` (`screendeck/devices/base.py`):

- `open()`: find and claim the USB device; safe to call twice.
- `send(image)`: encode one finished PIL image (already at the panel size) and
  write it; return `False` when the frame was not shown. The engine calls it
  again on the next frame, so a lost frame is not fatal.
- `close()`: release the device.
- `discover()` (classmethod, optional): return `DeviceInfo` for connected
  panels so `screendeck detect` lists them. Read-only, never write here.
- `from_config(cfg, sim_dir=None)` (classmethod, optional): build the device
  from the `device` block of `config.json`.

Then choose where it lives:

| Option | Steps |
|---|---|
| **In this repo** | add `screendeck/devices/<name>.py`; register it in `DRIVERS` and add a row to `KNOWN_PANELS` (`"verified": False` until tested) in `screendeck/devices/registry.py` |
| **Separate package** (no change here) | declare an entry point; ScreenDeck loads it at start |

```toml
[project.entry-points."screendeck.drivers"]
mypanel = "my_package.driver:MyDevice"
```

Users then select it with `"device": {"driver": "mypanel", "width": ..., "height": ...}`.
Width and height must be between 32 and 4096 px.

For a driver in this repo also:

1. add a udev line for the VID/PID to `udev/99-screendeck.rules`;
2. add unit tests for the byte encoding (no hardware needed; see
   `tests/test_config_devices.py`), never tests that need a real panel;
3. add a row to the table above and to the README.

Use public protocol documentation or your own captures. Do not copy code from
projects with an incompatible license (for example GPL) into this MIT repo;
see [THIRD-PARTY-NOTICES.md](../THIRD-PARTY-NOTICES.md).

## What to measure on a new panel

| What | How |
|---|---|
| VID:PID | `lsusb` (for example `ID 0416:5408`) |
| Endpoints, interface | `sudo lsusb -v -d VID:PID`, look for `bEndpointAddress` (OUT and IN, bulk or interrupt) |
| Resolution | vendor specs or the vendor app; confirm with a test frame |
| Orientation | does a normal frame appear upside down or sideways? |
| Frame format | JPEG, raw RGB565, other; captured with Wireshark + USBPcap (Windows) or `usbmon` (Linux) while the vendor app runs |
| Keep-alive | does the panel go back to its logo when frames stop? After how many seconds? |
| Brightness | does the vendor app send a separate brightness command? (ScreenDeck dims in software today) |

## Tips for testers

- Run `screendeck doctor` and `screendeck detect` and paste both outputs.
- Attach `sudo lsusb -v -d VID:PID` output.
- A photo of the panel showing a ScreenDeck frame is the best proof it works.
  Also note the model name printed on the box or the back of the panel.
- Run with `-v` (`screendeck -v run -c config.json`) for detailed logs.
- Stop the vendor app and any other panel software first; only one program can
  drive the panel at a time.
- Unplugging the panel while ScreenDeck runs is a useful test: it should come
  back by itself after replugging. Report if it does not.
