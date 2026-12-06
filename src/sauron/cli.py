from __future__ import annotations

import argparse
from pathlib import Path

from . import app, config


def main() -> None:
    p = argparse.ArgumentParser(prog="sauron", description="Webcam head + eye tracking for OpenTrack.")
    p.add_argument("-p", "--profile", help="game profile from config.toml, e.g. ets2 or fs25")
    p.add_argument("-c", "--config", type=Path, default=Path("config.toml"), help="config file (default: ./config.toml)")
    p.add_argument("--camera", type=int, help="override camera index")
    p.add_argument("--no-preview", action="store_true", help="run without the preview window")
    args = p.parse_args()

    cfg = config.load(args.config, args.profile)
    if args.camera is not None:
        cfg["camera"]["index"] = args.camera
    if args.no_preview:
        cfg["preview"]["enabled"] = False
    app.run(cfg, args.profile)


if __name__ == "__main__":
    main()
