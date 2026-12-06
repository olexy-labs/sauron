from __future__ import annotations

import argparse
from pathlib import Path

from . import config


def _print_cameras(cfg: dict) -> None:
    from .cameras import list_cameras

    c = cfg["camera"]
    print(f"Probing cameras (requesting {c['width']}x{c['height']} @ {c['fps']} fps)...", flush=True)
    cams = list_cameras(c)
    if not cams:
        print("No working cameras found.")
        return
    print(f"\n  {'index':>5}  {'resolution':>10}  {'fps':>5}  name")
    for cam in cams:
        print(f"  {cam.index:>5}  {cam.width:>4}x{cam.height:<5}  {cam.fps:5.1f}  {cam.name}")
    print(
        "\nPick one with --camera <index or name>, or in config.toml:\n"
        '  [camera] index = N      or   name = "part of the name"   (name: Linux only)'
    )


def main() -> None:
    p = argparse.ArgumentParser(prog="sauron", description="Webcam head + eye tracking for OpenTrack.")
    p.add_argument("-p", "--profile", help="game profile from config.toml, e.g. ets2 or fs25")
    p.add_argument("-c", "--config", type=Path, default=Path("config.toml"), help="config file (default: ./config.toml)")
    p.add_argument("--camera", help="camera index or (Linux) part of its name; overrides config")
    p.add_argument("--list-cameras", action="store_true", help="list working cameras and exit")
    p.add_argument("--no-preview", action="store_true", help="run without the preview window")
    args = p.parse_args()

    cfg = config.load(args.config, args.profile)
    if args.camera is not None:
        if args.camera.isdigit():
            cfg["camera"]["index"], cfg["camera"]["name"] = int(args.camera), ""
        else:
            cfg["camera"]["name"] = args.camera
    if args.list_cameras:
        _print_cameras(cfg)
        return
    if args.no_preview:
        cfg["preview"]["enabled"] = False

    from . import app  # imports mediapipe; keep --help / --list-cameras fast

    app.run(cfg, args.profile)


if __name__ == "__main__":
    main()
