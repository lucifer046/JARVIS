"""Desktop actions: apps, windows, workspaces (family A) and keyboard, clipboard, mouse (family B).

Importing this module registers them with the gate. Each one only calls jarvis/hands/; the gate
decides whether it may run, checks it worked (verify) and keeps what undo needs (snapshot).

Target binding (safety.md §2): actions on a window carry its address, filled in when the request
is understood (brain rules), so a "yes" always closes exactly the window it asked about. Without
an address they act on the focused window, and the address is written into the action's args
the first time it is looked up: snapshot, run, verify and undo all get the same args dict, so
they all see the same window even if the focus moves meanwhile.
"""

from jarvis.actions.registry import Spec, register
from jarvis.hands import apps, hyprland, keymouse, tools

VERIFY_WAIT_S = 1.0  # the compositor applies a dispatch within a few frames; look again for up to 1 s


def _eventually(check) -> bool:
    """Did `check()` become true within VERIFY_WAIT_S? (verify helper, no fixed sleeps)"""
    return tools.wait_for(check, VERIFY_WAIT_S)


def _app(args: dict) -> apps.App:
    """The app an action names, or a clear error (never a guess)."""
    app = apps.find(str(args.get("name", "")))
    if app is None:
        raise LookupError(f"I can't find an app called {args.get('name')!r}")
    return app


def _target(args: dict) -> hyprland.Window:
    """The window an action is about: the bound address, else the focused window."""
    address = args.get("address")
    window = hyprland.find(address) if address else hyprland.active()
    if window is None:
        raise LookupError("that window is gone" if address else "no window is in front")
    if window.own:
        raise PermissionError("that's my own window")
    args["address"] = window.address  # bind: everything after this acts on exactly this window
    return window


# ---------- A. apps ----------

register(Spec(
    kind="app.open", title="Open or switch to an app", risk="change",
    run=lambda a: apps.open_app(_app(a)),
    describe=lambda a: f"open {a.get('name')}",
    args={"name": "app name as in the launcher, or files / terminal / browser"},
    example={"name": "calculator"},
))

register(Spec(
    kind="app.close", title="Close an app", risk="floor",  # hands.md: closing can lose unsaved work, so it asks
    run=lambda a: apps.close_app(_app(a)),
    describe=lambda a: f"close {a.get('name')}",
    args={"name": "app name"},
    example={"name": "calculator"},
))


# ---------- A. windows ----------

def _close_window(args: dict) -> str:
    """Close the bound (or focused) window and wait until it is gone."""
    window = _target(args)
    apps.close_windows([window])
    return "Closed."


register(Spec(
    kind="window.close", title="Close a window", risk="floor",
    run=_close_window,
    describe=lambda a: f"close the window \"{a.get('title') or 'in front'}\"",
    args={"address": "window address (optional: the focused one)", "title": "its title, for the question (optional)"},
    example={},
))


def _focus(args: dict) -> str:
    """Bring the most recently used window of an app to the front."""
    app = _app(args)
    found = apps.windows_of(app)
    if not found:
        raise LookupError(f"{app.name} isn't open")
    hyprland.focus(found[0])
    return f"{app.name} is in front."


def _focused_address(_args: dict) -> str:
    """Snapshot for undo: which window was in front before."""
    window = hyprland.active()
    return window.address if window else ""


def _refocus(_args: dict, address: str) -> None:
    """Undo a focus change: bring the earlier window back."""
    window = hyprland.find(address) if address else None
    if window is None:
        raise LookupError("the earlier window is gone")
    hyprland.focus(window)


register(Spec(
    kind="window.focus", title="Switch to an app's window", risk="change",
    run=_focus,
    describe=lambda a: f"switch to {a.get('name')}",
    verify=lambda a, _: _eventually(lambda: (w := hyprland.active()) is not None and _app(a).owns(w)),
    snapshot=_focused_address, undo=_refocus,
    args={"name": "app name"},
    example={"name": "files"},
))


def _state_snapshot(args: dict) -> dict:
    """Before a state change: the exact window and whether the state was on."""
    window = _target(args)
    args["_was"] = hyprland.state_of(window, args["op"])  # for verify
    return {"address": window.address, "was": args["_was"]}


def _set_state(args: dict) -> str:
    """Toggle maximize / fullscreen / float / pin on the window."""
    if args.get("op") not in hyprland.STATES:
        raise ValueError(f"op must be one of {', '.join(hyprland.STATES)}")
    hyprland.window_state(_target(args), args["op"])
    return "Done."


def _state_verify(args: dict, _result) -> bool:
    """The state flipped (looked up by the bound address, so a focus change can't fool it)."""
    def flipped() -> bool:
        """The window still exists and its state is no longer what it was."""
        window = hyprland.find(args["address"])
        return window is not None and hyprland.state_of(window, args["op"]) != args["_was"]
    return _eventually(flipped)


def _state_undo(args: dict, saved: dict) -> None:
    """Toggle back if the window's state is no longer what it was."""
    window = hyprland.find(saved["address"])
    if window is None:
        raise LookupError("that window is gone")
    if hyprland.state_of(window, args["op"]) != saved["was"]:
        hyprland.window_state(window, args["op"])


register(Spec(
    kind="window.state", title="Maximize, fullscreen, float or pin a window", risk="change",
    run=_set_state, describe=lambda a: f"{a.get('op')} the window",
    verify=_state_verify, snapshot=_state_snapshot, undo=_state_undo,
    args={"op": "maximize | fullscreen | float | pin (each toggles)", "address": "window (optional)"},
    example={"op": "maximize"},
))


register(Spec(
    kind="windows.list", title="Say which windows are open", risk="read",
    run=lambda a: _list_windows(),
    describe=lambda a: "list the open windows",
    example={},
))


def _list_windows() -> str:
    """'Workspace 1: Claude. Workspace 2: Visual Studio Code …' grouped by workspace."""
    by_workspace: dict[str, list[str]] = {}
    for window in hyprland.windows():
        by_workspace.setdefault(window.workspace, []).append(window.app.rsplit(".", 1)[-1] or window.title)
    if not by_workspace:
        return "No windows are open."
    order = sorted(by_workspace, key=lambda n: (not n.isdigit(), int(n) if n.isdigit() else 0, n))
    return " ".join(f"Workspace {n}: {', '.join(by_workspace[n])}." for n in order)


# ---------- A. workspaces ----------

def _workspace(args: dict) -> str:
    """The workspace number from the arguments; 'empty' means the lowest-numbered empty one."""
    number = str(args.get("number", "")).strip()
    if number == "empty":
        args["number"] = number = hyprland.empty_workspace()  # bind: verify and undo use the same one
    if not number.isdigit() or not 1 <= int(number) <= 99:
        raise ValueError("workspace must be a number from 1 to 99, or 'empty'")
    return number


def _go(args: dict) -> str:
    """Switch to the workspace. "Workspace 3." is a fixed phrase, so it is spoken from the cache."""
    number = _workspace(args)
    hyprland.go_to_workspace(number)
    return f"Workspace {number}."


register(Spec(
    kind="workspace.go", title="Switch workspace", risk="change",
    run=_go, describe=lambda a: f"switch to workspace {a.get('number')}",
    verify=lambda a, result: _eventually(lambda: f"Workspace {hyprland.current_workspace()}." == result),
    snapshot=lambda a: hyprland.current_workspace(),
    undo=lambda a, before: hyprland.go_to_workspace(before),
    args={"number": "1-99, or 'empty' for the first empty one"},
    example={"number": "1"},
))


def _move_snapshot(args: dict) -> dict:
    """Before moving: which window, and where it was."""
    window = _target(args)
    return {"address": window.address, "from": window.workspace}


def _move(args: dict) -> str:
    """Move the window to the workspace (you stay where you are)."""
    number = _workspace(args)
    window = _target(args)
    hyprland.move_to_workspace(window, number)
    return f"Moved it to workspace {number}."


def _move_undo(_args: dict, saved: dict) -> None:
    """Put the window back on its old workspace."""
    window = hyprland.find(saved["address"])
    if window is None:
        raise LookupError("that window is gone")
    hyprland.move_to_workspace(window, saved["from"])


register(Spec(
    kind="workspace.move_window", title="Move a window to another workspace", risk="change",
    run=_move, describe=lambda a: f"move the window to workspace {a.get('number')}",
    verify=lambda a, _: _eventually(lambda: (w := hyprland.find(a["address"])) is not None
                                    and w.workspace == str(a["number"])),
    snapshot=_move_snapshot, undo=_move_undo,
    args={"number": "1-99 or 'empty'", "address": "window (optional: the focused one)"},
    example={"number": "1"},
))


MINIMIZED = "special:minimized"  # Hyprland has no real minimize: a hidden workspace (Kayra's way)


def _minimize(args: dict) -> str:
    """Hide the window on the hidden workspace; "undo" (or "show it") brings it back."""
    hyprland.move_to_workspace(_target(args), MINIMIZED)
    return "Minimized."


register(Spec(
    kind="window.minimize", title="Minimize a window", risk="change",
    run=_minimize, describe=lambda a: f"minimize \"{a.get('title') or 'the window'}\"",
    verify=lambda a, _: _eventually(lambda: (w := hyprland.find(a["address"])) is None or w.workspace == MINIMIZED),
    snapshot=_move_snapshot, undo=_move_undo,
    args={"address": "window (optional: the focused one)", "title": "its title, for the question (optional)"},
    example={},
))


# ---------- B. keyboard, clipboard, mouse ----------

register(Spec(
    kind="input.type", title="Type text into the focused app", risk="change",
    run=lambda a: keymouse.type_text(str(a.get("text", ""))),
    describe=lambda a: f"type \"{_short(a.get('text', ''))}\"",
    args={"text": "what to type"},
    example={"text": "hello from Jarvis"},
))

register(Spec(
    kind="input.keys", title="Press a keyboard shortcut", risk="change",
    run=lambda a: keymouse.press_keys(str(a.get("keys", ""))),
    describe=lambda a: f"press {a.get('keys')}",
    args={"keys": "e.g. ctrl+c, alt+tab, f5, enter"},
    example={"keys": "shift"},  # a lone Shift press changes nothing on screen
))


def _restore_clipboard(_args: dict, before: str) -> None:
    """Undo a copy: put the earlier clipboard text back."""
    keymouse.copy(before)


register(Spec(
    kind="clipboard.copy", title="Copy text to the clipboard", risk="change",
    run=lambda a: keymouse.copy(str(a.get("text", ""))),
    describe=lambda a: f"copy \"{_short(a.get('text', ''))}\" to the clipboard",
    verify=lambda a, _: tools.DRY_RUN is not None or _eventually(lambda: keymouse.clipboard() == a.get("text")),
    snapshot=lambda a: keymouse.clipboard(), undo=_restore_clipboard,
    args={"text": "the text"},
    example={"text": "copied by the Jarvis usertest"},
))

register(Spec(
    kind="mouse.click", title="Click the mouse", risk="change",
    run=lambda a: keymouse.click(str(a.get("button", "left")), _int(a.get("x")), _int(a.get("y")),
                                 bool(a.get("double"))),
    describe=lambda a: f"{'double-' if a.get('double') else ''}click {a.get('button', 'left')}"
                       + (f" at {a.get('x')}, {a.get('y')}" if a.get("x") is not None else ""),
    args={"button": "left | right | middle", "x": "screen x (optional)", "y": "screen y (optional)",
          "double": "true for a double click"},
    example={"button": "left"},
))

register(Spec(
    kind="mouse.scroll", title="Scroll with the mouse wheel", risk="change",
    run=lambda a: keymouse.scroll(str(a.get("direction", "down")), int(a.get("steps", 3))),
    describe=lambda a: f"scroll {a.get('direction', 'down')}",
    args={"direction": "up | down", "steps": "wheel notches (default 3)"},
    example={"direction": "down", "steps": 1},
))


def _short(text) -> str:
    """The first 40 characters of a text, for a question."""
    text = str(text)
    return text if len(text) <= 40 else text[:40] + "…"


def _int(value) -> int | None:
    """An int from an argument that may be missing or a string."""
    return None if value in (None, "") else int(value)
