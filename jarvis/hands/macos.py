"""Windows, the pointer, typing and the screen on a Mac (platforms P3 part 2, D303; plan 03-macos.md §2-3).

    desktop.windows()                 # the desktop layer forwards here when it runs on a Mac
    desktop.focus(window)             # through the Accessibility API

This is the `macos` backend of the desktop layer (P0, D301): the rest of Jarvis calls `hands/desktop.py`, which
imports this file only on a Mac, so PyObjC is never needed elsewhere. It answers the same questions as hyprland.py:
- windows come from the window server (CGWindowList), front to back, so the front window counts as the most recent;
- focusing, closing, minimising, moving and resizing go through the Accessibility API on the app's windows;
- the pointer, clicks, the wheel and keys are Quartz events (hands/macos_input.py); text is typed as Unicode, so
  Hindi and emoji work;
- pictures of the screen come from `screencapture`, then are scaled and converted with ImageIO.
A Mac has no public way to list Spaces or move a window to one (§3): workspaces have no names here, "workspace 3"
presses Ctrl+3 (Mission Control's "Switch to Desktop 3", when you switched those shortcuts on), and the hidden
"special:" workspaces Hyprland uses for minimising become a real minimise.
Accessibility (keys, clicks, windows) and Screen Recording (titles, pictures) are permissions you give once.
Jarvis's own windows (the web UI and the answer reader, part 4) are Chrome app windows of the UI's own Chrome
profile (D250): they are recognised by that profile on their process's command line and given the names they have
on Linux, so the rest of Jarvis never closes, counts or moves them.

Every call into macOS sits in the small functions at the end of this file ("the Mac's own calls"); the tests
replace them, so this file is tested on any machine (tests/test_macos_desktop.py) and for real on GitHub's Mac.
"""

import os
import tempfile

from jarvis.core import paths
from jarvis.hands import macos_apps, macos_input, tools
from jarvis.hands.desktop import READER_CLASS, Window

# what the Mac lacks of desktop.FEATURES (§2, §3): no Spaces to list or move windows to, no overlays above apps, no
# picker for screen shares, and no public way to set Night Shift, Focus, power modes or the exact brightness
CAN: set[str] = set()
NEAR_PT = 3  # a window's box from the window server and from Accessibility may differ by a point or two
MIN_SIZE_PT = 20  # smaller windows at the normal level are helpers (a tooltip, a hidden sheet), never targets
# F431: an off-screen window smaller than this is a helper surface (the full list had 61 entries, most of them those)
BIG_PT = 100
SPACE_WAIT_S = 1.5  # F420: after its app is brought forward, a window on another desktop shows within this
SAVED_BOX: dict = {}  # window address -> its box before maximize, so a second maximize puts it back
UI_PIDS: dict[int, bool] = {}  # a Chrome process -> is it the web UI's own Chrome? (asked once per process)
# D306: the hover bot's process (macos/companion/companion.py, started by main.py): its windows are Jarvis's own
OWN_PIDS: set[int] = set()
COMPANION_APP = "jarvis.companion"
UI_APP = "jarvis.ui"  # the web UI's windows on a Mac ("jarvis" in it makes them Jarvis's own, desktop.OWN_CLASSES)
READER_TITLE = "Jarvis answer"  # the reader page's title (ui/web/reader.html)


# ---------- windows ----------

def can(feature: str) -> bool:
    """Does a Mac have this desktop feature? None of desktop.FEATURES today (§2)."""
    return feature in CAN


def available() -> bool:
    """A Mac always has its window server."""
    return True


def _window(info: dict, recent: int) -> Window:
    """A Window from one entry of _window_list(). Every Mac window floats; workspaces have no names here."""
    app = _own_name(info["app"], int(info["pid"]), info["title"])
    return Window(str(info["id"]), app, info["title"], "", True, 0, False, recent,
                  tuple(int(v) for v in info["box"]), int(info["pid"]), str(info["id"]))


def _own_name(app: str, pid: int, title: str) -> str:
    """The app name a window is listed under: Linux's names for Jarvis's own Chrome windows (the reader by its
    title; without the Screen Recording permission there is no title, so it counts as the web UI, still Jarvis's
    own), the hover bot's windows by its process (D306), the bundle id for every other window."""
    if pid in OWN_PIDS:
        return COMPANION_APP
    if not any(name in app.lower() for name in ("chrome", "chromium", "brave")):
        return app
    if pid not in UI_PIDS:
        if len(UI_PIDS) > 200:  # processes come and go all day: forget the old ones now and then
            UI_PIDS.clear()
        UI_PIDS[pid] = f"--user-data-dir={paths.ui_chrome_dir()}" in _command_of(pid)
    if not UI_PIDS[pid]:
        return app
    return READER_CLASS if title.startswith(READER_TITLE) else UI_APP


def _all(hidden: bool) -> list[Window]:
    """Every normal window, Jarvis's own too, front to back. hidden=True adds minimised ones (and other Spaces')."""
    found = [info for info in _window_list(everything=hidden)
             if info["layer"] == 0 and min(info["box"][2:]) >= MIN_SIZE_PT and (hidden or info["onscreen"])]
    return [_window(info, recent) for recent, info in enumerate(found)]


def windows(hidden: bool = False) -> list[Window]:
    """Every window except Jarvis's own, most recently used (front) first. hidden=True includes minimised ones."""
    return [w for w in _all(hidden) if not w.own]


def active() -> Window | None:
    """The front window of the app in front, or None (an app with no window, the desktop)."""
    pid = _front_pid()
    return next((w for w in _all(False) if w.pid == pid), None)


def find(address: str) -> Window | None:
    """The window with this address (its window number), if it still exists (minimised ones too)."""
    return next((w for w in _all(True) if w.address == address), None)


def own_windows() -> list[Window]:
    """Jarvis's own windows: the web UI and the answer reader (the launcher lives in the menu bar)."""
    return [w for w in _all(True) if w.own]


def running_apps() -> list[dict]:
    """F431 (12-12: "how many apps are open?" got "no open windows"): every app that is open (in the Dock, not quit),
    Jarvis's own left out, with its windows counted: [{"name", "app" (bundle id), "windows", "minimized",
    "elsewhere" (on another desktop), "hidden" (the app is hidden, Cmd+H)}], in the order macOS lists them.
    The window server's list alone counts dozens of helper surfaces, so a window counts when Accessibility lists it
    as a standard window (this desktop and the Dock) or the window server shows it; one on another desktop counts
    when it is big, titled and not one of those (titles need Screen Recording)."""
    listed = [info for info in _window_list(everything=True)
              if info["layer"] == 0 and min(info["box"][2:]) >= MIN_SIZE_PT]
    trusted = macos_input.ax_trusted()
    found = []
    for app in macos_apps.dock_apps():
        pid, bundle = app["pid"], app["bundle"]
        if pid in OWN_PIDS or "jarvis" in bundle.lower() or "jarvis" in _own_name(bundle, pid, "").lower():
            continue  # the Jarvis app, the hover bot, the web UI's own Chrome
        mine = [info for info in listed if info["pid"] == pid]
        standard = [e for e in (_ax_windows(pid) if trusted else []) if _ax_get(e, "AXSubrole") == "AXStandardWindow"]
        titles = {str(_ax_get(e, "AXTitle") or "") for e in standard}
        elsewhere = sum(1 for info in mine if not info["onscreen"] and info["title"] and info["title"] not in titles
                        and min(info["box"][2:]) >= BIG_PT)
        shown = sum(1 for info in mine if info["onscreen"])
        found.append({"name": app["name"], "app": bundle, "hidden": app["hidden"], "elsewhere": elsewhere,
                      "windows": max(len(standard), shown) + elsewhere,
                      "minimized": sum(1 for e in standard if _ax_get(e, "AXMinimized"))})
    return found


def window_at(x: int, y: int) -> str:
    """The address of the topmost window under screen point (x, y), '' when none (re-checks a confirmed click)."""
    for window in _all(False):
        wx, wy, ww, wh = window.box
        if wx <= x < wx + ww and wy <= y < wy + wh:
            return window.address
    return ""


def _element(window: Window, retry: bool = True):
    """The window's Accessibility element: the one with the same box, else the same title, else the app's only
    window. LookupError when the window is gone; Unavailable without the Accessibility permission.
    F420 (12-12, "maximize the terminal": "isn't there any more"): Accessibility lists no window of another desktop
    or of a full-screen app, so with `retry` its app is brought forward first (macOS switches to its desktop) and
    the window looked for again. Terminal's title changes while a program runs in it, so the title alone can miss."""
    macos_input.need_access()
    elements = _ax_windows(window.pid)
    found = _match(elements, window)
    if found is None and len(elements) == 1 and sum(w.pid == window.pid for w in _all(True)) == 1:
        found = elements[0]  # the app's only window, whose title changed since the list was read
    if found is None and retry:
        _activate(window.pid)
        if tools.wait_for(lambda: _match(_ax_windows(window.pid), window) is not None, SPACE_WAIT_S, 0.1):
            return _element(window, retry=False)
    if found is None:
        raise LookupError(f"that window of {macos_apps.name_of(window.app)} isn't there any more")
    return found


def _match(elements: list, window: Window):
    """The element with the window's box (give or take NEAR_PT), else the first with its exact title, else None."""
    titled = None
    for element in elements:
        position, size = _ax_get(element, "AXPosition"), _ax_get(element, "AXSize")
        if position and size and _near((*position, *size), window.box):
            return element
        if titled is None and window.title and _ax_get(element, "AXTitle") == window.title:
            titled = element
    return titled


def _near(box: tuple, other: tuple) -> bool:
    """Are two boxes the same, give or take NEAR_PT points on each side?"""
    return all(abs(int(a) - int(b)) <= NEAR_PT for a, b in zip(box, other, strict=True))


def focus(window: Window) -> None:
    """Bring a window to the front: back from the Dock if minimised, its app in front, the window raised."""
    element = _element(window)
    if _ax_get(element, "AXMinimized"):
        _ax_set(element, "AXMinimized", False)
    _activate(window.pid)
    _ax_press(element, "AXRaise")


def bring_forward(window: Window) -> None:
    """Focus a window, wherever it is (a Mac has no hidden scratchpad to show first)."""
    focus(window)


def close(window: Window) -> None:
    """Press the window's close button (the app may still ask to save first). F456: a minimized window is brought
    back first (its close button can't be pressed in the Dock)."""
    element = _element(window)
    if _ax_get(element, "AXMinimized"):
        _ax_set(element, "AXMinimized", False)
    button = _ax_get(element, "AXCloseButton")
    if button is None or not _ax_press(button, "AXPress"):
        raise RuntimeError(f"{window.app} didn't let me close that window")


def window_state(window: Window, op: str) -> None:
    """Toggle maximize / fullscreen on one window. Every Mac window already floats, and none can be pinned."""
    if op == "fullscreen":
        element = _element(window)
        _ax_set(element, "AXFullScreen", not bool(_ax_get(element, "AXFullScreen")))
    elif op == "maximize":  # the screen's usable area (no menu bar, no Dock), and back to where it was
        if window.address in SAVED_BOX and state_of(window, "maximize"):
            place(window, SAVED_BOX.pop(window.address))
            return
        SAVED_BOX[window.address] = window.box
        place(window, _screen_of(window)["visible"])
    else:
        raise tools.Unavailable(f"{'floating' if op == 'float' else 'pinning'} a window isn't available on a Mac")


def state_of(window: Window, op: str) -> bool:
    """Is the window maximized (filling the screen's usable area) / fullscreen / floating / pinned right now?"""
    if op == "fullscreen":
        return bool(_ax_get(_element(window), "AXFullScreen"))
    if op == "maximize":
        return _near(window.box, _screen_of(window)["visible"])
    return op == "float"  # every Mac window floats; none is pinned


def place(window: Window, box: tuple, resize: bool = True) -> None:
    """Put a window's top-left at box[:2] and, with resize, give it the size box[2:] (points)."""
    element = _element(window)
    x, y, w, h = (int(v) for v in box)
    _ax_set(element, "AXPosition", (x, y))
    if resize:
        _ax_set(element, "AXSize", (w, h))


def place_next(name: str, app_pattern: str, box: tuple) -> bool:
    """A Mac has no window rules: the next window can't be placed before it opens (the caller places it after)."""
    return False


def _screen_of(window: Window) -> dict:
    """The screen the window's middle is on (the main screen when it is off every screen)."""
    x, y, w, h = window.box
    middle = (x + w / 2, y + h / 2)
    found = monitors()
    return next((m for m in found if m["x"] <= middle[0] < m["x"] + m["width"]
                 and m["y"] <= middle[1] < m["y"] + m["height"]), found[0])


# ---------- workspaces (§3: a Mac has no public way to list Spaces or move a window to one) ----------

def current_workspace() -> str:
    """'' : a Mac can't tell which Space is showing."""
    return ""


def empty_workspace() -> str:
    """A Mac can't tell which Space is empty."""
    raise tools.Unavailable("finding an empty workspace isn't available on a Mac")


def go_to_workspace(name: str) -> None:
    """Switch to Space 1-9 with Ctrl+number: Mission Control's "Switch to Desktop N" shortcuts, which you switch on
    once (System Settings, Keyboard, Keyboard Shortcuts, Mission Control)."""
    if not (name.isdigit() and 1 <= int(name) <= 9):
        raise tools.Unavailable(f"workspace {name} isn't available on a Mac; desktops 1 to 9 are")
    macos_input.press(["ctrl"], name)


def move_to_workspace(window: Window, name: str) -> None:
    """Hyprland's hidden "special:" workspaces (how Jarvis minimises there) become a real minimise; moving a window
    to another Space isn't possible on a Mac. "" (where a Mac window was before: undo of a minimise, F418) brings
    it back from the Dock."""
    if name == "":
        _ax_set(_element(window), "AXMinimized", False)
        return
    if not name.startswith("special:"):
        raise tools.Unavailable("moving a window to another workspace isn't possible on a Mac")
    _ax_set(_element(window), "AXMinimized", True)


def minimized(window: Window) -> bool:
    """Is the window in the Dock? (F418: a Mac window has no workspace name, so Hyprland's check could never pass.)
    Read only: the window's desktop is never switched to for it. False when it can't be found."""
    try:
        return bool(_ax_get(_element(window, retry=False), "AXMinimized"))
    except LookupError:
        return False


def hide_scratchpad() -> bool:
    """No scratchpad on a Mac."""
    return False


def overlay_layers(prefix: str) -> list[dict]:
    """No overlay layers on a Mac: the hover bot is two plain windows there (D306), marked by OWN_PIDS."""
    return []


def pause_animations() -> None:
    """Nothing to pause: a Mac can't peek at another Space."""
    return None


def resume_animations(saved) -> None:
    """Nothing to put back."""


def apply_share_setting() -> None:
    """Nothing to set: no overlay of Jarvis's to hide from screen shares on a Mac."""


def taken_keys() -> list[dict]:
    """A Mac can't list the shortcuts other apps use (the launcher learns a clash when it registers a key, part 5)."""
    return []


def load_keys(file: str) -> str:
    """The talk keys on a Mac belong to the Jarvis app (part 5), not to a file the desktop loads."""
    raise tools.Unavailable("the talk keys on a Mac come with the Jarvis app")


# ---------- the screen ----------

def monitors() -> list[dict]:
    """Every screen, as hyprland.monitors() gives them (points, top-left origin), plus `visible`: the box without the
    menu bar and the Dock. A Mac's screens have no workspace names."""
    return [{**screen, "workspace": "", "special": ""} for screen in _screens()]


def locked() -> bool:
    """Is the screen locked? False when macOS can't say."""
    return bool((_session() or {}).get("CGSSessionScreenIsLocked"))


def wake_screen() -> bool:
    """Turn a sleeping display on (a locked screen stays locked). False: no screensaver window was closed."""
    if tools.DRY_RUN is None:
        tools.change(["caffeinate", "-u", "-t", "2"], timeout=5)
    return False


def screenshot(box: tuple | None, file, scale: float | None = 1.0, fmt: str | None = "ppm", quality: int = 0,
               output: str = "", saving: bool = False) -> None:
    """The screen area box (x, y, width, height in points) into `file`, at `scale` pixels per point (None: the
    screen's own). fmt ppm | png | jpeg (None: from the file's name), quality for jpeg. Without a box: the whole
    screen `output` (a monitor's name; '' = the main one). saving=True (a screenshot you asked to keep) runs it as
    a change, so a dry run only records it."""
    args = ["screencapture", "-x", "-t", "png"]  # -x: no camera sound
    if box is not None:
        x, y, w, h = (int(v) for v in box)
        args += ["-R", f"{x},{y},{w},{h}"]
    elif output:
        names = [m["name"] for m in monitors()]
        args += ["-D", str(names.index(output) + 1 if output in names else 1)]
    _capture(args, file, scale, fmt, quality, saving, box[2:] if box is not None else None)


def screenshot_window(ident: str, file, scale: float | None = None, fmt: str = "ppm", quality: int = 0) -> None:
    """One window's own picture (nothing on top of it is in it), at its own scale unless `scale` is given."""
    if not ident:
        raise RuntimeError("no window id")
    window = find(ident)
    _capture(["screencapture", "-x", "-o", "-t", "png", "-l", ident], file, scale, fmt, quality, False,
             window.box[2:] if window else None)


def _capture(args: list[str], file, scale, fmt, quality: int, saving: bool, points: tuple | None) -> None:
    """Run screencapture into a PNG in a private temporary folder, then write `file` in the size and format asked
    (screencapture writes no PPM and always at the screen's own scale)."""
    fmt = fmt or {".jpg": "jpeg", ".jpeg": "jpeg", ".ppm": "ppm"}.get(os.path.splitext(str(file))[1].lower(), "png")
    size = (max(1, round(points[0] * scale)), max(1, round(points[1] * scale))) if scale and points else None
    if tools.DRY_RUN is not None:
        (tools.change if saving else tools.read)([*args, str(file)], timeout=10)
        return
    with tempfile.TemporaryDirectory(prefix="jarvis-shot-") as folder:
        raw = os.path.join(folder, "screen.png")
        (tools.change if saving else tools.read)([*args, raw], timeout=10)
        if not os.path.exists(raw):  # screencapture writes nothing without the Screen Recording permission
            raise tools.Unavailable("I need the Screen Recording permission for pictures of the screen: System "
                                    "Settings, Privacy & Security, Screen Recording, and switch Jarvis on")
        _image(raw, str(file), size, fmt, quality)


def permissions() -> dict:
    """Which of the two window permissions Jarvis's process has: accessibility (windows, keys, clicks) and
    screen_recording (window titles, pictures). For the testers' report and `doctor` (no window names)."""
    return {"accessibility": macos_input.ax_trusted(), "screen_recording": _screen_trusted()}


def pick_area() -> tuple:
    """A box can't be chosen on its own on a Mac: screencapture's picker gives the picture, never the box
    (a screenshot of an area you choose uses screenshot_picked instead)."""
    raise tools.Unavailable("choosing an area isn't available on a Mac; ask for a screenshot of an area instead")


def screenshot_picked(file) -> None:
    """You drag a box with macOS's own crosshair (Escape cancels: RuntimeError) and its picture is saved in `file`
    as PNG, at the screen's own scale. A change: a dry run only records it."""
    tools.change(["screencapture", "-i", "-s", "-x", "-t", "png", str(file)], timeout=60)
    if tools.DRY_RUN is None and not os.path.exists(file):  # Escape writes nothing; so does a missing permission
        raise RuntimeError("no area was chosen (cancelled, or Jarvis lacks the Screen Recording permission)")


# ---------- the pointer (clicks, the wheel and keys: hands/macos_input.py, used by keymouse) ----------

def move_cursor(x: float, y: float) -> None:
    """Put the pointer at screen position x, y (points), so apps see it move there too (a hover)."""
    macos_input.move(x, y)


def cursor_pos() -> tuple[int, int] | None:
    """Where the pointer is now (points), or None when macOS can't say."""
    found = macos_input.mouse_pos()
    return (int(found[0]), int(found[1])) if found else None


# ---------- the Mac's own calls (the only lines that touch macOS; the tests replace them) ----------
# PyObjC is imported inside each one: this file is imported only on a Mac, and the tests on Linux never reach them.

def _window_list(everything: bool) -> list[dict]:
    """The window server's windows, front to back: id, app (bundle id, else its name), title, box (points, top-left
    origin), pid, layer (0 = normal windows), onscreen. Titles need the Screen Recording permission ('' without)."""
    import AppKit
    import Quartz

    option = Quartz.kCGWindowListOptionAll if everything else Quartz.kCGWindowListOptionOnScreenOnly
    infos = Quartz.CGWindowListCopyWindowInfo(option | Quartz.kCGWindowListExcludeDesktopElements,
                                              Quartz.kCGNullWindowID) or []
    bundles: dict = {}
    found = []
    for entry in infos:
        info = dict(entry)  # the window server's dictionaries as plain Python ones
        pid = int(info.get("kCGWindowOwnerPID", 0))
        if pid not in bundles:
            app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
            bundles[pid] = str((app.bundleIdentifier() if app else None) or info.get("kCGWindowOwnerName") or "")
        bounds = dict(info.get("kCGWindowBounds") or {})
        found.append({"id": int(info.get("kCGWindowNumber", 0)), "app": bundles[pid],
                      "title": str(info.get("kCGWindowName") or ""), "pid": pid,
                      "box": (bounds.get("X", 0), bounds.get("Y", 0), bounds.get("Width", 0), bounds.get("Height", 0)),
                      "layer": int(info.get("kCGWindowLayer", 0)), "onscreen": bool(info.get("kCGWindowIsOnscreen"))})
    return found


def _command_of(pid: int) -> str:
    """A process's command line ('' when it is gone or can't be read)."""
    try:
        return tools.read(["ps", "-o", "command=", "-p", str(pid)], timeout=3)
    except (RuntimeError, tools.Unavailable, OSError):
        return ""


def _front_pid() -> int:
    """The process of the app in front (0 when none)."""
    import AppKit

    app = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
    return int(app.processIdentifier()) if app else 0


def _activate(pid: int) -> None:
    """Bring an app to the front."""
    import AppKit

    app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if app is not None:
        app.activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps)


def _screen_trusted() -> bool:
    """Has Jarvis's process the Screen Recording permission? (Asking never shows macOS's question.)"""
    import Quartz

    return bool(Quartz.CGPreflightScreenCaptureAccess())


def _ax_windows(pid: int) -> list:
    """The app's windows as Accessibility elements."""
    import ApplicationServices

    app = ApplicationServices.AXUIElementCreateApplication(pid)
    error, found = ApplicationServices.AXUIElementCopyAttributeValue(app, "AXWindows", None)
    return list(found or []) if error == 0 else []


def _ax_get(element, attribute: str):
    """One attribute of an element (AXPosition and AXSize as plain (x, y) / (w, h)); None when it has none."""
    import ApplicationServices

    error, value = ApplicationServices.AXUIElementCopyAttributeValue(element, attribute, None)
    if error != 0 or value is None:
        return None
    if attribute in ("AXPosition", "AXSize"):
        kind = ApplicationServices.kAXValueCGPointType if attribute == "AXPosition" \
            else ApplicationServices.kAXValueCGSizeType
        ok, found = ApplicationServices.AXValueGetValue(value, kind, None)
        if not ok:
            return None
        return (found.x, found.y) if attribute == "AXPosition" else (found.width, found.height)
    return value


def _ax_set(element, attribute: str, value) -> bool:
    """Set one attribute: a bool, or (x, y) for AXPosition, (w, h) for AXSize. True when the app took it."""
    import ApplicationServices
    import Quartz

    if attribute == "AXPosition":
        value = ApplicationServices.AXValueCreate(ApplicationServices.kAXValueCGPointType, Quartz.CGPointMake(*value))
    elif attribute == "AXSize":
        value = ApplicationServices.AXValueCreate(ApplicationServices.kAXValueCGSizeType, Quartz.CGSizeMake(*value))
    return ApplicationServices.AXUIElementSetAttributeValue(element, attribute, value) == 0


def _ax_press(element, action: str) -> bool:
    """Perform an action on an element (AXRaise, AXPress). True when it was done."""
    import ApplicationServices

    return ApplicationServices.AXUIElementPerformAction(element, action) == 0


def _screens() -> list[dict]:
    """Every screen: name, focused (the main one), x, y, width, height (points, top-left origin, as the window server
    and the pointer count them), scale, refresh, visible (the box without the menu bar and the Dock)."""
    import AppKit

    screens = list(AppKit.NSScreen.screens())
    if not screens:
        return []
    top = screens[0].frame().size.height  # Cocoa counts from the bottom of the first screen; flip to the top
    main = AppKit.NSScreen.mainScreen()

    def box(frame) -> tuple:
        return (int(frame.origin.x), int(top - frame.origin.y - frame.size.height), int(frame.size.width),
                int(frame.size.height))

    found = []
    for number, screen in enumerate(screens, 1):
        x, y, w, h = box(screen.frame())
        name = str(screen.localizedName()) if hasattr(screen, "localizedName") else f"screen {number}"
        refresh = float(screen.maximumFramesPerSecond()) if hasattr(screen, "maximumFramesPerSecond") else 60.0
        found.append({"name": name, "focused": screen == main, "x": x, "y": y, "width": w, "height": h,
                      "scale": float(screen.backingScaleFactor()), "refresh": refresh,
                      "visible": box(screen.visibleFrame())})
    return found


def _session() -> dict:
    """The login session's state (CGSSessionScreenIsLocked …)."""
    import Quartz

    return dict(Quartz.CGSessionCopyCurrentDictionary() or {})


def _image(source: str, target: str, size: tuple | None, fmt: str, quality: int) -> None:
    """Write the PNG `source` to `target` as ppm, png or jpeg, scaled to size (pixels; None: as it is)."""
    import Foundation
    import Quartz

    image = Quartz.CGImageSourceCreateImageAtIndex(
        Quartz.CGImageSourceCreateWithURL(Foundation.NSURL.fileURLWithPath_(source), None), 0, None)
    if image is None:
        raise RuntimeError("the picture of the screen couldn't be read")
    width, height = size or (Quartz.CGImageGetWidth(image), Quartz.CGImageGetHeight(image))
    context = Quartz.CGBitmapContextCreate(None, width, height, 8, width * 4, Quartz.CGColorSpaceCreateDeviceRGB(),
                                           Quartz.kCGImageAlphaNoneSkipLast)
    Quartz.CGContextSetInterpolationQuality(context, Quartz.kCGInterpolationHigh)
    Quartz.CGContextDrawImage(context, Quartz.CGRectMake(0, 0, width, height), image)
    if fmt == "ppm":  # RGBX rows, top row first -> P6 (what hands/screen.py reads, as from grim)
        raw = bytes(Quartz.CGBitmapContextGetData(context).as_buffer(width * height * 4))
        rgb = bytearray(width * height * 3)
        for channel in range(3):
            rgb[channel::3] = raw[channel::4]
        with open(target, "wb") as out:
            out.write(b"P6\n%d %d\n255\n" % (width, height) + bytes(rgb))
        return
    kind = "public.jpeg" if fmt == "jpeg" else "public.png"
    destination = Quartz.CGImageDestinationCreateWithURL(Foundation.NSURL.fileURLWithPath_(target), kind, 1, None)
    options = {Quartz.kCGImageDestinationLossyCompressionQuality: (quality or 80) / 100} if fmt == "jpeg" else None
    Quartz.CGImageDestinationAddImage(destination, Quartz.CGBitmapContextCreateImage(context), options)
    if not Quartz.CGImageDestinationFinalize(destination):
        raise RuntimeError("the picture of the screen couldn't be written")

