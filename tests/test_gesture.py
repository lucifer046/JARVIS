"""Hand gesture control (v1.27, D153): Kayra's own suites on Jarvis's copy, the host side (settings, pointer,
switch, the safety holds) and the control words. No camera, no MediaPipe, and the real pointer never moves."""

import subprocess
import sys
from pathlib import Path

import pytest

from jarvis.actions import share
from jarvis.hands import keymouse
from jarvis.services.gesture import host

ROOT = Path(__file__).resolve().parents[1]


# ---------- Kayra's suites, unchanged ----------

@pytest.mark.parametrize("suite", ["test_gesture_state.py", "test_camera_runtime.py"])
def test_kayras_own_gesture_suites_pass_unchanged_on_jarvis_copy(suite):
    """The build order's "done when": Kayra's tests run from archive/ untouched, with kayra.input.gesture pointing at
    jarvis/services/gesture (usertests/gesture.py ALIAS). They fake the camera; nothing real is opened."""
    sys.path.insert(0, str(ROOT))
    from usertests.gesture import ALIAS

    done = subprocess.run([sys.executable, "-c", ALIAS, str(ROOT / "archive/kayra-gesture/tests" / suite)],
                          capture_output=True, text=True, timeout=300, check=False, cwd=ROOT)
    failed = [line for line in done.stdout.splitlines() if line.lstrip().startswith("FAIL")]
    assert done.returncode == 0 and not failed, (failed or done.stderr[-2000:])


# ---------- the host: settings and imports ----------

def test_importing_gestures_is_free_and_settings_come_from_the_gesture_section():
    """No camera library is loaded by importing; GESTURE_CLICK_THRESHOLD is gesture.click_threshold, clamped."""
    from jarvis.core import paths

    assert "cv2" not in sys.modules and "mediapipe" not in sys.modules
    paths.ensure()
    paths.config_file().write_text("[gesture]\nclick_threshold = 0.95\n")  # any Kayra key, written by hand
    assert host.env("GESTURE_CLICK_THRESHOLD") == 0.95
    assert host.env_float("GESTURE_CLICK_THRESHOLD", 0.3, 0.10, 0.80) == 0.80  # clamped like Kayra
    assert host.env_int("GESTURE_CAMERA_INDEX", 5) == 0  # the default in config.py
    assert host.env_bool("GESTURE_ENABLED", True) is False  # off unless you chose it
    assert host.model_path("hand_landmarker.task").endswith("/models/hand_landmarker.task")  # a str: MediaPipe


# ---------- the pointer ----------

def fake_injector(monkeypatch):
    """A JarvisInjector whose Hyprland and uinput calls are recorded instead of done."""
    done = []
    monkeypatch.setattr(host.hyprland, "ask", lambda what: [{"focused": True, "width": 2880, "height": 1800,
                                                             "scale": 2.0, "x": 0, "y": 0}])
    monkeypatch.setattr(host.hyprland, "move_cursor", lambda x, y: done.append(("move", x, y)))
    monkeypatch.setattr(keymouse, "click", lambda button="left": done.append(("click", button)))
    monkeypatch.setattr(keymouse, "scroll", lambda direction, steps: done.append(("scroll", direction, steps)))
    return host.JarvisInjector(), done


def test_the_pointer_moves_through_hyprland_and_clicks_through_jarvis_uinput(monkeypatch):
    injector, done = fake_injector(monkeypatch)
    assert injector.screen_size() == (1440, 900)  # logical pixels on a 2x screen
    injector.move(100, 200)
    injector.click(host.RIGHT_DOWN, 0x0010)
    injector.click(host.LEFT_DOWN, 0x0004)
    injector.wheel(-240)
    assert done == [("move", 100, 200), ("click", "right"), ("click", "left"), ("scroll", "down", 2)]


def test_the_hand_reaches_every_monitor_and_never_lands_between_them(monkeypatch):
    """v1.27 known issue: with several monitors the pointer stayed on the monitor focused when gestures started.
    Now the hand's area is the box around every monitor: a 2x laptop (1440x900 logical) with a 1920x1080 monitor
    to its right; a point in the empty corner under the laptop goes to the nearest monitor."""
    done = []
    monkeypatch.setattr(host.hyprland, "ask", lambda what: [
        {"focused": True, "width": 2880, "height": 1800, "scale": 2.0, "x": 0, "y": 0, "refreshRate": 120.0},
        {"focused": False, "width": 1920, "height": 1080, "scale": 1.0, "x": 1440, "y": 0, "refreshRate": 60.0}])
    monkeypatch.setattr(host.hyprland, "move_cursor", lambda x, y: done.append((x, y)))
    injector = host.JarvisInjector()
    assert injector.screen_size() == (3360, 1080) and injector.pixel_step == 0.5 and injector.refresh_hz == 120.0
    injector.move(2000, 500)  # on the second monitor
    injector.move(700, 1000)  # below the laptop's screen: nothing shows that point
    assert done == [(2000, 500), (700, 899)]


def test_the_hand_moves_nothing_while_the_screen_is_shared(monkeypatch):
    """v1.27 rule: people in the call would see the pointer wander (gesture.during_share turns it back on)."""
    injector, done = fake_injector(monkeypatch)
    monkeypatch.setitem(share.STATE, "sharing", {"what": "screen"})
    injector.move(1, 1)
    injector.click(host.LEFT_DOWN, 0)
    injector.wheel(120)
    assert done == []


# ---------- the switch and the question hold ----------

class FakeController:
    """Stands in for the gesture runtime: records the switches and the pointer's enabled flag."""

    def __init__(self):
        self.gesture_enabled, self.camera = False, False
        self.pointer = type("P", (), {"enabled": False})()
        self.pointer.enable = lambda: setattr(self.pointer, "enabled", True)
        self.pointer.disable = lambda: setattr(self.pointer, "enabled", False)

    def set_gesture(self, on, reason=""):
        self.gesture_enabled = self.camera = on
        self.pointer.enabled = on
        return True, "ok"

    def set_camera(self, on):
        self.camera = on
        return True, "ok"

    def camera_enabled(self):
        return self.camera


def test_gestures_say_unavailable_without_opencv_or_mediapipe(monkeypatch):
    monkeypatch.setattr(host.importlib.util, "find_spec", lambda name: None)
    said = host.switch(True, lambda *a, **k: None)
    assert said.startswith("Hand gestures are unavailable: OpenCV and MediaPipe") and "setup.py --gesture" in said


def test_turning_gestures_on_shows_the_camera_and_a_question_stops_the_hand(monkeypatch):
    from jarvis.services.gesture import controller as controller_module

    fake = FakeController()
    monkeypatch.setattr(controller_module, "_CONTROLLER", fake)
    monkeypatch.setattr(controller_module, "get_gesture_controller", lambda: fake)
    monkeypatch.setattr(host.importlib.util, "find_spec", lambda name: object())
    monkeypatch.setattr(host, "_notify", lambda title, text: None)
    events = []
    assert host.switch(True, lambda event, **data: events.append((event, data))).startswith("Hand gestures on.")
    assert ("setting", {"key": "camera", "value": True}) in events and host.camera_on()
    host.hold(True)  # a question is open
    assert not fake.pointer.enabled
    host.hold(False)  # answered
    assert fake.pointer.enabled
    assert host.switch(False, lambda event, **data: events.append((event, data))).endswith("the camera is off.")
    assert not fake.camera and events[-1] == ("setting", {"key": "camera", "value": False})


def test_gesture_control_words_never_take_the_calls_camera_words():
    from jarvis.brain.fastpath import control, rules

    assert control.match("turn on hand gestures") == "gesture_on"
    assert control.match("gestures off") == "gesture_off"
    assert control.match("camera off") is None and rules.match("camera off") == ("web.call", {"op": "camera_off"})


def test_any_short_gesture_request_with_on_or_off_is_the_switch():
    """F110 (11-21 23:37: "Turn on hand gesture" went to Claude, which said there is no such control)."""
    from jarvis.brain.claude import tools as claude_tools
    from jarvis.brain.fastpath import control

    for said in ("Turn on hand gesture", "hand gesture on", "start the gesture mode", "enable gesture"):
        assert control.match(said) == "gesture_on", said
    for said in ("turn off hand gesture", "disable hand gesture control", "Gesture control off."):
        assert control.match(said) == "gesture_off", said
    assert control.match("what are hand gestures") is None
    assert "turn on hand gestures" in claude_tools.to_actions("find_action", {"query": "hand gesture"})


# ---------- the glide (D154): smooth, still, no overshoot ----------

def glide(mode="absolute", **changes):
    """A Glide without its thread, on the benchmark's simulated pointer (1440x900, 120 Hz, 2x)."""
    from dataclasses import replace

    from jarvis.services.gesture.config import GestureConfig
    from jarvis.services.gesture.motion import Glide, GlideSettings
    from usertests.gesture_bench import SimPointer

    pointer = SimPointer()
    return Glide(GestureConfig(), pointer, replace(GlideSettings(), pointer_mode=mode, **changes),
                 threaded=False), pointer


def test_the_glide_beats_kayras_stabiliser_on_simulated_hands():
    """The owner's report (11-22): the pointer wobbles. On the same simulated hands (usertests/gesture_bench.py) the
    glide is several times stiller and smoother, overshoots less and settles faster, for at most a little lag."""
    sys.path.insert(0, str(ROOT))
    from usertests import gesture_bench as bench

    old, new = bench.score("kayra", seeds=range(3)), bench.score("glide", seeds=range(3))
    assert new["rest jitter px"] < old["rest jitter px"] / 3
    assert new["moves/s at rest"] < old["moves/s at rest"] / 2
    assert new["pan wobble"] < old["pan wobble"] / 2.5
    assert new["overshoot px"] < old["overshoot px"] and new["overshoot px"] < 4
    assert new["settle ms"] < old["settle ms"] / 2
    assert new["pan lag ms"] < old["pan lag ms"] + 35 and new["circle error px"] < old["circle error px"] + 8


def test_the_palm_anchor_stays_still_while_the_fingers_pinch():
    """The fingertip moves when you pinch to click; the palm anchor (knuckles + wrist) doesn't."""
    from jarvis.services.gesture.features import INDEX_TIP, THUMB_TIP, FeatureExtractor

    hand = [(0.5 + 0.01 * (n % 5), 0.6 - 0.02 * n) for n in range(21)]
    pinched = list(hand)
    pinched[INDEX_TIP] = pinched[THUMB_TIP]
    open_hand, closed = FeatureExtractor().extract(hand, 0.75), FeatureExtractor().extract(pinched, 0.75)
    assert open_hand.pointer != closed.pointer and open_hand.anchor == closed.anchor


def test_the_spring_settles_on_a_jump_without_overshoot_and_then_rests():
    engine, pointer = glide()
    pointer.at = (100.0, 100.0)
    engine.update(0.0, 0.5, 0.5, 0.15)  # the hand appears in the middle: the glide starts where the pointer is
    xs, now = [], 0.0
    while engine.tick(now) and now < 2.0:
        xs.append(pointer.at[0])
        now += 1 / 120
    target = engine._held[0]
    assert xs[0] < target and max(xs) <= target + 0.5  # walked there, never past it
    assert all(b >= a - 1e-9 for a, b in zip(xs, xs[1:], strict=False))  # always forwards: no wobble
    assert now < 0.6  # settled well within half a second, then at rest
    sent = pointer.at
    assert engine.tick(now + 1.0) is False and pointer.at == sent  # a still glide sends nothing


def test_a_steady_move_glides_at_every_refresh_not_in_30_hz_steps():
    """Between two camera frames (30 a second) the pointer still moves at each of the 120 refreshes."""
    engine, pointer = glide()
    for frame in range(30):  # 1 s of a steady move to the right, 0.2 frame widths a second
        engine.update(frame / 30, 0.4 + 0.2 * frame / 30, 0.5, 0.15)
        for sub in range(4):
            engine.tick(frame / 30 + sub / 120)
    steps, last = [], pointer.at[0]
    for frame in range(30, 45):
        engine.update(frame / 30, 0.4 + 0.2 * frame / 30, 0.5, 0.15)
        for sub in range(4):
            engine.tick(frame / 30 + sub / 120)
            steps.append(pointer.at[0] - last)
            last = pointer.at[0]
    assert min(steps) > 0  # it moved at every refresh: no frozen refreshes, no staircase


def test_relative_mode_is_precise_when_slow_and_fast_when_fast():
    """Like a mouse: the same hand distance moves the pointer less when slow than when fast."""
    def travel(speed):
        engine, pointer = glide("relative", band_px=0.0)
        start, t, x = None, 0.0, 0.5
        while x < 0.6:
            engine.update(t, x, 0.5, 0.15)
            engine.tick(t)
            start = start or pointer.at[0]
            t, x = t + 1 / 30, x + speed / 30
        for _ in range(60):  # let it settle
            t += 1 / 120
            engine.tick(t)
        return pointer.at[0] - start
    assert travel(0.6) > 2 * travel(0.03)


def test_a_disabled_pointer_is_never_moved_by_the_glide():
    """Gesture off, or a question open (host.hold), disables the pointer: the glide thread can't move it."""
    from jarvis.services.gesture.config import GestureConfig
    from jarvis.services.gesture.motion import Glide, GlideSettings
    from jarvis.services.gesture.pointer import PointerController, RecordingInjector

    recorder = RecordingInjector(screen=(1440, 900))
    pointer = PointerController(injector=recorder)
    engine = Glide(GestureConfig(), pointer, GlideSettings(), threaded=False)
    for n in range(10):  # a hand moving steadily to the right (within what a hand can do: no outliers)
        engine.update(n / 30, 0.40 + 0.01 * n, 0.5, 0.15)
        engine.tick(n / 30 + 0.01)
    assert recorder.moves() == []  # disabled: nothing moved
    pointer.enable()  # the question was answered: the pointer catches up with where the glide is
    engine.tick(10 / 30)
    assert recorder.moves() and recorder.moves()[-1][0] > 0


def test_the_glide_thread_starts_with_the_hand_and_stops_on_close(monkeypatch):
    from jarvis.services.gesture.config import GestureConfig
    from jarvis.services.gesture.motion import Glide, GlideSettings, make_stabilizer
    from usertests.gesture_bench import SimPointer

    engine = Glide(GestureConfig(), SimPointer(), GlideSettings())
    assert engine._thread is None  # nothing until a hand is seen
    engine.update(0.0, 0.5, 0.5, 0.15)
    thread = engine._thread
    assert thread.is_alive()
    engine.close()
    assert not thread.is_alive()
    monkeypatch.setenv("GESTURE_MOTION", "kayra")  # Kayra's 30 Hz stabiliser is still one setting away
    assert type(make_stabilizer(GestureConfig(), SimPointer())).__name__ == "PointerStabilizer"


def test_the_camera_gives_each_frame_its_capture_time():
    from jarvis.services.gesture.camera import CameraSource
    from jarvis.services.gesture.config import GestureConfig

    camera = CameraSource(GestureConfig())
    camera._publish("frame one")
    frame, seq = camera.latest()
    stamp = camera.frame_time(seq)
    camera._publish("frame two")
    assert stamp is not None and camera.frame_time(seq) is None  # a replaced frame has no time any more


# ---------- the gesture accuracy upgrade (D164) ----------

def test_the_camera_stays_640x480_in_mjpg_unless_you_chose_otherwise():
    """Measured live (D164): 1280x720 doubled the CPU (58 % vs 30 % of a core) for the same frame rate, so the size
    stays Kayra's 640x480; MJPG is asked for. A size set in [gesture] still wins (720p needs MJPG for 30 fps)."""
    from jarvis.core import paths

    assert host.env("GESTURE_CAMERA_WIDTH", 640) == 640 and host.env("GESTURE_CAMERA_FOURCC", "") == "MJPG"
    paths.ensure()
    paths.config_file().write_text("[gesture]\ncamera_width = 1280\n")
    assert int(host.env("GESTURE_CAMERA_WIDTH", 640)) == 1280


def test_a_fixed_exposure_is_set_with_gestures_and_given_back_after(monkeypatch):
    """gesture.exposure = 80 sets a manual 8 ms exposure through v4l2-ctl and gestures off restores auto; "auto"
    (the default) changes nothing."""
    from types import SimpleNamespace

    from jarvis.core import paths
    from jarvis.hands import tools

    ran = []
    monkeypatch.setattr(tools, "EXEC", lambda args, timeout, stdin: ran.append(args) or SimpleNamespace(
        returncode=0, stdout="", stderr=""))
    assert host.set_exposure() == "exposure: auto" and ran == []
    paths.ensure()
    paths.config_file().write_text("[gesture]\nexposure = 80\n")
    assert host.set_exposure() == "exposure: fixed at 8 ms"
    host.restore_exposure()
    host.restore_exposure()  # a second call does nothing
    assert ran == [["v4l2-ctl", "-d", "/dev/video0", "-c", "auto_exposure=1", "-c", "exposure_time_absolute=80"],
                   ["v4l2-ctl", "-d", "/dev/video0", "-c", "auto_exposure=3"]]


def test_the_palm_centre_is_the_mean_of_the_palm_and_still_while_pinching():
    from jarvis.services.gesture.features import INDEX_TIP, PALM_POINTS, THUMB_TIP, FeatureExtractor

    hand = [(0.5 + 0.01 * (n % 5), 0.6 - 0.02 * n) for n in range(21)]
    pinched = list(hand)
    pinched[INDEX_TIP] = pinched[THUMB_TIP]
    open_hand, closed = FeatureExtractor().extract(hand, 0.75), FeatureExtractor().extract(pinched, 0.75)
    mean = (sum(hand[i][0] for i in PALM_POINTS) / 5, sum(hand[i][1] for i in PALM_POINTS) / 5)
    assert open_hand.palm == pytest.approx(mean) and open_hand.palm == closed.palm


def test_the_d164_glide_is_stiller_than_d154_on_simulated_hands():
    """D164's defaults (palm centre; cutoff, band and spring tuned on the owner's recorded hand AND these simulated
    hands): a still hand is stiller and moves less often, and the price stays small (a little more overshoot and
    settling time after a quick flick)."""
    sys.path.insert(0, str(ROOT))
    from usertests import gesture_bench as bench

    old, new = bench.score("glide", seeds=range(3)), bench.score("palm", seeds=range(3))
    assert new["rest jitter px"] < old["rest jitter px"] and new["moves/s at rest"] < old["moves/s at rest"] / 1.5
    assert new["pan wobble"] < old["pan wobble"] and new["pan lag ms"] < old["pan lag ms"] + 5
    assert new["overshoot px"] < 3 and new["settle ms"] < 250


def test_a_hand_leaving_the_picture_never_clicks():
    """Found on the owner's recording (D164): lowering the hand out of the picture curled the fingers into a pinch and
    clicked twice. A palm outside the pointer's box (plus a small margin) can't click; inside it can."""
    from types import SimpleNamespace

    engine, _pointer = glide()
    assert engine.can_click(SimpleNamespace(palm=(0.5, 0.5), anchor=(0.5, 0.5)))
    assert not engine.can_click(SimpleNamespace(palm=(0.45, 0.83), anchor=(0.45, 0.83)))  # the recording's clicks
    assert not engine.can_click(SimpleNamespace(palm=(0.05, 0.5), anchor=(0.05, 0.5)))


def _turned_hand(open_gap: float, degrees: float):
    """A right hand in metres (palm facing the camera), the thumb and index tips open_gap x the palm length apart,
    turned `degrees` about the vertical axis: (2-D landmarks in frame fractions, 3-D world landmarks)."""
    import math

    from jarvis.services.gesture.features import INDEX_TIP, MIDDLE_TIP, THUMB_TIP

    palm = 0.09  # wrist to the middle knuckle
    world = [(0.0, 0.0, 0.0)] * 21
    base = {0: (0.0, 0.0), 1: (-0.03, -0.02), 2: (-0.045, -0.04), 3: (-0.055, -0.06), 5: (-0.02, -0.085),
            6: (-0.02, -0.11), 7: (-0.02, -0.12), 9: (0.0, -palm), 10: (0.0, -0.12), 11: (0.0, -0.15),
            13: (0.02, -0.083), 14: (0.02, -0.11), 15: (0.02, -0.13), 16: (0.02, -0.15), 17: (0.038, -0.075),
            18: (0.038, -0.095), 19: (0.038, -0.11), 20: (0.038, -0.125)}
    world = [(*base.get(n, (0.0, -0.1)), 0.0) for n in range(21)]
    world[THUMB_TIP] = (-0.06, -0.08, 0.0)
    world[INDEX_TIP] = (-0.06 + open_gap * palm, -0.08, 0.0)
    world[MIDDLE_TIP] = (0.0, -0.17, 0.0)
    a = math.radians(degrees)
    turned = [(x * math.cos(a) - z * math.sin(a), y, x * math.sin(a) + z * math.cos(a)) for x, y, z in world]
    return [(0.5 + 3 * x, 0.7 + 3 * y) for x, y, _z in turned], turned


def test_a_pinch_is_measured_in_3d_so_a_turned_hand_neither_clicks_nor_misses():
    """D164: turned 45 degrees, an open-ish hand's FLAT thumb-index distance shrinks by ~0.7 and crosses the pinch
    threshold (a click nobody made); in 3-D it stays the same. A real pinch stays a pinch either way."""
    from jarvis.services.gesture.config import GestureConfig
    from jarvis.services.gesture.features import FeatureExtractor

    enter = GestureConfig().pinch_enter
    flat, world = _turned_hand(0.45, 45)
    assert FeatureExtractor().extract(flat, 1.0).index_pinch < enter  # 2-D alone: a false click
    assert FeatureExtractor().extract(flat, 1.0, world=world).index_pinch == pytest.approx(0.45, abs=0.01)
    flat, world = _turned_hand(0.12, 45)
    assert FeatureExtractor().extract(flat, 1.0, world=world).index_pinch < enter


def test_the_detector_hands_the_world_landmarks_on_and_pinch_3d_can_be_turned_off(monkeypatch):
    from types import SimpleNamespace

    from jarvis.core import paths
    from jarvis.services.gesture.config import GestureConfig
    from jarvis.services.gesture.detector import HandDetector

    flat, world = _turned_hand(0.45, 45)
    point = [SimpleNamespace(x=x, y=y) for x, y in flat]
    point3 = [SimpleNamespace(x=x, y=y, z=z) for x, y, z in world]
    results = SimpleNamespace(multi_hand_landmarks=[SimpleNamespace(landmark=point)], multi_handedness=None,
                              multi_hand_world_landmarks=[SimpleNamespace(landmark=point3)])
    rgb = SimpleNamespace(flags=SimpleNamespace(writeable=True))

    def detected():
        detector = HandDetector(GestureConfig())
        detector._hands = SimpleNamespace(process=lambda frame: results)
        return detector.detect(rgb, 1.0)

    assert detected().index_pinch == pytest.approx(0.45, abs=0.01)
    paths.ensure()
    paths.config_file().write_text("[gesture]\npinch_3d = false\n")
    assert detected().index_pinch < 0.34


def test_a_recorded_hand_replays_through_every_motion(tmp_path):
    """usertests/gesture_bench.py --recording: a still recording gives the raw and pointer jitter per motion; the
    palm centre (less noisy in this made-up recording) comes out stiller than D154's anchor."""
    import random

    sys.path.insert(0, str(ROOT))
    from usertests import gesture_bench as bench

    rng, rows = random.Random(3), []
    for n in range(120):
        shake = (rng.gauss(0, 0.001), rng.gauss(0, 0.001))
        rows.append({"t": n / 30, "scale": 0.15, "pinch": 0.8,
                     "palm": (0.5 + shake[0] + rng.gauss(0, 0.0006), 0.55 + shake[1] + rng.gauss(0, 0.0006)),
                     "anchor": (0.5 + shake[0] + rng.gauss(0, 0.0012), 0.52 + shake[1] + rng.gauss(0, 0.0012))})
    old, new = bench.replay(rows, "glide"), bench.replay(rows, "palm")
    assert new["raw jitter (frame %)"] < old["raw jitter (frame %)"]
    assert new["rest jitter px"] <= old["rest jitter px"] and "pan wobble" not in new



def test_the_usertest_sees_your_real_hand_model(tmp_path):
    """Found live 2026-11-24: `usertests/gesture.py --live` said the hand model was missing, because it runs in a
    throw-away Jarvis folder. The real models folder is now linked in (nothing copied); no models = nothing linked."""
    sys.path.insert(0, str(ROOT))
    from usertests.gesture import use_real_models

    real = tmp_path / "real-models"
    real.mkdir()
    (real / "hand_landmarker.task").write_text("model")
    throwaway = tmp_path / "throwaway"
    throwaway.mkdir()
    use_real_models(str(throwaway), real)
    use_real_models(str(throwaway), real)  # a second call changes nothing
    assert (throwaway / "models" / "hand_landmarker.task").read_text() == "model"
    use_real_models(None, real)  # --real-data: nothing to link
    empty = tmp_path / "empty"
    empty.mkdir()
    use_real_models(str(empty), tmp_path / "missing")
    assert not (empty / "models").exists()
