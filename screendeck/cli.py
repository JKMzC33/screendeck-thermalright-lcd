"""Command line entry point."""
from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import sys
import time
from pathlib import Path

from . import __version__
from .config import DEFAULTS, Config, ConfigError
from .demo import demo_data
from .devices import DeviceError, describe
from .engine import Engine
from .render.canvas import Renderer
from .render.theme import list_themes, load_theme, themes_dir

log = logging.getLogger("screendeck")


def parse_size(text: str) -> tuple[int, int]:
    try:
        width, height = text.lower().replace(" ", "").split("x")
        return int(width), int(height)
    except Exception as exc:
        raise argparse.ArgumentTypeError("size must look like 1920x462") from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="screendeck", description="Dashboards for USB LCD panels")
    parser.add_argument("--version", action="version", version=f"screendeck {__version__}")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run the panel service")
    run.add_argument("-c", "--config", default="config.json")
    run.add_argument("--sim-out", help="write simulated frames here instead of using the real panel")
    run.add_argument("--no-web", action="store_true", help="do not start the web UI")

    simulate = sub.add_parser("simulate", help="render screens to PNG files without hardware")
    simulate.add_argument("-c", "--config", default="config.json")
    simulate.add_argument("-o", "--out", default="previews")
    simulate.add_argument("--theme")
    simulate.add_argument("--size", type=parse_size)
    simulate.add_argument("--frames", type=int, default=1)
    simulate.add_argument("--live", action="store_true", help="use real providers instead of demo data")

    preview = sub.add_parser("preview", help="render one screen to an image")
    preview.add_argument("--theme", help="theme id (default: matrix, else the first available)")
    preview.add_argument("--screen")
    preview.add_argument("--size", type=parse_size)
    preview.add_argument("--image", help="photo to use for image screens")
    preview.add_argument("-o", "--out", default="preview.png")

    themes_cmd = sub.add_parser("themes", help="list bundled themes")
    themes_cmd.add_argument("--check", action="store_true", help="lint theme files")
    detect_cmd = sub.add_parser("detect", help="list connected panels")
    detect_cmd.add_argument("--usb", action="store_true", help="also list every USB device")
    sub.add_parser("doctor", help="check the environment")

    init = sub.add_parser("init", help="write a starter config.json")
    init.add_argument("-o", "--out", default="config.json")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    try:
        if args.command == "run":
            return cmd_run(args)
        if args.command == "simulate":
            return cmd_simulate(args)
        if args.command == "preview":
            return cmd_preview(args)
        if args.command == "themes":
            from .render.validate import validate_theme
            problems = 0
            for theme in list_themes():
                print(f"{theme['id']:12} {theme['name']:16} {theme['screen_count']:2} screens  {theme['description']}")
                if args.check:
                    issues = validate_theme(load_theme(theme["id"]))
                    problems += len(issues)
                    for issue in issues:
                        print(f"  ! {issue}")
            print(f"\nlooked in {themes_dir()}")
            return 1 if problems else 0
        if args.command == "detect":
            print(json.dumps(describe(with_usb=args.usb), indent=2, ensure_ascii=False))
            return 0
        if args.command == "doctor":
            return cmd_doctor()
        if args.command == "init":
            cfg = Config(dict(DEFAULTS))
            path = cfg.save(args.out)
            print(f"wrote {path}")
            return 0
    except (ConfigError, ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except DeviceError as exc:
        print(f"error: {exc}", file=sys.stderr)
        print("hint: run `screendeck doctor`, or `screendeck simulate` to try without a panel",
              file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    return 1


def cmd_run(args) -> int:
    cfg = Config.load(args.config)
    if not Path(args.config).exists():
        cfg.save(args.config)
        log.info("created default config at %s", args.config)
    engine = Engine(cfg, sim_dir=args.sim_out)
    engine.start()
    server = None
    if not args.no_web:
        from .web import serve
        try:
            server = serve(engine, cfg)
        except OSError as exc:
            log.warning("web ui disabled: %s", exc)

    def stop(*_):
        engine.stop_soon()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        engine.run()
    finally:
        if server is not None:
            server.shutdown()
    return 0


def cmd_simulate(args) -> int:
    cfg = Config.load(args.config)
    theme_id = args.theme or cfg.get("theme", "matrix")
    theme = load_theme(theme_id)
    size = args.size or (int(cfg.device().get("width", 1920)), int(cfg.device().get("height", 462)))
    renderer = Renderer(theme)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    data = demo_data(None)
    if args.live:
        engine = Engine(cfg, theme=theme)
        engine.hub.start()
        time.sleep(1.5)
        data = engine.data()
        engine.hub.stop()
    profile = (cfg.get("profiles") or {}).get(cfg.get("profile")) or {}
    screen_ids = [s for s in (profile.get("screens") or list(theme.screens)) if s in theme.screens]
    if not screen_ids:
        screen_ids = list(theme.screens)
    frame = 0
    frames = max(1, args.frames)
    for _ in range(frames):
        for screen_id in screen_ids:
            image = renderer.render(theme.screen(screen_id), data, size)
            image.save(out / f"{frame:02d}_{screen_id}.png")
            frame += 1
    print(f"wrote {frame} frames to {out} ({size[0]}x{size[1]}, theme {theme.id})")
    return 0


def cmd_preview(args) -> int:
    theme_id = args.theme
    if theme_id is None:
        # SCREENDECK_THEMES may point at a folder that does not ship `matrix`;
        # an explicit --theme still has to fail loudly, so only the default moves.
        available = sorted(path.stem for path in themes_dir().glob("*.json"))
        theme_id = "matrix" if "matrix" in available else (available[0] if available else "matrix")
    theme = load_theme(theme_id)
    screen = theme.screen(args.screen) if args.screen else next(iter(theme.screens.values()))
    aspect = float(theme.raw.get("aspect") or 4.156)
    width = 1920 if aspect >= 2 else 1200
    size = args.size or (width, max(64, round(width / aspect)))
    image = Renderer(theme).render(screen, demo_data(args.image), size)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    image.save(out)
    print(f"wrote {out} ({image.width}x{image.height})")
    return 0


def cmd_doctor() -> int:
    checks = []
    checks.append(("python", True, sys.version.split()[0]))
    checks.append(("Pillow", _has("PIL"), ""))
    checks.append(("psutil", _has("psutil"), ""))
    checks.append(("pyusb", _has("usb"), ""))
    usb_dir = Path("/dev/bus/usb")
    checks.append(("USB devices", os.access(usb_dir, os.R_OK), str(usb_dir)))
    sock = Path("/var/run/docker.sock")
    checks.append(("docker socket", sock.exists(), str(sock)))
    checks.append(("docker access", _docker_ok(sock), "socket connect"))
    checks.append(("themes", themes_dir().is_dir(), str(themes_dir())))
    for name, ok, detail in checks:
        mark = "ok  " if ok else "warn"
        print(f"[{mark}] {name:14} {detail}")
    return 0


def _docker_ok(path: Path) -> bool:
    import socket
    if not path.exists():
        return False
    sock = None
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(0.5)
        sock.connect(str(path))
        return True
    except OSError:
        return False
    finally:
        if sock is not None:
            sock.close()


def _has(module: str) -> bool:
    try:
        __import__(module)
        return True
    except Exception:
        return False


if __name__ == "__main__":
    raise SystemExit(main())
