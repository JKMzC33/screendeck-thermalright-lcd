#!/usr/bin/env bash
# End-to-end smoke test: run the service against the simulator and hit the API.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

PY="${PY:-.venv/bin/python}"
PORT="${PORT:-8099}"
WORK="$(mktemp -d)"
PID=""

cleanup() {
  [[ -n "${PID}" ]] && kill "${PID}" 2>/dev/null || true
  rm -rf "${WORK}"
}
trap cleanup EXIT

cat > "${WORK}/config.json" <<JSON
{
  "device": {"driver": "sim", "width": 640, "height": 200, "out": "${WORK}/sim"},
  "theme": "matrix",
  "profile": "diag",
  "providers": [{"type": "system", "name": "system", "interval": 1}],
  "web": {"bind": "127.0.0.1", "port": ${PORT}, "pin": null},
  "active_hours": ["00:00", "23:59"],
  "fps": 2
}
JSON

"${PY}" -m screendeck.cli run -c "${WORK}/config.json" >"${WORK}/service.log" 2>&1 &
PID=$!

for _ in $(seq 1 40); do
  if curl -sf "http://127.0.0.1:${PORT}/healthz" >/dev/null; then
    break
  fi
  sleep 0.25
done

curl -sf "http://127.0.0.1:${PORT}/healthz" >/dev/null || { cat "${WORK}/service.log"; exit 1; }
curl -sf "http://127.0.0.1:${PORT}/api/state" \
  | "${PY}" -c 'import json,sys; s=json.load(sys.stdin); assert s["running"]; assert s["device"]["driver"]=="sim"'
curl -sf "http://127.0.0.1:${PORT}/api/preview.jpg" -o "${WORK}/preview.jpg"
"${PY}" -c 'import sys; from PIL import Image; im=Image.open(sys.argv[1]); assert im.size==(640,200)' "${WORK}/preview.jpg"
test -s "${WORK}/sim/frame.jpg"

echo "smoke OK (service, API, preview, frames)"
