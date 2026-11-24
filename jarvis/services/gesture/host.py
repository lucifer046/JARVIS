"""What the gesture package needs from its host, given by Jarvis (v1.27, D153), and Jarvis's switch for it. The
ONLY Jarvis-specific file in this folder.

    await asyncio.to_thread(host.switch, True, bus.publish)   # "turn on hand gestures": camera + pointer
    host.hold(True)                                            # a question is open: the hand can't click

The other files in this folder are Kayra's gesture package, copied unchanged except for their imports (and two
files split for the 600-line limit, see states.py). Kayra imported six host modules; each now comes from here:

    kayra.core.logbus        -> Subsystem, debug / info / success / warning / error   (Jarvis's log, "gesture")
    kayra.core.config        -> env, env_bool, env_int, env_float                     ([gesture] in config.toml)
    kayra.core.paths         -> model_path                                            (~/.jarvis/models)
    kayra.core.runtime_state -> get_runtime_state().emit(...)                         (EMIT hook -> the event bus)
    kayra.platforms          -> pointer_injector()                                    (Hyprland + Jarvis's uinput)
    kayra.platforms.windows  -> dropped (Linux only for now)

Settings: Kayra read ~45 GESTURE_* variables from .env. Here GESTURE_CLICK_THRESHOLD is `click_threshold` in the
[gesture] section of config.toml (lowercase, no prefix); anything not set keeps Kayra's default.
"""

import importlib.util
import os

from jarvis.actions import share
from jarvis.core import config, log, paths
from jarvis.hands import hyprland, keymouse, tools

logger = log.get("gesture")


# ---------- kayra.core.logbus ----------

class Subsystem:
    """The two log sources the package names."""
    GESTURE = "GESTURE"
    CAMERA = "CAMERA"


def debug(subsystem: str, message: str, **_kwargs) -> None:
    """Kayra's logbus.debug -> Jarvis's log."""
    logger.debug("%s: %s", subsystem.lower(), message)


def info(subsystem: str, message: str, **_kwargs) -> None:
    """Kayra's logbus.info -> Jarvis's log."""
    logger.info("%s: %s", subsystem.lower(), message)


success = info  # Kayra printed successes in green; in Jarvis's log they are plain info lines


def warning(subsystem: str, message: str, **_kwargs) -> None:
    """Kayra's logbus.warning -> Jarvis's log."""
    logger.warning("%s: %s", subsystem.lower(), message)


def error(subsystem: str, message: str, **_kwargs) -> None:
    """Kayra's logbus.error -> Jarvis's log."""
    logger.error("%s: %s", subsystem.lower(), message)


# ---------- kayra.core.config ----------

# Jarvis's own defaults where they differ from Kayra's (gesture accuracy upgrade, D164). Measured live 2026-11-24:
# 1280x720 cost 58 % of one core against 30 % at 640x480, with the same frame rate and the hand seen as often, so the
# size stays Kayra's 640x480. MJPG is asked for (the measured 30 % was with it; 1280x720 runs at 30 fps only in MJPG,
# for anyone who sets camera_width = 1280 and camera_height = 720 in [gesture]). A value in [gesture] or the
# environment still wins.
JARVIS_DEFAULTS = {"GESTURE_CAMERA_FOURCC": "MJPG"}


def env(name: str, default=None):
    """A GESTURE_* setting from [gesture] in config.toml ("GESTURE_CAMERA_INDEX" -> gesture.camera_index), else the
    real environment, else Jarvis's own default (JARVIS_DEFAULTS), else Kayra's default. Blank means unset."""
    key = name.lower().removeprefix("gesture_")
    value = (config.load().get("gesture") or {}).get(key)
    if value is None or str(value).strip() == "":
        value = os.environ.get(name)
    if value is None or str(value).strip() == "":
        return JARVIS_DEFAULTS.get(name, default)
    return value


def env_bool(name: str, default: bool = False) -> bool:
    """A yes/no setting (true, 1, yes, on)."""
    raw = env(name)
    return default if raw is None else str(raw).strip().lower() in ("1", "true", "yes", "on")


def env_int(name: str, default: int, minimum=None, maximum=None) -> int:
    """A whole-number setting, clamped; a bad value keeps the default."""
    try:
        value = int(str(env(name, default)).strip())
    except (TypeError, ValueError):
        return default
    if minimum is not None:
        value = max(minimum, value)
    return min(maximum, value) if maximum is not None else value


def env_float(name: str, default: float, minimum=None, maximum=None) -> float:
    """A number setting, clamped; a bad value keeps the default."""
    try:
        value = float(str(env(name, default)).strip())
    except (TypeError, ValueError):
        return default
    if minimum is not None:
        value = max(minimum, value)
    return min(maximum, value) if maximum is not None else value


# ---------- kayra.core.paths ----------

def model_path(*parts: str) -> str:
    """~/.jarvis/models/<parts> as a string, like Kayra's (MediaPipe refuses a Path: found on the first real start).
    setup.py --gesture puts hand_landmarker.task there."""
    return str(paths.folder("models").joinpath(*parts))


# ---------- kayra.core.runtime_state ----------

# set by switch(): (event, **data) -> the event bus. None = nobody listens (tests, the usertest)
EMIT: dict = {"to": None}


class _Runtime:
    """Kayra's runtime_state: the controller emits its status here ("gesture_state", **status)."""

    def emit(self, event: str, **data) -> None:
        """Pass the event on; a listener's failure never reaches the 30 Hz gesture thread."""
        if EMIT["to"] is not None:
            try:
                EMIT["to"](event, **data)
            except Exception as failure:  # the UI being slow or gone must not stop the pointer
                logger.debug("gesture event not delivered: %s", failure)


_RUNTIME = _Runtime()


def get_runtime_state() -> _Runtime:
    """The one runtime-state object."""
    return _RUNTIME


# ---------- kayra.platforms: the pointer ----------

# Kayra's pointer.py speaks Windows mouse flags; these are the ones it sends
LEFT_DOWN, RIGHT_DOWN = 0x0002, 0x0008


class JarvisInjector:
    """Moves the pointer through Hyprland (absolute, layout pixels) and clicks / scrolls through Jarvis's own uinput
    mouse (hands/keymouse.py: the standard library, no evdev). Same methods as Kayra's LinuxInjector.

    The hand's area is the whole desktop: every monitor, side by side as Hyprland lays them out (a v1.27 known issue
    was a pointer stuck on the monitor focused when gestures started). A point between monitors of different sizes
    is put on the nearest monitor. The layout is read when gestures turn on: after plugging in a monitor, turn
    gestures off and on again.

    v1.27 safety rule: while Jarvis shares your screen the hand moves nothing (people in the call would see a
    pointer wandering and could watch an accidental click), unless gesture.during_share is true."""

    name = "hyprland+uinput"

    def __init__(self):
        # read once: config.load() parses a file, far too slow for 30 moves a second
        self._during_share = env_bool("GESTURE_DURING_SHARE", False)
        self.refresh_hz, self.pixel_step = 120.0, 1.0  # for the glide (motion.py): ticks a second, one pixel
        try:
            monitors = [m for m in hyprland.ask("monitors") if not m.get("disabled")]
        except (tools.Unavailable, RuntimeError):
            monitors = []
        self._rects = [_layout_rect(m) for m in monitors] or [(0, 0, 1920, 1080)]  # (x, y, width, height)
        focused = next((m for m in monitors if m.get("focused")), monitors[0] if monitors else None)
        if focused:
            self.refresh_hz = float(focused.get("refreshRate") or 120.0)
        if monitors:  # one physical pixel on the sharpest monitor: half a layout pixel on a 2x screen
            self.pixel_step = min(1.0 / (float(m.get("scale") or 1.0) or 1.0) for m in monitors)
        # the box around every monitor: the hand's area, in layout pixels
        left, top = min(r[0] for r in self._rects), min(r[1] for r in self._rects)
        right, bottom = max(r[0] + r[2] for r in self._rects), max(r[1] + r[3] for r in self._rects)
        self._origin, self._size = (left, top), (right - left, bottom - top)

    def screen_size(self) -> tuple[int, int]:
        """The desktop's size in layout pixels (the box around every monitor)."""
        return self._size

    def _on_a_monitor(self, x: float, y: float) -> tuple[float, float]:
        """The point itself when a monitor shows it, else the nearest point on the nearest monitor (monitors of
        different sizes leave empty corners in the box, where Hyprland can't put the pointer)."""
        best, best_gap = (x, y), None
        for left, top, width, height in self._rects:
            px, py = min(max(x, left), left + width - 1), min(max(y, top), top + height - 1)
            gap = (px - x) ** 2 + (py - y) ** 2
            if gap == 0:
                return x, y
            if best_gap is None or gap < best_gap:
                best, best_gap = (px, py), gap
        return best

    def _sharing(self) -> bool:
        """Is a screen share running (and the hand not allowed to act during one)?"""
        return share.STATE["sharing"] is not None and not self._during_share

    def move(self, x: float, y: float) -> None:
        """Put the pointer at x, y of the desktop (fractions allowed: the glide sends physical pixels)."""
        if not self._sharing():
            hyprland.move_cursor(*self._on_a_monitor(self._origin[0] + x, self._origin[1] + y))

    def position(self) -> tuple[int, int]:
        """Where the pointer is on the desktop; LookupError when Hyprland can't say."""
        found = hyprland.cursor_pos()
        if found is None:
            raise LookupError("the pointer position is unknown")
        return found[0] - self._origin[0], found[1] - self._origin[1]

    def click(self, down: int, _up: int) -> None:
        """One click of the button Kayra's flag names (left unless it is the right-button flag)."""
        if not self._sharing():
            keymouse.click("right" if down == RIGHT_DOWN else "left")

    def wheel(self, delta: int) -> None:
        """Windows wheel units (120 a notch) -> uinput notches."""
        notches = int(delta / 120) or (1 if delta > 0 else -1 if delta < 0 else 0)
        if notches and not self._sharing():
            keymouse.scroll("up" if notches > 0 else "down", abs(notches))

    def release_buttons(self) -> None:
        """Let go of anything held (gesture off mid-pinch must never leave a button down)."""
        keymouse.release_all()


def _layout_rect(monitor: dict) -> tuple[int, int, int, int]:
    """A Hyprland monitor as (x, y, width, height) in LOGICAL pixels, the space movecursor uses (Kayra's
    _layout_size): its pixel size divided by its scale, turned when the monitor is rotated 90 or 270 degrees."""
    scale = float(monitor.get("scale") or 1.0) or 1.0
    width, height = round(int(monitor["width"]) / scale), round(int(monitor["height"]) / scale)
    if int(monitor.get("transform") or 0) % 2:
        width, height = height, width
    return int(monitor.get("x") or 0), int(monitor.get("y") or 0), width, height


def pointer_injector():
    """(injector, detail) like Kayra's; None when Hyprland isn't running. Clicks need /dev/uinput write access."""
    if hyprland.socket_path() is None:
        return None, "Hyprland isn't running, so the pointer can't be moved"
    detail = JarvisInjector.name
    if not os.access("/dev/uinput", os.W_OK):
        detail += " (clicks unavailable: no write access to /dev/uinput)"
    return JarvisInjector(), detail


# ---------- Jarvis's side: the switch, the camera indicator, the safety hold ----------

HELD = {"on": False}  # a question is open (v1.27 safety rule): the hand moves nothing until it is answered


def running():
    """The gesture controller if one was started, else None (asking never starts a camera)."""
    from jarvis.services.gesture.controller import gesture_controller_if_running  # here: controller imports host

    return gesture_controller_if_running()


def camera_on() -> bool:
    """Is the gesture camera on right now? (the indicator)"""
    controller = running()
    return bool(controller is not None and controller.camera_enabled())


# ---------- the camera's exposure (gesture accuracy upgrade, D164) ----------

EXPOSURE = {"device": None}  # the camera whose exposure Jarvis fixed, so gestures off can give it back


def set_exposure() -> str:
    """gesture.exposure = a number (in 100 microsecond steps, e.g. 80 = 8 ms): a fixed, short exposure while gestures
    are on, so a moving hand isn't blurred when the room is dim and the camera's auto exposure lengthens. "auto" (the
    default) leaves the camera alone. Returns what was done, for the log. Never raises: the camera still works."""
    value = str(env("GESTURE_EXPOSURE", "auto") or "auto").strip().lower()
    if value in ("", "auto"):
        return "exposure: auto"
    try:
        steps = min(max(int(float(value)), 50), 10000)  # the webcam's own range (v4l2-ctl --list-ctrls)
    except ValueError:
        return f"exposure: {value!r} isn't a number, left on auto"
    device = f"/dev/video{env_int('GESTURE_CAMERA_INDEX', 0, 0, 16)}"
    try:  # auto_exposure 1 = manual on UVC webcams; exposure_time_absolute is in 100 microsecond steps
        tools.change(["v4l2-ctl", "-d", device, "-c", "auto_exposure=1", "-c", f"exposure_time_absolute={steps}"])
    except (tools.Unavailable, RuntimeError) as failure:
        return f"exposure not fixed: {failure}"
    EXPOSURE["device"] = device
    return f"exposure: fixed at {steps / 10:g} ms"


def restore_exposure() -> None:
    """Give the camera its automatic exposure back (gestures off). Does nothing if Jarvis never changed it."""
    device, EXPOSURE["device"] = EXPOSURE["device"], None
    if device is None:
        return
    try:  # 3 = aperture priority, the webcam's own default
        tools.change(["v4l2-ctl", "-d", device, "-c", "auto_exposure=3"])
    except (tools.Unavailable, RuntimeError) as failure:
        logger.info("camera exposure not restored: %s", failure)


def switch(on: bool, publish) -> str:
    """Turn hand gesture control (and its camera) on or off; returns what to say. Blocking (the camera and MediaPipe
    take ~1 s to start): call it in a worker thread. publish(event, **data) is the event bus: the "camera" setting
    is the indicator the companion panel shows, and a desktop notification says the camera is on."""
    from jarvis.services.gesture.controller import get_gesture_controller

    if on:
        missing = [name for module, name in (("cv2", "OpenCV"), ("mediapipe", "MediaPipe"))
                   if importlib.util.find_spec(module) is None]
        if missing:
            return f"Hand gestures are unavailable: {' and '.join(missing)} isn't installed. Run python setup.py " \
                   "--gesture."
        EMIT["to"] = lambda event, **data: publish("gesture", **data) if event == "gesture_state" else None
        controller = get_gesture_controller()
        ok, detail = controller.set_gesture(True, reason="voice")
        if not ok:
            return f"Hand gestures didn't start: {detail}."
        if HELD["on"]:
            controller.pointer.disable()
        logger.info(set_exposure())
        publish("setting", key="camera", value=True)
        _notify("Camera on for hand gestures", "Say \"gestures off\" to turn it off.")
        return "Hand gestures on. Point to move, pinch to click, make a fist to pause. Say gestures off to stop."
    controller = running()
    if controller is not None:
        controller.set_gesture(False, reason="voice")
        controller.set_camera(False)  # gesture off also releases the camera: no light left on
    restore_exposure()
    publish("setting", key="camera", value=False)
    return "Hand gestures off, and the camera is off."


def hold(on: bool) -> None:
    """While a question is open the hand can't click (a pinch could press Yes on the web page by accident): the
    pointer is stopped, and given back once nothing is waiting for an answer."""
    HELD["on"] = on
    controller = running()
    if controller is None or not controller.gesture_enabled:
        return
    if on:
        controller.pointer.disable()  # also lets go of a held button
    else:
        controller.pointer.enable()


def _notify(title: str, text: str) -> None:
    """A desktop notification (the privacy indicator); a missing notify-send is not an error here."""
    try:
        tools.change(["notify-send", "-a", "Jarvis", "-i", "camera-web", title, text])
    except (tools.Unavailable, RuntimeError) as failure:
        logger.info("camera notification not shown: %s", failure)
