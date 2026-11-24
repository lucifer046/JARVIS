# Kayra hand-gesture control — archived verbatim for Jarvis

> **Integrated 2026-11-21 (v1.27, D153)** as `jarvis/services/gesture/` — see
> [docs/subsystems/gesture.md](../../docs/subsystems/gesture.md). This folder stays unchanged: Jarvis runs the tests
> in `tests/` against its copy and copies `models/hand_landmarker.task` from here (`python setup.py --gesture`).

Copied **unmodified** from `~/Documents/project-kayra` on 2026-11-12 so it can be re-integrated into Jarvis later without re-deriving anything. Nothing in here is imported by Jarvis until you decide to enable gestures (BLUEPRINT milestone M6). Do not edit these files in place; copy them into `jarvis/src/jarvis/...` when integrating and adapt there.

## What is here
```
kayra-gesture/
├─ src/kayra/input/gesture/     the whole package (3,837 lines): camera, detector, features, filters,
│                               state_machine, pointer, controller, config, __init__, __main__
├─ tests/                       test_gesture_state.py, test_gesture_control.py, test_camera_runtime.py, test_gesture_live.py (needs a human + camera)
├─ docs/GESTURE.md              Kayra's design notes (every gotcha and the bug that taught it) — read BEFORE changing anything
├─ models/hand_landmarker.task  MediaPipe Tasks hand model (7.8 MB; re-downloadable, kept so integration is offline)
└─ dependencies/src/kayra/      the few Kayra modules the package imports (originals, for reference/standalone runs)
   ├─ platforms/{__init__,linux,hyprland,detect,fallback,windows}.py   ← pointer backend: LinuxInjector = Hyprland IPC movement + uinput buttons/wheel
   ├─ core/{logbus,config,paths,runtime_state}.py
   └─ utils/{console,text,timing,__init__}.py
```
Sanity check done: with `src/` and `dependencies/src/` on `PYTHONPATH`, the pure-Python modules (`state_machine`, `filters`, `config`) import without OpenCV/MediaPipe. Camera/detector need `opencv-python` and `mediapipe`. Not run against a camera here.

## Pipeline (from GESTURE.md)
`camera → preprocess → detect → features → stabilise → FSM → arbitrate → pointer`, preview pulled from the same frame (no second capture). One `VideoCapture`, one thread, single-frame mailbox; One Euro filter + dead-zone + outlier gate + speed ceiling; hysteresis gates; one action per frame; pointer is the only code touching the desktop. Gesture runs on its own threads, **emits state only, writes nothing** — camera activity can never pause the microphone or move the assistant state machine. Off by default.

## Python dependencies (from Kayra `requirements.txt`)
`numpy>=1.26`, `opencv-python>=4.9`, `mediapipe>=0.10.14,<1.0` (**every mediapipe 1.x SIGKILLed during HandLandmarker construction on the reference machine; ≥0.10.30 removed `mp.solutions`, so `detector.py` has a Tasks-API adapter `_TasksHands`**), `evdev>=1.7` (Linux uinput clicks/scroll), `psutil`.
System: `/dev/uinput` access (udev rule — see Kayra `LINUX_AUTOMATION.md` "Clicks need /dev/uinput"; Jarvis's ops.md installs the same rule), Hyprland IPC for pointer movement (Lua dispatch, 0.55+: `movecursor` once silently broke).

## The integration surface (everything the package expects from its host)
| Imports | Where used | What Jarvis must provide |
|---|---|---|
| `kayra.core.logbus` (`Subsystem`, `debug/info/warning/error/success`) | camera, detector, pointer, controller, `__main__` | Jarvis's `core/logbus` with a `GESTURE` subsystem constant |
| `kayra.core.config` (`env`, `env_int`, `env_float`, `env_bool`, `load_environment`) | `config.py`, `__main__` | Jarvis's config accessor. Kayra reads `GESTURE_*` env vars (≈45, e.g. `GESTURE_ENABLED`, `_SENSITIVITY`, `_SMOOTHING`, `_CLICK_*`, `_SCROLL_*`, `_CAMERA_*`, `_GPU`, `_DIAGNOSTICS`); map them to `[gesture]` in `config.toml` (blank = unset) |
| `kayra.core.paths.model_path(HAND_MODEL_FILE)` | `detector.py` | `~/.jarvis/models/hand_landmarker.task` (data-and-persistence.md) |
| `kayra.core.runtime_state.get_runtime_state().emit("gesture_state", **status)` | `controller.py` | Jarvis's runtime event bus → UI feed (`jarvis.sock`) |
| `kayra.platforms.pointer_injector()` → `LinuxInjector` (`move`, `click(down, up)`, `scroll`) | `pointer.py` | Jarvis's `platforms/linux` + `hyprland` (copy `LinuxInjector` and the Lua-dispatch wrapper) |
| `kayra.platforms.windows` | `pointer.py` (Win32 injector alias) | not needed on Linux; drop the alias when integrating (Windows later) |
| `kayra.utils` (`print_*`) | `__main__`, tests | console helpers for the standalone runner only |
Rename plan when integrating: package `kayra.input.gesture` → `jarvis.services.gesture` (localbrain.md puts gesture under services/), `Subsystem`/env prefix `KAYRA_`→`JARVIS_`.

## How Jarvis will use it (decided)
- **Opt-in only.** Voice "turn on hand gesture control / camera on/off" are control words in the local control layer (T0) — they never reach the classifier (Kayra rule). Config `gesture.enabled=false` by default; UI toggle on Home/Settings.
- Own threads, own two switches (camera, control), never touches voice state.
- Needs `/dev/uinput` for clicks; without it the pointer still moves and Jarvis says clicks are unavailable once.
- Safety: pointer clicks are not routed through the action policy (30 Hz path), so gesture is off during confirmations and while screen sharing unless enabled (new rule), and the overlay shows when the camera is on (privacy indicator).
- Test: `usertests/11_services/gesture` (preview with landmarks, fps, dry-run pointer) reuses `RecordingInjector` from `pointer.py`.
- Run Kayra's four tests unchanged first after copying, to prove the integration before changing anything.

## First integration checklist (when you decide to do it)
1. Copy package into `Jarvis/jarvis/services/gesture/`; replace the six host imports above with Jarvis equivalents (no code changes inside the filters/FSM/features).
2. Add `gesture` extra to Jarvis's dependency groups (`opencv-python`, `mediapipe<1.0`, `evdev`); download the model to the data dir.
3. Port the four tests; run `test_gesture_state` and `test_gesture_control` (no camera), then `test_gesture_live` by hand.
4. Wire control words and the UI toggle; add the camera indicator; add `[gesture]` config section; add the usertest.
