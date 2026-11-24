# Gesture accuracy upgrade — camera input, palm centre, 3-D pinch (D164)

| | |
|---|---|
| **Date** | 2026-11-24 |
| **Milestone** | M6 (not numbered: built before v1.28, so the later steps keep their numbers) |
| **Status** | done: steps 1-3 built, tested and tuned on your recorded hand; step 4 (optional GPU model) not recommended now |
| **Plan** | [gesture-accuracy.md](../../docs/planning/gesture-accuracy.md), [BUILD-ORDER.md](../../docs/overview/BUILD-ORDER.md) → "Before v1.28" |

## Summary
The camera asks for MJPG at 640x480 (1280x720 was tried and measured: double the CPU, so it is only a setting), the
pointer follows the palm's centre (the mean of the wrist and the four
knuckles), clicks are measured in 3-D so a hand turned sideways no longer clicks by itself, and a hand leaving the
picture can't click. The glide was re-tuned on your own recorded hand together with the simulated hands: on your
recording a still hand jitters 26 % less and a slow pan is 34 % smoother than with D154, for 4 ms more lag. The planned
Kalman filter was built, tuned on both and removed: it lost. The plan's 2x target isn't reached, because your real
jitter is mostly the whole hand moving, which no filter or averaging can tell from a real move.

## What was built
- **Camera input** (`services/gesture/host.py`, `camera.py`): the pixel format is asked for before the size
  (`camera_fourcc`, Jarvis default MJPG in `host.JARVIS_DEFAULTS`; this webcam's YUYV gives 720p at only 5 fps).
  1280x720 was the default for a day's testing and is now only a setting: live it cost 58 % of one core against 30 %
  at 640x480, same frame rate, the hand seen as often. Optional `exposure` (e.g. 150 = 15 ms): set with `v4l2-ctl`
  when gestures go on, auto exposure given back when they go off; default `auto` changes nothing. MediaPipe's pip
  build uses one full hand model, so `model_complexity` no longer matters.
- **Palm centre** (`features.py palm_centre`, `HandFeatures.palm`): the least-squares rigid fit of the palm puts its
  centre at the mean of its rigid points, so that mean is what the glide follows (`aim = palm`; `anchor` = D154's).
- **Kalman filter** (tried, removed): a constant-velocity filter, tuned with a grid search on the simulated hands and
  then on your recording + the simulated hands together. Best combined: worse than One Euro (it jittered over 3 px on
  simulated hands whenever it was quick enough on your pan). Deleted, with its settings and test.
- **Tuned on your hand:** two recordings (`still`, `pan`; 80 and 119 frames at 19.8 fps), using only their steady
  parts (your "still" hand drifted for its first 2.4 s; the pan ended by lowering the hand). New glide defaults:
  `smooth_cutoff` 0.9, `band_px` 5, `spring_hz` 12 (were 0.7, 2.5, 18).
- **No clicks at the picture's edge** (`motion.py Glide.can_click`, asked in `controller.py` before a click fires):
  your pan recording clicked left and right while you lowered the hand out of the picture (the fingers curled to a
  pinch distance of 0.11). A palm outside the pointer's box plus 3 % of the frame can't click.
- **3-D pinch** (`detector.py` keeps MediaPipe's world landmarks; `features.py _pinches_3d`): pinch and spread
  distances in 3-D divided by the 3-D palm length; `pinch_3d = false` goes back to 2-D.
- **Measuring your hand:** `usertests/gesture.py --live N --record NAME` saves each frame's palm centre, D154 anchor,
  pinch and scale (no picture) to `~/.jarvis/data/gesture-recordings/NAME.jsonl` and prints the CPU use;
  `usertests/gesture_bench.py --recording FILE` replays a still or slow-pan recording through D154's and today's glide
  (raw jitter, pointer jitter and moves a second, or pan wobble). The benchmark table: Kayra, Glide D154, Glide D164.
  `--live` prints the CPU use once the camera is running (start-up not counted).

## Files added or changed
| File | Lines | What it does |
|---|---|---|
| `jarvis/services/gesture/host.py` | 356 | Jarvis's camera defaults, exposure set / restore |
| `jarvis/services/gesture/camera.py` | 471 | asks for MJPG before the size |
| `jarvis/services/gesture/features.py` | 460 | palm centre, 3-D pinch |
| `jarvis/services/gesture/detector.py` | 388 | world landmarks handed on; `pinch_3d` switch |
| `jarvis/services/gesture/motion.py` | 389 | `aim`, tuned defaults, `can_click` |
| `jarvis/services/gesture/controller.py` | 597 | asks `can_click` before a click (597 lines: at the limit; split before it grows) |
| `usertests/gesture.py`, `usertests/gesture_bench.py` | | `--record`, CPU %; four motions, `--tune-kalman`, `--recording` |
| `tests/test_gesture.py` | | 9 new tests |
| docs | | D164, gesture.md, gesture-accuracy.md, BUILD-ORDER, README |

## Decisions made
- D164 (see decisions.md). Kayra's files keep their own defaults; Jarvis's live in host.py.

## Tests
| Check | Command | Result |
|---|---|---|
| Automated | `uv run pytest` | 1046 passed, 1 skipped |
| Lint | `uv run ruff check .` | clean |
| Kayra's suites | `tests/test_gesture.py` (state machine + camera runtime, unchanged) | pass |
| Benchmark (simulated) | `python usertests/gesture_bench.py` | score Kayra 106, Glide D154 44.2, Glide D164 44.5: rest jitter 0.58 -> 0.42 px, still-hand events 3.4 -> 1.4 /s, pan wobble 0.73 -> 0.60; settling after a flick 0.14 -> 0.20 s, overshoot 2.1 -> 2.5 px |
| Your recorded hand | replay of the steady parts of `still` and `pan` | D154 -> D164: rest jitter 2.05 -> 1.52 px, pan wobble 0.70 -> 0.46, lag 89 -> 93 ms |
| Kalman (tried) | grid searches, simulated and combined | best combined score worse than One Euro: removed |
| Detection cost | MediaPipe on synthetic 640x480 vs 1280x720 frames | 9.2 vs 9.4 ms; JPEG decode 2.1 vs 6.3 ms (noise picture, worst case) |
| CPU, live 10 s | `python usertests/gesture.py --live 10` at 1280x720, then at 640x480 | 58 % vs 30 % of one core; 19.8 fps both; hand seen 193/199 vs 198/199 |
| Live run by you | `python usertests/gesture.py --live 4 --record still`, `--live 6 --record pan` | camera 1280x720 at 19.8 fps (night, auto exposure); detection 7.8-8.1 ms; hand seen in every frame; 2 false clicks while lowering the hand (now blocked) |

## Timings and resources
- Live: detection 7.8-8.1 ms a frame at 1280x720; the camera gave 19.8 fps (auto exposure in a dim room at night).
- CPU: the first live runs printed 76-82 % of one core, but that counted MediaPipe's start-up inside a 4-6 s run (and
  printed "ms" for a percentage). Fixed: `--live` now measures only while running. **Measured 2026-11-24 (10 s,
  1280x720, 19.8 fps): 58 % of one core**, over the ~25 % budget; detection 8.1 ms a frame; hand seen in 193 of 199
  frames. **At 640x480 (same 10 s): 30 % of one core**, 19.8 fps, detection 8.7 ms, hand seen in 198 of 199 frames.
  The default went back to 640x480.
- Palm centre, 3-D pinch, edge check: a few microseconds a frame.

## Fixed in this step
- (found by the owner's first live run, 2026-11-24) `usertests/gesture.py --live` said "hand_landmarker.task is missing": the usertest runs in a throw-away Jarvis folder with no models. It now links your real `~/.jarvis/models` in (`use_real_models`, test `test_the_usertest_sees_your_real_hand_model`).

## Fixes to earlier steps
- None.

## Known issues (not fixed yet)
- The 2x less jitter target is not reached (-26 % on your hand): what is left is mostly the whole hand moving. A GPU
  hand model (step 4) would sharpen each frame's landmarks, not this, so it is not recommended now.
- At night the camera runs at ~20 fps (auto exposure). `exposure = 150` in `[gesture]` should give 30 fps with a darker
  picture; not tried yet.
- CPU while running is 30 % of one core at 640x480, a little over the ~25 % budget; most of it is MediaPipe itself.
- The glide was tuned on recordings made at 1280x720; at 640x480 each frame's landmarks may jitter slightly more. A
  new recording at 640x480 (`--live 10 --record still`) would confirm the numbers.
- The tuning used ~1.6 s of still hand and ~2 s of steady pan: a longer recording (`--live 10 --record still`) would
  make the numbers surer.

## Later fixes
- (none yet)
