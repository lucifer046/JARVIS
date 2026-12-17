"""Apps: find them by exact name, open (or bring forward), close (family A, hands.md §2).

    app = apps.find("vs code")      # an App, or None — never a guess
    apps.open_app(app)              # focuses its window if it is open, else starts it and waits
    apps.close_app(app)             # closes every window of it

Apps come from the XDG desktop entries (the same list as the app launcher), matched by identity:
the entry's name, its file name, or a short alias ("files", "terminal", "browser"). F206: spaces,
hyphens and a trailing "app" don't count ("anti-gravity" = "antigravity"), and the first whole
words of ONE launcher name are enough ("antigravity" -> "Antigravity IDE").
Kayra lesson: fuzzy matching once turned "open GitHub" into Git GUI, so nothing closer than that
is tried (no misspellings, no parts of words); anything else goes to a smarter brain instead.

On a Mac (P3 part 4, D303) the apps are the `.app` bundles instead (hands/macos_apps.py): known by their bundle
id, opened with `open -b`, quit the way Cmd+Q does. A Mac has no workspaces to move a window to, so "out of sight"
means minimised there, and "on workspace 3" switches to desktop 3 before the app opens.
"""

import os
import re
import signal
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from jarvis.core import platform
from jarvis.hands import desktop, macos_apps, tools

OPEN_WAIT_S = 10  # how long a starting app may take to show its first window
CLOSE_WAIT_S = 3  # how long closing windows may take before we say it didn't work

# spoken name -> desktop entry id. "@browser" / "@terminal" mean "your default one".
ALIASES = {
    "browser": "@browser", "web browser": "@browser", "the browser": "@browser",
    "terminal": "@terminal", "the terminal": "@terminal", "console": "@terminal",
    "files": "org.gnome.Nautilus", "file manager": "org.gnome.Nautilus", "nautilus": "org.gnome.Nautilus",
    "my files": "org.gnome.Nautilus",
    "chrome": "google-chrome", "google chrome": "google-chrome",
    "vs code": "com.microsoft.VSCode", "vscode": "com.microsoft.VSCode", "code": "com.microsoft.VSCode",
    "visual studio code": "com.microsoft.VSCode",
    "calculator": "omacalc", "system monitor": "btop", "task manager": "btop", "btop": "btop",
    "lm studio": "ai.elementlabs.lmstudio",
    # F206: the launcher calls it just "Claude"; "Claude Desktop" is how it is said
    "claude desktop": "com.anthropic.Claude",
}


@dataclass
class App:
    """One installed app (a desktop entry)."""
    id: str  # file name without .desktop, e.g. "org.gnome.Nautilus"
    name: str  # what the launcher shows, e.g. "Files"
    exec: str  # its command line from the entry
    classes: set[str] = field(default_factory=set)  # window classes that belong to it (lowercase)
    site: str = ""  # for web apps: the site they show, e.g. "web.whatsapp.com"

    def owns(self, window: desktop.Window) -> bool:
        """Does this window belong to the app? Web apps match by site, whatever Chrome profile they use."""
        app = window.app.lower()
        if self.site:  # Kayra lesson: the class names ONE profile ("…__-Default"); other profiles differ
            return app.startswith(f"chrome-{self.site}__")
        return app in self.classes


# ---------- finding apps ----------

def _mac() -> bool:
    """Is this a Mac (P3)? Its apps are bundles, not desktop entries."""
    return platform.system() == "macos"


def _folders() -> list[Path]:
    """Where desktop entries live, your own first (they override the system ones)."""
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    others = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    roots = [data_home, data_home / "flatpak/exports/share", Path("/var/lib/flatpak/exports/share"),
             *(Path(p) for p in others.split(":") if p)]
    return [root / "applications" for root in roots]


def _read_entry(file: Path) -> dict[str, str]:
    """The [Desktop Entry] section of a .desktop file as a dict (other sections are actions, ignored)."""
    fields, inside = {}, False
    for line in file.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("["):
            inside = line.strip() == "[Desktop Entry]"
        elif inside and "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            fields.setdefault(key.strip(), value.strip())
    return fields


_CACHE: dict = {"stamp": None, "apps": {}}  # read the entries again only when a folder changed


def installed() -> dict[str, App]:
    """Every launchable app, by id (on a Mac by its lower-case bundle id). Entries marked hidden or NoDisplay are
    left out."""
    if _mac():
        return {key: App(bundle, name, path, {bundle.lower()})
                for key, (bundle, name, path) in macos_apps.installed().items()}
    stamp = tuple(folder.stat().st_mtime_ns if folder.is_dir() else 0 for folder in _folders())
    if stamp != _CACHE["stamp"]:  # installing or removing an app changes its folder's time
        _CACHE.update(stamp=stamp, apps=_scan())
    return _CACHE["apps"]


def _scan() -> dict[str, App]:
    """Read every desktop entry (about 5 ms for ~100 entries)."""
    apps: dict[str, App] = {}
    seen: set[str] = set()
    for folder in _folders():
        for file in sorted(folder.glob("*.desktop")) if folder.is_dir() else []:
            app_id = file.stem
            if app_id in seen:  # an earlier folder (yours) already defined this id
                continue
            seen.add(app_id)
            entry = _read_entry(file)
            if entry.get("Type") != "Application" or "true" in (entry.get("NoDisplay"), entry.get("Hidden")):
                continue
            command = entry.get("Exec", "")
            program = Path(command.split()[0]).name if command else ""
            site = re.search(r"omarchy-launch-webapp\s+\"?https?://(?:www\.)?([^/\"\s]+)", command)
            classes = {c.lower() for c in (entry.get("StartupWMClass"), app_id, app_id.rsplit(".", 1)[-1], program)
                       if c}
            apps[app_id] = App(app_id, entry.get("Name", app_id), command, classes, site.group(1) if site else "")
    return apps


def _default(kind: str) -> str:
    """The desktop entry id of your default browser or terminal ('' if it can't be found)."""
    if _mac():
        return macos_apps.default(kind)
    try:
        if kind == "@browser":
            return tools.read(["omarchy-cmd-default-browser"]).removesuffix(".desktop")
        listing = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "xdg-terminals.list"
        lines = [line.strip() for line in listing.read_text().splitlines() if line.strip()[:1] not in ("", "#")]
        return lines[0].removesuffix(".desktop") if lines else ""
    except (OSError, RuntimeError):
        return ""


def find(name: str) -> App | None:
    """The app with this name (or alias, or entry id), or None. Two equal matches = None. Tried in order: exactly,
    then without spaces, hyphens and a trailing "app", then the first whole words of one launcher name (F206)."""
    wanted = re.sub(r"\s+", " ", name.lower().strip(" .")).removeprefix("the app ")
    if len(wanted) < 3:  # Kayra bug B6: misheard short words ("on", "it") are never app names
        return None
    apps = installed()
    # F206 (log 2026-11-26/27): "the Claude Desktop app", "Anti-Gravity" — "app" is not part of the name
    plain = re.sub(r"\s+(?:app|application)$", "", wanted.removeprefix("the "))
    aliases = macos_apps.ALIASES if _mac() else ALIASES
    alias = aliases.get(wanted) or aliases.get(plain)
    if alias:
        app_id = _default(alias) if alias.startswith("@") else alias
        return apps.get(app_id)
    matches = [a for a in apps.values() if wanted in (a.name.lower(), a.id.lower())]
    if matches:
        return matches[0] if len(matches) == 1 else None
    said = _flat(plain)
    matches = [a for a in apps.values() if said in (_flat(a.name), _flat(a.id))]
    if not matches and len(said) >= 4:  # the first whole words of the launcher name ("antigravity" -> "… IDE")
        matches = [a for a in apps.values() if said in _leading(a.name)]
    return matches[0] if len(matches) == 1 else None


def _flat(words: str) -> str:
    """'Anti-Gravity IDE' -> 'antigravityide': only letters and digits count when comparing names."""
    return "".join(c for c in words.lower() if c.isalnum())


def _leading(name: str) -> set[str]:
    """The flattened first words of a name: 'Antigravity IDE' -> {'antigravity'} (never the whole name, never a part
    of a word, so "github" can't become "Git GUI")."""
    words = re.findall(r"[a-z0-9]+", name.lower())
    return {"".join(words[:n]) for n in range(1, len(words))}


# ---------- doing things ----------

def windows_of(app: App) -> list[desktop.Window]:
    """The app's open windows, most recently used first. On a Mac, an app with none on screen may still have some
    minimised or on another desktop (F393): those count as open too (Linux lists every workspace's windows already)."""
    found = [w for w in desktop.windows() if app.owns(w)]
    if found or not _mac():
        return found
    return [w for w in desktop.windows(hidden=True) if app.owns(w)]


def open_app(app: App, workspace: str = "", quiet: bool = False) -> str:
    """Bring the app forward if it is open; otherwise start it and wait for its first window. A showing scratchpad
    is hidden first (a new window would open inside it). With a workspace, the window is moved there, Jarvis goes
    there too, and the move is checked (from Auren; F44 did this for Chrome only). `quiet` (D204, with a workspace):
    the window goes there out of sight and you stay where you are; an app already open is left where it is.
    A desktop without workspaces (a Mac): out of sight is minimised, and another workspace is switched to first."""
    open_now = windows_of(app)
    spaces = desktop.can("workspaces") if workspace else True  # only asked when a workspace was named
    if workspace and not spaces and not quiet and not open_now:
        desktop.go_to_workspace(workspace)  # a Mac: desktop N first (Ctrl+N), so the new window opens there
    if not open_now:
        desktop.hide_scratchpad()
        launch(macos_apps.open_args(app.id) if _mac() else ["uwsm-app", "--", f"{app.id}.desktop"])
        if tools.DRY_RUN is not None:
            return f"Opening {app.name}."
        if not tools.wait_for(lambda: windows_of(app), OPEN_WAIT_S, 0.2):  # readiness polling, no fixed sleep
            raise RuntimeError(f"{app.name} didn't open a window in {OPEN_WAIT_S} seconds")
    window = windows_of(app)[0]
    if workspace and not spaces:
        return _without_workspaces(app, window, workspace, quiet, bool(open_now))
    if quiet and workspace:
        if open_now:  # never moves a window you already have somewhere (F131's lesson)
            return f"{app.name} is already open, on workspace {window.workspace}."
        desktop.move_to_workspace(window, workspace)  # Hyprland's silent move: your workspace stays in front
        moved = desktop.find(window.address)
        if moved is None or moved.workspace != workspace:
            raise RuntimeError(f"{app.name} opened, but its window didn't move to workspace {workspace}")
        return f"{app.name} is open on workspace {workspace}, out of sight."
    if not workspace:
        return _bring_forward(app, window) if open_now else f"{app.name} is open."
    if window.workspace != workspace:
        desktop.move_to_workspace(window, workspace)
    desktop.go_to_workspace(workspace)
    moved = desktop.find(window.address)
    if moved is None or moved.workspace != workspace:
        raise RuntimeError(f"{app.name} opened, but its window didn't move to workspace {workspace}")
    desktop.focus(moved)
    return f"{app.name} is on workspace {workspace}."


MINIMIZE_WAIT_S = 2  # a minimised window leaves the screen's window list once its animation ends


def _without_workspaces(app: App, window: desktop.Window, workspace: str, quiet: bool, was_open: bool) -> str:
    """open_app's ending on a desktop that can't move windows between workspaces (a Mac, plan 03-macos.md §3).
    quiet (WhatsApp at start, D204): the new window is minimised, so it stays out of your way (an open one is left
    as it is, F131); otherwise the app was opened on the desktop switched to, or is brought forward where it is."""
    if quiet:
        if was_open:
            return f"{app.name} is already open."
        desktop.move_to_workspace(window, MINIMIZED)  # the Mac backend minimises for a hidden workspace

        def gone() -> bool:
            """Has the window left the screen (minimised windows aren't listed)?"""
            return all(w.address != window.address for w in desktop.windows())

        if tools.DRY_RUN is None and not tools.wait_for(gone, MINIMIZE_WAIT_S, 0.1):  # the animation takes ~0.3 s
            raise RuntimeError(f"{app.name} opened, but its window didn't minimise")
        return f"{app.name} is open, minimised, out of sight."
    if was_open:
        said = _bring_forward(app, window)
        return f"{said[:-1]} (it can't be moved to another desktop here)."
    return f"{app.name} is open on desktop {workspace}."


FRONT_WAIT_S = 1.5  # F316: a focused window shows as active within a few hundred ms


def _bring_forward(app: App, window: desktop.Window) -> str:
    """Focus an app that is already open and check it is really in front. F316 (12-03 01:44-01:59): "open Chrome"
    was said done four times in a row while Chrome sat on another workspace; done now means the window is active,
    and the answer says which workspace it is on when Jarvis had to go there."""
    if _mac():
        return _mac_forward(app, window)
    before = desktop.current_workspace()
    desktop.focus(window)
    if tools.DRY_RUN is None and not tools.wait_for(
            lambda: (desktop.active() or window).address == window.address and desktop.active(), FRONT_WAIT_S, 0.1):
        raise RuntimeError(f"{app.name} is open on workspace {window.workspace}, but I couldn't bring it to the front")
    if window.workspace != before:
        return f"{app.name} is in front, on workspace {window.workspace}."
    return f"{app.name} is in front."


MAC_FRONT_WAIT_S = 3  # a Mac's window coming back from the Dock or from another desktop animates for about 1 s
MAC_FOCUS_WAIT_S = 1.5  # F417: a raise that macOS took shows within this; after it, open -b is tried as well


def _mac_forward(app: App, window: desktop.Window) -> str:
    """_bring_forward on a Mac. The window itself is raised (back from the Dock) when Jarvis has the Accessibility
    permission; without it (F394, 12-12: "open Finder" failed for an open Finder), `open -b` brings the app forward
    instead, as a Dock click does: no permission needed, and a minimised window comes back too. Done once a window
    of the app is in front (on another desktop, macOS switches there).
    F417 (12-12): macOS 14 and later may ignore a background app's request to bring another app forward, and
    `focus` raises nothing then; so when the app is still not in front, `open -b` is tried too, and checked again."""
    def in_front() -> bool:
        return (front := desktop.active()) is not None and app.owns(front)

    try:
        desktop.focus(window)
        opened = False
    except (tools.Unavailable, LookupError):
        launch(macos_apps.open_args(app.id))
        opened = True
    if tools.DRY_RUN is not None:
        return f"{app.name} is in front."
    if not tools.wait_for(in_front, MAC_FRONT_WAIT_S if opened else MAC_FOCUS_WAIT_S, 0.1):
        if not opened:  # F417: the request was ignored: ask the way a Dock click does
            launch(macos_apps.open_args(app.id))
        if opened or not tools.wait_for(in_front, MAC_FRONT_WAIT_S, 0.1):
            raise RuntimeError(f"{app.name} is open, but I couldn't bring it to the front")
    return f"{app.name} is in front."


# F26 (11-20 22:52): "close claude which is running on workspace 5" was about to close the owner's Claude Code session
# in a terminal. A terminal running Claude Code is never closed by Jarvis: the owner closes it by hand. Matched by the
# terminal's title only, so a browser tab about Claude isn't protected.
# F133 (11-23 01:57): the Claude DESKTOP app used to be protected too, so "close claude" and "close everything" left
# it open. The owner wants it closed like any app; Jarvis's own Claude (the brain) has no window and isn't touched.
# F133 (owner, 11-23): "close" for the Claude desktop app means taking its window off your screen. Its background
# process keeps running (quick entry, sessions), so the window is hidden, never closed or quit.
HIDE_ONLY = ("com.anthropic.claude", "com.anthropic.claudefordesktop")  # Linux's class, the Mac app's bundle id
MINIMIZED = "special:minimized"  # Hyprland has no real minimize: a hidden workspace (Kayra's way)
TERMINALS = ("ghostty", "alacritty", "kitty", "foot", "wezterm", "konsole", "gnome-terminal", "xterm", "terminal",
             "iterm")  # Mac bundle ids contain these too: com.apple.Terminal, com.googlecode.iterm2
PROTECTED_WHY = "it's a terminal running your Claude Code session, so I never close it; close it yourself if you want"


def is_terminal(window: desktop.Window) -> bool:
    """Is this a terminal window? (D128: closing one ends its running jobs without asking to save.)"""
    return any(name in window.app.lower() for name in TERMINALS)


def protected(window: desktop.Window) -> bool:
    """Is this window one Jarvis must never close (a terminal running Claude Code; F133: not the Claude desktop app)?"""
    return is_terminal(window) and "claude" in window.title.lower()


def close_app(app: App, workspace: str = "") -> str:
    """Close every window of the app (only those on `workspace`, if given), then check they are gone.
    Protected windows (F26) are left open and said so."""
    targets = [w for w in windows_of(app) if not workspace or w.workspace == workspace]
    where = f" on workspace {workspace}" if workspace else ""
    if not targets and not workspace and _mac() and app.id.lower() in {a["app"].lower() for a in _dock()}:
        # F453: on a Mac an app closed with its red button keeps running in the Dock with no window: quit it
        macos_apps.quit_app(app.id)
        return f"Quit {app.name} (it was still running in the Dock)."
    if not targets:
        return f"{app.name} isn't open{where}."
    kept = [w for w in targets if protected(w)]
    targets = [w for w in targets if not protected(w)]
    if not targets:
        raise PermissionError(PROTECTED_WHY)
    if _mac() and not kept and not workspace and not any(hide_only(w) or never_quit(w) for w in targets):
        return _quit(app, targets)
    close_windows(targets)
    if all(hide_only(w) for w in targets):  # F133: the Claude app's window is hidden; its process keeps running
        return f"{app.name} is off your screen (it keeps running in the background)."
    said = f"Closed {app.name}{where}." if len(targets) == 1 else f"Closed {len(targets)} {app.name} windows{where}."
    return said + (" I left your Claude Code terminal open." if kept else "")


def _quit(app: App, targets: list[desktop.Window]) -> str:
    """Close an app on a Mac by quitting it (closing its windows leaves it running in the Dock there), then check
    its windows are gone. An app asking you to save stays open, as on Linux."""
    macos_apps.quit_app(app.id)
    if tools.DRY_RUN is None:
        addresses = {w.address for w in targets}
        # every window, minimised ones too (F393): a quit app's windows all go
        if not tools.wait_for(lambda: not any(w.address in addresses for w in desktop.windows(hidden=True)),
                              CLOSE_WAIT_S, 0.1):
            raise RuntimeError("it's still open (it may be asking you to save)")
    return f"Closed {app.name}."


def on_workspace(number: str, keep: list[str] | None = None) -> list[desktop.Window]:
    """The windows on a workspace that may be closed: not protected (F26), and not of an app in `keep`."""
    keep_apps = [found for name in keep or [] if (found := find(name)) is not None]
    return [w for w in desktop.windows() if w.workspace == number and not protected(w)
            and not any(app.owns(w) for app in keep_apps)]


# F388 (12-12, the first Mac run): "close Finder" quit Finder, which macOS starts again 30 s later with your Finder
# windows gone. A Mac app listed here is closed by its windows only, and never quit or ended, also by close everything.
WINDOWS_ONLY = ("com.apple.finder",)


def never_quit(window: desktop.Window) -> bool:
    """Is this the window of a Mac app that is closed by its windows only, never quit (F388: Finder)?"""
    return _mac() and window.app.lower() in WINDOWS_ONLY


def hide_only(window: desktop.Window) -> bool:
    """Is "close" for this window really "hide it" (the Claude desktop app, F133)?"""
    return window.app.lower() in HIDE_ONLY


def close_windows(targets: list[desktop.Window]) -> None:
    """Close these windows (each by its own address: no keys are sent, so none can reach the wrong window), then
    check they are gone. The Claude desktop app's window is hidden instead (F133). Raises when one stays open."""
    left = _close_and_wait(targets)
    if left:
        raise RuntimeError("it's still open (it may be asking you to save)")


def _close_and_wait(targets: list[desktop.Window], wait_s: float = CLOSE_WAIT_S) -> list[desktop.Window]:
    """Ask every target to close at once (apps still get to save), hide the hide-only ones, wait once for all of
    them; the windows still open afterwards (asking you to save, most likely)."""
    if any(protected(w) for w in targets):  # F26: the last guard, whichever action got here
        raise PermissionError(PROTECTED_WHY)
    for window in targets:
        if hide_only(window):
            desktop.move_to_workspace(window, MINIMIZED)  # off the screen; its process keeps running
        else:
            desktop.close(window)
    if tools.DRY_RUN is not None:
        return []
    # F456: looked for among minimized windows too (one that minimized instead of closing is not gone); a Claude app
    # window that was hidden on purpose (F133) is done
    addresses = {w.address for w in targets if not hide_only(w)}

    def still_open() -> list[desktop.Window]:
        """The targets still open, minimized ones included."""
        return [w for w in desktop.windows(hidden=True) if w.address in addresses]
    tools.wait_for(lambda: not still_open(), wait_s, 0.1)
    return still_open()


EVERYTHING_WAIT_S = 6  # closing many apps at once: browsers and editors may take a few seconds to save and quit


# F452 (12-16 01:11): "close all the apps except the app in workspace 2" closed every app, that one too: an exception
# that wasn't an app's name was dropped without a word. Now it may name an app, a workspace ("workspace 2", "the apps
# on workspace two") or the window in front ("this app"); one that is none of these stops the whole close.
_WORKSPACE_KEEP = re.compile(r"(?:(?:the |all the |all |my )?(?:apps?|applications?|windows?|things|stuff|ones?|"
                             r"everything) (?:in|on|from) )?(?:the |my )?workspace (?:number )?(\w+)")
_THIS_KEEP = re.compile(r"(?:this|the current|current|the active|my current) (?:app|application|window|one)"
                        r"|(?:the )?(?:app|window) (?:in front|i'?m (?:using|in|on))|this")
_NUMBERS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
            "nine": "9", "ten": "10", "to": "2", "too": "2", "for": "4"}


class UnknownKeep(LookupError):
    """An exception to "close everything" that names no app, workspace or window (F452): nothing is closed."""


def _keeps(keep: list[str]) -> tuple[list[App], set[str], set[str]]:
    """What `keep` names: (apps, workspaces, window addresses). Raises UnknownKeep for words that name none of them."""
    keep_apps, spaces, addresses = [], set(), set()
    for said in keep:
        words = re.sub(r"\s+", " ", said.lower().strip(" .,"))
        if found := _WORKSPACE_KEEP.fullmatch(words):
            spaces.add(_NUMBERS.get(found.group(1), found.group(1)))
        elif _THIS_KEEP.fullmatch(words):
            if (front := desktop.active()) is not None:
                addresses.add(front.address)
        elif (app := find(words)) is not None:
            keep_apps.append(app)
        else:
            raise UnknownKeep(f"I don't know which app \"{said.strip()}\" is, so I closed nothing. Name the app, a "
                              "workspace (\"except workspace 2\") or \"this app\"")
    return keep_apps, spaces, addresses


def _all_closable() -> list[desktop.Window]:
    """Every window close everything closes, minimized ones too (F456, a friend's Mac 12-17: "close all the apps"
    said ok and left every minimized app in the Dock). Linux: Jarvis's minimized workspace and a group's hidden tabs
    count, Omarchy's scratchpad doesn't, nor a Claude app window already hidden (F133). A Mac: the windows on screen,
    plus Finder's minimized or other-desktop ones (every other app is quit anyway, F453, which closes them all)."""
    shown = desktop.windows()
    if _mac():
        seen = {w.address for w in shown}
        return shown + [w for w in desktop.windows(hidden=True) if w.address not in seen and never_quit(w)]
    return [w for w in desktop.windows(hidden=True)
            if (not w.workspace.startswith("special:") or w.workspace == MINIMIZED)
            and not (hide_only(w) and w.workspace == MINIMIZED)]


def everything(keep: list[str] | None = None) -> tuple[list[desktop.Window], list[desktop.Window]]:
    """Every window on every workspace that may be closed: (to close, kept). Kept = a terminal running Claude Code
    (F26) and what `keep` names: apps, workspaces, "this app" (F452; "*" keeps everything: the action's harmless
    example). Raises UnknownKeep when an exception names nothing known. Minimized windows count (F456); Jarvis's
    own never do."""
    if "*" in (keep or []):
        return [], desktop.windows()
    keep_apps, spaces, addresses = _keeps(list(keep or []))  # first: an unknown exception refuses on any desktop
    windows = _all_closable()
    kept = [w for w in windows if protected(w) or w.workspace in spaces or w.address in addresses
            or any(app.owns(w) for app in keep_apps)]
    kept_at = {w.address for w in kept}
    return [w for w in windows if w.address not in kept_at], kept


def close_everything(keep: list[str] | None = None) -> tuple[list[desktop.Window], list[desktop.Window]]:
    """Close every window on every workspace at once ("close all my apps"): (closed, still open). A window still
    open asked you something (save?); it is left for you, never forced."""
    targets, _kept = everything(keep)
    left = _close_and_wait(targets, EVERYTHING_WAIT_S) if targets else []
    still = {w.address for w in left}
    return [w for w in targets if w.address not in still], left


def _dock() -> list[dict]:
    """The apps open on a Mac ([{"name", "app" (bundle id), "windows", …}], Jarvis's own left out); [] elsewhere."""
    try:
        return desktop.running_apps() or []
    except (tools.Unavailable, RuntimeError):
        return []


def dock_apps_to_quit(keep: list[str] | None = None) -> list[dict]:
    """F453 (a friend's Mac, 12-17: "close all the apps" said there was nothing to close): on a Mac closing a window
    leaves its app running in the Dock, and an app closed with its red button has no window at all, so close
    everything also QUITS every open app: not one that keeps a window (an exception, a Claude Code terminal), not
    one named in `keep`, never Finder (F388) or the Claude app (F133). [] on Linux, where a window is its app."""
    if not _mac() or "*" in (keep or []):
        return []
    keep_apps = _keeps(list(keep or []))[0]
    kept = {w.app.lower() for w in everything(keep)[1]} | {app.id.lower() for app in keep_apps}
    return [a for a in _dock() if a["app"].lower() not in kept | set(WINDOWS_ONLY) | set(HIDE_ONLY)]


def quit_dock_apps(keep: list[str] | None = None) -> list[str]:
    """Quit what dock_apps_to_quit() lists (Cmd+Q: an app may still ask to save); the names asked to quit."""
    quitting = dock_apps_to_quit(keep)
    for found in quitting:
        macos_apps.quit_app(found["app"])
    return [found["name"] for found in quitting]


EXIT_WAIT_S = 15  # F209: Chrome needs a few seconds after its window is gone to save its session and quit


def wait_exited(closed: list[desktop.Window], seconds: float = EXIT_WAIT_S) -> list[desktop.Window]:
    """Wait until the apps of closed windows have really quit (F209); the windows whose app still runs after
    `seconds` (EXIT_WAIT_S). A window going away is not the app being done: on 2026-11-26 Chrome's window was gone
    in 120 ms and the shutdown that followed killed Chrome while it was still saving, so it restored every tab at
    the next start.
    An app that still has another window open (one that was kept) is not waited for: it isn't quitting."""
    if tools.DRY_RUN is not None:
        return []
    try:
        open_now = {w.pid for w in desktop.windows(hidden=True)}
    except (tools.Unavailable, RuntimeError):
        open_now = set()
    pids = {w.pid for w in closed if w.pid > 1 and w.pid != os.getpid() and not never_quit(w)} - open_now

    def running() -> set[int]:
        """The waited-for processes still alive (a zombie counts as gone: it has quit, only not been reaped)."""
        if _mac():  # no /proc on a Mac: ask the process itself
            return {pid for pid in pids if macos_apps.running(pid)}
        alive = set()
        for pid in pids:
            try:
                state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
            except (OSError, IndexError):
                continue  # gone
            if state != "Z":
                alive.add(pid)
        return alive

    tools.wait_for(lambda: not running(), seconds, 0.2)
    left = running()
    return [w for w in closed if w.pid in left]


def end_gently(windows: list[desktop.Window]) -> None:
    """F335: ask the apps of these (already closed) windows to quit, by their own process id (SIGTERM: an app saves
    and exits, as at a normal logout). Chrome with "Continue running background apps" on never quits by itself when
    its last window closes, so on 12-06 a shutdown after "close all the apps" waited 15 s and then refused.
    Only processes Jarvis itself just closed the windows of; never by name (AGENTS.md §5), never Jarvis."""
    if tools.DRY_RUN is not None:
        return
    for pid in {w.pid for w in windows if w.pid > 1 and w.pid != os.getpid() and not never_quit(w)}:  # F388
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:  # it quit in the meantime, or isn't ours
            pass


def launch(args: list[str]) -> None:
    """Start a program detached from Jarvis (it keeps running if Jarvis stops). Recorded in a dry run.

    This is the one place that doesn't wait for the program: an app runs until you close it.
    """
    if tools.DRY_RUN is not None:
        tools.DRY_RUN.append(" ".join(args))
        return
    if tools.EXEC is not tools._exec:  # tests: let the fake see it, like any other command
        tools.change(args)
        return
    if not tools.have(args[0]):
        raise tools.Unavailable(f"{args[0]} isn't installed")
    subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
