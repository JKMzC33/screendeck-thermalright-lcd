#!/usr/bin/env bash
# Install ScreenDeck on a Linux host with a USB LCD panel.
# Usage: sudo ./install.sh
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
  echo "run as root: sudo ./install.sh" >&2
  exit 1
fi

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="/opt/screendeck"
CONF_DIR="/etc/screendeck"
SERVICE_USER="screendeck"

command -v python3 >/dev/null || { echo "python3 is required" >&2; exit 1; }
python3 -c 'import venv' 2>/dev/null || { echo "python3-venv is required (apt install python3-venv)" >&2; exit 1; }

id -u "${SERVICE_USER}" >/dev/null 2>&1 || useradd --system --create-home --home-dir "${PREFIX}" "${SERVICE_USER}"
getent group plugdev >/dev/null && usermod -aG plugdev "${SERVICE_USER}"
getent group docker >/dev/null && usermod -aG docker "${SERVICE_USER}"

install -d "${PREFIX}" "${CONF_DIR}"
python3 -m venv "${PREFIX}/.venv"
"${PREFIX}/.venv/bin/pip" install --upgrade pip >/dev/null
"${PREFIX}/.venv/bin/pip" install "${SRC}"

install -m 0644 "${SRC}/udev/99-screendeck.rules" /etc/udev/rules.d/99-screendeck.rules
udevadm control --reload-rules
udevadm trigger

if [[ ! -f "${CONF_DIR}/config.json" ]]; then
  cp "${SRC}/examples/config.json" "${CONF_DIR}/config.json"
  echo "wrote ${CONF_DIR}/config.json"
fi

# If a known panel is on USB, switch the fresh config from sim to that driver.
"${PREFIX}/.venv/bin/python" - "${CONF_DIR}/config.json" "${PREFIX}/.venv/bin/screendeck" <<'PY'
import json
import os
import subprocess
import sys

path, exe = sys.argv[1], sys.argv[2]
with open(path, encoding="utf-8") as fh:
    cfg = json.load(fh)
if cfg.get("device", {}).get("driver", "sim") == "sim":
    try:
        out = subprocess.run([exe, "detect"], capture_output=True, text=True, timeout=10)
        detected = json.loads(out.stdout).get("detected") or []
    except Exception:
        detected = []
    if detected:
        panel = detected[0]
        device = cfg.setdefault("device", {})
        device.update({
            "driver": panel["driver"], "width": panel["width"], "height": panel["height"],
            "vid": panel["vid"], "pid": panel["pid"], "rotate": True,
        })
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
        print(f"detected {panel['name']} ({panel['usb_id']}); config switched to {panel['driver']}")
    else:
        print("no panel detected yet; config keeps the simulator")
PY

chown -R "${SERVICE_USER}:${SERVICE_USER}" "${CONF_DIR}"

install -m 0644 "${SRC}/systemd/screendeck.service" /etc/systemd/system/screendeck.service
systemctl daemon-reload
systemctl enable --now screendeck.service

echo
echo "ScreenDeck installed."
echo "  config: ${CONF_DIR}/config.json"
echo "  logs:   journalctl -u screendeck -f"
echo "  web:    http://127.0.0.1:8087"
