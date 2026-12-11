# Contributing

Thanks for helping. You do not need to write code to contribute: testing a
panel, reporting a bug with logs or designing a theme in JSON all count.

## Setup

```bash
git clone https://github.com/JKMzC33/screendeck-thermalright-lcd && cd screendeck
uv venv && source .venv/bin/activate
uv pip install -e ".[dev]"
```

Plain `python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"` works too.
Python 3.10 or newer. No panel needed: everything runs with the simulator.

## Checks (CI runs ruff and pytest; pytest also lints bundled themes)

```bash
ruff check .
pytest -q
screendeck themes --check
```

All three must pass before a pull request is merged. Tests must not need a
real panel, network access or Docker.

## Add a theme (JSON only)

1. Copy `themes/matrix.json` (wide) or `themes/square.json` (square) to
   `themes/<your-id>.json` and change `id`, `name`, `description`.
2. Edit widgets; the format is in [docs/themes.md](docs/themes.md).
3. Check it at the sizes it targets:

   ```bash
   screendeck themes --check
   screendeck preview --theme <your-id> --size 1920x462 -o preview.png
   screendeck simulate --theme <your-id> --size 480x480 -o previews
   ```

4. Attach one preview image to the pull request.

## Add a data provider

1. Create `screendeck/providers/<name>.py` with a class based on `Provider`
   (`providers/base.py`): set `type`, implement `collect() -> dict`, optionally
   `setup()` to validate config.
2. Register it in `TYPES` in `screendeck/providers/__init__.py`.
3. Keep `collect()` fast and let it raise on errors; the base class catches the
   exception, logs it once and keeps the last data.
4. Use only the standard library if possible (`urllib`, `json`); new
   dependencies need a good reason.
5. Never log or return secrets (tokens, passwords) in the payload.
6. Tests: mock the network (see `tests/test_engine_providers_web.py`).
7. Document the config keys and the fields it returns in the README table and
   in the pull request.

## Add a panel

See [docs/PANELS.md](docs/PANELS.md). Mark a panel `"verified": True` only
after it ran on real hardware, and say who tested it.

## Pull requests

- One topic per pull request, small is better.
- Describe what changed and how you tested it; fill in the checklist.
- Update docs and `CHANGELOG.md` (`Unreleased`) when behaviour changes.
- Code style: ruff, line length 100, type hints for public functions.
- Licensing: contributions are MIT. Do not paste code from GPL or other
  incompatible projects; describe protocols in your own words and code.

## Reporting bugs

Use the issue templates. Always include `screendeck --version`,
`screendeck doctor`, `screendeck detect` and the relevant log lines
(`journalctl -u screendeck -n 50` or the terminal output with `-v`).
Security problems: see [SECURITY.md](SECURITY.md), not a public issue.
