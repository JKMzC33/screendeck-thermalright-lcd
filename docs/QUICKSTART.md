# Quick start: from zero to a working panel

About 10 minutes on a Linux machine with Python 3.10+. Pick **one** way to run
it: plain command (try it out), systemd (permanent, recommended) or Docker.

```
 1. try in simulator  ->  2. plug in panel  ->  3. USB permission  ->  4. run  ->  5. make it permanent
```

## 1. Try it in the simulator (2 min)

```bash
git clone https://github.com/JKMzC33/screendeck-thermalright-lcd && cd screendeck
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
screendeck doctor
screendeck simulate -o previews
```

Open the PNG files in `previews/`. If they look right, the software works.

## 2. Plug in the panel and check it is visible

```bash
lsusb | grep -i 0416:5408        # TROFEO VISION 9.16 shows up here
screendeck detect                # "detected" should list the panel
```

`detected: []` while `lsusb` shows the panel usually means a permission problem
(step 3). If `lsusb` does not show it either, try another cable or USB port.

## 3. Allow your user to talk to the panel (udev rule)

```bash
sudo cp udev/99-screendeck.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger
sudo usermod -aG plugdev "$USER"     # then log out and back in
```

The rule gives the `plugdev` group access to `0416:5408`. Distros without a
`plugdev` group (for example Fedora, Arch) can create it with
`sudo groupadd plugdev` or change `GROUP=` in the rule.

## 4. Configure and run

```bash
screendeck init -o config.json
```

Open `config.json` and change the `device` block:

```json
"device": {"driver": "ly", "width": 1920, "height": 462, "rotate": true}
```

The reference panel is mounted upside down, so `rotate` defaults to `true`; set it to `false` if your picture is upside down. Then:

```bash
screendeck run -c config.json
```

The panel should show the `status` screen within a few seconds. The control
page is at <http://127.0.0.1:8087>.

## 5a. Make it permanent: systemd (recommended)

```bash
sudo ./install.sh
```

What the script does:

- creates a system user `screendeck` and adds it to `plugdev` and, if it
  exists, `docker` (needed for the container list),
- installs ScreenDeck into `/opt/screendeck/.venv`,
- copies `examples/config.json` to `/etc/screendeck/config.json` (only if missing),
- installs the udev rule and `screendeck.service`, then starts the service.

If a known panel is on USB, the installer writes its driver into the config automatically. Otherwise the copied config uses the **simulator**; switch it to the panel by hand:

```bash
sudoedit /etc/screendeck/config.json       # set "driver": "ly"
sudo systemctl restart screendeck
journalctl -u screendeck -f                # watch the log
```

The example config also lists a photo folder `/srv/photos`. If you do not have
it, remove the `images` provider or point `dirs` at your own folder; otherwise
the log shows a harmless warning.

Note: membership in the `docker` group is equal to root access on the host.
If you do not want that, run `sudo gpasswd -d screendeck docker` and remove
the `docker` provider from the config.

## 5b. Make it permanent: Docker

> Not yet tested on hardware in a container. Feedback welcome.

Prepare the config **before** the first start, then bring it up:

```bash
mkdir -p data
cp examples/config.json data/config.json
# edit data/config.json: "driver": "ly" and
# "web": {"bind": "0.0.0.0", "pin": "choose-a-pin"}
getent group docker plugdev              # third field is the ID
printf 'DOCKER_GID=999\nPLUGDEV_GID=46\n' > .env   # use your numbers
docker compose up -d --build
docker compose logs -f
```

Inside a container the app must listen on all container interfaces, hence
`0.0.0.0` there; a PIN is mandatory for any bind other than localhost. The
host side stays limited to `127.0.0.1` by the `ports:` line, so the UI is not
reachable from your LAN.

`compose.yaml` passes `/dev/bus/usb` into the container, mounts the Docker
socket read-only and a photo folder `/srv/photos` (change or remove that line),
and publishes the web UI on `127.0.0.1:8087` of the host. The container runs as
an unprivileged user (uid 10001) and gets USB and Docker access through
`group_add`.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `screendeck doctor` shows `[warn] USB devices /dev/bus/usb` | no USB access in this environment (container without `devices:`, VM, WSL) | Docker: keep `/dev/bus/usb:/dev/bus/usb` under `devices:`. VM/WSL: pass the USB device through to the guest first |
| Log says `panel not ready, will keep retrying` | panel unplugged, other VID/PID, or no permission | check `lsusb`; install the udev rule (step 3) and re-login. The service keeps running and picks the panel up when it appears |
| `Permission denied` / `Access denied (insufficient permissions)` for USB | udev rule missing or user not in `plugdev` | step 3, then log out/in (or reboot); `ls -l /dev/bus/usb/*/*` shows the group |
| `provider docker: PermissionError` in the log | no access to `/var/run/docker.sock` | see the Docker note in 5a, or remove the `docker` provider. `screendeck doctor` shows it as `[warn] docker access` |
| `panel did not answer the handshake` | another program is using the panel | only one program can drive it at a time: stop the vendor app or any other panel service |
| Panel shows the vendor logo again / "disappears" | the panel drops back to its logo about 2 s after the last frame | check the service is running (`systemctl status screendeck`); the driver reconnects automatically after a USB reset, watch `reconnects` and `last_error` at <http://127.0.0.1:8087/api/state> |
| Panel disappears and comes back repeatedly | weak cable, unpowered hub, USB power saving | try a direct port and another cable; note the times from `journalctl -u screendeck` in a bug report |
| Picture upside down | panel mounted rotated | flip `"rotate"` in `device` (default `true`) |
| Web page not reachable from another device | by design it listens on `127.0.0.1` | use an SSH tunnel: `ssh -L 8087:127.0.0.1:8087 your-server`, then open <http://127.0.0.1:8087> |
| Web page asks for a PIN | `web.pin` is set in the config | enter it; it is remembered in the browser |
| `set web.pin before binding the web UI beyond loopback` | `web.bind` is not `127.0.0.1` and no PIN | add `"pin"` (4+ characters) to `web` |
| `error: ... not found` for a theme | wrong theme id | `screendeck themes` lists valid ids |

Still stuck? Open a bug report with the output of `screendeck doctor`,
`screendeck detect` and the last 50 log lines.
