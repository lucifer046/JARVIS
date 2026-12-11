"""The pointer and the keyboard on a Mac (platforms P3 part 2, D303; plan 03-macos.md §2), for hands/keymouse.py
and the macos desktop backend.

    macos_input.press(["logo"], "v")    # Cmd+V: keymouse's key names (logo is Command)
    macos_input.type_text("नमस्ते 👋")   # any text, as Unicode key events: no clipboard needed
    macos_input.click("left")           # where the pointer is

Everything here is a Quartz event, which macOS delivers only when Jarvis (the launcher app) has the Accessibility
permission; without it macOS drops them without a word, so every function asks first and says so (need_access).
Split from hands/macos.py (size limit). Imported only on a Mac; the tests replace the Mac's own calls at the end.
"""

import time

from jarvis.hands import tools

CHUNK = 20  # UTF-16 units per typed event: Quartz takes at most 20

ACCESS_HELP = ("I need the Accessibility permission for that: System Settings, Privacy & Security, Accessibility, "
               "and switch Jarvis on")

# keymouse's key names (wtype's) -> Mac virtual key codes (the US layout; HIToolbox Events.h)
KEY_CODES = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "q": 12, "w": 13,
    "e": 14, "r": 15, "y": 16, "t": 17,
    "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "=": 24, "9": 25, "7": 26, "-": 27, "8": 28, "0": 29,
    "]": 30, "o": 31, "u": 32, "[": 33, "i": 34, "p": 35, "Return": 36, "l": 37, "j": 38, "'": 39, "k": 40, ";": 41,
    "\\": 42, ",": 43, "/": 44, "n": 45, "m": 46, ".": 47, "Tab": 48, "space": 49, " ": 49, "`": 50,
    "BackSpace": 51, "Escape": 53, "Super_L": 55, "Shift_L": 56, "Alt_L": 58, "Control_L": 59,
    "F1": 122, "F2": 120, "F3": 99, "F4": 118, "F5": 96, "F6": 97, "F7": 98, "F8": 100, "F9": 101, "F10": 109,
    "F11": 103, "F12": 111, "Home": 115, "Prior": 116, "Delete": 117, "End": 119, "Next": 121,
    "Left": 123, "Right": 124, "Down": 125, "Up": 126,
}


# ---------- the pointer and the keyboard ----------

def mouse_pos() -> tuple[float, float] | None:
    """Where the pointer is now (points, top-left origin), or None when macOS can't say."""
    return _mouse_pos()


def move(x: float, y: float) -> None:
    """Put the pointer at x, y (points), so apps see it move there too (a hover)."""
    need_access()
    _post_mouse("move", x, y)


def click(button: str, double: bool = False) -> None:
    """Press and release a mouse button where the pointer is (twice, as one double click, with double)."""
    need_access()
    x, y = _mouse_pos() or (0, 0)
    for count in (1, 2) if double else (1,):
        _post_mouse("down", x, y, button, count)
        _post_mouse("up", x, y, button, count)


def scroll(notches: int) -> None:
    """Turn the wheel: positive up, negative down."""
    need_access()
    _post_scroll(notches)


def press(mods: list[str], key: str) -> None:
    """Press one shortcut (keymouse's names: mods ctrl, shift, alt, logo = Command; the key from its KEYS or one
    character). The modifiers ride on the key's own events, so nothing is ever left held (the Kayra rule)."""
    need_access()
    code = KEY_CODES.get(key, KEY_CODES.get(key.lower()))
    if code is None:
        raise ValueError(f"the key {key!r} isn't known on a Mac")
    _post_key(code, True, mods)
    _post_key(code, False, mods)


def type_text(text: str) -> None:
    """Type any text (Hindi and emoji too) as Unicode key events, CHUNK UTF-16 units at a time, never splitting one
    character in two."""
    need_access()
    chunk = ""
    for char in text:
        if len((chunk + char).encode("utf-16-le")) // 2 > CHUNK:
            _post_text(chunk)
            chunk = ""
        chunk += char
    if chunk:
        _post_text(chunk)


def ax_trusted() -> bool:
    """Has Jarvis's process the Accessibility permission? (For the testers' report and `doctor`.)"""
    return _ax_trusted()


def need_access() -> None:
    """Without the Accessibility permission macOS drops Jarvis's events without a word: say so instead."""
    if not _ax_trusted():
        raise tools.Unavailable(ACCESS_HELP)


# ---------- the Mac's own calls (the only lines that touch macOS; the tests replace them) ----------
# PyObjC is imported inside each one: this file is imported only on a Mac, and the tests on Linux never reach them.

def _ax_trusted() -> bool:
    """Has Jarvis (the launcher app) the Accessibility permission?"""
    import ApplicationServices

    return bool(ApplicationServices.AXIsProcessTrusted())


def _mouse_pos() -> tuple[float, float] | None:
    """The pointer's position (points, top-left origin)."""
    import Quartz

    event = Quartz.CGEventCreate(None)
    if event is None:
        return None
    point = Quartz.CGEventGetLocation(event)
    return point.x, point.y


def _post_mouse(kind: str, x: float, y: float, button: str = "left", clicks: int = 1) -> None:
    """Post one mouse event: kind move | down | up, for button left | right | middle."""
    import Quartz

    if kind == "move":
        Quartz.CGWarpMouseCursorPosition((x, y))
        event_type, number = Quartz.kCGEventMouseMoved, Quartz.kCGMouseButtonLeft
    else:
        types = {"left": (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp, Quartz.kCGMouseButtonLeft),
                 "right": (Quartz.kCGEventRightMouseDown, Quartz.kCGEventRightMouseUp, Quartz.kCGMouseButtonRight),
                 "middle": (Quartz.kCGEventOtherMouseDown, Quartz.kCGEventOtherMouseUp, Quartz.kCGMouseButtonCenter)}
        down, up, number = types[button]
        event_type = down if kind == "down" else up
    event = Quartz.CGEventCreateMouseEvent(None, event_type, (x, y), number)
    Quartz.CGEventSetIntegerValueField(event, Quartz.kCGMouseEventClickState, clicks)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)


def _post_scroll(notches: int) -> None:
    """Post one wheel event of `notches` lines (positive up)."""
    import Quartz

    event = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitLine, 1, int(notches))
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)


def _post_key(code: int, down: bool, mods: list[str]) -> None:
    """Post one key event with these modifiers held on it."""
    import Quartz

    masks = {"ctrl": Quartz.kCGEventFlagMaskControl, "shift": Quartz.kCGEventFlagMaskShift,
             "alt": Quartz.kCGEventFlagMaskAlternate, "logo": Quartz.kCGEventFlagMaskCommand}
    event = Quartz.CGEventCreateKeyboardEvent(None, code, down)
    flags = 0
    for mod in mods:
        flags |= masks[mod]
    Quartz.CGEventSetFlags(event, flags)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)


def _post_text(chunk: str) -> None:
    """Type a short piece of text (at most CHUNK UTF-16 units) as one key press carrying it."""
    import Quartz

    units = len(chunk.encode("utf-16-le")) // 2
    for down in (True, False):
        event = Quartz.CGEventCreateKeyboardEvent(None, 0, down)
        Quartz.CGEventKeyboardSetUnicodeString(event, units, chunk)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
    time.sleep(0.005)  # a moment per piece, so a busy app takes them in order
