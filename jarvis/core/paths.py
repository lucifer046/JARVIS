"""Where Jarvis keeps its files.

Everything Jarvis saves lives in one hidden folder, ~/.jarvis/ (or $JARVIS_HOME).
This is the only file that knows that location — all other code asks here. It also knows the system's own places
Jarvis uses: the runtime folder for its sockets, and the Chromium browsers' folders (P3, D303: they differ on a Mac).
Standard library only (setup.py imports it before any library is installed).
"""

import os
import tempfile
from pathlib import Path

from jarvis.core import platform

FOLDERS = ("config", "data", "logs", "backups", "cache", "models", "bin")
# browser -> its own folder: under ~/.config (or $XDG_CONFIG_HOME) on Linux, under ~/Library/Application Support on a
# Mac (P3). Chrome, Chromium and Brave are the three browser.md §4 names.
BROWSER_FOLDERS = {"linux": {"chrome": "google-chrome", "chromium": "chromium", "brave": "BraveSoftware/Brave-Browser"},
                   "macos": {"chrome": "Google/Chrome", "chromium": "Chromium", "brave": "BraveSoftware/Brave-Browser"}}


def home() -> Path:
    """The Jarvis data folder: $JARVIS_HOME if set, otherwise ~/.jarvis."""
    custom = os.environ.get("JARVIS_HOME", "").strip()
    return Path(custom).expanduser().resolve() if custom else Path.home() / ".jarvis"


def folder(name: str) -> Path:
    """One of the sub-folders in FOLDERS, e.g. folder("data")."""
    if name not in FOLDERS:
        raise ValueError(f"unknown Jarvis folder {name!r}; expected one of {FOLDERS}")
    return home() / name


def config_file() -> Path:
    """~/.jarvis/config/config.toml: your settings."""
    return folder("config") / "config.toml"


def secrets_file() -> Path:
    """~/.jarvis/config/secrets.env: API keys when the keyring isn't used (mode 600)."""
    return folder("config") / "secrets.env"


def log_file() -> Path:
    """~/.jarvis/logs/jarvis.log: the one log file."""
    return folder("logs") / "jarvis.log"


def runtime_dir() -> Path:
    """Sockets and locks. Lives in $XDG_RUNTIME_DIR so it is wiped at logout. A Mac has none (P3): its own temporary
    folder ($TMPDIR, /var/folders/…/T) is private to you, emptied at restart and short enough for a socket's path
    (104 characters at most on a Mac)."""
    base = os.environ.get("XDG_RUNTIME_DIR", "").strip()
    if not base and platform.system() == "macos":
        base = tempfile.gettempdir()
    return (Path(base) if base else home() / "run") / "jarvis"


def browser_dir(browser: str = "chrome") -> Path:
    """A Chromium browser's own folder: its profiles, "Local State" and NativeMessagingHosts (where Chrome finds the
    programs its extensions may start). browser: chrome, chromium or brave."""
    if platform.system() == "macos":
        return Path.home() / "Library" / "Application Support" / BROWSER_FOLDERS["macos"][browser]
    config_home = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(config_home) / BROWSER_FOLDERS["linux"][browser]


def ui_chrome_dir() -> Path:
    """The web UI's own small Chrome profile (D250), in the cache folder. Its windows are Jarvis's own: on a Mac
    (P3) they are told apart from your Chrome's by this folder on their program's command line."""
    return folder("cache") / "ui-chrome"


def hosts_dir(browser: str = "chrome") -> Path:
    """Where a browser reads the link files for the programs its extensions may start (native messaging hosts)."""
    return browser_dir(browser) / "NativeMessagingHosts"


def ensure() -> list[Path]:
    """Create the data folder and its sub-folders (private: 0700). Returns what was created."""
    created = []
    for path in [home(), *(home() / name for name in FOLDERS)]:
        if not path.exists():
            path.mkdir(mode=0o700, parents=True)
            created.append(path)
    home().chmod(0o700)  # the top folder must stay private even if someone loosened it
    return created


def write_text_atomic(path: Path, text: str, mode: int = 0o600) -> None:
    """Write a file so a crash never leaves it half-written: temp file, fsync, rename."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
