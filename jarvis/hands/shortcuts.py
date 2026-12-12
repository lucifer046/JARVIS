"""Jarvis's keyboard shortcuts (D218): which key does what, checked, and given to Hyprland live.

    shortcuts.ACTIONS                       name -> (default keys, what it does, the run.py arguments it runs)
    shortcuts.normalise("super+shift+r")    -> "SUPER + SHIFT + R" (Hyprland's way of writing it), or ValueError
    shortcuts.check("reader", "Super+Shift+R")   the same, plus "is it free?" (not another Jarvis key, not Omarchy's)
    shortcuts.apply()                       write ~/.jarvis/config/keys.lua from the settings and load it in Hyprland

On a Mac (D305) the Jarvis app registers them as hotkeys instead: `apply()` writes keys.json in the runtime folder
(each key as a Mac key code and its modifiers, with the command it sends over jarvis.sock) and the app reads it
within a second. Super is Cmd+Option there (the owner's choice): Cmd alone belongs to the apps (Cmd+Z is undo,
Cmd+A select all), so Jarvis never takes a plain Cmd shortcut.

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

from jarvis.core import config, paths, platform
from jarvis.hands import desktop, macos_input, tools

ROOT = Path(__file__).resolve().parents[2]  # the project folder: run.py is here (the keys run it, like setup.py's)

# name -> (default, what it does as Hyprland's description says it, the run.py arguments). In Settings' order.
ACTIONS: dict[str, tuple[str, str, str]] = {
    "talk": ("SUPER + Z", "Jarvis: talk (press again to send)", "ctl talk toggle"),
    "stop": ("SUPER + A", "Jarvis: stop everything now", "ctl stop"),
    "yes": ("SUPER + Y", "Jarvis: yes (answer the open question)", "ctl yes"),
    "web_ui": ("SUPER + SHIFT + J", "Jarvis: open the web UI", "ui"),
    "reader": ("SUPER + SHIFT + R", "Jarvis: open or close the answer reader", "ctl reader toggle"),  # D236
}
# D305, a Mac: what each shortcut sends over jarvis.sock (the same as its run.py arguments above)
SOCKET = {"talk": ("talk", {"action": "toggle"}), "stop": ("stop", {}), "yes": ("yes", {}),
          "web_ui": ("open_ui", {}), "reader": ("reader", {"toggle": True})}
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
        binds = desktop.taken_keys()
    except (tools.Unavailable, RuntimeError):
        return ""
    for bind in binds:
        ours = bind["description"].startswith("Jarvis:")
        if bind["mods"] == mask and bind["key"].upper() == key.upper() and not ours:
            return bind["what"]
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
    are still there, and binding the keys again would make each one fire twice (Super+Z: talk on, then off).
    A Mac has nothing to install: the Jarvis app reads keys.json by itself (D305)."""
    if platform.system() == "macos":
        return True
    try:
        return keys_file().name in BINDINGS.read_text(encoding="utf-8")
    except OSError:
        return False


# ---------- giving them to the Mac's Jarvis app (D305) ----------

MAC_MODS = {"SUPER": ("command", "option"), "CTRL": ("control",), "ALT": ("option",), "SHIFT": ("shift",)}
# Hyprland's key names -> keymouse's, whose Mac key codes macos_input knows (letters and digits: lower case)
MAC_NAMES = {"SPACE": "space", "RETURN": "Return", "TAB": "Tab", "BACKSPACE": "BackSpace", "DELETE": "Delete",
             "HOME": "Home", "END": "End", "ESCAPE": "Escape", "UP": "Up", "DOWN": "Down", "LEFT": "Left",
             "RIGHT": "Right", "PAGE_UP": "Prior", "PAGE_DOWN": "Next", "COMMA": ",", "PERIOD": ".", "SLASH": "/",
             "SEMICOLON": ";", "APOSTROPHE": "'", "GRAVE": "`", "MINUS": "-", "EQUAL": "=", "BRACKETLEFT": "[",
             "BRACKETRIGHT": "]", "BACKSLASH": "\\"}


def mac_keys(keys: dict[str, str]) -> list[dict]:
    """keys.json's entries: each shortcut that is on, as {name, code, mods, cmd, args}. A key a Mac keyboard has no
    code for here (F13 and up, Insert, Print) is left out."""
    entries = []
    for name, keys_set in keys.items():
        if not keys_set or name not in SOCKET:
            continue
        *mods, key = keys_set.split(" + ")
        code = macos_input.KEY_CODES.get(MAC_NAMES.get(key, key.lower()))
        if code is None:
            continue
        cmd, args = SOCKET[name]
        entries.append({"name": name, "code": code, "mods": sorted({m for mod in mods for m in MAC_MODS[mod]}),
                        "cmd": cmd, "args": args})
    return entries


MAC_NAMES_SHOWN = {"command": "Cmd", "control": "Control", "option": "Option", "shift": "Shift"}


def shown(keys: str) -> list[str]:
    """How these keys are written for people on this computer, one key cap each: "SUPER + SHIFT + R" is
    ["Super", "Shift", "R"] on Linux and ["Cmd", "Option", "Shift", "R"] on a Mac (D305: Super is Cmd+Option there;
    Ctrl is Control, Alt is Option). [] for no keys."""
    if not keys:
        return []
    *mods, key = keys.split(" + ")
    if platform.system() == "macos":
        wanted = {name for mod in mods for name in MAC_MODS[mod]}  # command, control, option, shift
        names = [MAC_NAMES_SHOWN[name] for name in ("command", "control", "option", "shift") if name in wanted]
    else:
        names = [mod.title() for mod in mods]
    return names + [key if len(key) == 1 else key[0] + key[1:].lower().replace("_", " ")]


def talk_key() -> str:
    """The talk shortcut as people write it on this computer ("Super+Z", "Cmd+Option+Z"); '' when it is off."""
    return "+".join(shown(current().get("talk", "")))


def mac_keys_file() -> Path:
    """keys.json in the runtime folder, where the Jarvis app looks for it."""
    return paths.runtime_dir() / "keys.json"


def apply() -> str:
    """Write keys.lua from the settings and load it in Hyprland now. Returns "ok", or why Hyprland didn't take it
    (the file is still written, so the next login has the new keys). On a Mac: keys.json for the Jarvis app."""
    if platform.system() == "macos":
        mac_keys_file().parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        paths.write_text_atomic(mac_keys_file(), json.dumps(mac_keys(current()), indent=1))
        return "ok"
    paths.write_text_atomic(keys_file(), lua(current()))
    if not installed():
        return "shortcuts saved; run python setup.py --desktop once so Hyprland uses them"
    reply = desktop.load_keys(str(keys_file()))
    return "ok" if reply == "ok" else f"Hyprland didn't load the shortcuts ({reply or 'no Hyprland'})"

