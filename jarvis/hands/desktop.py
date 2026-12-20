"""The desktop layer (P0, D301): the one door between Jarvis and the window system, for every platform.

    desktop.windows()                       # every window, most recently used first
    desktop.go_to_workspace("3")
    if desktop.can("workspaces"): …         # ask first where a desktop may lack something

Everything that lists, focuses, closes or moves windows, switches workspaces, reads the pointer or the screens goes
through these functions, never through `hyprland` directly. Each one forwards to the backend module picked once:
`hyprland`, and `macos` (P3, hands/macos.py); `gnome` (P2) is added next to them later, so the code calling these
functions never changes again (docs/planning/platforms/00-desktop-layer.md).

The backend is imported only when it is picked, so a GNOME or Mac library is never loaded on Arch. With Hyprland's
signature set, Hyprland is always picked, whatever else is set (the promise that Arch never breaks).
"""

import os
from dataclasses import dataclass

from jarvis.core import config, platform
from jarvis.hands import tools

OWN_CLASSES = ("jarvis",)  # window classes that belong to Jarvis itself (never closed or moved)
# the answer reader's window class (Chrome names an app window after its address; "-<profile>" follows)
READER_CLASS = "chrome-jarvis.localhost__reader"
STATES = ("maximize", "fullscreen", "float", "pin")  # what window_state() toggles

# what a desktop may lack (can()); Hyprland has all of them
FEATURES = ("workspaces", "move_window_to_workspace", "peek_workspace", "overlay", "share_picker", "night_light",
            "dnd", "clear_notifications", "power_profiles", "exact_brightness", "echo_cancel")


# ---------- the shared window ----------

@dataclass
class Window:
    """One window, as the desktop reports it (only the fields Jarvis uses). Every backend fills the same fields."""
    address: str  # a stable id for this window (Hyprland's address)
    app: str  # window class, e.g. "com.microsoft.VSCode"
    title: str
    workspace: str  # "" on a desktop without workspaces
    floating: bool
    fullscreen: int  # 0 none, 1 maximized, 2 fullscreen
    pinned: bool
    recent: int  # focus history: 0 = focused now, 1 = before that …
    box: tuple = (0, 0, 0, 0)  # x, y, width, height in layout points (a screenshot of just this window, D177)
    pid: int = 0  # the app's process; a closed window's app may still be saving (F209: wait for it to exit)
    ident: str = ""  # the window's own picture id (Hyprland's stableId for `grim -T`); '' when unknown

    @property
    def selector(self) -> str:
        """How Hyprland's dispatchers name this exact window (never by name: by address)."""
        return f"address:{self.address}"

    @property
    def own(self) -> bool:
        """True for Jarvis's own windows."""
        return any(name in self.app.lower() for name in OWN_CLASSES)


# ---------- which backend ----------

BACKEND: dict = {"module": None, "name": ""}  # picked once at first use (tests set the module to a fake)


class NoDesktop:
    """The backend when this desktop has none yet (GNOME before P2) or `desktop.backend` = none:
    every window call says plainly that it isn't available here, and Jarvis still runs (voice, brain, WhatsApp,
    web UI). The few calls that never raise on Hyprland (locked, cursor_pos, wake_screen) answer "no" here too."""

    def __init__(self, name: str) -> None:
        """name: the desktop that was found, said in the message."""
        self.name = name

    def __getattr__(self, function: str):
        """Any other function: one that raises Unavailable when called."""
        def unavailable(*_args, **_kwargs):
            raise tools.Unavailable(f"windows and workspaces aren't available on this desktop ({self.name})")
        return unavailable

    def locked(self) -> bool:
        """Can't tell: not locked."""
        return False

    def cursor_pos(self) -> None:
        """Can't tell where the pointer is."""
        return None

    def wake_screen(self) -> bool:
        """Nothing to close."""
        return False

    def can(self, _feature: str) -> bool:
        """Nothing is available."""
        return False

    def available(self) -> bool:
        """No window system Jarvis can work with."""
        return False

    def hide_scratchpad(self) -> bool:
        """No scratchpad to hide."""
        return False

    def apply_share_setting(self) -> None:
        """No share rule to set."""


def choose() -> str:
    """Which backend to use: the setting `desktop.backend`, or with "auto" Hyprland's signature first, then GNOME,
    then macOS. Nothing matched (a terminal, a test, CI): Hyprland, as before P0, whose calls say it isn't reachable."""
    setting = str(config.get("desktop.backend") or "auto").lower()
    if setting != "auto":
        return setting
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):  # exactly today's condition: Arch always lands here
        return "hyprland"
    if "GNOME" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper():
        return "gnome"
    if platform.system() == "macos":  # core.platform, the one answer (F396: the tests can pin it)
        return "macos"
    return "hyprland"


def backend():
    """The backend module, picked once (choose()) and imported only then."""
    if BACKEND["module"] is None:
        name = choose()
        if name == "hyprland":
            from jarvis.hands import hyprland  # late: hyprland imports Window from this file
            BACKEND["module"] = hyprland
        elif name == "macos":  # P3 (D303): imported only here, so PyObjC is never needed anywhere else
            from jarvis.hands import macos
            BACKEND["module"] = macos
        else:  # TODO(P2): the gnome backend
            BACKEND["module"] = NoDesktop(name)
        BACKEND["name"] = name
    return BACKEND["module"]


def name() -> str:
    """The backend's name ("hyprland", "gnome", "macos", "none"), for `doctor`."""
    backend()
    return BACKEND["name"]


def can(feature: str) -> bool:
    """Does this desktop have `feature` (one of FEATURES)? Ask before something a desktop may lack, so a missing
    feature says "unavailable on this desktop" the same way everywhere instead of failing halfway."""
    return bool(backend().can(feature))


def need(feature: str, what: str) -> None:
    """Raise Unavailable ("<what> isn't available on this desktop") unless the desktop has `feature`."""
    if not can(feature):
        raise tools.Unavailable(f"{what} isn't available on this desktop")


# ---------- windows (forwarded to the backend; see hyprland.py for what each does there) ----------

def windows(hidden: bool = False) -> list[Window]:
    """Every window except Jarvis's own, most recently used first. hidden=True includes minimized ones."""
    # the plain call stays plain, so a backend (or a test's fake) without the argument works as before P0
    return backend().windows(hidden=True) if hidden else backend().windows()


def active() -> Window | None:
    """The focused window, or None."""
    return backend().active()


def find(address: str) -> Window | None:
    """The window with this id, if it still exists (minimized ones too)."""
    return backend().find(address)


def minimized(window: Window) -> bool:
    """Is the window minimised? Hyprland: it is on the hidden workspace Jarvis minimises to (as before); a backend
    with real minimising (a Mac, F418) says it itself."""
    if window.workspace == "special:minimized":
        return True
    check = getattr(backend(), "minimized", None)
    return bool(check(window)) if check else False


def running_apps() -> list[dict] | None:
    """The apps that are open, each with its windows counted (a Mac, F431), or None where the desktop has no such
    list (Hyprland: windows are listed by workspace instead)."""
    found = getattr(backend(), "running_apps", None)
    return found() if found else None


def window_at(x: int, y: int) -> str:
    """The id of the topmost window under screen point (x, y) ('' when none)."""
    return backend().window_at(x, y)


def focus(window: Window) -> None:
    """Bring a window to the front (switches to its workspace)."""
    backend().focus(window)


def close(window: Window) -> None:
    """Ask a window to close (the app may still ask to save first)."""
    backend().close(window)


def window_state(window: Window, op: str) -> None:
    """Toggle maximize / fullscreen / float / pin on one window."""
    backend().window_state(window, op)


def state_of(window: Window, op: str) -> bool:
    """Is the window maximized / fullscreen / floating / pinned right now?"""
    return backend().state_of(window, op)


# ---------- workspaces, screen and pointer ----------

def current_workspace() -> str:
    """The name of the workspace on screen ("1", "2" …)."""
    return backend().current_workspace()


def empty_workspace() -> str:
    """The lowest-numbered workspace with no windows."""
    return backend().empty_workspace()


def go_to_workspace(name: str) -> None:
    """Switch the screen to a workspace."""
    backend().go_to_workspace(name)


def move_to_workspace(window: Window, name: str) -> None:
    """Move a window to another workspace without following it (you stay where you are)."""
    backend().move_to_workspace(window, name)


def locked() -> bool:
    """Is the screen locked? False when the desktop can't say."""
    return backend().locked()


def wake_screen() -> bool:
    """Close the screensaver and turn the screens on, so Jarvis works on the real desktop. Never raises."""
    return backend().wake_screen()


def move_cursor(x: float, y: float) -> None:
    """Put the mouse pointer at screen position x, y (layout pixels)."""
    backend().move_cursor(x, y)


def cursor_pos() -> tuple[int, int] | None:
    """Where the mouse pointer is now (layout pixels), or None when the desktop can't say."""
    return backend().cursor_pos()


# ---------- named questions and moves (P0: these replaced raw Hyprland requests in the callers) ----------

def available() -> bool:
    """Is the desktop's window system reachable here?"""
    return bool(backend().available())


def monitors() -> list[dict]:
    """Every screen that is on: name, focused, x, y, width, height (layout points), scale, refresh, workspace (the
    one showing), special (a scratchpad showing on it, or '')."""
    return backend().monitors()


def focused_monitor() -> dict:
    """The screen with the focus (the first one if none says so). Unavailable when there is no screen."""
    found = monitors()
    if not found:
        raise tools.Unavailable("no screen found")
    return next((m for m in found if m["focused"]), found[0])


def own_windows() -> list[Window]:
    """Jarvis's own windows (the answer reader, the web UI), which windows() leaves out."""
    return backend().own_windows()


# the web UI's window: Chrome names an app window after its address on Linux; on a Mac hands/macos.py lists it so
UI_CLASSES = ("chrome-jarvis.localhost", "jarvis.ui")


def ui_windows() -> list[Window]:
    """The web UI's windows (the control panel), never the answer reader's. F496: windows() leaves Jarvis's own
    windows out, so nothing that closes windows could see the control panel."""
    return [w for w in own_windows()
            if w.app.lower().startswith(UI_CLASSES) and not w.app.startswith(READER_CLASS)]


def overlay_layers(prefix: str) -> list[dict]:
    """Jarvis's own overlay layers whose name starts with `prefix`: namespace, monitor and box of each."""
    return backend().overlay_layers(prefix)


def hide_scratchpad() -> bool:
    """Hide a scratchpad showing on the focused screen, so a new window opens where you are. Best effort."""
    return backend().hide_scratchpad()


def bring_forward(window: Window) -> None:
    """Focus a window, showing the hidden scratchpad it may be on first."""
    backend().bring_forward(window)


def place(window: Window, box: tuple, resize: bool = True) -> None:
    """Put a floating window at box[:2] and, with resize, give it the size box[2:]."""
    backend().place(window, box, resize)


def place_next(name: str, app_pattern: str, box: tuple) -> bool:
    """Open the next window of the app matching `app_pattern` floating at box, without the focus. True if taken."""
    return bool(backend().place_next(name, app_pattern, box))


def pause_animations():
    """Turn the workspace switch animation off for a blink; returns what resume_animations() puts back."""
    return backend().pause_animations()


def resume_animations(saved) -> None:
    """Put the workspace switch animation back."""
    backend().resume_animations(saved)


def taken_keys() -> list[dict]:
    """Every key combination the desktop has bound (mods, key, what it does)."""
    return backend().taken_keys()


def load_keys(file: str) -> str:
    """Load Jarvis's key file into the running desktop now: "ok", or what the desktop answered."""
    return backend().load_keys(file)


def apply_share_setting() -> None:
    """Make the no-screen-share rule for Jarvis's character follow companion.show_in_shares."""
    backend().apply_share_setting()


# ---------- pictures of the screen ----------

def screenshot(box: tuple | None, file, scale: float | None = 1.0, fmt: str | None = "ppm", quality: int = 0,
               output: str = "", saving: bool = False) -> None:
    """A picture of the screen area box (x, y, width, height in layout points) into `file`, `scale` pixels per point
    (None: the screen's own); without a box the screen `output`. saving=True: a screenshot you keep (a change)."""
    backend().screenshot(box, file, scale, fmt, quality, output, saving)


def screenshot_window(ident: str, file, scale: float | None = None, fmt: str = "ppm", quality: int = 0) -> None:
    """One window's own picture (nothing on top of it in it). RuntimeError when the desktop can't take one."""
    backend().screenshot_window(ident, file, scale, fmt, quality)


def pick_area() -> tuple:
    """Let you drag a box on the screen: (x, y, width, height). RuntimeError when you cancel."""
    return backend().pick_area()


def screenshot_picked(file) -> None:
    """Let you drag a box and keep its picture in `file` (PNG, the screen's own scale): a screenshot you asked for,
    so a change. RuntimeError when you cancel. (A Mac's picker gives the picture, never the box: P3 part 4.)"""
    backend().screenshot_picked(file)
