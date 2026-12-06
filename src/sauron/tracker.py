"""MediaPipe Face Landmarker -> head pose (6DOF) + raw eye gaze."""

from __future__ import annotations

import math
import os
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"
)

# Landmark indices (MediaPipe face mesh, 478 points with iris).
# Each eye is ordered image-left -> image-right so both eyes share one convention.
RIGHT_EYE = {"a": 33, "b": 133, "top": 159, "bottom": 145, "iris": 468}
LEFT_EYE = {"a": 362, "b": 263, "top": 386, "bottom": 374, "iris": 473}


def _cache_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / "sauron"


def ensure_model() -> Path:
    path = _cache_dir() / "face_landmarker.task"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        print(f"Downloading face model to {path} ...", flush=True)
        tmp = path.with_suffix(".part")
        urllib.request.urlretrieve(MODEL_URL, tmp)
        tmp.replace(path)
    return path


@dataclass
class Observation:
    # Head: cm and degrees. yaw + = turning to your left, pitch + = looking down.
    x: float
    y: float
    z: float
    yaw: float
    pitch: float
    roll: float
    # Gaze: iris offset from eye center, normalized by eye width.
    # h + = looking to your left (image right), v + = looking down.
    gaze_h: float
    gaze_v: float
    openness: float  # lid gap / eye width, ~0.25-0.35 open, <0.15 closed
    points: np.ndarray  # (478, 2) pixel coords, for the preview overlay


def _matrix_to_pose(m: np.ndarray) -> tuple[float, ...]:
    r = m[:3, :3]
    # R = Ry(yaw) @ Rx(pitch) @ Rz(roll)
    yaw = math.degrees(math.atan2(r[0, 2], r[2, 2]))
    pitch = math.degrees(math.asin(max(-1.0, min(1.0, -r[1, 2]))))
    roll = math.degrees(math.atan2(r[1, 0], r[1, 1]))
    x, y, z = (float(v) for v in m[:3, 3])
    return x, y, z, yaw, pitch, roll


def _eye(points: np.ndarray, idx: dict[str, int]) -> tuple[float, float, float]:
    a, b = points[idx["a"]], points[idx["b"]]
    axis = b - a
    width2 = float(axis @ axis)
    if width2 < 1e-6:
        return 0.0, 0.0, 0.0
    normal = np.array([-axis[1], axis[0]])  # points "down" in image space
    rel = points[idx["iris"]] - (a + b) / 2
    h = float(rel @ axis) / width2
    v = float(rel @ normal) / width2
    openness = float(np.linalg.norm(points[idx["top"]] - points[idx["bottom"]])) / math.sqrt(width2)
    return h, v, openness


class FaceTracker:
    def __init__(self) -> None:
        options = vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(ensure_model())),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            output_facial_transformation_matrixes=True,
            output_face_blendshapes=False,
        )
        self._landmarker = vision.FaceLandmarker.create_from_options(options)
        self._last_ts = -1

    def process(self, frame_bgr: np.ndarray, t_ms: int) -> Observation | None:
        t_ms = max(t_ms, self._last_ts + 1)  # MediaPipe needs strictly increasing timestamps
        self._last_ts = t_ms
        rgb = np.ascontiguousarray(frame_bgr[:, :, ::-1])
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect_for_video(image, t_ms)
        if not result.face_landmarks or not result.facial_transformation_matrixes:
            return None

        h_px, w_px = frame_bgr.shape[:2]
        pts = np.array([(lm.x * w_px, lm.y * h_px) for lm in result.face_landmarks[0]], dtype=np.float64)
        pose = _matrix_to_pose(np.asarray(result.facial_transformation_matrixes[0]))

        rh, rv, ro = _eye(pts, RIGHT_EYE)
        lh, lv, lo = _eye(pts, LEFT_EYE)
        return Observation(*pose, gaze_h=(rh + lh) / 2, gaze_v=(rv + lv) / 2, openness=(ro + lo) / 2, points=pts)

    def close(self) -> None:
        self._landmarker.close()
