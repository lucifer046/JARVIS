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
