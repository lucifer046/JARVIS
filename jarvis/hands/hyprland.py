"""Windows and workspaces through Hyprland's own socket (family A, hands.md §2).

    hyprland.go_to_workspace("3")
    hyprland.window_state(hyprland.active(), "fullscreen")

Why the socket and not `hyprctl`: it is the same request without starting a process (~0.1 ms).
The socket is $XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE/.socket.sock; a leading "j/"
asks for JSON.

Kayra lesson (Hyprland 0.55+): `dispatch` now takes a Lua expression such as
`hl.dsp.focus({ workspace = "3" })`. The old form gets an error *string* back, not a refused
connection, so a client that took "any reply" as success silently did nothing. dispatch() tries
Lua first, falls back to the old form, and counts only a literal "ok" as success.

Jarvis's own windows are never targets (automation-catalog §P).
"""

import json
import os
import socket
import time
from dataclasses import dataclass

from jarvis.core import config, log
from jarvis.hands import tools

TIMEOUT_S = 0.5
# the answer reader's window class (Chrome names an app window after its address; "-<profile>" follows)
READER_CLASS = "chrome-jarvis.localhost__reader"
OWN_CLASSES = ("jarvis",)  # window classes that belong to Jarvis itself (never closed or moved)
_LUA = {"works": None}  # learned from the first dispatch: does this Hyprland speak Lua?


# ---------- the socket ----------

def socket_path() -> str | None:
    """The request socket, or None when this isn't a Hyprland session."""
    signature = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    if not signature:
        return None
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    path = os.path.join(runtime, "hypr", signature, ".socket.sock")
    return path if os.path.exists(path) else None


def _send(command: str) -> str | None:
    """One request, the raw reply (tests swap SEND for a fake). None when Hyprland can't be reached."""
    path = socket_path()
    if not path:
        return None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(TIMEOUT_S)
            sock.connect(path)
            sock.sendall(command.encode())
            chunks = []
            while data := sock.recv(65536):
                chunks.append(data)
        return b"".join(chunks).decode(errors="replace")
    except OSError:
        return None


SEND = _send


def ask(what: str):
    """A JSON query such as "clients" or "activeworkspace". Raises Unavailable without Hyprland."""
    reply = SEND("j/" + what)
    if reply is None:
        raise tools.Unavailable("Hyprland isn't reachable")
    try:
        return json.loads(reply)
    except ValueError as error:
        raise RuntimeError(f"Hyprland gave an odd answer to {what}") from error


def lua(value) -> str:
    """A Lua literal for a dispatch argument (strings are quoted and escaped)."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return str(value)
    text = str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
    return f'"{text}"'


def dispatch(lua_call: str, legacy: str) -> None:
    """Run one dispatcher: the Lua form first, then the old form. Raises unless Hyprland said "ok"."""
    if tools.DRY_RUN is not None:
        tools.DRY_RUN.append(f"hyprland dispatch {lua_call}")
        return
    if _LUA["works"] is not False and (SEND(f"dispatch {lua_call}") or "").strip() == "ok":
        _LUA["works"] = True
        return
    if _LUA["works"] is not True and (SEND(f"dispatch {legacy}") or "").strip() == "ok":
        _LUA["works"] = False
        return
    raise RuntimeError("Hyprland refused that")


def apply_share_setting() -> None:
    """Make the no-screen-share rule follow companion.show_in_shares (without Hyprland: nothing to do).
    Moved here from services/conversation.py (size limit, v1.31)."""
    try:
        show_in_shares(bool(config.get("companion.show_in_shares")))
    except (tools.Unavailable, RuntimeError) as error:
        log.get("hands").info("share setting not applied: %s", error)


def show_in_shares(show: bool) -> None:
    """Let screen shares and recordings see Jarvis's character and bubble (True), or black them out (False).

    Turns the layer rule JARVIS_NO_SHARE on or off while Hyprland runs (setup.py --desktop puts it in
    bindings.lua; that line also reads companion.show_in_shares, so a config reload keeps the choice).
    This is the companion's own look, set only by you (companion.show_in_shares), not a gate Action.
    Raises Unavailable without Hyprland, RuntimeError if Hyprland refused.
    """
    reply = SEND(f"eval if JARVIS_NO_SHARE then JARVIS_NO_SHARE:set_enabled({lua(not show)}) end")
    if reply is None:
        raise tools.Unavailable("Hyprland isn't reachable")
    if reply.strip() != "ok":
        raise RuntimeError(f"Hyprland refused the share setting: {reply.strip()[:80]}")


# ---------- windows ----------

@dataclass
class Window:
    """One window, as Hyprland reports it (only the fields Jarvis uses)."""
    address: str
    app: str  # window class, e.g. "com.microsoft.VSCode"
    title: str
    workspace: str
    floating: bool
    fullscreen: int  # 0 none, 1 maximized, 2 fullscreen
    pinned: bool
    recent: int  # focus history: 0 = focused now, 1 = before that …
    box: tuple = (0, 0, 0, 0)  # x, y, width, height in layout points (a screenshot of just this window, D177)
    pid: int = 0  # the app's process; a closed window's app may still be saving (F209: wait for it to exit)

    @property
    def selector(self) -> str:
        """How dispatchers name this exact window (never by name: by address)."""
        return f"address:{self.address}"

    @property
    def own(self) -> bool:
        """True for Jarvis's own windows."""
        return any(name in self.app.lower() for name in OWN_CLASSES)


def _window(client: dict) -> Window:
    """A Window from one entry of `clients` / `activewindow`."""
    return Window(client["address"], str(client.get("class") or client.get("initialClass") or ""),
                  str(client.get("title") or ""), str((client.get("workspace") or {}).get("name", "")),
                  bool(client.get("floating")), int(client.get("fullscreen") or 0), bool(client.get("pinned")),
                  int(client.get("focusHistoryID", 99)),
                  (*client.get("at", (0, 0)), *client.get("size", (0, 0))), int(client.get("pid") or 0))


def windows(hidden: bool = False) -> list[Window]:
    """Every window except Jarvis's own, most recently used first. hidden=True includes minimized ones."""
    found = [_window(c) for c in ask("clients")
             if c.get("mapped", True) and c.get("address") and (hidden or not _hidden(c))]
    return sorted((w for w in found if not w.own), key=lambda w: w.recent)


def _hidden(client: dict) -> bool:
    """Hidden from view: minimized (a special workspace) or behind another tab in a group."""
    return bool(client.get("hidden")) or str((client.get("workspace") or {}).get("name", "")).startswith("special:")


def active() -> Window | None:
    """The focused window, or None."""
    client = ask("activewindow")
    return _window(client) if isinstance(client, dict) and client.get("address") else None


def find(address: str) -> Window | None:
    """The window with this address, if it still exists (minimized ones too)."""
    return next((w for w in windows(hidden=True) if w.address == address), None)


def hide_special() -> bool:
    """Hide a special workspace (the scratchpad) showing on the focused screen, so a new window opens on the
    normal workspace instead of inside it (from Auren). True when one was hidden; best effort (False when Hyprland
    can't say)."""
    try:
        monitor = next((m for m in ask("monitors") if m.get("focused")), {})
    except (tools.Unavailable, RuntimeError):
        return False
    special = str((monitor.get("specialWorkspace") or {}).get("name") or "")
    if not special.startswith("special:"):
        return False
    name = special.removeprefix("special:")
    dispatch(f"hl.dsp.workspace.toggle_special({lua(name)})", f"togglespecialworkspace {name}")
    return True


def window_at(x: int, y: int) -> str:
    """The address of the window under screen point (x, y) on a workspace that is showing ('' when none): the
    topmost one (floating first, then the most recently used). Used to re-check a confirmed click (from Auren)."""
    shown = {str((m.get("activeWorkspace") or {}).get("name", "")) for m in ask("monitors")}
    under = [c for c in ask("clients") if c.get("mapped", True) and not c.get("hidden")
             and str((c.get("workspace") or {}).get("name", "")) in shown
             and c["at"][0] <= x < c["at"][0] + c["size"][0] and c["at"][1] <= y < c["at"][1] + c["size"][1]]
    if not under:
        return ""
    return min(under, key=lambda c: (not c.get("floating"), int(c.get("focusHistoryID", 99))))["address"]


def focus(window: Window) -> None:
    """Bring a window to the front (switches to its workspace)."""
    dispatch(f"hl.dsp.focus({{ window = {lua(window.selector)} }})", f"focuswindow {window.selector}")


def close(window: Window) -> None:
    """Ask a window to close (the app may still ask to save first)."""
    dispatch(f"hl.dsp.window.close({{ window = {lua(window.selector)} }})", f"closewindow {window.selector}")


# op -> (Lua call, old-style dispatcher, the field that shows it worked). All are toggles, so undo = same op.
STATES = {
    "maximize": ('fullscreen({{ mode = "maximized", action = "toggle", window = {w} }})', "fullscreen 1"),
    "fullscreen": ('fullscreen({{ mode = "fullscreen", action = "toggle", window = {w} }})', "fullscreen 0"),
    "float": ('float({{ action = "toggle", window = {w} }})', "togglefloating"),
    "pin": ("pin({{ window = {w} }})", "pin"),
}


def window_state(window: Window, op: str) -> None:
    """Toggle maximize / fullscreen / float / pin on one window."""
    call, legacy = STATES[op]
    dispatch("hl.dsp.window." + call.format(w=lua(window.selector)), f"{legacy} {window.selector}")


def state_of(window: Window, op: str) -> bool:
    """Is the window maximized / fullscreen / floating / pinned right now?"""
    return {"maximize": window.fullscreen == 1, "fullscreen": window.fullscreen == 2,
            "float": window.floating, "pin": window.pinned}[op]


# ---------- workspaces ----------

def current_workspace() -> str:
    """The name of the workspace on screen ("1", "2" …)."""
    return str(ask("activeworkspace").get("name", ""))


def empty_workspace() -> str:
    """The lowest-numbered workspace with no windows ("an empty workspace", automation-catalog A)."""
    used = {w.workspace for w in windows()}
    return str(next(n for n in range(1, 100) if str(n) not in used))


def go_to_workspace(name: str) -> None:
    """Switch the screen to a workspace."""
    dispatch(f"hl.dsp.focus({{ workspace = {lua(name)} }})", f"workspace {name}")


def move_to_workspace(window: Window, name: str) -> None:
    """Move a window to another workspace without following it (you stay where you are)."""
    dispatch(f"hl.dsp.window.move({{ workspace = {lua(name)}, follow = false, window = {lua(window.selector)} }})",
             f"movetoworkspacesilent {name},{window.selector}")


def locked() -> bool:
    """Is the screen locked (Omarchy's lock or hyprlock)? A picture would only show the lock screen. False when
    Hyprland can't say."""
    try:
        return bool(ask("locked").get("locked"))
    except (tools.Unavailable, RuntimeError, AttributeError):
        return False


# ---------- the screensaver (D188) ----------

SCREENSAVER = "org.omarchy.screensaver"  # Omarchy's screensaver: a full-screen terminal window, one per screen
CLOSE_ANIMATION_S = 0.3  # the window fades out; a picture taken sooner would still show part of it


def _screensavers() -> list[str]:
    """The addresses of the screensaver's windows ([] when it isn't up)."""
    return [str(c["address"]) for c in ask("clients")
            if c.get("address") and SCREENSAVER in (str(c.get("class") or ""), str(c.get("initialClass") or ""))]


def wake_screen() -> bool:
    """Close the screensaver if it is up and turn the screens on, so Jarvis sees and works on the real desktop
    (a picture would show the screensaver, and the first key or click would only close it). True when it closed one.
    A locked screen stays locked: only your password opens it. Best effort, never raises."""
    if tools.DRY_RUN is not None:
        return False
    try:
        found = _screensavers()
        if not found or locked():
            return False
        for address in found:
            selector = f"address:{address}"
            dispatch(f"hl.dsp.window.close({{ window = {lua(selector)} }})", f"closewindow {selector}")
        tools.wait_for(lambda: not _screensavers(), 1.0)
        time.sleep(CLOSE_ANIMATION_S)
        if tools.have("omarchy-system-wake"):  # the screens may have been dimmed or turned off while idle
            tools.change(["omarchy-system-wake"], timeout=5)
    except (tools.Unavailable, RuntimeError, TypeError, KeyError) as error:
        log.get("hands").info("screensaver not closed: %s", error)
        return False
    log.get("hands").info("screensaver closed so Jarvis can use the screen")
    return True


def workspace_slide() -> dict | None:
    """The workspace switch animation as Hyprland has it now ({enabled, speed, bezier, style}), or None."""
    return next((item for item in ask("animations")[0] if item.get("name") == "workspaces"), None)


def set_workspace_slide(saved: dict | None, on: bool) -> None:
    """Turn the workspace slide off (on=False) or back to what `saved` held (on=True). A screen peek switches
    there and back in a blink, and the owner's 0.5 s slide would make it 1.2 s and two slides (D177). Lua first
    (Hyprland 0.55+), then the old `keyword` form. Raises RuntimeError if Hyprland refused both."""
    if on and (not saved or not saved.get("enabled")):  # it was off before the peek: leave it off
        return
    if on:
        call = (f'hl.animation({{ leaf = "workspaces", enabled = true, speed = {float(saved["speed"]):g}, '
                f'bezier = {lua(saved.get("bezier") or "default")}, style = {lua(saved.get("style") or "slide")} }})')
        legacy = (f"keyword animation workspaces,1,{float(saved['speed']):g},{saved.get('bezier') or 'default'},"
                  f"{saved.get('style') or 'slide'}")
    else:
        call, legacy = 'hl.animation({ leaf = "workspaces", enabled = false })', "keyword animation workspaces,0"
    if (SEND(f"eval {call}") or "").strip() != "ok" and (SEND(legacy) or "").strip() != "ok":
        raise RuntimeError("Hyprland refused the animation setting")


def move_cursor(x: float, y: float) -> None:
    """Put the mouse pointer at screen position x, y (layout pixels). The Lua form takes fractions (half pixels on a
    2x screen: the gesture glide, D154); the old form only whole pixels."""
    dispatch(f"hl.dsp.cursor.move({{ x = {round(float(x), 2):g}, y = {round(float(y), 2):g} }})",
             f"movecursor {int(x)} {int(y)}")


def cursor_pos() -> tuple[int, int] | None:
    """Where the mouse pointer is now (layout pixels), or None when Hyprland can't say."""
    try:
        found = ask("cursorpos")
    except (tools.Unavailable, RuntimeError):
        return None
    return (int(found["x"]), int(found["y"])) if isinstance(found, dict) and "x" in found else None
