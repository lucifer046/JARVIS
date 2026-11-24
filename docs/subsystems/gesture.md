# Hand gestures (v1.27, D153)

Kayra's camera gesture control, taken into Jarvis. Off by default; the camera is never on unless you turn it on.

## Use
- Once: `python setup.py --gesture` installs OpenCV + MediaPipe (the optional `gesture` extra, ~150 MB) and copies the
  hand model to `~/.jarvis/models/hand_landmarker.task`.
- "turn on hand gestures" / "gestures off" (control words, never sent to a model). Not "camera on / off": in a call
  those mean your video. The companion panel's **Gestures** button does the same.
- Point to move the pointer, pinch (thumb + index) to click, thumb + middle for a right click, two fingers moving up
  or down to scroll, a fist held for half a second to pause (open the hand to go on).
- `gesture.enabled = true` in config.toml starts it with Jarvis.

## How it is built
```
jarvis/services/gesture/
  host.py           the ONLY Jarvis file: Kayra's six host imports (log, settings, model path, events, pointer)
                    and Jarvis's switch (switch, hold, camera_on)
  camera.py  detector.py  features.py  filters.py  state_machine.py  controller.py  pointer.py  config.py
  states.py         the state names, labels and GestureDecision, moved out of state_machine.py and controller.py
                    only for the 600-line limit (imported back, so every old name still works)
```
Pipeline (Kayra's; the cursor part is Jarvis's glide since D154, below): camera → detect (MediaPipe Tasks HandLandmarker, CPU, ~9 ms a frame here) → features →
One Euro filter + dead-zone + outlier gate → hysteresis FSM → one action per frame → pointer. One thread while the
camera is on; it never touches voice state; it only emits `gesture_state`, which Jarvis publishes as `gesture`.

The pointer is Hyprland's `move_cursor` (absolute layout pixels, half pixels on a 2x screen) and Jarvis's own uinput
mouse for clicks and the wheel (`hands/keymouse.py`, standard library: no evdev). The hand's area is the box around
**every monitor** as Hyprland lays them out (D162; it was the monitor focused when gestures started); a point in an
empty corner between monitors of different sizes goes to the nearest monitor. The layout is read when gestures turn
on: after plugging in a monitor, turn gestures off and on. Switches: the voice words, the companion panel's
Gestures button, and the web UI's hand button on the left rail (all the `switch` command).

## The cursor's motion: Glide (D154)
Kayra's stabiliser moved the pointer 30 times a second from the fingertip; the owner saw it wobble. `motion.py`
(Jarvis's own file) replaces it, unless `motion = "kayra"`:

```
palm anchor (knuckles + wrist) -> outlier gate -> 2-D One Euro on capture times -> the screen point
-> soft dead-zone (shrinks while the hand clearly moves) -> target + velocity
glide thread, at the monitor's refresh rate: critically damped spring tracking the target and its velocity
```
- **Still when still:** the palm is ~2x steadier than the fingertip, and the band absorbs what is left (0.6 px).
- **Smooth when moving:** 120 even pointer updates a second instead of 30 steps; the spring never overshoots, adds
  no lag on a steady move, and settles in ~0.15–0.3 s.
- **Clicks land where you aim:** pinching moves the fingertip, not the palm (and Kayra's freeze during a pinch
  still applies).
- Measured on `python usertests/gesture_bench.py` (simulated hands; table in D154 and motion.py's docstring).
  `--tune` re-runs the search.
- **Relative mode** (`pointer_mode = "relative"`): like a trackpad. Slow hand = precise, fast hand = far; make a fist
  (pause), move the hand back, open it, to "lift" the finger.

Glide settings, in `[gesture]`: `motion` (glide | kayra), `pointer_mode` (absolute | relative), `smooth_cutoff`
(0.9 Hz since D164: lower = calmer, slower), `smooth_beta` (8), `band_px` (5), `spring_hz` (12: lower = silkier,
higher = snappier), `refresh_hz` (0 = the monitor's), `slow_gain` / `fast_gain` (relative mode: 0.45 / 1.6).

## The accuracy upgrade (D164, 2026-11-24; plan: [gesture-accuracy.md](../planning/gesture-accuracy.md))
- **Camera:** 640x480 (Kayra's size) in MJPG. 1280x720 was tried and measured live: 58 % of one core against 30 % at
  640x480, with the same frame rate (19.8 fps at night) and the hand seen as often, so it is not the default; set
  `camera_width = 1280` and `camera_height = 720` to use it (MJPG gives it 30 fps on this webcam). An optional fixed
  exposure (`exposure` = 100 microsecond steps, e.g. 150) is set through `v4l2-ctl` while gestures are on and given
  back when they go off; default `auto` (no change). MediaPipe's current pip build (Tasks API) has one full hand
  model, so `model_complexity` changes nothing any more.
- **Palm centre:** the pointer follows the mean of the wrist and the four knuckles (`features.palm_centre`). A
  least-squares rigid fit of the palm puts its centre exactly there, so no SVD is needed; independent per-point noise
  shrinks by sqrt(5) instead of 1/0.6. Simulated hands: rest jitter 0.58 -> 0.50 px, still-hand pointer events 3.4 ->
  2.3 a second, the rest unchanged. Whole-hand shake isn't helped by any averaging, so the real gain shows only on
  your recordings.
- **Tuned on your hand** (2026-11-24, `usertests/gesture.py --record still / pan`): the glide's numbers were tuned on
  your recorded hand and the simulated hands together: `smooth_cutoff` 0.7 -> 0.9, `band_px` 2.5 -> 5, `spring_hz`
  18 -> 12. On your recording against D154: rest jitter 2.05 -> 1.52 px (-26 %), pan wobble 0.70 -> 0.46 (-34 %), lag
  89 -> 93 ms. Simulated hands: rest jitter 0.58 -> 0.42 px, still-hand pointer events 3.4 -> 1.4 a second, a little
  more settling after a quick flick (0.14 -> 0.20 s). The plan's 2x target is not reached: your real jitter is
  mostly the whole hand moving together, which no averaging removes.
- **Kalman filter: tried and removed.** Tuned on both, every setting either jittered badly on the simulated hands or
  lost to One Euro on the combined score: a fixed filter can't be calm at rest and quick on a move; One Euro adapts.
- **A hand leaving the picture never clicks:** on your pan recording, lowering the hand out of the picture curled the
  fingers into a pinch and clicked twice. A palm outside the pointer's box (plus 3 % of the frame) can't click now
  (`Glide.can_click`, asked by the controller).
- **What your live runs showed:** 19.8 frames a second at either size (at 3:30 am the auto exposure lengthens:
  try `exposure = 150` for 30); detection ~8-9 ms a frame; CPU while running 30 % of one core at 640x480.
- **3-D pinch:** the click distances come from MediaPipe's world landmarks (`pinch_3d`, on): turned 45 degrees, an
  open-ish hand's flat thumb-index distance shrinks by ~0.7 and could click by itself; in 3-D it doesn't change.
- **Your hand's numbers:** `python usertests/gesture.py --live 4 --record still` (hold still) and `--record pan`
  (move slowly sideways) save the hand's points (no picture) to `~/.jarvis/data/gesture-recordings/`;
  `python usertests/gesture_bench.py --recording <file>` replays them through every motion. `--live` also prints the
  CPU use (% of one core).
- Not built: the optional GPU hand model (step 4). It would make each frame's landmarks more precise, but your
  recording's noise is mostly the hand moving, so it is not recommended now.

## Settings
`[gesture]` in config.toml: `enabled`, `camera_index`, `during_share` (default false); D164's `camera_width` /
`camera_height` (640 / 480), `camera_fourcc` (MJPG), `exposure` (auto), `aim` (palm | anchor), `pinch_3d` (true);
and any of Kayra's ~45
GESTURE_* settings in lowercase without the prefix, e.g. `click_threshold`, `sensitivity`, `cursor_max_speed`,
`scroll_gain`, `diagnostics` (the full list and their ranges: `config.py`, `ENV_KEYS`). Blank or missing = Kayra's
default, clamped to Kayra's limits.

## Safety
The hand's clicks don't pass the safety gate (30 a second), so: nothing moves while Jarvis is asking you something
(`host.hold`, from the gate's confirm events) or while a screen share runs (unless `during_share`). The camera
indicator: "camera on" in the panel's status and a desktop notification when it turns on.

## Tests
- Kayra's `test_gesture_state.py` (174 checks) and `test_camera_runtime.py` (64) run **unchanged** from
  `archive/kayra-gesture/tests` against Jarvis's copy (module aliases; `tests/test_gesture.py` and
  `python usertests/gesture.py --kayra-tests`).
- Kayra's `test_gesture_control.py` imports Kayra's own app (`kayra.app`, `kayra.core.voice_control`), which Jarvis
  doesn't have; its Jarvis-relevant checks are in `tests/test_gesture.py`.
- `test_gesture_live.py` (a person + a camera) = `python usertests/gesture.py --live 15` (pointer recorded, not
  moved) or `--live 15 --move`.

## Design notes kept from Kayra's controller.py

These were the docstrings of `jarvis/services/gesture/controller.py` when it came from Kayra; they were moved here unchanged (v1.27, D153) so the file stays under 600 lines.

### controller.py

```
The single authoritative gesture-control runtime. One per process.

    camera ──▶ preprocess ──▶ detect ──▶ features ──▶ recogniser ──▶ arbitration ──▶ pointer
                 │
                 └──▶ preview (throttled, same frame, no second capture)

WHAT THIS OWNS
--------------
The camera, the detector, the recogniser, the pointer stabiliser, the pointer controller, the
processing thread, the preview buffer and the runtime state. Nothing else in the process
constructs any of them — `tests/test_gesture_control.py` walks the tree and asserts there is
exactly one `VideoCapture` call site and exactly one `solutions.hands` call site, both here
and in the two modules this owns.

TWO SWITCHES, NOT ONE
---------------------
    Camera:  ON / OFF        — the device
    Gesture: ON / OFF        — whether the device drives the mouse

They are separate because three of the four combinations are meaningful:

    camera ON,  gesture OFF   valid — the preview works, nothing touches the pointer
    camera ON,  gesture ON    valid — the feature, running
    camera OFF, gesture OFF   valid — nothing running, device released
    camera OFF, gesture ON    IMPOSSIBLE, and it is prevented rather than repaired

Enabling gesture control with the camera off starts the camera first and reports a single
outcome; if the camera fails, gesture control stays OFF and says why. Turning the camera off
while gesture control is on turns gesture control off too, in that order, because the
alternative is a gesture runtime waiting forever for frames that will not come.

ONE THREAD
----------
`kayra-gesture` runs whenever the camera is on. With gesture control off it does nothing but
republish a preview frame at the preview rate — a few hundred microseconds every 66ms. With
gesture control on it runs the full pipeline. One thread for both is what guarantees the
preview and the recogniser see the same frame and that there is never a second consumer
racing the mailbox.

IT NEVER TOUCHES VOICE STATE
----------------------------
No call here reaches `set_listening`, `set_sleeping`, the STT engine, the TTS engine or the
voice state machine, and `tests/test_gesture_control.py` asserts that by AST. Camera activity
must never be able to pause the microphone or repaint the orb; the two systems share only the
runtime event bus, in one direction, for notification.
```

### set_camera()

```
Turns the camera on or off. Returns `(ok, detail)`.

Turning it OFF stops gesture control first. The order matters: a gesture runtime whose
camera has been released spends its grace period, resets, and then polls an empty
mailbox forever — alive, doing nothing, and reporting ACTIVE. Stopping the consumer
before the producer means the runtime state is honest at every instant of the
transition.
```

### _loop()

```
The processing loop. Always on the NEWEST frame, never on a queued one.

There is no `sleep(frame_interval)` pacing here and that is deliberate. The loop blocks
on nothing and polls the mailbox; when no new frame has arrived it waits a short slice
and asks again. Pacing to a target rate would make the loop drift against the camera's
actual cadence, and the whole point of the mailbox is that the loop's rate does not
have to match anything.
```

### _maybe_publish_preview()

```
Converts the current frame to a display-ready RGB buffer, at the PREVIEW rate.

Throttled independently of the processing rate — 15 FPS by default against 30 FPS of
processing — because the preview is a reassurance, not an instrument. The conversion
and resize cost ~0.4ms at the preview size; doing it every processed frame would be
1.2% of the frame budget spent producing images nobody looks at between repaints.

SINGLE SLOT, OVERWRITTEN. The UI pulls the newest buffer on its own timer and stale
buffers are simply replaced. There is no signal carrying frames and no Qt queue to
grow, which is the whole of the "never let the UI queue grow" requirement — a pull
model cannot have a backlog.
```

### _publish()

```
Announces the current status on the runtime bus.

NOTIFICATION ONLY, AND IN ONE DIRECTION. Nothing here writes assistant state — not
`set_state`, not `set_listening`, not `set_sleeping`. The gesture runtime and the voice
runtime are independent systems that happen to share a process, and the moment camera
activity can move the voice state machine, "Listening paused" appears on screen because
somebody turned a camera on.
```
