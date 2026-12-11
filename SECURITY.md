# Security policy

## Supported versions

| Version | Supported |
|---|---|
| 0.1.x | yes |
| older | no |

## Reporting a vulnerability

Please **do not open a public issue** for security problems.

Use GitHub's private reporting: **Security** tab of this repository ->
**Report a vulnerability**. Include the version (`screendeck --version`), your
setup (systemd, Docker, plain), steps to reproduce and the impact you expect.

What to expect: an acknowledgement within 7 days, a fix or a mitigation plan
for confirmed issues, and credit in the changelog if you want it. This is a
volunteer project, so timelines are best effort.

## How ScreenDeck is meant to be run

ScreenDeck is a local tool. Its threat model assumes that the machine and the
people who can reach the web UI are trusted.

- The web UI listens on `127.0.0.1:8087` by default. Any other `web.bind`
  requires `web.pin`; `0.0.0.0` exposes it to your whole network. Prefer an
  SSH tunnel or a VPN such as Tailscale.
- `web.pin` (4+ characters) protects **writes** (profile, theme, config,
  providers). `/api/state` and `/api/preview.jpg` are readable without it and
  show engine status, provider health and the panel picture. Provider settings
  (including `headers` with tokens) are only returned by `/api/config`, which
  requires the PIN when one is set.
- The PIN travels in plain HTTP and is stored in the browser's local storage.
  It is a lock against accidents, not strong authentication.
- Writes are limited to 64 KiB, 60 per minute per client, and cross-origin
  POST requests are refused.
- Access to `/var/run/docker.sock` (for the `docker` provider) is equivalent to
  root on the host. ScreenDeck only reads from it, but mount it read-only and
  grant it consciously.
- The `http` provider fetches any URL you configure, the `images` provider reads
  any folder you list. Anyone who can change the config can point them at
  local resources.

## Known limitations

- No TLS; use a tunnel or VPN for remote access.
- Reads (`/api/state`, preview) are not protected by the PIN; provider settings are.
