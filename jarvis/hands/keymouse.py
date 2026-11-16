"""Keyboard, clipboard and mouse (family B, hands.md §2–3).

    keymouse.type_text("hello")         # typed into the focused app with wtype (text goes on stdin)
    keymouse.press_keys("ctrl+shift+t") # one shortcut, modifiers always released afterwards
    keymouse.copy("some text")          # onto the clipboard
    keymouse.click("left", 800, 450)    # move the pointer there, then click (uinput)

Kayra rule: never press modifiers in separate calls (a crash in between left Ctrl held down).
press_keys() sends the whole shortcut in ONE wtype call that presses and releases everything.

Mouse buttons and the wheel go through /dev/uinput, written with the standard library only (no
evdev dependency): a small virtual mouse is created on first use and kept open. Moving the
pointer to an exact position uses Hyprland instead (uinput only knows relative moves).
release_all() lets go of every mouse button; "stop everything" calls it.
"""

import fcntl
import os
import struct
import threading
import time

from jarvis.hands import hyprland, tools

# spoken / written key names -> wtype key names
MODIFIERS = {"ctrl": "ctrl", "control": "ctrl", "shift": "shift", "alt": "alt", "super": "logo",
             "win": "logo", "windows": "logo", "meta": "logo", "logo": "logo"}
KEYS = {"enter": "Return", "return": "Return", "esc": "Escape", "escape": "Escape", "tab": "Tab",
        "space": "space", "backspace": "BackSpace", "delete": "Delete", "del": "Delete", "up": "Up",
        "down": "Down", "left": "Left", "right": "Right", "home": "Home", "end": "End",
        "pageup": "Prior", "page up": "Prior", "pagedown": "Next", "page down": "Next",
        **{f"f{n}": f"F{n}" for n in range(1, 13)},
        # a modifier on its own ("press shift") is an ordinary key press
        "shift": "Shift_L", "ctrl": "Control_L", "control": "Control_L", "alt": "Alt_L", "super": "Super_L"}
MAX_TYPED = 2000  # longer text goes on the clipboard instead (and is pasted)


# ---------- keyboard ----------

def type_text(text: str) -> str:
    """Type text into the focused app. Long text is pasted from the clipboard instead."""
    if not text:
        raise ValueError("there's nothing to type")
    if len(text) > MAX_TYPED:
        copy(text)
        press_keys("ctrl+v")
        return f"Pasted {len(text)} characters."
    tools.change(["wtype", "-"], stdin=text)  # stdin: no quoting problems, text never on a command line
    return f"Typed {len(text)} characters."


def parse_keys(combo: str) -> tuple[list[str], str]:
    """'Ctrl + Shift + T' -> (['ctrl', 'shift'], 't'). Raises ValueError for an unknown key."""
    parts = [p.strip().lower() for p in combo.replace(" plus ", "+").split("+") if p.strip()]
    if not parts:
        raise ValueError("no keys given")
    mods, key = parts[:-1], parts[-1]
    if any(m not in MODIFIERS for m in mods):
        raise ValueError(f"unknown modifier in {combo!r}")
    if key not in KEYS and len(key) != 1:
        raise ValueError(f"unknown key {key!r}")
    return [MODIFIERS[m] for m in mods], KEYS.get(key, key)


def press_keys(combo: str) -> str:
    """Press one shortcut such as 'ctrl+c' — pressed and released in a single wtype call."""
    mods, key = parse_keys(combo)
    args = ["wtype"]
    for mod in mods:
        args += ["-M", mod]
    args += ["-k", key]
    for mod in reversed(mods):
        args += ["-m", mod]
    tools.change(args)
    return f"Pressed {combo}."


# ---------- clipboard ----------

def clipboard() -> str:
    """What is on the clipboard now ('' when it is empty or holds an image)."""
    try:
        return tools.read(["wl-paste", "--no-newline", "--type", "text"])
    except RuntimeError:  # wl-paste fails when the clipboard is empty
        return ""


def copy(text: str) -> str:
    """Put text on the clipboard."""
    tools.change(["wl-copy", "--"], stdin=text)  # "--": text that starts with "-" isn't an option
    return f"Copied {len(text)} characters."


# ---------- mouse (uinput) ----------
# Linux input constants (linux/input-event-codes.h, linux/uinput.h)
EV_SYN, EV_KEY, EV_REL = 0, 1, 2
REL_X, REL_Y, REL_WHEEL = 0, 1, 8
BUTTONS = {"left": 0x110, "right": 0x111, "middle": 0x112}
UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_RELBIT = 0x40045564, 0x40045565, 0x40045566
UI_DEV_SETUP, UI_DEV_CREATE = 0x405C5503, 0x5501
SETTLE_S = 0.3  # a brand-new device needs a moment before the compositor listens to it

_MOUSE: dict = {"fd": None}
_LOCK = threading.Lock()


def _mouse() -> int:
    """The virtual mouse's file descriptor, created on first use."""
    if _MOUSE["fd"] is not None:
        return _MOUSE["fd"]
    try:
        fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
    except OSError as error:
        raise tools.Unavailable("I can't use /dev/uinput (no permission), so I can't click") from error
    for bit, value in [(UI_SET_EVBIT, EV_KEY), (UI_SET_EVBIT, EV_REL), *((UI_SET_KEYBIT, b) for b in BUTTONS.values()),
                       (UI_SET_RELBIT, REL_X), (UI_SET_RELBIT, REL_Y), (UI_SET_RELBIT, REL_WHEEL)]:
        fcntl.ioctl(fd, bit, value)
    # struct uinput_setup: input_id (bustype=USB, vendor, product, version), name[80], ff_effects_max
    fcntl.ioctl(fd, UI_DEV_SETUP, struct.pack("HHHH80sI", 0x03, 0x1209, 0x4A52, 1, b"Jarvis virtual mouse", 0))
    fcntl.ioctl(fd, UI_DEV_CREATE)
    time.sleep(SETTLE_S)
    _MOUSE["fd"] = fd
    return fd


def _emit(events: list[tuple[int, int, int]]) -> None:
    """Write input events followed by a sync (struct input_event: time, type, code, value)."""
    fd = _mouse()
    for kind, code, value in [*events, (EV_SYN, 0, 0)]:
        os.write(fd, struct.pack("llHHi", 0, 0, kind, code, value))


def click(button: str = "left", x: int | None = None, y: int | None = None, double: bool = False) -> str:
    """Click a mouse button, first moving the pointer to x, y if given."""
    if button not in BUTTONS:
        raise ValueError(f"unknown mouse button {button!r}")
    if x is not None and y is not None:
        hyprland.move_cursor(x, y)
    if tools.DRY_RUN is not None:
        tools.DRY_RUN.append(f"uinput {'double-' if double else ''}click {button}")
        return "Clicked."
    with _LOCK:
        for _ in range(2 if double else 1):
            _emit([(EV_KEY, BUTTONS[button], 1)])
            _emit([(EV_KEY, BUTTONS[button], 0)])
    return "Clicked."


def scroll(direction: str, steps: int = 3) -> str:
    """Turn the mouse wheel up or down by a few notches, over whatever is under the pointer."""
    notches = max(1, min(int(steps), 20)) * (1 if direction == "up" else -1)
    if tools.DRY_RUN is not None:
        tools.DRY_RUN.append(f"uinput wheel {notches}")
        return "Scrolled."
    with _LOCK:
        for _ in range(abs(notches)):
            _emit([(EV_REL, REL_WHEEL, 1 if notches > 0 else -1)])
    return "Scrolled."


def release_all() -> None:
    """Let go of every mouse button (panic). Harmless when nothing is held or no mouse was made."""
    if _MOUSE["fd"] is None:
        return
    with _LOCK:
        _emit([(EV_KEY, code, 0) for code in BUTTONS.values()])
