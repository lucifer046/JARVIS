"""Desktop actions: apps, windows, workspaces (family A) and keyboard, clipboard, mouse (family B).

Importing this module registers them with the gate. Each one only calls jarvis/hands/; the gate
decides whether it may run, checks it worked (verify) and keeps what undo needs (snapshot).

Target binding (safety.md §2): actions on a window carry its address, filled in when the request
is understood (brain rules), so a "yes" always closes exactly the window it asked about. Without
an address they act on the focused window, and the address is written into the action's args
the first time it is looked up: snapshot, run, verify and undo all get the same args dict, so
they all see the same window even if the focus moves meanwhile.
"""

from jarvis.actions import browser as browser_actions
from jarvis.actions.registry import Spec, register
from jarvis.hands import apps, desktop, keymouse, system, tools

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


def _target(args: dict) -> desktop.Window:
    """The window an action is about: the bound address, else the focused window."""
    address = args.get("address")
    window = desktop.find(address) if address else desktop.active()
    if window is None:
        raise LookupError("that window is gone" if address else "no window is in front")
    if window.own:
        raise PermissionError("that's my own window")
    args["address"] = window.address  # bind: everything after this acts on exactly this window
    return window


# ---------- A. apps ----------

register(Spec(
    kind="app.open", title="Open or switch to an app", risk="change",
    run=lambda a: apps.open_app(_app(a), str(a.get("workspace") or ""), bool(a.get("quiet"))),
    describe=lambda a: f"open {a.get('name')}" + (f" on workspace {a['workspace']}" if a.get("workspace") else "")
    + (", out of sight" if a.get("quiet") else ""),
    args={"name": "app name as in the launcher, or files / terminal / browser",
          "workspace": "optional: put its window on this workspace (1-10) and go there",
          "quiet": "optional, with a workspace: open it there out of sight; you stay where you are (D204)"},
    example={"name": "calculator"},
))

def _describe_close(args: dict) -> str:
    """F26: the question names the windows and the workspace ("close Google Chrome 'Meet' on workspace 5")."""
    where = f" on workspace {args['workspace']}" if args.get("workspace") else ""
    try:
        found = [w for w in apps.windows_of(_app(args))
                 if (not args.get("workspace") or w.workspace == args["workspace"]) and not apps.protected(w)]
    except (LookupError, tools.Unavailable, RuntimeError):
        found = []
    titles = ", ".join(f"'{w.title[:40]}'" for w in found[:3])
    if args.get("tabs"):
        return f"close your {args.get('name')} tabs in Chrome"
    return f"close {args.get('name')}{f' ({titles})' if titles else ''}{where}"


def _close_app(args: dict) -> str:
    """Close an app's windows. A web app with no window of its own (YouTube, Gmail) is closed in Chrome instead:
    F370 (12-09 20:03): "close YouTube" said "YouTube isn't open" while the song Jarvis had just played kept going in
    a Chrome tab, because only Omarchy's YouTube web-app window was looked for."""
    app, workspace = _app(args), str(args.get("workspace") or "")
    if args.get("tabs"):  # F454: "close the YouTube tab": the tabs only, even when the web app's window is open
        closed = browser_actions.close_site_tabs(app.site) if app.site else 0
        return f"Closed {closed} {app.name} tab{'s' if closed != 1 else ''} in Chrome." if closed \
            else f"No {app.name} tab is open in Chrome."
    if app.site and not workspace and not apps.windows_of(app):
        if closed := browser_actions.close_site_tabs(app.site):
            return f"Closed {closed} {app.name} tab{'s' if closed != 1 else ''} in Chrome."
    return apps.close_app(app, workspace)


register(Spec(
    # D128: closing can lose unsaved work in that app ("loss": asks, or a countdown at "free"); a terminal's running
    # jobs die without asking, so closing one is "floor"
    kind="app.close", title="Close an app", risk="loss", risk_of=lambda a: _close_risk(a),
    run=_close_app,
    describe=_describe_close,
    args={"name": "app name", "workspace": "only its windows on this workspace (optional)",
          "tabs": "true: only a web app's tabs in Chrome (\"close the YouTube tab\", F454)"},
    example={"name": "calculator"},
))


def _close_workspace(args: dict) -> str:
    """F26: close every window on a workspace except the protected ones and the apps the owner kept."""
    targets = apps.on_workspace(str(args.get("number", "")), list(args.get("keep") or []))
    if not targets:
        return f"Nothing to close on workspace {args.get('number')}."
    apps.close_windows(targets)
    return f"Closed {len(targets)} window{'s' if len(targets) != 1 else ''} on workspace {args.get('number')}."


def _describe_close_workspace(args: dict) -> str:
    """'close Google Chrome 'Meet', YouTube on workspace 5' (a terminal running Claude Code stays open, F26)."""
    try:
        targets = apps.on_workspace(str(args.get("number", "")), list(args.get("keep") or []))
    except (tools.Unavailable, RuntimeError):
        targets = []
    names = ", ".join(f"{w.app.rsplit('.', 1)[-1]} '{w.title[:30]}'" for w in targets[:5]) or "nothing"
    return f"close {names} on workspace {args.get('number')}"


register(Spec(
    kind="windows.close_workspace", title="Close the windows on a workspace", risk="floor",
    run=_close_workspace, describe=_describe_close_workspace,
    args={"number": "workspace number", "keep": "app names to leave open (optional)"},
    example={"number": "99"},  # an empty workspace: nothing to close
))


# ---------- A. close everything (and then shut down) ----------

THEN = {"shutdown": ("poweroff", "shut down the computer"), "restart": ("reboot", "restart the computer")}
# F364: an app that is quitting by itself has usually gone within a second; one that hasn't (Chrome keeps running
# for its background apps) never will, so it is asked to quit after 1 s instead of after a 15 s wait
QUIT_ALONE_S = 1.0
END_WAIT_S = 10  # F335: after being asked to quit, an app gets this long to save and exit (Chrome takes 1-3 s)


def app_name(window) -> str:
    """A short spoken name for a window's app: "Chrome", "WhatsApp" for Chrome's WhatsApp app window, "Code".
    F335 (12-06 14:09): the old cut said "google, com__ are still quitting" for google-chrome and
    chrome-web.whatsapp.com__-Default."""
    app = window.app
    if app in ("google-chrome", "google-chrome-stable", "com.google.Chrome"):  # the last: a Mac's bundle id (P3)
        return "Chrome"
    if app.lower().startswith("com.google.chrome.app."):  # a Mac's Chrome web app: its id ends in a random id
        return window.title[:20] or "Chrome app"
    if app.startswith("chrome-") and "__" in app:  # an installed web app: chrome-<site>__-<profile>
        labels = app.removeprefix("chrome-").split("__", 1)[0].split(".")
        site = labels[-2] if len(labels) > 1 else labels[0]  # web.whatsapp.com -> whatsapp
        return window.title[:20] if site in ("google", "localhost") and window.title else site.capitalize()
    return app.rsplit(".", 1)[-1].split("-")[0] or window.title[:20]


def _app_counts(windows: list) -> str:
    """'Chrome ×3, Code, Files, Claude' (short app names, most windows first)."""
    counts: dict[str, int] = {}
    for window in windows:
        name = app_name(window)
        counts[name] = counts.get(name, 0) + 1
    ordered = sorted(counts.items(), key=lambda item: -item[1])
    return ", ".join(f"{name} ×{n}" if n > 1 else name for name, n in ordered)


def _describe_close_all(args: dict) -> str:
    """The one read-back for the whole plan: 'close 9 windows on 4 workspaces (Chrome ×3, Code …) and then shut down
    the computer; your Claude Code terminal stays open, and shutting down ends it'."""
    try:
        targets, kept = apps.everything(list(args.get("keep") or []))
    except apps.UnknownKeep as error:  # F452: the run refuses too; the read-back says why
        return f"close nothing: {error}"
    except (tools.Unavailable, RuntimeError):
        targets, kept = [], []
    spaces = len({w.workspace for w in targets})
    said = (f"close {len(targets)} window{'s' if len(targets) != 1 else ''} on {spaces} workspace"
            f"{'s' if spaces != 1 else ''} ({_app_counts(targets)})") if targets else "close nothing (no windows open)"
    try:  # F453: on a Mac, the apps left running in the Dock are quit too
        dock = [a["name"] for a in apps.dock_apps_to_quit(list(args.get("keep") or []))]
    except (tools.Unavailable, RuntimeError, apps.UnknownKeep):
        dock = []
    if dock:
        apps_word = f"{len(dock)} app{'s' if len(dock) != 1 else ''}"
        said = (said if targets else "close no windows") + f" and quit {apps_word} in the Dock ({', '.join(dock)})"
    if then := THEN.get(str(args.get("then") or "")):
        said += f" and then {then[1]}"
    protected = [w for w in kept if apps.protected(w)]
    if staying := [w for w in kept if not apps.protected(w)]:  # F452: what the exceptions keep is said, by name
        said += f"; {_app_counts(staying)} stay{'s' if len(staying) == 1 else ''} open"
    if protected:
        said += "; your Claude Code terminal stays open" + (", and shutting down ends it" if args.get("then") else "")
    return said


def _close_all(args: dict) -> str:
    """Close every window on every workspace at once (Claude is hidden, F133), then shut down or restart if asked,
    but never while an app is still open asking you to save: that would lose your work."""
    closed, left = apps.close_everything(list(args.get("keep") or []))
    then = THEN.get(str(args.get("then") or ""))
    if left:
        names = _app_counts(left)
        stop = f", so I didn't {then[1].replace(' the computer', '')}" if then else ""
        raise RuntimeError(f"{names} {'is' if len(left) == 1 else 'are'} still open (asking you to save?){stop}")
    quit_ = apps.quit_dock_apps(list(args.get("keep") or []))  # F453: a Mac's apps in the Dock (none elsewhere)
    said = f"Closed {len(closed)} window{'s' if len(closed) != 1 else ''}." if closed else ""
    if quit_:
        said += f" Quit {', '.join(quit_)}." if said else f"Quit {', '.join(quit_)}."
    said = said.strip() or "Nothing was open."
    if then:
        # F209: a window going away is not its app being done (Chrome saves its session after): wait for every
        # closed app to quit, or a shutdown kills it halfway and Chrome brings all the tabs back next time
        if busy := apps.wait_exited(closed, QUIT_ALONE_S):
            # F335: one that hasn't quit by itself (Chrome keeps running for its background apps) is asked to.
            # SIGTERM is what a normal logout sends: Chrome saves its tabs and exits, so F209 stays fixed.
            apps.end_gently(busy)
            busy = apps.wait_exited(busy, END_WAIT_S)
        if busy:
            apps_left = sorted({app_name(w) for w in busy})  # apps, not windows: "Chrome is", not "Chrome ×2 are"
            names = ", ".join(apps_left)
            raise RuntimeError(f"{said} {names} {'is' if len(apps_left) == 1 else 'are'} still quitting, so I didn't "
                               f"{then[1].replace(' the computer', '')}; ask again in a moment")
        return said + " " + system.power(str(args["then"]))
    return said


register(Spec(
    # F134: one action, one question (or one countdown at "free") for the whole plan, instead of one per workspace
    # plus one for the shutdown. "floor": every app on the computer closes, so it always asks or counts down.
    kind="windows.close_all", title="Close every app on every workspace (then shut down or restart)", risk="floor",
    run=_close_all, describe=_describe_close_all,
    args={"keep": "app names to leave open (optional)", "then": "optional: shutdown or restart afterwards"},
    example={"keep": ["*"], "then": ""},  # "*" keeps every window: nothing is closed, nothing shuts down
))


# ---------- A. windows ----------

def _close_window(args: dict) -> str:
    """Close the bound (or focused) window and wait until it is gone."""
    window = _target(args)
    apps.close_windows([window])
    return "Closed."


def _close_risk(args: dict) -> str:
    """D128: "floor" for a terminal (its running jobs die without a save question), else "loss"."""
    try:
        if args.get("address"):
            window = desktop.find(str(args["address"]))
            targets = [window] if window else []
        elif args.get("name"):
            targets = apps.windows_of(_app(args))
        else:
            targets = [w for w in [desktop.active()] if w]
    except (LookupError, tools.Unavailable, RuntimeError):
        return "floor"  # can't tell what it would close: the safe answer
    return "floor" if any(apps.is_terminal(w) for w in targets) else "loss"


register(Spec(
    kind="window.close", title="Close a window", risk="loss", risk_of=lambda a: _close_risk(a),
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
    desktop.focus(found[0])
    return f"{app.name} is in front."


def _focused_address(_args: dict) -> str:
    """Snapshot for undo: which window was in front before."""
    window = desktop.active()
    return window.address if window else ""


def _refocus(_args: dict, address: str) -> None:
    """Undo a focus change: bring the earlier window back."""
    window = desktop.find(address) if address else None
    if window is None:
        raise LookupError("the earlier window is gone")
    desktop.focus(window)


def _focus_title(args: dict) -> str:
    """F36 (11-20 13:46): "switch to the Meet tab". First a window whose title holds the words (a browser tab in
    front); else (v1.24, finishing F36) a Chrome tab anywhere, even behind other tabs, through Open Browser Use:
    it is brought to the front, then its window is focused. Exactly one match, or Jarvis asks which."""
    words = str(args.get("title", "")).lower().split()
    if not words:
        raise ValueError("which window? say words from its title")
    found = [w for w in desktop.windows() if all(word in w.title.lower() for word in words)]
    # F454 (12-16 21:15): "switch to YouTube tab" with YouTube Music open too failed "several tabs match": words that
    # name a web app pick the tabs on its own site (their addresses tell YouTube from YouTube Music)
    app = apps.find(" ".join(words))
    site = app.site if app is not None else ""
    if not found or (len(found) > 1 and site):
        title = browser_actions.bring_tab(words, site)
        if title:  # the tab is in front of its window now: that window's title starts with the tab's title
            tools.wait_for(lambda: any(w.title.startswith(title[:30]) for w in desktop.windows()), 2.0)
            found = [w for w in desktop.windows() if w.title.startswith(title[:30])][:1]
    if not found:
        raise LookupError(f"no window or browser tab shows '{args.get('title')}'")
    if len(found) > 1:
        raise LookupError("several windows match: " + "; ".join(f"'{w.title[:40]}'" for w in found[:4])
                          + ". Which one?")
    desktop.focus(found[0])
    args["address"] = found[0].address  # bind: verify looks at exactly this window
    return f"Switched to {found[0].title[:50]}."


register(Spec(
    kind="window.focus_title", title="Switch to a window by its title (a browser tab in front)", risk="view",
    run=_focus_title,
    describe=lambda a: f"switch to the window showing {a.get('title')}",
    verify=lambda a, _: _eventually(lambda: (w := desktop.active()) is not None and w.address == a.get("address")),
    snapshot=_focused_address, undo=_refocus,
    args={"title": "words from the window's title"},
    example={"title": "downloads"},
))


register(Spec(
    kind="window.focus", title="Switch to an app's window", risk="view",
    run=_focus,
    describe=lambda a: f"switch to {a.get('name')}",
    verify=lambda a, _: _eventually(lambda: (w := desktop.active()) is not None and _app(a).owns(w)),
    snapshot=_focused_address, undo=_refocus,
    args={"name": "app name"},
    example={"name": "files"},
))


def _state_snapshot(args: dict) -> dict:
    """Before a state change: the exact window and whether the state was on."""
    window = _target(args)
    args["_was"] = desktop.state_of(window, args["op"])  # for verify
    return {"address": window.address, "was": args["_was"]}


def _set_state(args: dict) -> str:
    """Toggle maximize / fullscreen / float / pin on the window."""
    if args.get("op") not in desktop.STATES:
        raise ValueError(f"op must be one of {', '.join(desktop.STATES)}")
    desktop.window_state(_target(args), args["op"])
    return "Done."


def _state_verify(args: dict, _result) -> bool:
    """The state flipped (looked up by the bound address, so a focus change can't fool it)."""
    def flipped() -> bool:
        """The window still exists and its state is no longer what it was."""
        window = desktop.find(args["address"])
        return window is not None and desktop.state_of(window, args["op"]) != args["_was"]
    return _eventually(flipped)


def _state_undo(args: dict, saved: dict) -> None:
    """Toggle back if the window's state is no longer what it was."""
    window = desktop.find(saved["address"])
    if window is None:
        raise LookupError("that window is gone")
    if desktop.state_of(window, args["op"]) != saved["was"]:
        desktop.window_state(window, args["op"])


register(Spec(
    kind="window.state", title="Maximize, fullscreen, float or pin a window", risk="view",
    run=_set_state, describe=lambda a: f"{a.get('op')} the window",
    verify=_state_verify, snapshot=_state_snapshot, undo=_state_undo,
    args={"op": "maximize | fullscreen | float | pin (each toggles)", "address": "window (optional)"},
    example={"op": "maximize"},
))


register(Spec(
    kind="windows.list", title="Say which apps and windows are open", risk="read",
    run=lambda a: _list_windows(),
    describe=lambda a: "list the open apps and windows",
    example={},
))


def _list_windows() -> str:
    """'Workspace 1: Claude. Workspace 2: Visual Studio Code …' grouped by workspace; on a Mac the open apps and
    their windows instead (F431)."""
    apps_now = desktop.running_apps()
    if apps_now is not None:
        return _list_apps(apps_now)
    by_workspace: dict[str, list[str]] = {}
    for window in desktop.windows():
        # F26: the title too ("what runs on workspace 5?"), and which windows Jarvis may never close
        name = f"{window.app.rsplit('.', 1)[-1] or 'window'} \"{window.title[:40]}\""
        by_workspace.setdefault(window.workspace, []).append(name + (" (protected)" if apps.protected(window) else ""))
    if not by_workspace:
        return "No windows are open."
    order = sorted(by_workspace, key=lambda n: (not n.isdigit(), int(n) if n.isdigit() else 0, n))
    return " ".join(f"Workspace {n}: {', '.join(by_workspace[n])}." for n in order)


def _list_apps(found: list[dict]) -> str:
    """F431 (12-12): "8 apps are open, with 6 windows: Google Chrome (3 windows, 1 minimised), Terminal (1 window),
    Finder (no window) …". A Mac has no workspaces, and an app with no window still counts (it is in the Dock)."""
    if not found:
        return "No apps are open."
    parts = []
    for app in sorted(found, key=lambda a: -a["windows"]):
        n = app["windows"]
        notes = [f"{n} window{'s' if n != 1 else ''}" if n else "no window"]
        notes += [f"{app['minimized']} minimised"] if app["minimized"] else []
        notes += [f"{app['elsewhere']} on another desktop"] if app["elsewhere"] else []
        notes += ["hidden"] if app["hidden"] else []
        parts.append(f"{app['name']} ({', '.join(notes)})")
    total = sum(app["windows"] for app in found)
    return (f"{len(found)} app{'s are' if len(found) != 1 else ' is'} open, with {total} window"
            f"{'s' if total != 1 else ''}: {', '.join(parts)}.")


# ---------- A. workspaces ----------

def _workspace(args: dict) -> str:
    """The workspace number from the arguments; 'empty' means the lowest-numbered empty one."""
    number = str(args.get("number", "")).strip()
    if number == "empty":
        args["number"] = number = desktop.empty_workspace()  # bind: verify and undo use the same one
    if not number.isdigit() or not 1 <= int(number) <= 99:
        raise ValueError("workspace must be a number from 1 to 99, or 'empty'")
    return number


def _go(args: dict) -> str:
    """Switch to the workspace. "Workspace 3." is a fixed phrase, so it is spoken from the cache."""
    number = _workspace(args)
    desktop.go_to_workspace(number)
    return f"Workspace {number}."


register(Spec(
    kind="workspace.go", title="Switch workspace", risk="view",
    run=_go, describe=lambda a: f"switch to workspace {a.get('number')}",
    verify=lambda a, result: _eventually(lambda: f"Workspace {desktop.current_workspace()}." == result),
    snapshot=lambda a: desktop.current_workspace(),
    undo=lambda a, before: desktop.go_to_workspace(before),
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
    desktop.move_to_workspace(window, number)
    return f"Moved it to workspace {number}."


def _move_undo(_args: dict, saved: dict) -> None:
    """Put the window back on its old workspace."""
    window = desktop.find(saved["address"])
    if window is None:
        raise LookupError("that window is gone")
    desktop.move_to_workspace(window, saved["from"])


register(Spec(
    kind="workspace.move_window", title="Move a window to another workspace", risk="view",
    run=_move, describe=lambda a: f"move the window to workspace {a.get('number')}",
    verify=lambda a, _: _eventually(lambda: (w := desktop.find(a["address"])) is not None
                                    and w.workspace == str(a["number"])),
    snapshot=_move_snapshot, undo=_move_undo,
    args={"number": "1-99 or 'empty'", "address": "window (optional: the focused one)"},
    example={"number": "1"},
))


MINIMIZED = apps.MINIMIZED  # Hyprland has no real minimize: a hidden workspace (Kayra's way)


def _minimize(args: dict) -> str:
    """Hide the window on the hidden workspace; "undo" (or "show it") brings it back."""
    desktop.move_to_workspace(_target(args), MINIMIZED)
    return "Minimized."


register(Spec(
    kind="window.minimize", title="Minimize a window", risk="view",
    run=_minimize, describe=lambda a: f"minimize \"{a.get('title') or 'the window'}\"",
    # F418: desktop.minimized is Hyprland's hidden workspace as before, and a Mac window's real minimised state
    verify=lambda a, _: _eventually(lambda: (w := desktop.find(a["address"])) is None or desktop.minimized(w)),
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


CLIPBOARD_MAX = 100_000  # characters: more is refused (a pasted book, not a copy)


def _copy(args: dict) -> str:
    """Put text on the PC's clipboard, at most CLIPBOARD_MAX."""
    text = str(args.get("text", ""))
    if len(text) > CLIPBOARD_MAX:
        raise ValueError(f"that text is too long for the clipboard (over {CLIPBOARD_MAX:,} characters)")
    return keymouse.copy(text)


register(Spec(
    kind="clipboard.copy", title="Copy text to the clipboard", risk="change",
    run=_copy,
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
