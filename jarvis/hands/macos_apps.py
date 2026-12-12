"""Apps on a Mac (platforms P3 part 4, D303; plan 03-macos.md §5): which are installed, how to open and quit one.

    macos_apps.installed()          # {"com.apple.notes": ("com.apple.Notes", "Notes", "/System/Applications/…")}
    macos_apps.open_args(bundle)    # ["open", "-b", "com.apple.Notes"]
    macos_apps.quit_app(bundle)         # asks the app to quit, the way Cmd+Q does (it may still ask to save)

hands/apps.py calls these on a Mac instead of reading Linux's desktop entries; everything else in apps.py (finding
an app by its exact name, waiting for its window, the protected Claude Code terminal) stays the same. An app is a
`.app` bundle in the usual folders, known by its bundle id (the same id the window list gives each window, so a
window is matched to its app exactly) and named by its folder, as Finder and Spotlight show it.
Chrome's installed web apps (WhatsApp) are bundles of their own in ~/Applications/Chrome Apps.localized.

Nothing here imports apps.py (it would import itself back): the bundles come back as plain tuples.
"""

import os
import plistlib
from pathlib import Path

from jarvis.hands import macos_system, tools

# where apps live: yours first (an app copied into ~/Applications wins over the same one in /Applications)
FOLDERS = ("~/Applications", "~/Applications/Chrome Apps.localized", "/Applications", "/Applications/Utilities",
           "/System/Applications", "/System/Applications/Utilities")
EXTRA = ("/System/Library/CoreServices/Finder.app",)  # Finder lives outside every folder above
# spoken name -> bundle id (lower case). "@browser" / "@terminal" mean "your default one", as on Linux.
ALIASES = {
    "browser": "@browser", "web browser": "@browser", "the browser": "@browser",
    "terminal": "@terminal", "the terminal": "@terminal", "console": "@terminal",
    "files": "com.apple.finder", "file manager": "com.apple.finder", "my files": "com.apple.finder",
    "chrome": "com.google.chrome", "google chrome": "com.google.chrome",
    "vs code": "com.microsoft.vscode", "vscode": "com.microsoft.vscode", "code": "com.microsoft.vscode",
    "visual studio code": "com.microsoft.vscode",
    "calculator": "com.apple.calculator",
    "system monitor": "com.apple.activitymonitor", "task manager": "com.apple.activitymonitor",
    "settings": "com.apple.systempreferences", "system settings": "com.apple.systempreferences",
    "system preferences": "com.apple.systempreferences",
    "lm studio": "ai.elementlabs.lmstudio",
    "claude desktop": "com.anthropic.claudefordesktop",  # F206's alias, with the Mac app's own id
}
ITERM = "com.googlecode.iterm2"  # someone who installed iTerm uses it as their terminal
TERMINAL = "com.apple.terminal"
_CACHE: dict = {"stamp": None, "apps": {}}  # read the bundles again only when a folder changed


# ---------- which apps are installed ----------

def _folders() -> list[Path]:
    """The app folders, with ~ expanded."""
    return [Path(folder).expanduser() for folder in FOLDERS]


def installed() -> dict[str, tuple[str, str, str]]:
    """Every app that can be opened: lower-case bundle id -> (bundle id, name, bundle path). An app's folder time
    changes when an app is added or removed, so the bundles are read again only then (~20 ms for ~80 apps)."""
    stamp = tuple(folder.stat().st_mtime_ns if folder.is_dir() else 0 for folder in _folders())
    if stamp != _CACHE["stamp"]:
        _CACHE.update(stamp=stamp, apps=_scan())
    return _CACHE["apps"]


def _scan() -> dict[str, tuple[str, str, str]]:
    """Read every bundle's Info.plist once. Background-only helpers (no window, nothing to open) are left out."""
    found: dict[str, tuple[str, str, str]] = {}
    bundles = [b for folder in _folders() if folder.is_dir() for b in sorted(folder.glob("*.app"))]
    for bundle in [*bundles, *(Path(p) for p in EXTRA)]:
        info = _info(bundle)
        bundle_id = str(info.get("CFBundleIdentifier") or "")
        if not bundle_id or info.get("LSBackgroundOnly") or bundle_id.lower() in found:
            continue  # an earlier folder (yours) already has this app
        found[bundle_id.lower()] = (bundle_id, bundle.stem, str(bundle))
    return found


def _info(bundle: Path) -> dict:
    """A bundle's Info.plist as a dict ({} when it can't be read: a broken or half-copied app)."""
    try:
        with open(bundle / "Contents" / "Info.plist", "rb") as file:
            return plistlib.load(file)  # reads both the XML and the binary form
    except (OSError, plistlib.InvalidFileException, ValueError):
        return {}


def default(kind: str) -> str:
    """The lower-case bundle id of your default browser (@browser) or terminal (@terminal); '' when unknown.
    The terminal: iTerm when it is installed, else Terminal (a Mac has no "default terminal" setting)."""
    if kind == "@terminal":
        return ITERM if ITERM in installed() else TERMINAL
    try:
        return _default_browser().lower()
    except Exception:  # PyObjC missing or LaunchServices didn't answer: not known, never guessed
        return ""


# ---------- opening and quitting ----------

def open_args(bundle_id: str) -> list[str]:
    """How to start (or show) an app: `open -b`, so LaunchServices starts it the way a Dock click does, and an app
    already running with no window opens one."""
    return ["open", "-b", bundle_id]


def quit_app(bundle_id: str) -> None:
    """Ask an app to quit (AppleScript's quit: what Cmd+Q does, so it may ask to save first). The bundle id is
    passed as an argument, never written into the script. macOS asks once whether Jarvis may control that app."""
    tools.change(["osascript", "-e", "on run argv", "-e", "tell application id (item 1 of argv) to quit",
                  "-e", "end run", bundle_id], timeout=10)


def running(pid: int) -> bool:
    """Is this process still alive? (A Mac has no /proc; Jarvis didn't start these apps, so none is its zombie.)"""
    try:
        os.kill(pid, 0)  # signal 0 only checks that the process exists
    except ProcessLookupError:
        return False
    except PermissionError:  # alive, but another user's
        return True
    return True


def name_of(bundle_id: str) -> str:
    """An app's name as Finder shows it ("Terminal" for com.apple.Terminal); the id itself when it isn't installed
    (F420: a message said "that window of com.apple.Terminal")."""
    found = installed().get(bundle_id.lower())
    return found[1] if found else bundle_id


# ---------- Terminal (F422: coding agents on a Mac) ----------

# A new Terminal window running one shell line. Terminal opens a window of its own when it starts, so a Terminal
# that wasn't running gets the line in that window (not in a second one). The line is an argument, never part of
# the script. macOS asks once whether Jarvis may control Terminal.
RUN_IN_TERMINAL = ("on run argv", 'set wasOpen to application "Terminal" is running',
                   'tell application "Terminal"', "if wasOpen then", "do script (item 1 of argv)", "else",
                   "do script (item 1 of argv) in window 1", "end if", "activate", "end tell", "end run")
# The id of the Terminal window whose tab has this terminal (the window server's own window number, the same as
# the window list's address); with "select" that tab is made the window's front tab. Terminal is never started.
TERMINAL_TAB = ("on run argv", 'if application "Terminal" is not running then return ""',
                'tell application "Terminal"', "repeat with w in windows", "repeat with t in tabs of w",
                "if tty of t is item 1 of argv then", 'if item 2 of argv is "select" then set selected of t to true',
                "return id of w as text", "end if", "end repeat", "end repeat", "end tell", 'return ""', "end run")


def _script(lines: tuple) -> list[str]:
    """osascript's arguments for a script given line by line."""
    return ["osascript", *[part for line in lines for part in ("-e", line)]]


def run_in_terminal(folder: str, args: list[str]) -> None:
    """Open a new Terminal window in `folder` running `args` (both quoted for the shell), as typing it yourself."""
    import shlex

    tools.change([*_script(RUN_IN_TERMINAL), f"cd {shlex.quote(folder)} && {shlex.join(args)}"], timeout=15)


def terminal_window(tty: str, select: bool = False) -> str:
    """The address of the Terminal window that shows terminal `tty` ("ttys003"), '' when none does. Terminal draws
    every window from one process, so the process alone can't tell which window an agent runs in."""
    if not tty:
        return ""
    try:
        return tools.read([*_script(TERMINAL_TAB), f"/dev/{tty}", "select" if select else ""], timeout=5).strip()
    except (RuntimeError, tools.Unavailable):  # not allowed to control Terminal yet, or it didn't answer
        return ""


# ---------- the Mac's own calls (the tests replace them) ----------

def _default_browser() -> str:
    """The bundle id of the app that opens web pages (LaunchServices, through AppKit)."""
    import AppKit

    url = AppKit.NSWorkspace.sharedWorkspace().URLForApplicationToOpenURL_(AppKit.NSURL.URLWithString_("https:"))
    bundle = AppKit.NSBundle.bundleWithURL_(url) if url is not None else None
    return str(bundle.bundleIdentifier() or "") if bundle is not None else ""


def dock_apps() -> list[dict]:
    """The apps that are open, as the Dock shows them (F431): pid, name, bundle (id, else name), hidden. Asked per
    process of an app bundle (from ps), never NSWorkspace's runningApplications: without a Cocoa run loop (the daemon
    has none) that list is read once and never updated."""
    import AppKit

    found = []
    for proc in macos_system.processes():
        if ".app/Contents/MacOS/" not in " ".join(proc["args"]):
            continue  # not an app's own program: no Dock icon (a wrong guess is dropped by the policy just below)
        app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(proc["pid"])
        if app is None or app.activationPolicy() != AppKit.NSApplicationActivationPolicyRegular:
            continue  # a helper, an agent or a menu-bar extra: not in the Dock
        name = str(app.localizedName() or "")
        found.append({"pid": proc["pid"], "name": name, "bundle": str(app.bundleIdentifier() or name),
                      "hidden": bool(app.isHidden())})
    return found
