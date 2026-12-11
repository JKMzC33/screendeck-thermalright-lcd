## What and why

<!-- One or two sentences. Link the issue: "Closes #123". -->

## Type

- [ ] Bug fix
- [ ] New theme
- [ ] New provider
- [ ] New panel / driver
- [ ] Docs
- [ ] Other:

## How I tested it

- [ ] Simulator (`screendeck simulate` / `screendeck run --sim-out`)
- [ ] Real panel: <!-- model and USB ID -->
- [ ] Not tested on hardware (say why)

## Checklist

- [ ] `ruff check .` passes
- [ ] `pytest -q` passes; new code has tests that need no hardware, network or Docker
- [ ] `screendeck themes --check` passes (themes only)
- [ ] Preview image attached (themes and visual changes)
- [ ] Docs updated (README, docs/, theme or provider keys)
- [ ] `CHANGELOG.md` updated under `Unreleased`
- [ ] No secrets, tokens, private hostnames or personal paths in code, configs or screenshots
- [ ] No code copied from GPL or other incompatible projects
- [ ] Panels: `"verified": True` only if tested on real hardware
