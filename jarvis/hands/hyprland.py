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

This is the `hyprland` backend of the desktop layer (P0, D301): the rest of Jarvis calls `hands/desktop.py`, which
forwards here. `Window` lives in desktop.py, shared by every backend.
"""

import json
import os
import socket
import time

from jarvis.core import config, log
from jarvis.hands import tools
from jarvis.hands.desktop import OWN_CLASSES, READER_CLASS, Window  # noqa: F401  (shared by every backend)

TIMEOUT_S = 0.5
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

def can(feature: str) -> bool:
    """Hyprland (with Omarchy or the plain tools) has every feature the desktop layer asks about."""
    return True


def _window(client: dict) -> Window:
    """A Window from one entry of `clients` / `activewindow`."""
    return Window(client["address"], str(client.get("class") or client.get("initialClass") or ""),
                  str(client.get("title") or ""), str((client.get("workspace") or {}).get("name", "")),
                  bool(client.get("floating")), int(client.get("fullscreen") or 0), bool(client.get("pinned")),
                  int(client.get("focusHistoryID", 99)),
                  (*client.get("at", (0, 0)), *client.get("size", (0, 0))), int(client.get("pid") or 0),
                  str(client.get("stableId") or ""))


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


# ---------- named questions and moves for the desktop layer (P0, D301) ----------
# Before P0 the rest of Jarvis sent these raw requests itself; now they have names that say what they are for, so
# the GNOME and macOS backends can answer the same questions their own way.

def available() -> bool:
    """Is Hyprland running here (its socket found)?"""
    return socket_path() is not None


def monitors() -> list[dict]:
    """Every screen that is on, as plain data: name, focused, x, y, width, height (layout points, turned for a
    rotated screen), scale, refresh (Hz), workspace (the one showing), special (a scratchpad showing on it, or '')."""
    found = []
    for monitor in ask("monitors") or []:
        if monitor.get("disabled"):
            continue
        scale = float(monitor.get("scale") or 1.0) or 1.0
        width = round(int(monitor.get("width") or 0) / scale)
        height = round(int(monitor.get("height") or 0) / scale)
        if int(monitor.get("transform") or 0) % 2:  # turned 90 or 270 degrees
            width, height = height, width
        found.append({"name": str(monitor.get("name", "")), "focused": bool(monitor.get("focused")),
                      "x": int(monitor.get("x") or 0), "y": int(monitor.get("y") or 0), "width": width,
                      "height": height, "scale": scale, "refresh": float(monitor.get("refreshRate") or 60.0),
                      "workspace": str((monitor.get("activeWorkspace") or {}).get("name", "")),
                      "special": str((monitor.get("specialWorkspace") or {}).get("name") or "")})
    return found


def own_windows() -> list[Window]:
    """Jarvis's own windows (the answer reader, the web UI), which windows() leaves out; hidden ones too."""
    return [w for w in (_window(c) for c in ask("clients") if c.get("address")) if w.own]


def overlay_layers(prefix: str) -> list[dict]:
    """Jarvis's own overlay layers (the character, its bubble; namespaces starting with `prefix`): namespace,
    monitor and box (x, y, width, height in layout points) of each."""
    return [{"namespace": str(layer.get("namespace", "")), "monitor": str(monitor),
             "box": (layer["x"], layer["y"], layer["w"], layer["h"])}
            for monitor, data in (ask("layers") or {}).items() for level in data.get("levels", {}).values()
            for layer in level if str(layer.get("namespace", "")).startswith(prefix)]


def hide_scratchpad() -> bool:
    """Hide a scratchpad showing on the focused screen, so a new window opens on the normal workspace. True when one
    was hidden; best effort."""
    return hide_special()


def bring_forward(window: Window) -> None:
    """Focus a window, first showing the hidden scratchpad (special workspace) it may be on."""
    if window.workspace.startswith("special:") and window.workspace not in {m["special"] for m in monitors()}:
        name = window.workspace.removeprefix("special:")
        dispatch(f"hl.dsp.workspace.toggle_special({lua(name)})", f"togglespecialworkspace {name}")
    focus(window)


def place(window: Window, box: tuple, resize: bool = True) -> None:
    """Put a floating window's top-left at box[:2] and, with resize, give it the size box[2:]. Hyprland resizes
    around the centre (measured 12-01: 420x560 -> 360x420 moved it by +30,+70), so the move comes after the resize."""
    x, y, w, h = (int(v) for v in box)
    if resize:
        dispatch(f"hl.dsp.window.resize({{ x = {w}, y = {h}, window = {lua(window.selector)} }})",
                 f"resizewindowpixel exact {w} {h},{window.selector}")
    dispatch(f"hl.dsp.window.move({{ x = {x}, y = {y}, window = {lua(window.selector)} }})",
             f"movewindowpixel exact {x} {y},{window.selector}")


def place_next(name: str, app_pattern: str, box: tuple) -> bool:
    """Open the next window whose class matches `app_pattern` (a regular expression of the WHOLE class) floating at
    box, opaque and without taking the focus: a named window rule, so setting it again replaces it. True when
    Hyprland took it."""
    x, y, w, h = box
    pattern = app_pattern.replace("\\", "\\\\")
    rule = (f'hl.window_rule({{ name = {lua(name)}, match = {{ class = "{pattern}" }}, float = true, '
            f'size = "{w} {h}", move = "{x} {y}", no_initial_focus = true, opacity = "1.0 override 1.0 override" }})')
    return (SEND(f"eval {rule}") or "").strip() == "ok"


def pause_animations() -> dict | None:
    """Turn the workspace slide off for a blink (a screen peek); returns what to put back."""
    saved = workspace_slide()
    set_workspace_slide(saved, False)
    return saved


def resume_animations(saved: dict | None) -> None:
    """Put the workspace slide back as pause_animations() found it."""
    set_workspace_slide(saved, True)


def taken_keys() -> list[dict]:
    """Every key combination the desktop has bound: mods (Hyprland's modifier mask), key, and what it does."""
    return [{"mods": bind.get("modmask"), "key": str(bind.get("key", "")),
             "what": str(bind.get("description") or bind.get("arg") or bind.get("dispatcher") or "another shortcut"),
             "description": str(bind.get("description", ""))} for bind in ask("binds")]


def load_keys(file: str) -> str:
    """Load Jarvis's key file into the running Hyprland now. "ok", or Hyprland's answer ('' without Hyprland)."""
    return (SEND(f"eval dofile({json.dumps(file)})") or "").strip()


# ---------- pictures of the screen (grim; P0 moved them here from hands/screen.py) ----------

def screenshot(box: tuple | None, file, scale: float | None = 1.0, fmt: str | None = "ppm", quality: int = 0,
               output: str = "", saving: bool = False) -> None:
    """grim: the screen area box (x, y, width, height in layout points) into `file`, at `scale` pixels per point
    (None: the screen's own scale). fmt ppm | png | jpeg (None: from the file's name), quality for jpeg. Without a
    box: the whole screen `output` (a monitor's name; '' = all). saving=True (a screenshot you asked to keep) runs
    it as a change, so a dry run only records it."""
    args = ["grim"]
    if scale is not None:
        args += ["-s", f"{scale:.4f}".rstrip("0").rstrip(".")]
    if fmt:
        args += ["-t", fmt, *(["-q", str(quality)] if quality else [])]
    if box is not None:
        x, y, w, h = box
        args += ["-g", f"{x},{y} {w}x{h}"]
    elif output:
        args += ["-o", output]
    (tools.change if saving else tools.read)([*args, str(file)], timeout=10)


def screenshot_window(ident: str, file, scale: float | None = None, fmt: str = "ppm", quality: int = 0) -> None:
    """grim -T: one window's own picture (F264: nothing on top of it is in it), at its own scale unless `scale` is
    given. RuntimeError when the window's id is unknown or grim is too old for -T."""
    if not ident:
        raise RuntimeError("no toplevel id")
    args = ["grim", "-T", ident]
    if scale is not None:
        args += ["-s", f"{scale:.4f}"]
    tools.read([*args, "-t", fmt, *(["-q", str(quality)] if quality else []), str(file)], timeout=10)


def screenshot_picked(file) -> None:
    """You drag a box (slurp) and its picture is saved in `file` at the screen's own scale. Escape: RuntimeError."""
    screenshot(pick_area(), file, None, None, saving=True)


def pick_area() -> tuple:
    """Let you drag a box on the screen (slurp); (x, y, width, height). Escape cancels: RuntimeError."""
    found = tools.read(["slurp"], timeout=60).strip()
    corner, size = found.split(" ")
    x, y = corner.split(",")
    w, h = size.split("x")
    return int(x), int(y), int(w), int(h)
