"""Jarvis's keyboard shortcuts (D218): which key does what, checked, and given to Hyprland live.

    shortcuts.ACTIONS                       name -> (default keys, what it does, the run.py arguments it runs)
    shortcuts.normalise("super+shift+r")    -> "SUPER + SHIFT + R" (Hyprland's way of writing it), or ValueError
    shortcuts.check("reader", "Super+Shift+R")   the same, plus "is it free?" (not another Jarvis key, not Omarchy's)
    shortcuts.apply()                       write ~/.jarvis/config/keys.lua from the settings and load it in Hyprland

The keys are settings (`keys.talk`, `keys.reader` …, changed in the web UI's Settings → Shortcuts). Hyprland reads
them from keys.lua, which your bindings.lua loads (`python setup.py --desktop` puts that one line there), so they
are there from login, before Jarvis starts. A change is applied at once: keys.lua is written again and Hyprland
runs it (`eval dofile(…)`); the file first removes the binds it made last time (kept in the Lua global
JARVIS_KEYS), so running it twice never leaves a key bound twice. The word "off" turns a shortcut off (an empty
setting means its default, as every setting does).
"""

import json
import re
import sys
from pathlib import Path

from jarvis.core import config, paths
from jarvis.hands import hyprland, tools

ROOT = Path(__file__).resolve().parents[2]  # the project folder: run.py is here (the keys run it, like setup.py's)

# name -> (default, what it does as Hyprland's description says it, the run.py arguments). In Settings' order.
ACTIONS: dict[str, tuple[str, str, str]] = {
    "talk": ("SUPER + Z", "Jarvis: talk (press again to send)", "ctl talk toggle"),
    "stop": ("SUPER + A", "Jarvis: stop everything now", "ctl stop"),
    "yes": ("SUPER + Y", "Jarvis: yes (answer the open question)", "ctl yes"),
    "web_ui": ("SUPER + SHIFT + J", "Jarvis: open the web UI", "ui"),
    "reader": ("SUPER + SHIFT + R", "Jarvis: open or close the answer reader", "ctl reader toggle"),  # D236
}
MODS = ("SUPER", "CTRL", "ALT", "SHIFT")  # in the order Hyprland is written to; SHIFT alone is not enough
MASK = {"SHIFT": 1, "CTRL": 4, "ALT": 8, "SUPER": 64}  # Hyprland's modmask bits (`hyprctl binds`)
ALIASES = {"WIN": "SUPER", "META": "SUPER", "MOD4": "SUPER", "CMD": "SUPER", "CONTROL": "CTRL", "OPTION": "ALT",
           "ENTER": "RETURN", "ESC": "ESCAPE", "DEL": "DELETE", "SPACEBAR": "SPACE"}
# keys a shortcut may end in: letters, digits, F1-F24 and a few named ones (as Hyprland names them)
NAMED = {"SPACE", "RETURN", "TAB", "BACKSPACE", "DELETE", "HOME", "END", "INSERT", "PRINT", "ESCAPE", "UP", "DOWN",
         "LEFT", "RIGHT", "PAGE_UP", "PAGE_DOWN", "COMMA", "PERIOD", "SLASH", "SEMICOLON", "APOSTROPHE", "GRAVE",
         "MINUS", "EQUAL", "BRACKETLEFT", "BRACKETRIGHT", "BACKSLASH"}


def keys_file() -> Path:
    """~/.jarvis/config/keys.lua (0600): the binds Hyprland loads."""
    return paths.folder("config") / "keys.lua"


OFF = "off"  # the setting's word for a shortcut that is off


def current() -> dict[str, str]:
    """name -> the keys set now ('' = off; a hand-edited key that can't be a shortcut counts as off)."""
    found = {}
    for name in ACTIONS:
        try:
            found[name] = normalise(str(config.get(f"keys.{name}") or ""))
        except ValueError:
            found[name] = ""
    return found


# ---------- checking a shortcut ----------

def normalise(text: str) -> str:
    """Any usual spelling ("super+shift+r", "Super Shift R", "ctrl+alt+F5") -> Hyprland's "SUPER + SHIFT + R".
    "off" or '' -> '' (no key). Raises ValueError, in plain words, for anything that can't be a shortcut."""
    parts = [ALIASES.get(p, p) for p in re.split(r"[\s+]+", text.strip().upper()) if p]
    if not parts or parts == [OFF.upper()]:
        return ""
    mods, keys = [p for p in parts if p in MODS], [p for p in parts if p not in MODS]
    if len(keys) != 1:
        raise ValueError("a shortcut is modifier keys and ONE other key, like Super + Shift + R")
    key = keys[0]
    if not (re.fullmatch(r"[A-Z0-9]", key) or re.fullmatch(r"F([1-9]|1[0-9]|2[0-4])", key) or key in NAMED):
        raise ValueError(f"{key.title()} isn't a key Jarvis can use in a shortcut")
    if not set(mods) - {"SHIFT"}:  # a bare key or Shift + key would fire while you type
        raise ValueError("a shortcut needs Super, Ctrl or Alt, or it would go off while you type")
    return " + ".join([m for m in MODS if m in mods] + [key])


def _mask(keys: str) -> tuple[int, str]:
    """"SUPER + SHIFT + R" -> (65, "R"): how `hyprctl binds` writes it."""
    *mods, key = keys.split(" + ")
    return sum(MASK[m] for m in mods), key


def taken_by(keys: str) -> str:
    """What already uses these keys outside Jarvis (Omarchy's description, or its command), '' when free.
    Without Hyprland nothing can be checked: ''."""
    mask, key = _mask(keys)
    try:
        binds = hyprland.ask("binds")
    except (tools.Unavailable, RuntimeError):
        return ""
    for bind in binds:
        if bind.get("modmask") == mask and str(bind.get("key", "")).upper() == key.upper() \
                and not str(bind.get("description", "")).startswith("Jarvis:"):
            return str(bind.get("description") or bind.get("arg") or bind.get("dispatcher") or "another shortcut")
    return ""


def check(name: str, text: str) -> str:
    """What to save for shortcut `name`: its keys written Hyprland's way if they are usable and free, or "off";
    else ValueError saying why (another Jarvis shortcut has them, or Omarchy does: "… is already used: Launch apps")."""
    if name not in ACTIONS:
        raise ValueError(f"there is no shortcut called {name!r}")
    keys = normalise(text)
    if not keys:
        return OFF
    for other, given in current().items():
        if other != name and given == keys:
            raise ValueError(f"{spoken(keys)} is already Jarvis's {ACTIONS[other][1].removeprefix('Jarvis: ')}")
    if used := taken_by(keys):
        raise ValueError(f"{spoken(keys)} is already used: {used}")
    return keys


def spoken(keys: str) -> str:
    """"SUPER + SHIFT + R" -> "Super + Shift + R" (for people)."""
    return " + ".join(part if len(part) == 1 else part.title() for part in keys.split(" + "))


# ---------- giving them to Hyprland ----------

def lua(keys: dict[str, str]) -> str:
    """keys.lua's text: remove the binds made last time, then bind each shortcut that is on (pcall: one bad key never
    stops the others or Hyprland's own config)."""
    run = f"{sys.executable} {ROOT / 'run.py'}"
    lines = ["-- Jarvis's keyboard shortcuts (D218). Written by Jarvis from Settings -> Shortcuts: change them there,",
             "-- not here (this file is written again at every change and every start).",
             "for _, bound in ipairs(JARVIS_KEYS or {}) do pcall(function() bound:remove() end) end",
             "JARVIS_KEYS = {}",
             "local function key(keys, description, command)",
             "  local ok, bound = pcall(hl.bind, keys, hl.dsp.exec_cmd(command), { description = description })",
             "  if ok and bound then table.insert(JARVIS_KEYS, bound) end",
             "end"]
    for name, (_default, description, args) in ACTIONS.items():
        if keys.get(name):
            lines.append(f"key({json.dumps(keys[name])}, {json.dumps(description)}, {json.dumps(f'{run} {args}')})")
    return "\n".join(lines) + "\n"


BINDINGS = Path.home() / ".config" / "hypr" / "bindings.lua"  # tests point it at a temporary file


def installed() -> bool:
    """Does your bindings.lua load keys.lua (python setup.py --desktop)? Until it does, its old fixed Jarvis lines
    are still there, and binding the keys again would make each one fire twice (Super+Z: talk on, then off)."""
    try:
        return keys_file().name in BINDINGS.read_text(encoding="utf-8")
    except OSError:
        return False


def apply() -> str:
    """Write keys.lua from the settings and load it in Hyprland now. Returns "ok", or why Hyprland didn't take it
    (the file is still written, so the next login has the new keys)."""
    paths.write_text_atomic(keys_file(), lua(current()))
    if not installed():
        return "shortcuts saved; run python setup.py --desktop once so Hyprland uses them"
    reply = (hyprland.SEND(f"eval dofile({json.dumps(str(keys_file()))})") or "").strip()
    return "ok" if reply == "ok" else f"Hyprland didn't load the shortcuts ({reply or 'no Hyprland'})"

