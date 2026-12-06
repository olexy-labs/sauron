# sauron

Webcam head **and eye** tracking for sim games (ETS2, ATS, FS25) based on
[MediaPipe Face Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker).
It sends a 6DOF pose to [OpenTrack](https://github.com/opentrack/opentrack), which hands
it to the game as TrackIR.

```
webcam -> sauron (MediaPipe: head pose + iris) -> UDP :4242 -> OpenTrack -> game (TrackIR)
```

**Eye tracking = gaze-assisted look.** Games only accept head pose, so your eyes add extra
yaw/pitch on top of your head: glance at the mirror with a small head turn, and the camera
swings the whole way while you keep looking at the monitor.

## Run

Requires [uv](https://docs.astral.sh/uv/). Nothing else: uv fetches Python and dependencies, and the
face model (~4 MB) downloads on the first run.

```sh
uv run sauron --profile ets2     # or: --profile fs25, or no profile for the defaults
```

When it starts, **look at the center of the screen for ~1 s**: this calibrates the gaze center.

### Choosing a camera

```sh
uv run sauron --list-cameras            # working cameras: index, resolution, measured fps, name
uv run sauron --camera 2                # by index
uv run sauron --camera "C920"           # by part of the name (Linux)
```

Or set `camera.index` / `camera.name` in `config.toml`. You can also set it per profile, e.g.
`[profiles.ets2] camera = { name = "C920" }`. A name keeps working when USB cameras get re-plugged
in a different order and their `/dev/videoN` numbers change. Pick the camera with the highest measured fps:
anything under ~25 fps feels laggy.

Preview window keys: `c` recalibrate gaze · `g` gaze on/off · `space` pause sending · `q` quit.
Other options: `--camera 1`, `--no-preview`, `--config path/to/config.toml`.

## Config

Everything is in [`config.toml`](config.toml). The top-level sections are the defaults;
`[profiles.ets2]` / `[profiles.fs25]` override only what differs per game. To add a game,
add a `[profiles.<name>]` section.

Settings you'll most likely tune:

| key | what it does |
|---|---|
| `gaze.yaw_max_deg` | extra camera yaw at a full sideways glance |
| `gaze.deadzone` | how far your eyes can move before the gaze kicks in (no "swimming" while reading the HUD) |
| `gaze.range_yaw` | how far *your* eyes move to reach a full glance; raise it if gaze feels too twitchy |
| `filter.*` | smoothing; lower `min_cutoff` = steadier but laggier |
| `head.invert.*`, `gaze.invert_*` | axis direction |

**Check the direction once:** in the preview, turn your head left, then glance left. `head yaw` and
the gaze contribution must have the same sign. If they don't, flip `gaze.invert_yaw`. If the whole camera moves
the wrong way in the game, invert in OpenTrack instead.

## OpenTrack setup

1. **Input:** `UDP over network`, port `4242`.
2. **Output:**
   - Windows: `freetrack 2.0 Enhanced` (it installs the TrackIR/NPClient interface).
   - Linux: run the game through Proton (FS25 is Windows-only, and native Linux ETS2 has no TrackIR support),
     and set output to `Wine -- Windows layer for Unix`, pointing it at the game's Proton/Wine prefix.
3. **Filter:** `none`, or `Accela` with low smoothing (sauron already filters, so don't filter twice).
4. **Mapping:** start close to 1:1 for yaw; the gaze already amplifies it. Keep the curves gentle.
5. Bind a **Center** hotkey in OpenTrack. That's how you recenter while the game has focus.
6. Make one OpenTrack profile per game (e.g. `ets2.ini`, `fs25.ini`) to go with the sauron profile.

In-game: ETS2 → Options → Controls → enable TrackIR. FS25 → Settings → enable head tracking.

## Tips

- Light your face from the front. Webcam iris tracking falls apart in a dark room or with strong backlight.
- Put the camera centered above or below the monitor, at roughly eye height.
- Glasses with reflections hurt gaze. Head tracking still works, so set `gaze.enabled = false` if needed.
