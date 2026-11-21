"""Browsers and profiles (browser.md §4, D18, v1.20): which profiles you have, and which one a request means.

    every()                 -> [Profile(browser="chrome", directory="Default", name="Personal", obu=True), …]
    find("work")            -> the Chrome profile named "Work"
    find("study 2")         -> "Study 2" (not "Study": the whole name wins over a part)
    default()               -> the browser.profile setting ("Default" = Personal, the owner's choice 2026-11-21)

Profiles are read from each browser's own `Local State` file every time (nothing about them is stored in the
code or the config; Kayra's privacy rule). Questions name windows by profile ("Work or Personal?", Kayra B4).
"""

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from jarvis.core import config

# browser -> its folder under ~/.config (Chrome, Chromium, Brave: the three browser.md §4 names)
FOLDERS = {"chrome": "google-chrome", "chromium": "chromium", "brave": "BraveSoftware/Brave-Browser"}
LABELS = {"chrome": "Chrome", "chromium": "Chromium", "brave": "Brave"}
OBU_ID = "bgjoihaepiejlfjinojjfgokghnodnhd"  # the Open Browser Use extension's id


@dataclass(frozen=True)
class Profile:
    """One browser profile: which browser, its folder name, the name you gave it, and whether OBU is in it."""
    browser: str
    directory: str
    name: str
    obu: bool

    @property
    def label(self) -> str:
        """How Jarvis says it: "Chrome (Work)"."""
        return f"{LABELS.get(self.browser, self.browser)} ({self.name})"


def config_home() -> Path:
    """~/.config (or $XDG_CONFIG_HOME)."""
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def every() -> list[Profile]:
    """Every profile of every installed Chromium browser, in the browser's own order."""
    found = []
    for browser, folder in FOLDERS.items():
        root = config_home() / folder
        try:
            state = json.loads((root / "Local State").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue  # that browser isn't installed or never ran
        cache = (state.get("profile") or {}).get("info_cache") or {}
        order = (state.get("profile") or {}).get("profiles_order") or sorted(cache)
        for directory in [d for d in order if d in cache] + [d for d in cache if d not in order]:
            name = str(cache[directory].get("name") or directory)
            found.append(Profile(browser, directory, name, has_obu(root / directory)))
    return found


def has_obu(folder: Path) -> bool:
    """Is the Open Browser Use extension installed in this profile folder?"""
    return (folder / "Extensions" / OBU_ID).is_dir()


WEBMCP_KEY = b"OPEN_BROWSER_USE_WEBMCP_ENABLED"  # F95: OBU's switch for its scripts in every page (default on)


def webmcp_off(profile: Profile) -> bool:
    """Has the owner turned off Open Browser Use's WebMCP scripts in this profile? (F95: they load into every page
    you open unless the switch is false.) Read from the extension's own storage files without opening them as a
    database: the newest record for the key is looked at. False when the switch was never set (= on)."""
    folder = config_home() / FOLDERS[profile.browser] / profile.directory / "Local Extension Settings" / OBU_ID
    data = b"".join(f.read_bytes() for f in sorted(folder.glob("*.l*"), key=lambda f: f.stat().st_mtime)
                    if f.suffix in (".log", ".ldb")) if folder.is_dir() else b""
    at = data.rfind(WEBMCP_KEY)
    return at >= 0 and data[at + len(WEBMCP_KEY):at + len(WEBMCP_KEY) + 12].lstrip(b"\x00\x01\x05\"").startswith(
        b"false")


def _words(text: str) -> str:
    """Lower case, letters and digits only ("Study-2" -> "study 2")."""
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def find(words: str, browser: str | None = None) -> Profile | None:
    """The profile a request names: its own name ("work", "study 2"), its folder ("profile 1"), or
    "default". The whole name wins over a part; two equally good matches = None (ask, never guess)."""
    want = _words(words).removesuffix(" profile").removeprefix("my ").strip()
    if want in ("", "default", "my"):
        return default()
    candidates = [p for p in every() if browser in (None, p.browser)]
    for test in (lambda p: _words(p.name) == want, lambda p: _words(p.directory) == want,
                 lambda p: _words(p.label) == want, lambda p: want in _words(p.name).split()):
        hits = [p for p in candidates if test(p)]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            chrome = [p for p in hits if p.browser == "chrome"]  # the same name in two browsers: Chrome first
            return chrome[0] if len(chrome) == 1 else None
    return None


def default() -> Profile | None:
    """The profile used when a request names none: the browser.profile setting (folder or name)."""
    want = str(config.get("browser.profile") or "Default")
    chrome = [p for p in every() if p.browser == "chrome"]
    for p in chrome:
        if want in (p.directory, p.name):
            return p
    return chrome[0] if chrome else None


def names(profiles: list[Profile]) -> str:
    """"Personal, Work or Study" for a question (Kayra B4: windows are named by profile)."""
    labels = [p.name for p in profiles]
    return labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " or " + labels[-1]
