"""Camera discovery and opening.

A camera can be chosen by index (/dev/videoN on Linux, 0..N on Windows) or by
name substring (Linux), which survives USB devices being re-plugged in a different order.
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2

IS_LINUX = sys.platform.startswith("linux")
MAX_PROBE = 10


@dataclass
class CameraInfo:
    index: int
    name: str
    width: int
    height: int
    fps: float


def _linux_names() -> dict[int, str]:
    """/dev/videoN -> device name, skipping secondary (metadata) nodes of the same device."""
    names = {}
    for d in Path("/sys/class/video4linux").glob("video*"):
        try:
            if (d / "index").read_text().strip() != "0":
                continue
            names[int(d.name[5:])] = (d / "name").read_text().strip()
        except (ValueError, OSError):
            pass
    return names


def open_camera(cfg: dict[str, Any], index: int) -> cv2.VideoCapture:
    backend = cv2.CAP_V4L2 if IS_LINUX else cv2.CAP_ANY
    cap = cv2.VideoCapture(index, backend)
    if cfg.get("mjpg", True):
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg["width"])
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg["height"])
    cap.set(cv2.CAP_PROP_FPS, cfg["fps"])
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # always process the newest frame
    return cap


def _probe(cfg: dict[str, Any], index: int, name: str, measure_frames: int) -> CameraInfo | None:
    cap = open_camera(cfg, index)
    try:
        if not cap.isOpened():
            return None
        ok, frame = cap.read()  # metadata-only nodes (e.g. /dev/video1) fail here
        if not ok or frame is None:
            return None
        t0 = time.monotonic()
        n = 0
        for _ in range(measure_frames):
            if cap.read()[0]:
                n += 1
        dt = time.monotonic() - t0
        h, w = frame.shape[:2]
        return CameraInfo(index, name, w, h, n / dt if dt > 0 else 0.0)
    finally:
        cap.release()


def list_cameras(cfg: dict[str, Any], measure_frames: int = 30) -> list[CameraInfo]:
    """Cameras that actually deliver frames, with the configured size/fps requested."""
    if IS_LINUX:
        candidates = sorted(_linux_names().items())
    else:
        candidates = [(i, f"camera {i}") for i in range(MAX_PROBE)]
    found = []
    for index, name in candidates:
        info = _probe(cfg, index, name, measure_frames)
        if info is not None:
            found.append(info)
    return found


def resolve(cfg: dict[str, Any]) -> int:
    """Pick the camera index: by `name` substring if set (Linux), else `index`."""
    name = str(cfg.get("name") or "").strip()
    if not name:
        return int(cfg["index"])
    if not IS_LINUX:
        raise SystemExit("camera.name works on Linux only; use camera.index (see --list-cameras)")
    matches = [i for i, n in sorted(_linux_names().items()) if name.lower() in n.lower()]
    for index in matches:  # first matching node that really gives frames (skips metadata nodes)
        cap = open_camera(cfg, index)
        ok = cap.isOpened() and cap.read()[0]
        cap.release()
        if ok:
            return index
    raise SystemExit(f"No working camera matching name '{name}'. Run: uv run sauron --list-cameras")
