"""Browsers and profiles (browser.md §4, D18, v1.20): which profiles you have, and which one a request means.

    every()                 -> [Profile(browser="chrome", directory="Default", name="Personal", obu=True), …]
    find("work")            -> the Chrome profile named "Work"
    find("study 2")         -> "Study 2" (not "Study": the whole name wins over a part)
    debugger_silenced()     -> is --silent-debugger-extension-api in ~/.config/chrome-flags.conf? (F119, D155; on a
                               Mac: was the running Chrome started with it?)
    debugger_extensions(p)  -> ["Open Browser Use", …]: extensions in a profile that may use Chrome's debugger
    default()               -> the browser.profile setting ("Default" = Personal, the owner's choice 2026-11-21)
    holding("DBMS notes")   -> the Chrome profile whose saved session has a tab of that title (F256), or None
    history(p, "meet")      -> [(seconds since 1970, title, url)]: pages visited in a profile, newest first (F289)

Profiles are read from each browser's own `Local State` file every time (nothing about them is stored in the
code or the config; Kayra's privacy rule). Questions name windows by profile ("Work or Personal?", Kayra B4).
"""

import contextlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from jarvis.core import config, paths, platform

# Chrome, Chromium, Brave: the three browser.md §4 names. Their folders come from core/paths.py browser_dir()
# (under ~/.config on Linux, under ~/Library/Application Support on a Mac, P3)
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
    """~/.config (or $XDG_CONFIG_HOME): where Linux's Chrome launcher reads chrome-flags.conf."""
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def every() -> list[Profile]:
    """Every profile of every installed Chromium browser, in the browser's own order."""
    found = []
    for browser in LABELS:
        root = paths.browser_dir(browser)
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


def holding(title: str) -> Profile | None:
    """The Chrome profile with a tab of this title, from Chrome's own saved sessions (F256), or None.

    The day watcher asks Open Browser Use first, but a profile without the extension (the owner's Study) can't
    answer there. Chrome saves each profile's open tabs, titles included (UTF-16), in its newest
    Sessions/Session_… file within seconds of a change. Several profiles may have the title (a page open in two,
    or an old tab still in the file): the profile that saved most recently is the one in use. Read only; a few
    hundred KB per profile, and only when the window in front or its title changed.
    """
    wanted = title.strip().encode("utf-16-le")
    if not wanted:
        return None
    best: tuple[float, Profile] | None = None
    root = paths.browser_dir("chrome")
    for profile in (p for p in every() if p.browser == "chrome"):
        try:
            # Chrome names the files by time: the last one is the session in use (older ones are kept a while)
            newest = max((root / profile.directory / "Sessions").glob("Session_*"), key=lambda f: f.name)
            saved_at = newest.stat().st_mtime
            if (best is None or saved_at > best[0]) and wanted in newest.read_bytes():
                best = (saved_at, profile)
        except (OSError, ValueError):  # no Sessions folder (never opened), or no file in it yet
            continue
    return best[1] if best else None


CHROME_EPOCH_S = 11_644_473_600  # Chrome counts time from 1601, in microseconds


def history(profile: Profile, words: str, limit: int = 10) -> list[tuple[float, str, str]]:
    """The pages of a profile's history whose title or address holds every word, newest visit first, each page once.
    Chrome keeps the file locked while it runs, so a private copy is read and deleted at once (a few milliseconds)."""
    source = paths.browser_dir(profile.browser) / profile.directory / "History"
    if not source.exists():
        return []
    # the words are data: bound as parameters, with LIKE's own wildcards escaped
    likes = ["%" + re.sub(r"([\\%_])", r"\\\1", word) + "%" for word in words.split()]
    wanted = "".join(r" and (u.title like ? escape '\' or u.url like ? escape '\')" for _ in likes)
    with tempfile.TemporaryDirectory() as folder:  # readable only by this user
        copy = Path(shutil.copy(source, folder))
        with contextlib.closing(sqlite3.connect(copy)) as db:
            rows = db.execute("select max(v.visit_time), u.title, u.url from visits v join urls u on u.id = v.url "
                              f"where u.url like 'http%'{wanted} group by u.id order by 1 desc limit ?",
                              [like for one in likes for like in (one, one)] + [limit]).fetchall()
    return [(when / 1_000_000 - CHROME_EPOCH_S, str(title or ""), str(url)) for when, title, url in rows]


def has_obu(folder: Path) -> bool:
    """Is the Open Browser Use extension installed in this profile folder?"""
    return (folder / "Extensions" / OBU_ID).is_dir()


WEBMCP_KEY = b"OPEN_BROWSER_USE_WEBMCP_ENABLED"  # F95: OBU's switch for its scripts in every page (default on)


def webmcp_off(profile: Profile) -> bool:
    """Has the owner turned off Open Browser Use's WebMCP scripts in this profile? (F95: they load into every page
    you open unless the switch is false.) Read from the extension's own storage files without opening them as a
    database: the newest record for the key is looked at. False when the switch was never set (= on)."""
    folder = paths.browser_dir(profile.browser) / profile.directory / "Local Extension Settings" / OBU_ID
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


# ---------- Chrome's debugger bar (F119, D155) ----------

SILENT_FLAG = "--silent-debugger-extension-api"  # Chrome's switch: no "started debugging this browser" bar


def debugger_silenced() -> bool:
    """Is Chrome told (in ~/.config/chrome-flags.conf, read by the google-chrome launcher) not to show the debugger
    bar? A commented-out line doesn't count. On a Mac (P3) there is no such file: Jarvis starts Chrome with the flag
    (obu.MAC_FLAGS), so the question is whether the Chrome running now was started that way."""
    if platform.system() == "macos":
        return SILENT_FLAG in _mac_chrome_command()
    flags = config_home() / "chrome-flags.conf"
    text = flags.read_text(encoding="utf-8") if flags.exists() else ""
    return any(line.strip().split("=")[0] == SILENT_FLAG for line in text.splitlines())


def _mac_chrome_command() -> str:
    """The command line of Chrome's main process on a Mac ('' when Chrome isn't running). Its helpers (renderers,
    the GPU) run the same program with --type=…, so they are skipped."""
    program = platform.mac_browser("chrome")
    try:
        listing = subprocess.run(["ps", "-ax", "-o", "command="], capture_output=True, text=True, timeout=5,
                                 check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return next((line for line in listing.splitlines()
                 if program and line.startswith(program) and "--type=" not in line), "")


def debugger_extensions(profile: Profile) -> list[str]:
    """Names of the extensions in this profile whose manifest asks for the `debugger` permission. With the flag on,
    Chrome no longer warns when any of these attaches, so doctor lists them for the owner to look over."""
    names = []
    for manifest in sorted((paths.browser_dir(profile.browser) / profile.directory / "Extensions")
                           .glob("*/*/manifest.json")):
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if "debugger" in (data.get("permissions") or []):
            name = str(data.get("name") or manifest.parent.parent.name)
            # "__MSG_appName__": the real name is in the extension's locale files; its id says enough
            names.append(manifest.parent.parent.name if name.startswith("__MSG_") else name)
    return sorted(set(names))
