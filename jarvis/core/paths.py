"""Where Jarvis keeps its files.

Everything Jarvis saves lives in one hidden folder, ~/.jarvis/ (or $JARVIS_HOME).
This is the only file that knows that location — all other code asks here.
"""

import os
import tempfile
from pathlib import Path

FOLDERS = ("config", "data", "logs", "backups", "cache", "models", "bin")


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
    """Sockets and locks. Lives in $XDG_RUNTIME_DIR so it is wiped at logout."""
    base = os.environ.get("XDG_RUNTIME_DIR", "").strip()
    return (Path(base) if base else home() / "run") / "jarvis"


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
