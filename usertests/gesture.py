"""Hand gesture check (v1.27, D153): what gestures need, Kayra's own tests on Jarvis's copy, and a live camera run.

  python usertests/gesture.py                    what is installed: OpenCV, MediaPipe, the hand model, a camera,
                                                 Hyprland (pointer moves), /dev/uinput (clicks); nothing is changed
  python usertests/gesture.py --kayra-tests      runs Kayra's test_gesture_state.py and test_camera_runtime.py from
                                                 archive/kayra-gesture UNCHANGED against jarvis/services/gesture
                                                 (no camera needed: they fake it)
  python usertests/gesture.py --live 15          turns the camera on for 15 s with a RECORDING pointer: shows the
                                                 fps, whether your hand was seen and which gestures were recognised;
                                                 your real pointer does not move
  python usertests/gesture.py --live 15 --move   the same, but the pointer really follows your hand

The camera is only on during --live (its light shows it). Gesture control is off by default in Jarvis: say "turn on
hand gestures" (or "camera off" to stop it).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import importlib.util  # noqa: E402
import os  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402

from usertests.harness import Report, temp_home  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
KAYRA_TESTS = ROOT / "archive" / "kayra-gesture" / "tests"

# Runs one of Kayra's test files with `kayra.input.gesture` pointing at Jarvis's copy. kayra.utils (Kayra's rich
# console helpers) is replaced by plain prints: the tests only use it to print their PASS / FAIL lines.
ALIAS = """
import importlib, pkgutil, re, runpy, sys, types
import jarvis.services.gesture as package
for found in pkgutil.iter_modules(package.__path__):
    importlib.import_module("jarvis.services.gesture." + found.name)
sys.modules["kayra"] = types.ModuleType("kayra")
sys.modules["kayra.input"] = types.ModuleType("kayra.input")
sys.modules["kayra.input.gesture"] = package
for name, module in list(sys.modules.items()):
    if name.startswith("jarvis.services.gesture."):
        sys.modules["kayra.input.gesture." + name.rsplit(".", 1)[1]] = module
utils = types.ModuleType("kayra.utils")
plain = lambda *parts, **_: print(*(re.sub(r"\\[/?[a-z ]+\\]", "", str(p)) for p in parts))
for name in ("print_banner", "print_info", "print_success", "print_error", "print_system", "print_warning"):
    setattr(utils, name, plain)
sys.modules["kayra.utils"] = utils
sys.argv = [sys.argv[1]]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def requirements(report: Report) -> None:
    """What gesture control needs, each said as present or missing (nothing is installed or changed)."""
    from jarvis.hands import hyprland
    from jarvis.services.gesture import host
    from jarvis.services.gesture.detector import HAND_MODEL_FILE

    found = {
        "OpenCV (cv2)": importlib.util.find_spec("cv2") is not None,
        "MediaPipe": importlib.util.find_spec("mediapipe") is not None,
        f"hand model ({host.model_path(HAND_MODEL_FILE)})": Path(host.model_path(HAND_MODEL_FILE)).exists(),
        "a camera (/dev/video0)": Path("/dev/video0").exists(),
        "Hyprland (the pointer moves)": hyprland.socket_path() is not None,
        "/dev/uinput writable (clicks and scrolling)": os.access("/dev/uinput", os.W_OK),
    }
    for what, ok in found.items():
        report.details.append(f"{'ok     ' if ok else 'MISSING'}  {what}")
    if not all(found.values()):
        report.details.append("install the missing parts with: python setup.py --gesture")


def kayra_tests(report: Report) -> None:
    """Kayra's two hardware-free suites, unchanged, in a child Python each."""
    for name in ("test_gesture_state.py", "test_camera_runtime.py"):
        started = time.perf_counter()
        done = subprocess.run([sys.executable, "-c", ALIAS, str(KAYRA_TESTS / name)], capture_output=True, text=True,
                              timeout=300, check=False, cwd=ROOT)
        report.timings[name] = round((time.perf_counter() - started) * 1000, 2)
        passed = sum(1 for line in done.stdout.splitlines() if line.lstrip().startswith("PASS"))
        failed = [line.strip() for line in done.stdout.splitlines() if line.lstrip().startswith("FAIL")]
        report.details.append(f"{name}: {passed} checks passed, {len(failed)} failed (exit {done.returncode})")
        report.details += [f"  {line}" for line in failed[:10]]
        if done.returncode != 0:
            report.details.append(f"  {(done.stderr or done.stdout).strip().splitlines()[-1:]}")
            report.fail(f"{name} did not pass")


def live(report: Report, seconds: float, move: bool) -> None:
    """The real camera for `seconds`, with a recording pointer unless move=True."""
    from jarvis.services.gesture import GestureConfig, GestureController, PointerController, RecordingInjector

    recorder = None if move else RecordingInjector()
    controller = GestureController(config=GestureConfig.from_env(),
                                   pointer=PointerController(injector=recorder) if recorder else None)
    states: dict[str, int] = {}
    try:
        ok, detail = controller.set_gesture(True, reason="usertest")
        report.details.append(f"gesture on: {ok} ({detail})")
        if not ok:
            report.fail(detail)
            return
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            status = controller.status()
            label = str(status.get("gesture") or status.get("state_label") or "?")
            states[label] = states.get(label, 0) + 1
            time.sleep(0.1)
        report.details.append(f"telemetry: {controller.telemetry()}")
    finally:
        controller.shutdown()
    report.details.append("seen (tenths of a second): " + ", ".join(f"{k} {v}" for k, v in states.items()))
    if recorder:
        report.details.append(f"recorded: {len(recorder.moves())} moves, {recorder.left_clicks()} left clicks, "
                              f"{recorder.right_clicks()} right clicks, {len(recorder.wheel_deltas())} scrolls")


def main() -> int:
    """Parse options, run, print the report."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--kayra-tests", action="store_true", help="run Kayra's own tests on Jarvis's copy")
    parser.add_argument("--live", type=float, default=0, metavar="SECONDS", help="camera on for this long")
    parser.add_argument("--move", action="store_true", help="with --live: really move the pointer")
    args = parser.parse_args()
    report = Report("Hand gesture control", requires="--live: a camera, OpenCV and MediaPipe")
    with temp_home():
        if args.kayra_tests:
            kayra_tests(report)
        elif args.live:
            live(report, args.live, args.move)
        else:
            requirements(report)
    report.should_see = ("every requirement ok; Kayra's suites all PASS; live: a steady fps, your hand seen, and "
                         "the gestures you made")
    report.next_step = 'say "turn on hand gestures", then "camera off" to stop'
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
