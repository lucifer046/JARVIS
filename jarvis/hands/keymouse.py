"""Keyboard, clipboard and mouse (family B, hands.md §2–3).

    keymouse.type_text("hello")         # pasted into the focused app (a terminal: wtype, text on stdin)
    keymouse.press_keys("ctrl+shift+t") # one shortcut, modifiers always released afterwards
    keymouse.copy("some text")          # onto the clipboard
    keymouse.click("left", 800, 450)    # move the pointer there, then click (uinput)
    keymouse.glide(800, 450)            # move the pointer there smoothly, so you can see where it goes (v1.30)

Kayra rule: never press modifiers in separate calls (a crash in between left Ctrl held down).
press_keys() sends the whole shortcut in ONE wtype call that presses and releases everything.

Mouse buttons and the wheel go through /dev/uinput, written with the standard library only (no
evdev dependency): a small virtual mouse is created on first use and kept open. Moving the
pointer to an exact position uses Hyprland instead (uinput only knows relative moves).
release_all() lets go of every mouse button; "stop everything" calls it.
On a Mac (P3) the keys, text, clicks and the wheel are Quartz events (hands/macos_input.py), and app shortcuts use
Cmd: "cmd" and "command" are names for the logo key (Super on Linux, Command on a Mac), "option" for alt.
"""

import fcntl
import os
import struct
import threading
import time

from jarvis.core import platform
from jarvis.hands import desktop, tools

# spoken / written key names -> wtype key names
MODIFIERS = {"ctrl": "ctrl", "control": "ctrl", "shift": "shift", "alt": "alt", "option": "alt", "super": "logo",
             "win": "logo", "windows": "logo", "meta": "logo", "logo": "logo", "cmd": "logo", "command": "logo"}
KEYS = {"enter": "Return", "return": "Return", "esc": "Escape", "escape": "Escape", "tab": "Tab",
        "space": "space", "backspace": "BackSpace", "delete": "Delete", "del": "Delete", "up": "Up",
        "down": "Down", "left": "Left", "right": "Right", "home": "Home", "end": "End",
        "pageup": "Prior", "page up": "Prior", "pagedown": "Next", "page down": "Next",
        **{f"f{n}": f"F{n}" for n in range(1, 13)},
        # a modifier on its own ("press shift") is an ordinary key press
        "shift": "Shift_L", "ctrl": "Control_L", "control": "Control_L", "alt": "Alt_L", "super": "Super_L"}
MAX_TYPED = 2000  # longer text goes on the clipboard instead (and is pasted)


# ---------- keyboard ----------

TERMINALS = ("kitty", "alacritty", "foot", "ghostty", "wezterm", "xterm", "konsole", "terminal")
PASTE_SETTLE_S = 0.3  # the app reads the clipboard after Ctrl+V arrives; only then is your clipboard put back


def type_text(text: str) -> str:
    """Type text into the focused app. Apps other than terminals get it PASTED (from Auren: wtype drops letters
    in Chrome and Electron apps, and a typed newline presses Enter, which sends in a chat); your clipboard is put
    back afterwards. Terminals get wtype (Ctrl+V isn't paste there), unless the text is very long. F318 (12-04
    14:28): "typed into the box" was said, but the text wasn't there: the answer now names the window that got it,
    and with no window in front (or only Jarvis's own) nothing is typed."""
    if not text:
        raise ValueError("there's nothing to type")
    known, window = _front()
    if len(text) > MAX_TYPED or (known and not _is_terminal(window)):
        said = _paste(text)
    else:  # a terminal, or no desktop to ask (typing key by key is the old, safe way)
        _send_text(text)
        said = f"Typed {len(text)} characters."
    return f"{said[:-1]} into {window.title[:40] or window.app}." if window else said


def _front() -> tuple[bool, "desktop.Window | None"]:
    """(Hyprland answered, the window in front). F318: typing with nothing in front, or into Jarvis's own window,
    would land nowhere you can see, so it is refused (LookupError)."""
    try:
        window = desktop.active()
    except (tools.Unavailable, RuntimeError):
        return False, None
    if window is None:
        raise LookupError("no window is in front, so the text would go nowhere; click the box first")
    if window.own:
        raise LookupError("my own window is in front; click the box you want the text in first")
    return True, window


def _is_terminal(window) -> bool:
    """Is this window a terminal (Ctrl+V isn't paste there)?"""
    return any(name in window.app.lower() for name in TERMINALS)


def _paste(text: str) -> str:
    """Paste text through the clipboard, marked sensitive (a clipboard history doesn't keep it), then put the old
    clipboard back, unless you copied something else meanwhile."""
    before = clipboard()
    _clipboard_set(text, sensitive=True)
    press_keys(f"{primary()}+v")
    if tools.DRY_RUN is None:
        time.sleep(PASTE_SETTLE_S)
    if before and clipboard() == text:
        copy(before)
    return f"Pasted {len(text)} characters."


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
    """Press one shortcut such as 'ctrl+c' — pressed and released in a single wtype call. A modifier with a digit
    (Ctrl+2: "go to tab 2") goes through Jarvis's own uinput device by physical key instead: wtype's keys sit on
    made-up keycodes and Chromium reads the keycode for Ctrl+1..9, so wtype's Ctrl+2 did nothing in Chrome (Auren's
    lesson). Without uinput it falls back to wtype."""
    mods, key = parse_keys(combo)
    if mods and key.isdigit() and not _mac():  # a Mac's key events are physical keys already
        try:
            return _press_physical(mods, key, combo)
        except tools.Unavailable:
            pass
    _send_keys(mods, key)
    return f"Pressed {combo}."


# physical key codes (linux/input-event-codes.h) for _press_physical
KEY_CODES = {"ctrl": 29, "shift": 42, "alt": 56, "logo": 125,
             **{str(n): 1 + n for n in range(1, 10)}, "0": 11}  # KEY_1 = 2 … KEY_9 = 10, KEY_0 = 11


def _press_physical(mods: list[str], key: str, combo: str) -> str:
    """Press modifiers + a digit as real keys on the virtual device, and release them all (never left held)."""
    codes = [KEY_CODES[m] for m in mods] + [KEY_CODES[key]]
    if tools.DRY_RUN is not None:
        tools.DRY_RUN.append(f"uinput keys {combo}")
        return f"Pressed {combo}."
    _mouse()  # the virtual device (made on first use) has these keys too
    with _LOCK:
        try:
            for code in codes:
                _emit([(EV_KEY, code, 1)])
        finally:
            for code in reversed(codes):  # Kayra rule: modifiers are always released, even after an error
                _emit([(EV_KEY, code, 0)])
    return f"Pressed {combo}."


# ---------- clipboard ----------

def clipboard() -> str:
    """What is on the clipboard now ('' when it is empty or holds an image)."""
    return _clipboard_get()


def selection() -> str:
    """The text selected in the app in front ('' when nothing is): Ctrl+C over a marker put on the clipboard first,
    so "nothing was copied" can be told apart from your own clipboard; the clipboard is put back after."""
    before, mark = clipboard(), f"jarvis-{time.monotonic_ns()}"
    _clipboard_set(mark, sensitive=True)  # sensitive: a clipboard history skips it
    press_keys(f"{primary()}+c")
    if tools.DRY_RUN is None:
        time.sleep(PASTE_SETTLE_S)
    got = clipboard()
    if before:
        copy(before)
    return "" if got == mark else got


def copy(text: str) -> str:
    """Put text on the clipboard."""
    _clipboard_set(text)
    return f"Copied {len(text)} characters."


def copy_image(file) -> None:
    """Put a PNG picture (a file) on the clipboard. On a Mac (P3 part 4) AppleScript reads it as PNG data: pbcopy
    takes text only. The path is an argument there, never written into the script."""
    if _mac():
        tools.change(["osascript", "-e", "on run argv", "-e",
                      "set the clipboard to (read (POSIX file (item 1 of argv)) as «class PNGf»)", "-e", "end run",
                      str(file)])
        return
    with open(file, "rb") as picture:
        tools.change(["wl-copy", "--type", "image/png"], stdin=picture.read())


# ---------- the system's tools (P0, D301) ----------
# The only lines in this file that start a program: typing, key presses and the clipboard. P2 (GNOME: Jarvis's own
# keyboard and a paste) and P3 (macOS: Quartz events, pbcopy) put their own way behind these few functions, so
# type_text, press_keys, copy and their callers never change. The mouse goes through _emit (uinput) below.

def _mac() -> bool:
    """Is this a Mac (P3)? Keys, text, clicks and the wheel go through hands/macos_input.py there."""
    return platform.system() == "macos"


def primary() -> str:
    """The modifier app shortcuts use (copy, paste, new tab): ctrl on Linux, cmd on a Mac (P3). Callers write
    f"{primary()}+c", never "ctrl+c", for an app's own shortcut."""
    return "cmd" if _mac() else "ctrl"


def _send_text(text: str) -> None:
    """Type text key by key (wtype). On stdin: no quoting problems, and the text is never on a command line."""
    if _mac():
        _on_mac("type", lambda m: m.type_text(text))
        return
    tools.change(["wtype", "-"], stdin=text)


def _send_keys(mods: list[str], key: str) -> None:
    """Press one shortcut in a single call that presses and releases everything (Kayra rule)."""
    if _mac():
        _on_mac(f"keys {'+'.join([*mods, key])}", lambda m: m.press(mods, key))
        return
    args = ["wtype"]
    for mod in mods:
        args += ["-M", mod]
    args += ["-k", key]
    for mod in reversed(mods):
        args += ["-m", mod]
    tools.change(args)


def _clipboard_get() -> str:
    """The clipboard's text ('' when it is empty or holds an image)."""
    if _mac():  # P3: pbpaste prints nothing for an empty clipboard or an image
        return tools.read(["pbpaste"])
    try:
        return tools.read(["wl-paste", "--no-newline", "--type", "text"])
    except RuntimeError:  # wl-paste fails when the clipboard is empty
        return ""


def _clipboard_set(text: str, sensitive: bool = False) -> None:
    """Put text on the clipboard; sensitive=True asks a clipboard history not to keep it (Linux's wl-copy only)."""
    if _mac():  # P3: pbcopy reads stdin; macOS keeps no clipboard history of its own
        tools.change(["pbcopy"], stdin=text)
        return
    if sensitive:
        try:
            tools.change(["wl-copy", "--sensitive", "--"], stdin=text)
            return
        except RuntimeError:  # an older wl-copy without --sensitive: a plain copy
            pass
    tools.change(["wl-copy", "--"], stdin=text)  # "--": text that starts with "-" isn't an option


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
        # F463: say how to get it back, not only that it is missing
        raise tools.Unavailable(f"I can't use /dev/uinput (no permission), so I can't click: "
                                f"{platform.uinput_fix()}") from error
    keys = [*BUTTONS.values(), *KEY_CODES.values()]  # mouse buttons, and the keys for Ctrl+digit shortcuts
    for bit, value in [(UI_SET_EVBIT, EV_KEY), (UI_SET_EVBIT, EV_REL), *((UI_SET_KEYBIT, b) for b in keys),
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


GLIDE_STEPS = 12  # the screen agent's pointer: 12 small moves …
GLIDE_S = 0.35  # … over 0.35 s: slow enough to follow with your eyes, fast enough not to feel slow


def glide(x: int, y: int) -> None:
    """Move the pointer to x, y in small eased steps (v1.30: you see where the screen agent is about to click).
    Without a known start position it simply jumps there."""
    start = desktop.cursor_pos() if tools.DRY_RUN is None else None
    if start is None:
        desktop.move_cursor(x, y)
        return
    for step in range(1, GLIDE_STEPS + 1):
        t = step / GLIDE_STEPS
        eased = t * t * (3 - 2 * t)  # smoothstep: starts and ends gently
        desktop.move_cursor(round(start[0] + (x - start[0]) * eased), round(start[1] + (y - start[1]) * eased))
        time.sleep(GLIDE_S / GLIDE_STEPS)


def click(button: str = "left", x: int | None = None, y: int | None = None, double: bool = False) -> str:
    """Click a mouse button, first moving the pointer to x, y if given."""
    if button not in BUTTONS:
        raise ValueError(f"unknown mouse button {button!r}")
    if x is not None and y is not None:
        desktop.move_cursor(x, y)
    if _mac():
        _on_mac(f"{'double-' if double else ''}click {button}", lambda m: m.click(button, double))
        return "Clicked."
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
    if _mac():
        _on_mac(f"wheel {notches}", lambda m: m.scroll(notches))
        return "Scrolled."
    if tools.DRY_RUN is not None:
        tools.DRY_RUN.append(f"uinput wheel {notches}")
        return "Scrolled."
    with _LOCK:
        for _ in range(abs(notches)):
            _emit([(EV_REL, REL_WHEEL, 1 if notches > 0 else -1)])
    return "Scrolled."


def release_all() -> None:
    """Let go of every mouse button and key of the virtual device (panic). Harmless when nothing is held or no
    device was made."""
    if _MOUSE["fd"] is None:
        return
    with _LOCK:
        _emit([(EV_KEY, code, 0) for code in [*BUTTONS.values(), *KEY_CODES.values()]])


def _on_mac(what: str, act) -> None:
    """Do one input act with hands/macos_input.py (imported only on a Mac); a dry run only records it."""
    if tools.DRY_RUN is not None:
        tools.DRY_RUN.append(f"quartz {what}")
        return
    from jarvis.hands import macos_input

    act(macos_input)
