"""Main loop: camera -> tracker -> filters + gaze fusion -> OpenTrack."""

from __future__ import annotations

import statistics
import sys
import time
from typing import Any

import cv2

from .filters import OneEuro
from .opentrack import OpenTrackSender
from .tracker import LEFT_EYE, RIGHT_EYE, FaceTracker

AXES = ("x", "y", "z", "yaw", "pitch", "roll")
FACE_LOST_RESET_S = 0.5


def open_camera(cfg: dict[str, Any]) -> cv2.VideoCapture:
    backend = cv2.CAP_V4L2 if sys.platform.startswith("linux") else cv2.CAP_ANY
    cap = cv2.VideoCapture(cfg["index"], backend)
    if cfg.get("mjpg", True):
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg["width"])
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg["height"])
    cap.set(cv2.CAP_PROP_FPS, cfg["fps"])
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # always process the newest frame
    return cap


def _shape(n: float, deadzone: float) -> float:
    """Clamp to [-1, 1] and remove a center deadzone, keeping the output continuous."""
    n = max(-1.0, min(1.0, n))
    mag = max(0.0, abs(n) - deadzone) / (1.0 - deadzone) if deadzone < 1 else 0.0
    return mag if n >= 0 else -mag


class GazeFusion:
    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.enabled = bool(cfg["enabled"])
        self.center: tuple[float, float] | None = None
        self._samples: list[tuple[float, float]] = []
        self._last = (0.0, 0.0)

    def recalibrate(self) -> None:
        self.center = None
        self._samples.clear()
        self._last = (0.0, 0.0)

    @property
    def calibrating(self) -> bool:
        return self.center is None

    def update(self, h: float, v: float, openness: float) -> tuple[float, float]:
        """Returns (yaw_deg, pitch_deg) to add to the head pose."""
        c = self.cfg
        if openness < c["blink_threshold"]:
            return self._last  # blink / squint: hold
        if self.center is None:
            self._samples.append((h, v))
            if len(self._samples) >= c["calibration_frames"]:
                self.center = (
                    statistics.median(s[0] for s in self._samples),
                    statistics.median(s[1] for s in self._samples),
                )
            return (0.0, 0.0)
        if not self.enabled:
            self._last = (0.0, 0.0)
            return self._last
        nh = _shape((h - self.center[0]) / c["range_yaw"], c["deadzone"])
        nv = _shape((v - self.center[1]) / c["range_pitch"], c["deadzone"])
        yaw = nh * c["yaw_max_deg"] * (-1 if c["invert_yaw"] else 1)
        pitch = nv * c["pitch_max_deg"] * (-1 if c["invert_pitch"] else 1)
        self._last = (yaw, pitch)
        return self._last


def _draw(frame, obs, out, gaze: GazeFusion, fps: float, sending: bool) -> None:
    if obs is not None:
        for eye in (RIGHT_EYE, LEFT_EYE):
            for key in ("a", "b", "top", "bottom"):
                p = obs.points[eye[key]]
                cv2.circle(frame, (int(p[0]), int(p[1])), 2, (0, 200, 255), -1)
            p = obs.points[eye["iris"]]
            cv2.circle(frame, (int(p[0]), int(p[1])), 3, (0, 255, 0), -1)
    lines = [f"{fps:5.1f} fps   {'SENDING' if sending else 'PAUSED'}"]
    if obs is None:
        lines.append("no face")
    else:
        lines.append(f"head yaw {obs.yaw:+6.1f} pitch {obs.pitch:+6.1f} roll {obs.roll:+6.1f}")
        lines.append(f"pos  x {obs.x:+6.1f} y {obs.y:+6.1f} z {obs.z:+6.1f} cm")
        if gaze.calibrating:
            lines.append("GAZE: look at screen center... calibrating")
        else:
            state = "on" if gaze.enabled else "off"
            lines.append(f"gaze [{state}] h {obs.gaze_h:+.3f} v {obs.gaze_v:+.3f} open {obs.openness:.2f}")
        if out is not None:
            lines.append(f"-> yaw {out[3]:+6.1f} pitch {out[4]:+6.1f}")
    lines.append("q quit  c recalibrate gaze  g gaze on/off  space pause")
    for i, text in enumerate(lines):
        y = 22 + i * 22
        cv2.putText(frame, text, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(frame, text, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)


def run(cfg: dict[str, Any], profile: str | None) -> None:
    fcfg = cfg["filter"]
    head_filters = {a: OneEuro(fcfg["head_min_cutoff"], fcfg["head_beta"]) for a in AXES}
    gaze_filters = [OneEuro(fcfg["gaze_min_cutoff"], fcfg["gaze_beta"]) for _ in range(2)]
    inv = {a: -1.0 if cfg["head"]["invert"].get(a, False) else 1.0 for a in AXES}
    head_on = bool(cfg["head"]["enabled"])

    gaze = GazeFusion(cfg["gaze"])
    sender = OpenTrackSender(cfg["opentrack"]["host"], cfg["opentrack"]["port"])
    tracker = FaceTracker()
    cap = open_camera(cfg["camera"])
    show = bool(cfg["preview"]["enabled"])

    print(
        f"sauron: profile={profile or 'default'} -> OpenTrack udp://"
        f"{cfg['opentrack']['host']}:{cfg['opentrack']['port']}  (Ctrl+C to quit)",
        flush=True,
    )

    sending = True
    last_face = 0.0
    fps, fps_t, fps_n = 0.0, time.monotonic(), 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("camera read failed, reopening...", flush=True)
                cap.release()
                time.sleep(1.0)
                cap = open_camera(cfg["camera"])
                continue

            now = time.monotonic()
            obs = tracker.process(frame, int(now * 1000))
            out = None
            if obs is not None:
                if now - last_face > FACE_LOST_RESET_S:
                    for f in (*head_filters.values(), *gaze_filters):
                        f.reset()
                last_face = now

                g_yaw, g_pitch = gaze.update(obs.gaze_h, obs.gaze_v, obs.openness)
                g_yaw = gaze_filters[0](g_yaw, now)
                g_pitch = gaze_filters[1](g_pitch, now)

                raw = {a: getattr(obs, a) if head_on else 0.0 for a in AXES}
                h = {a: head_filters[a](raw[a], now) * inv[a] for a in AXES}
                out = (h["x"], h["y"], h["z"], h["yaw"] + g_yaw, h["pitch"] + g_pitch, h["roll"])
                if sending:
                    sender.send(*out)
            # Face lost: send nothing, OpenTrack holds the last pose.

            fps_n += 1
            if now - fps_t >= 1.0:
                fps, fps_t, fps_n = fps_n / (now - fps_t), now, 0

            if show:
                _draw(frame, obs, out, gaze, fps, sending)
                cv2.imshow("sauron", frame)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break
                if key == ord("c"):
                    gaze.recalibrate()
                elif key == ord("g"):
                    gaze.enabled = not gaze.enabled
                elif key == ord(" "):
                    sending = not sending
    except KeyboardInterrupt:
        pass
    finally:
        cap.release()
        tracker.close()
        sender.close()
        if show:
            cv2.destroyAllWindows()
