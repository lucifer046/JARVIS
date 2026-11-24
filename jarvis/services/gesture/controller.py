# ┌────────────────────────────────────────────────────────────────────────┐
# │                      gesture/controller.py                             │
# │            THE Gesture Runtime — one owner for everything              │
# └────────────────────────────────────────────────────────────────────────┘
"""The one gesture runtime (Kayra's controller, v1.27 D153): camera -> detect -> features -> recogniser ->
arbitration -> pointer, plus a throttled preview from the same frame.

Two switches: the camera (the device) and gesture (whether it drives the pointer). Gesture on starts the camera
first; camera off stops gesture first. One thread runs while the camera is on. It never touches voice state: it
only emits "gesture_state" on the runtime bus (host.py). Kayra's full design notes for this file are in
docs/subsystems/gesture.md ("controller.py").
"""

import threading

from jarvis.services.gesture.camera import CameraSource
from jarvis.services.gesture.config import GestureConfig
from jarvis.services.gesture.detector import HandDetector, accelerator_report
from jarvis.services.gesture.filters import monotonic
from jarvis.services.gesture.host import Subsystem, debug, error, get_runtime_state, info, success, warning
from jarvis.services.gesture.motion import make_stabilizer
from jarvis.services.gesture.pointer import PointerController
from jarvis.services.gesture.state_machine import PAUSED_STATES, STATE_LABELS, GestureRecognizer, GestureState

# Jarvis (v1.27, D153): the runtime states moved to states.py (600-line limit); imported back here
from jarvis.services.gesture.states import RUNNING_STATES, RUNTIME_LABELS, GestureRuntimeState  # noqa: F401


class GestureController:
    """
    The runtime. Construct once, via `get_gesture_controller()`.

    Every public method is safe from any thread and every one of them is idempotent, because
    the four surfaces that drive it — the Home toggles, the spoken commands, the settings
    screen and the shutdown path — can and do arrive concurrently.
    """

    def __init__(self, config=None, pointer=None):
        self.config = config or GestureConfig.from_env()
        self._lock = threading.RLock()

        self.camera = CameraSource(self.config)
        self.detector = HandDetector(self.config)
        self.recognizer = GestureRecognizer(self.config)
        self.pointer = pointer or PointerController()
        self.stabilizer = make_stabilizer(self.config, self.pointer)  # Jarvis D154: the glide, or Kayra's

        self._thread = None
        self._stop = threading.Event()

        self.state = GestureRuntimeState.OFF
        self.gesture_enabled = False
        self.error_detail = ""

        self._last_seq = None
        self._last_hand_t = None
        self._preview = None            # (bytes, width, height) RGB888
        self._preview_lock = threading.Lock()
        self._preview_t = 0.0

        # Telemetry. Counters and two rolling means — nothing that grows.
        self._process_fps = 0.0
        self._fps_t = None
        self._fps_n = 0
        self._decision = None
        self._runtime = None
        # Whether a hand was in the previous frame, so "Detected" and "Lost" are logged on the
        # transition and never per frame.
        self._hand_present = False
        self._published_t = 0.0
        self._published = None

        if self.config.corrections:
            for note in self.config.corrections:
                warning(Subsystem.GESTURE, f"Configuration corrected: {note}")

    # ──────────────────────────────────────────────────────────────────
    #                            THE CAMERA
    # ──────────────────────────────────────────────────────────────────

    def set_camera(self, enabled: bool):
        """Turns the camera on or off. Returns `(ok, detail)`. Off stops gesture control FIRST, so the runtime state
        is honest at every instant (design note in docs/subsystems/gesture.md)."""
        enabled = bool(enabled)
        with self._lock:
            if enabled and self.camera.running:
                return True, "already on"
            if not enabled and not self.camera.running:
                return True, "already off"

        if not enabled:
            if self.gesture_enabled:
                self.set_gesture(False, reason="camera off")
            self._stop_thread()
            self.camera.stop()
            self._publish()
            return True, "off"

        info(Subsystem.CAMERA, "Starting…")
        ok, detail = self.camera.start()
        if not ok:
            self.error_detail = detail
            self._set_state(GestureRuntimeState.ERROR)
            self._publish()
            return False, detail

        self.error_detail = ""
        self._start_thread()
        self._publish()
        return True, detail

    def camera_enabled(self) -> bool:
        return self.camera.running

    # ──────────────────────────────────────────────────────────────────
    #                        THE GESTURE ENGINE
    # ──────────────────────────────────────────────────────────────────

    def set_gesture(self, enabled: bool, reason: str = ""):
        """
        Turns hand gesture control on or off. Returns `(ok, detail)`.

        Enabling starts the camera if it is not already running — the invalid combination is
        prevented here, once, rather than being checked by every caller. If the camera cannot
        start, gesture control does not come on and the failure is the camera's message, not a
        generic one: "gesture control unavailable" tells the user nothing they can fix.
        """
        enabled = bool(enabled)

        if not enabled:
            with self._lock:
                if not self.gesture_enabled:
                    return True, "already off"
                self.gesture_enabled = False
            # The pointer is disabled BEFORE the recogniser is reset, so there is no window in
            # which a decision produced by the last in-flight frame can still reach the mouse.
            self.pointer.disable()
            self.recognizer.reset(monotonic())
            self.stabilizer.reset()
            self.stabilizer.close()  # Jarvis D154: the glide thread stops with gesture control
            self.detector.stop()
            self._decision = None
            self._hand_present = False
            self._set_state(GestureRuntimeState.OFF if self.camera.running
                            else GestureRuntimeState.OFF)
            info(Subsystem.GESTURE, "Stopping hand gesture control"
                                    + (f" ({reason})" if reason else ""))
            success(Subsystem.GESTURE, "Control disabled")
            self._publish()
            return True, "off"

        with self._lock:
            if self.gesture_enabled:
                return True, "already on"

        info(Subsystem.GESTURE, "Starting hand gesture control")
        self._set_state(GestureRuntimeState.STARTING)

        if not self.camera.running:
            ok, detail = self.set_camera(True)
            if not ok:
                self.error_detail = detail
                self._set_state(GestureRuntimeState.ERROR)
                self._publish()
                return False, detail

        ok, detail = self.detector.start()
        if not ok:
            self.error_detail = detail
            self._set_state(GestureRuntimeState.ERROR)
            error(Subsystem.GESTURE, f"Detector unavailable: {detail}")
            self._publish()
            return False, detail

        # Screen geometry is re-read on every start: a laptop docked since the last run has a
        # different desktop, and a stabiliser mapping into the old one puts the pointer in the
        # wrong monitor or off the edge entirely.
        self.stabilizer.close()
        self.stabilizer = make_stabilizer(self.config, self.pointer)
        self.recognizer.reset(monotonic())
        self._last_hand_t = None
        self._decision = None
        self._hand_present = False

        with self._lock:
            self.gesture_enabled = True
        self.pointer.enable()
        self._start_thread()
        self._set_state(GestureRuntimeState.ACTIVE)
        self.error_detail = ""
        success(Subsystem.GESTURE, "Control active")
        self._publish()
        return True, "on"

    # ──────────────────────────────────────────────────────────────────
    #                            SHUTDOWN
    # ──────────────────────────────────────────────────────────────────

    def shutdown(self):
        """
        Releases everything. Called from `app.request_shutdown`, and safe to call twice.

        Deliberately does NOT go through `set_gesture`/`set_camera`: those publish state and
        log transitions, and a teardown that narrates itself competes with the shutdown
        sequence's own reporting. This is the quiet path — stop acting, stop the thread,
        release the device, close the graph.
        """
        try:
            self.pointer.disable()
        except Exception:
            pass
        with self._lock:
            self.gesture_enabled = False
        self.stabilizer.close()
        self._stop_thread()
        try:
            self.camera.stop()
        except Exception:
            pass
        try:
            self.detector.stop()
        except Exception:
            pass
        with self._preview_lock:
            self._preview = None
        self.state = GestureRuntimeState.OFF

    # ──────────────────────────────────────────────────────────────────
    #                          THE ONE THREAD
    # ──────────────────────────────────────────────────────────────────

    def _start_thread(self):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, name="jarvis-gesture",
                                            daemon=True)
            self._thread.start()

    def _stop_thread(self):
        with self._lock:
            thread, self._thread = self._thread, None
            self._stop.set()
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=2.0)

    def _loop(self):
        """The processing loop, always on the NEWEST frame; no sleep() pacing (it polls the single-frame mailbox).
        Design note in docs/subsystems/gesture.md."""
        cfg = self.config
        idle_wait = min(cfg.frame_interval * 0.4, 0.012)

        while not self._stop.is_set():
            frame, seq = self.camera.latest(since_seq=self._last_seq)
            if frame is None:
                if self._stop.wait(idle_wait):
                    break
                continue
            self._last_seq = seq
            self.camera.note_consumed(seq)

            try:
                self._process(frame, self.camera.frame_time(seq))
            except Exception as exc:
                # ONE frame is lost. The thread survives, because a dead processing thread is
                # a gesture system that stops working with no message — the exact failure this
                # rewrite exists to remove.
                debug(Subsystem.GESTURE, f"Frame error: {type(exc).__name__}: {exc}")

            self._tick_fps()

    # ──────────────────────────────────────────────────────────────────

    def _process(self, frame, captured=None):
        """One frame, all the way through. Called only from the gesture thread. captured: when the camera took it
        (Jarvis D154: the cursor filter uses it; timing from processing jittered by the detector's time)."""
        import cv2

        cfg = self.config
        now = monotonic()
        captured = captured or now

        if cfg.mirror:
            frame = cv2.flip(frame, 1)

        # The preview is published from the SAME frame, before inference, so a slow inference
        # cannot stall the preview and the two can never disagree about what the camera saw.
        self._maybe_publish_preview(frame, cv2)

        if not self.gesture_enabled or not self.detector.ready:
            return

        height, width = frame.shape[:2]
        aspect = height / max(width, 1)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        features = self.detector.detect(rgb, aspect)

        grace = False
        if features is None or not features.valid:
            if self._last_hand_t is not None:
                elapsed_ms = (now - self._last_hand_t) * 1000.0
                grace = elapsed_ms <= cfg.hand_lost_grace_ms
            if not grace:
                # Past the grace period the hand is genuinely gone. The stabiliser is reset so
                # the next acquisition cannot be smoothed FROM a stale position across the
                # screen, and the recogniser is reset so no gate survives to fire on the
                # first frame of a new hand.
                self.stabilizer.reset()
                self._last_hand_t = None
        else:
            if self._last_hand_t is None:
                # Re-acquisition: filter history dropped, emitted pointer position KEPT, so
                # the pointer walks to the hand under the speed ceiling instead of teleporting.
                self.stabilizer.reacquire()
            self._last_hand_t = now

        decision = self.recognizer.update(features, now, grace_active=grace)
        self._decision = decision

        if decision.changed:
            debug(Subsystem.GESTURE, f"State: {decision.state}")

        if not self.gesture_enabled:
            return                              # switched off during this frame

        if decision.track_pointer and features is not None and features.valid:
            aim_x, aim_y = self.stabilizer.aim(features)
            point = self.stabilizer.update(captured, aim_x, aim_y, features.hand_scale)
            if point is not None:
                self.pointer.move(point[0], point[1])

        # Jarvis (D164): a hand leaving the picture never clicks (Kayra's own stabiliser has no such check)
        clickable = features is None or not features.valid or getattr(self.stabilizer, "can_click", None) is None \
            or self.stabilizer.can_click(features)
        if not clickable and (decision.fire_double or decision.fire_left or decision.fire_right):
            debug(Subsystem.GESTURE, "Click ignored: the hand is at the edge of the picture")
        elif decision.fire_double:
            self.pointer.double_click()
            info(Subsystem.GESTURE, "Double click")
        elif decision.fire_left:
            self.pointer.left_click()
            info(Subsystem.GESTURE, "Left click")
        if decision.fire_right and clickable:
            self.pointer.right_click()
            info(Subsystem.GESTURE, "Right click")
        if decision.scroll_delta:
            self.pointer.scroll(decision.scroll_delta)

        self._note_hand(decision)

        # THE MAPPING FROM GESTURE STATE TO RUNTIME STATE, AND THE THREE OUTCOMES IT KEEPS
        # APART. Only a DELIBERATE pause reaches PAUSED; an empty frame reaches ACTIVE_NO_HAND;
        # everything else is ACTIVE. The previous version mapped `state == PAUSED` to PAUSED
        # and *everything else* to ACTIVE, which was correct as far as it went — the flapping
        # came from upstream, where a per-frame comparator decided what PAUSED meant.
        if decision.state in PAUSED_STATES:
            target = GestureRuntimeState.PAUSED
        elif decision.state == GestureState.NO_HAND:
            target = GestureRuntimeState.ACTIVE_NO_HAND
        else:
            target = GestureRuntimeState.ACTIVE

        if target != self.state:
            if (target == GestureRuntimeState.PAUSED
                    and self.state != GestureRuntimeState.PAUSED):
                info(Subsystem.GESTURE, "Pause gesture detected")
            self._set_state(target)
        if decision.changed:
            # Throttled, and only when the SHAPE of the status changed. Cursor and
            # left-click-candidate alternate several times a second while a user hovers with
            # their fingers loosely together, and every one of those transitions would
            # otherwise become a queued Qt signal and a repaint of the Home card. The bus is
            # synchronous, so a chatty publisher spends the gesture thread's budget in the
            # subscribers.
            self._publish(throttled=True)

    def _note_hand(self, decision):
        """
        Logs `Hand: Detected` / `Hand: Lost` ON THE TRANSITION, and only then.

        A hand appearing and disappearing is the single most frequent event in this subsystem,
        so it is exactly the one that must never be logged per frame. It is also a genuinely
        useful line — "is it seeing me?" is the first question a user asks — which is why it is
        at INFO rather than being pushed to DEBUG with everything else.
        """
        present = decision.state not in (GestureState.NO_HAND,)
        if present == self._hand_present:
            return
        self._hand_present = present
        info(Subsystem.GESTURE, "Hand: Detected" if present else "Hand: Lost")

    # ──────────────────────────────────────────────────────────────────
    #                             PREVIEW
    # ──────────────────────────────────────────────────────────────────

    def _maybe_publish_preview(self, frame, cv2):
        """Converts the current frame to an RGB buffer at the PREVIEW rate (15 FPS against 30 of processing), into
        one slot the UI pulls: a pull model can't build a backlog (design note in docs/subsystems/gesture.md)."""
        now = monotonic()
        if (now - self._preview_t) < self.config.preview_interval:
            return
        self._preview_t = now

        height, width = frame.shape[:2]
        # Fixed WIDTH, height derived. Preserving the source aspect is what stops the preview
        # stretching on a 16:9 camera in a 4:3 panel; the panel letterboxes instead.
        target_w = 240
        target_h = max(1, int(round(height * (target_w / max(width, 1)))))
        small = cv2.resize(frame, (target_w, target_h), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        buffer = bytes(rgb.tobytes())
        with self._preview_lock:
            self._preview = (buffer, target_w, target_h)

    def preview(self):
        """
        The newest preview frame as `(rgb_bytes, width, height)`, or None.

        Never blocks and never converts — the conversion already happened on the gesture
        thread. A GUI thread that had to do a colour conversion to paint would be a GUI thread
        that stutters when the camera is busy.
        """
        with self._preview_lock:
            return self._preview

    # ──────────────────────────────────────────────────────────────────
    #                        STATE AND TELEMETRY
    # ──────────────────────────────────────────────────────────────────

    def _set_state(self, state):
        with self._lock:
            if state == self.state:
                return
            previous, self.state = self.state, state
        info(Subsystem.GESTURE, f"State: {previous} -> {state}")

    def _tick_fps(self):
        now = monotonic()
        if self._fps_t is None:
            self._fps_t, self._fps_n = now, 0
            return
        self._fps_n += 1
        span = now - self._fps_t
        if span >= 1.0:
            self._process_fps = self._fps_n / span
            self._fps_t, self._fps_n = now, 0

    def status(self) -> dict:
        """
        The whole picture in one synchronous read. Cheap: no I/O, no locks held across work.

        THE THREE FACTS ARE SEPARATE FIELDS. `camera`, `gesture` and `state` answer different
        questions and a screen that showed one of them as all three would be the same defect
        as a speech card showing the requested device as the active one.
        """
        decision = self._decision
        camera = self.camera.telemetry()
        running = self.gesture_enabled and self.state in RUNNING_STATES
        return {
            "camera": camera["status"],
            "camera_device": camera["device"],
            "gesture_enabled": self.gesture_enabled,
            "state": self.state,
            "state_label": RUNTIME_LABELS.get(self.state, self.state),
            # THREE INDEPENDENT FACTS, THREE FIELDS. "Is the feature on", "did the user pause
            # it", and "can it see a hand" are different questions with different answers, and
            # a screen that derived any of them from another would eventually tell a user who
            # lowered their hand that they had paused the system.
            "paused": bool(running and self.state == GestureRuntimeState.PAUSED),
            "hand": bool(running and decision is not None
                         and decision.state != GestureState.NO_HAND),
            "gesture": (decision.label if decision is not None and running
                        else STATE_LABELS[GestureState.NO_HAND]),
            "gesture_state": (decision.state if decision is not None
                              else GestureState.NO_HAND),
            "error": self.error_detail or camera["error"],
        }

    def telemetry(self) -> dict:
        """
        Diagnostics. Everything measurable, in one dict, for the advanced view and `--doctor`.

        NOT shown on Home. A status card with eleven numbers on it is a status card nobody
        reads; the three facts a user needs are in `status()` and everything here is behind the
        diagnostics switch.
        """
        decision = self._decision
        camera = self.camera.telemetry()
        return {
            "camera": camera,
            "detector": self.detector.telemetry(),
            "pointer": self.pointer.telemetry(),
            "processing_fps": round(self._process_fps, 1),
            "camera_fps": camera["fps"],
            "dropped_frames": camera["dropped"],
            "outliers_dropped": self.stabilizer.dropped_outliers,
            "deadzone_holds": self.stabilizer.deadzone_holds,
            "speed_clamps": self.stabilizer.speed_clamps,
            "cursor_velocity": round(self.stabilizer.velocity, 4),
            "hand_stability": round(decision.stability, 3) if decision else 0.0,
            "gesture": decision.label if decision else "—",
            "gesture_confidence": round(max(
                decision.cursor_confidence, decision.left_click_confidence,
                decision.right_click_confidence, decision.scroll_confidence), 3
            ) if decision else 0.0,
            "accelerator": accelerator_report(),
            "config": self.config.summary(),
        }

    def log_diagnostics(self):
        """One DEBUG line of live telemetry. Called on demand, never per frame."""
        data = self.telemetry()
        debug(Subsystem.GESTURE,
              f"fps={data['processing_fps']} camera_fps={data['camera_fps']} "
              f"latency={data['detector']['latency_ms']}ms "
              f"stability={data['hand_stability']} "
              f"confidence={data['gesture_confidence']} "
              f"dropped={data['dropped_frames']} outliers={data['outliers_dropped']}")

    # ──────────────────────────────────────────────────────────────────
    #                          EVENT PUBLICATION
    # ──────────────────────────────────────────────────────────────────

    # How often status may reach the bus from the per-frame path. Explicit changes (a switch
    # being thrown, an error) publish immediately and ignore this.
    PUBLISH_INTERVAL_S = 0.2

    def _publish(self, throttled=False):
        """Announces the current status on the runtime bus: notification only, one direction; nothing here writes
        assistant state (design note in docs/subsystems/gesture.md)."""
        try:
            status = self.status()
            if throttled:
                now = monotonic()
                fingerprint = (status["camera"], status["gesture_enabled"], status["state"],
                               status["hand"], status["gesture"])
                if (fingerprint == self._published
                        and (now - self._published_t) < self.PUBLISH_INTERVAL_S):
                    return
                if (now - self._published_t) < self.PUBLISH_INTERVAL_S:
                    return
                self._published, self._published_t = fingerprint, now
            else:
                self._published_t = monotonic()
                self._published = (status["camera"], status["gesture_enabled"],
                                   status["state"], status["hand"], status["gesture"])
            if self._runtime is None:
                self._runtime = get_runtime_state()
            self._runtime.emit("gesture_state", **status)
        except Exception:
            pass


# ┌────────────────────────────────────────────────────────────────────────┐
# │                        PROCESS-WIDE ACCESSOR                           │
# └────────────────────────────────────────────────────────────────────────┘
# One controller, for the same reason `RuntimeState` and `CentralizedLLMEngine` have one: two
# would each own a camera, and most webcams cannot be opened twice. `reset_gesture_controller`
# exists for the test suite and shuts the previous one down rather than orphaning its thread.

_CONTROLLER = None
_CONTROLLER_LOCK = threading.Lock()


def get_gesture_controller(config=None, pointer=None) -> GestureController:
    global _CONTROLLER
    if _CONTROLLER is None:
        with _CONTROLLER_LOCK:
            if _CONTROLLER is None:
                _CONTROLLER = GestureController(config=config, pointer=pointer)
    return _CONTROLLER


def gesture_controller_if_running():
    """
    The live controller, or None — WITHOUT constructing one.

    Used by anything that only wants to report on gesture control (the startup report, the
    status card, `--doctor`). Asking "is gesture control running?" must not be the thing that
    starts a camera, which is the same rule `automation.targets.kayra_owned_pids` follows for
    the STT engine.
    """
    return _CONTROLLER


def reset_gesture_controller():
    """Tears the singleton down. Test-suite only."""
    global _CONTROLLER
    with _CONTROLLER_LOCK:
        controller, _CONTROLLER = _CONTROLLER, None
    if controller is not None:
        try:
            controller.shutdown()
        except Exception:
            pass
