#!/usr/bin/env bash
# Everything that must pass before a release. Run from the repo root.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

PY="${PY:-.venv/bin/python}"
UV="${UV:-uv}"
WORK="$(mktemp -d)"
trap 'rm -rf "${WORK}"' EXIT

echo "== tests =="
"${PY}" -m pytest -q

echo "== lint =="
"${PY}" -m ruff check .

echo "== smoke =="
./scripts/smoke.sh

echo "== themes =="
"${PY}" -m screendeck.cli themes --check

echo "== wheel =="
if "${PY}" -c 'import build' 2>/dev/null; then
  "${PY}" -m build --wheel --out-dir "${WORK}/dist" >/dev/null
elif command -v "${UV}" >/dev/null; then
  "${UV}" build --wheel --out-dir "${WORK}/dist" >/dev/null
else
  echo "install 'build' or uv to test packaging" >&2
  exit 1
fi

echo "== clean install =="
if command -v "${UV}" >/dev/null; then
  "${UV}" venv "${WORK}/venv" >/dev/null
  "${UV}" pip install --python "${WORK}/venv/bin/python" "${WORK}"/dist/*.whl >/dev/null
else
  "${PY}" -m venv "${WORK}/venv"
  "${WORK}/venv/bin/pip" install --quiet "${WORK}"/dist/*.whl
fi
(cd "${WORK}" && "${WORK}/venv/bin/screendeck" themes >/dev/null)
(cd "${WORK}" && "${WORK}/venv/bin/screendeck" preview --theme aurora --size 800x192 -o "${WORK}/preview.png" >/dev/null)

echo "preflight OK"
