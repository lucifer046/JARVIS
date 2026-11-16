"""Apps: find them by exact name, open (or bring forward), close (family A, hands.md §2).

    app = apps.find("vs code")      # an App, or None — never a guess
    apps.open_app(app)              # focuses its window if it is open, else starts it and waits
    apps.close_app(app)             # closes every window of it

Apps come from the XDG desktop entries (the same list as the app launcher), matched by EXACT
identity: the entry's name, its file name, or a short alias ("files", "terminal", "browser").
Kayra lesson: fuzzy matching once turned "open GitHub" into Git GUI, so a name that isn't an
exact match is simply not an app here, and the request goes to a smarter brain instead.
"""

import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from jarvis.hands import hyprland, tools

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
}


@dataclass
class App:
    """One installed app (a desktop entry)."""
    id: str  # file name without .desktop, e.g. "org.gnome.Nautilus"
    name: str  # what the launcher shows, e.g. "Files"
    exec: str  # its command line from the entry
    classes: set[str] = field(default_factory=set)  # window classes that belong to it (lowercase)
    site: str = ""  # for web apps: the site they show, e.g. "web.whatsapp.com"

    def owns(self, window: hyprland.Window) -> bool:
        """Does this window belong to the app? Web apps match by site, whatever Chrome profile they use."""
        app = window.app.lower()
        if self.site:  # Kayra lesson: the class names ONE profile ("…__-Default"); other profiles differ
            return app.startswith(f"chrome-{self.site}__")
        return app in self.classes


# ---------- finding apps ----------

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
    """Every launchable app, by id. Entries marked hidden or NoDisplay are left out."""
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
    try:
        if kind == "@browser":
            return tools.read(["omarchy-cmd-default-browser"]).removesuffix(".desktop")
        listing = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "xdg-terminals.list"
        lines = [line.strip() for line in listing.read_text().splitlines() if line.strip()[:1] not in ("", "#")]
        return lines[0].removesuffix(".desktop") if lines else ""
    except (OSError, RuntimeError):
        return ""


def find(name: str) -> App | None:
    """The app with exactly this name (or alias, or entry id), or None. Two equal matches = None."""
    wanted = re.sub(r"\s+", " ", name.lower().strip(" .")).removeprefix("the app ")
    if len(wanted) < 3:  # Kayra bug B6: misheard short words ("on", "it") are never app names
        return None
    apps = installed()
    alias = ALIASES.get(wanted)
    if alias:
        app_id = _default(alias) if alias.startswith("@") else alias
        return apps.get(app_id)
    matches = [a for a in apps.values() if wanted in (a.name.lower(), a.id.lower())]
    return matches[0] if len(matches) == 1 else None


# ---------- doing things ----------

def windows_of(app: App) -> list[hyprland.Window]:
    """The app's open windows, most recently used first."""
    return [w for w in hyprland.windows() if app.owns(w)]


def open_app(app: App) -> str:
    """Bring the app forward if it is open; otherwise start it and wait for its first window."""
    open_now = windows_of(app)
    if open_now:
        hyprland.focus(open_now[0])
        return f"{app.name} is in front."
    launch(["uwsm-app", "--", f"{app.id}.desktop"])
    if tools.DRY_RUN is not None:
        return f"Opening {app.name}."
    if tools.wait_for(lambda: windows_of(app), OPEN_WAIT_S, 0.2):  # readiness polling, no fixed sleep
        return f"{app.name} is open."
    raise RuntimeError(f"{app.name} didn't open a window in {OPEN_WAIT_S} seconds")


def close_app(app: App) -> str:
    """Close every window of the app, then check they are gone."""
    targets = windows_of(app)
    if not targets:
        return f"{app.name} isn't open."
    close_windows(targets)
    return f"Closed {app.name}." if len(targets) == 1 else f"Closed {len(targets)} {app.name} windows."


def close_windows(targets: list[hyprland.Window]) -> None:
    """Close these windows one by one (never all at once: Kayra once sent keys to the wrong window)."""
    for window in targets:
        hyprland.close(window)
    if tools.DRY_RUN is not None:
        return
    addresses = {w.address for w in targets}
    if tools.wait_for(lambda: not any(w.address in addresses for w in hyprland.windows()), CLOSE_WAIT_S, 0.1):
        return
    raise RuntimeError("it's still open (it may be asking you to save)")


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
