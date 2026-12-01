"""Set up Jarvis: virtual environment, libraries, your data folder (~/.jarvis) and the speech models.

  python setup.py              do everything (safe to run again: only missing things are done)
                               includes building the web UI (needs Node.js/npm; skipped with a note if missing)
  python setup.py --no-models  skip the model download (~100 MB)
  python setup.py --service    also install Jarvis as a systemd user service (not started automatically)
  python setup.py --desktop    add the Super+Z talk and Super+Y "yes" keys (Hyprland) and the Jarvis bar widget
  python setup.py --undo-desktop   remove both again
  python setup.py --gesture    also install hand gestures (OpenCV + MediaPipe, ~150 MB) and its hand model (v1.27)

Works with Python 3.13 or 3.14. Uses `uv` if it is installed (fast, exact versions from uv.lock),
otherwise the standard `venv` + `pip`. Uses only the standard library, so it runs before anything is installed.
`run.py` calls ensure_venv() from here, so `python run.py` sets itself up on the first run.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
VENV_PYTHON = VENV / "bin" / "python"
STAMP = VENV / ".jarvis-setup"  # remembers which pyproject/uv.lock the libraries were installed from
# v1.27: present once you chose hand gestures, so every later `uv sync` keeps the gesture extra (uv sync removes
# extras it isn't asked for)
GESTURE_MARK = VENV / ".jarvis-gesture"
HAND_MODEL = ROOT / "archive" / "kayra-gesture" / "models" / "hand_landmarker.task"
SUPPORTED = ((3, 13), (3, 14))


def requirements_hash() -> str:
    """Fingerprint of pyproject.toml + uv.lock, to notice when the libraries change."""
    digest = hashlib.sha256()
    for name in ("pyproject.toml", "uv.lock"):
        file = ROOT / name
        if file.exists():
            digest.update(file.read_bytes())
    return digest.hexdigest()


def is_ready() -> bool:
    """True when the venv exists and its libraries match pyproject.toml / uv.lock."""
    return VENV_PYTHON.exists() and STAMP.exists() and STAMP.read_text().strip() == requirements_hash()


def pick_python() -> str:
    """The Python to build the venv with: this one if it is 3.13/3.14, else one found on PATH."""
    if sys.version_info[:2] in SUPPORTED:
        return sys.executable
    for major, minor in reversed(SUPPORTED):
        found = shutil.which(f"python{major}.{minor}")
        if found:
            return found
    if shutil.which("uv"):
        return "3.13"  # uv downloads it
    sys.exit("Jarvis needs Python 3.13 or 3.14. Install one (e.g. `sudo pacman -S python`) or install uv.")


def run(argv: list) -> None:
    """Print and run one setup command; stop setup if it fails."""
    print("  $ " + " ".join(str(a) for a in argv))
    subprocess.run([str(a) for a in argv], cwd=ROOT, check=True)


def install_libraries() -> None:
    """Create .venv and install the libraries (uv sync, or venv + pip without uv)."""
    python = pick_python()
    uv = shutil.which("uv")
    gesture = GESTURE_MARK.exists()
    if uv:  # fast path: exact versions from uv.lock; recreates .venv if its Python version differs
        run([uv, "sync", "--python", python, *(["--extra", "gesture"] if gesture else [])])
    else:  # no uv: standard venv + pip (pip >= 25.1 understands --group)
        if not VENV_PYTHON.exists():
            run([python, "-m", "venv", VENV])
        run([VENV_PYTHON, "-m", "pip", "install", "--quiet", "--upgrade", "pip"])
        run([VENV_PYTHON, "-m", "pip", "install", "--quiet", "-e", ".[gesture]" if gesture else ".", "--group", "dev",
             "--group", "eval"])
    if gesture and GESTURE_MARK.parent.exists():
        GESTURE_MARK.touch()  # uv recreates .venv when its Python changes: keep the choice
    STAMP.write_text(requirements_hash())  # lets run.py skip setup next time unless the libraries change


def build_web_ui() -> None:
    """Build the Vue web UI into ui/web/dist (needs Node.js + npm; exact versions from package-lock.json)."""
    web = ROOT / "ui" / "web"
    npm = shutil.which("npm")
    if not npm:
        print("   npm not found: the web UI isn't built (install Node.js, then run setup again)")
        return
    if not (web / "node_modules").exists():
        run([npm, "ci", "--no-audit", "--no-fund", "--prefix", web])
    run([npm, "run", "build", "--prefix", web])


def setup(models: bool = True) -> None:
    """Full setup: libraries, data folder + machine check, the web UI, then the speech models."""
    print("1/4 libraries (virtual environment in .venv)")
    install_libraries()
    print("2/4 your data folder and machine check")
    run([VENV_PYTHON, ROOT / "main.py", "doctor"])
    print("3/4 web UI (Vue, built into ui/web/dist)")
    build_web_ui()
    if models:
        print("4/4 speech models into ~/.jarvis/models (only missing ones)")
        run([VENV_PYTHON, "-m", "eval.run", "fetch"])
    else:
        print("4/4 models skipped (--no-models)")
    print("\nDone. Start Jarvis with:  python run.py")


def install_gesture() -> None:
    """v1.27: install OpenCV + MediaPipe (the `gesture` extra) and copy the hand model into ~/.jarvis/models."""
    print("hand gestures: OpenCV + MediaPipe (~150 MB) and the hand model")
    VENV.mkdir(exist_ok=True)
    GESTURE_MARK.touch()
    install_libraries()
    home = Path(os.environ.get("JARVIS_HOME", "").strip() or Path.home() / ".jarvis").expanduser()
    target = home / "models" / HAND_MODEL.name
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(HAND_MODEL, target)  # kept in the archive, so this works offline
    print(f"   hand model: {target}\n   Gestures stay OFF until you say \"turn on hand gestures\".")


def install_service() -> None:
    """Write ~/.config/systemd/user/jarvis.service from systemd/jarvis.service. Does not enable it."""
    text = (ROOT / "systemd" / "jarvis.service").read_text()
    text = text.replace("@PYTHON@", str(VENV_PYTHON)).replace("@ROOT@", str(ROOT))
    target = Path.home() / ".config" / "systemd" / "user" / "jarvis.service"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)
    run(["systemctl", "--user", "daemon-reload"])
    print(f"Installed {target}\nStart now and at every login:  systemctl --user enable --now jarvis")


# ---------- desktop integration (Omarchy / Hyprland) ----------

HYPR_BINDINGS = Path.home() / ".config" / "hypr" / "bindings.lua"
PLUGIN_LINK = Path.home() / ".config" / "omarchy" / "plugins" / "jarvis.assistant"
SHELL_JSON = Path.home() / ".config" / "omarchy" / "shell.json"
def config_toml() -> Path:
    """Your Jarvis settings file (the same rule as jarvis/core/paths.py; setup.py can't import Jarvis)."""
    custom = os.environ.get("JARVIS_HOME", "").strip()
    return (Path(custom).expanduser().resolve() if custom else Path.home() / ".jarvis") / "config" / "config.toml"


LAUNCHER = Path.home() / ".local" / "share" / "applications" / "jarvis.desktop"  # "Jarvis" in the app launcher (D101)
BIND_MARK = "-- Jarvis voice assistant (added by: python setup.py --desktop)"


def backup(file: Path) -> None:
    """Copy a config file to <name>.bak.<timestamp> before changing it."""
    import time

    if file.exists():
        shutil.copy2(file, file.with_name(f"{file.name}.bak.{int(time.time())}"))


def keys_lua() -> Path:
    """Where Jarvis writes your keyboard shortcuts (jarvis/hands/shortcuts.py; setup.py can't import Jarvis)."""
    return config_toml().with_name("keys.lua")


def key_lines() -> list[str]:
    """The Hyprland lines Jarvis adds: one that loads Jarvis's keyboard shortcuts from keys.lua (D218: Super+Z talk,
    Super+A stop everything, Super+Y yes, Super+Shift+J the web UI, Super+Shift+R the answer reader, each changeable
    in the web UI's Settings -> Shortcuts; Jarvis writes the file and reloads it live), and a rule that keeps the
    companion out of screen shares (v1.18, D64: Hyprland draws a black box over these surfaces in a share or
    recording, never over your own screen). The rule is the global JARVIS_NO_SHARE so Jarvis can switch it live, and
    it reads companion.show_in_shares from config.toml when Hyprland loads it, so a config reload keeps your choice.
    pcall: before Jarvis has written keys.lua the first time, the missing file is skipped quietly."""
    return [f"pcall(dofile, {json.dumps(str(keys_lua()))})  -- Jarvis's shortcuts (Settings -> Shortcuts)",
            'JARVIS_NO_SHARE = hl.layer_rule({ match = { namespace = "^jarvis-(overlay|bubble)$" }, '
            'no_screen_share = true, enabled = not (function() local f = io.open(' + json.dumps(str(config_toml()))
            + ') if not f then return false end local t = f:read("a") f:close() '
            'return t:find("show_in_shares%s*=%s*true") ~= nil end)() })']


# every line Jarvis has ever added (the four fixed keys before D218 too, so an update replaces them)
OUR_KEYS = ('o.bind("SUPER + Z", "Jarvis', 'o.bind("SUPER + A", "Jarvis', 'o.bind("SUPER + Y", "Jarvis',
            'o.bind("SUPER + SHIFT + J", "Jarvis', "pcall(dofile, ",
            'hl.layer_rule({ match = { namespace = "^jarvis-', "JARVIS_NO_SHARE = hl.layer_rule(")


def add_keys(lines: list[str]) -> tuple[list[str], list[str]]:
    """bindings.lua lines -> (lines with every Jarvis key, the keys added). Keys go INSIDE the marked
    block (marker, then our lines), so --undo-desktop removes them together; an old install with only
    Super+Z gets Super+Y added next to it. A Jarvis line that is no longer one of key_lines() (an older
    form, like v1.18's first share rule) is dropped and its new form added."""
    lines = [line for line in lines if not line.startswith(OUR_KEYS) or line in key_lines()]
    if BIND_MARK not in lines:
        lines += ["", BIND_MARK]
    end = lines.index(BIND_MARK) + 1
    while end < len(lines) and lines[end].startswith(OUR_KEYS):
        end += 1
    missing = [key for key in key_lines() if not any(line.startswith(key.split(", ")[0]) for line in lines)]
    names = ["your shortcuts (keys.lua)" if key.startswith("pcall(dofile") else "the no-screen-share rule"
             for key in missing]
    return lines[:end] + missing + lines[end:], names


def remove_keys(lines: list[str]) -> list[str]:
    """bindings.lua lines without the Jarvis marker and its key lines (everything else kept)."""
    keep, inside = [], False
    for line in lines:
        if line == BIND_MARK:
            inside = True
            continue
        if inside and line.startswith(OUR_KEYS):
            continue
        inside = False
        keep.append(line)
    return keep


def launcher_entry() -> str:
    """The app launcher's "Jarvis" entry: opens the web UI in a Chrome app window, logged in (`run.py ui`)."""
    return ("[Desktop Entry]\nType=Application\nName=Jarvis\nComment=Open the Jarvis web UI\n"
            f"Exec={VENV_PYTHON} {ROOT / 'run.py'} ui\nIcon=applications-science\nTerminal=false\n"
            "Categories=Utility;\nX-Jarvis=1\n")  # X-Jarvis marks it as ours, so --undo-desktop removes only this


def install_desktop() -> None:
    """The keys (keys.lua, D218: Super+Z talk, Super+Y yes, Super+Shift+J web UI … changeable in Settings), the
    no-screen-share rule, the bar panel and the app-launcher entry. Safe to run again."""
    # 1. the keys: appended to your bindings.lua (backed up first), then validated by Hyprland
    lines = HYPR_BINDINGS.read_text().splitlines() if HYPR_BINDINGS.exists() else []
    new, added = add_keys(lines)
    if added:
        backup(HYPR_BINDINGS)
        HYPR_BINDINGS.write_text("\n".join(new).rstrip("\n") + "\n")
        print(f"added {', '.join(added)} to {HYPR_BINDINGS} (backup kept next to it)")
    run(["hyprctl", "reload"])
    errors = subprocess.run(["hyprctl", "configerrors"], capture_output=True, text=True).stdout.strip()
    if errors and "no errors" not in errors.lower():
        print(f"Hyprland reports config errors:\n{errors}")
    # 2. the bar panel: a link to ui/quickshell in your Omarchy plugins, then enabled in the bar
    updating = PLUGIN_LINK.exists()
    if not updating:
        PLUGIN_LINK.parent.mkdir(parents=True, exist_ok=True)
        PLUGIN_LINK.symlink_to(ROOT / "ui" / "quickshell")
    backup(SHELL_JSON)
    run(["omarchy-shell", "shell", "rescanPlugins"])
    import time

    for _ in range(20):  # the rescan finishes in the background: wait until the shell has found the widget
        listing = subprocess.run(["omarchy", "plugin", "list"], capture_output=True, text=True).stdout
        if "jarvis.assistant" in listing:
            break
        time.sleep(0.25)
    run(["omarchy", "plugin", "enable", "jarvis.assistant"])
    if updating:  # the shell scans a plugin's QML files only when it starts: new files need a restart (v1.18)
        run(["omarchy-restart-shell"])
    # 3. "Jarvis" in the app launcher
    LAUNCHER.parent.mkdir(parents=True, exist_ok=True)
    LAUNCHER.write_text(launcher_entry())
    print("Desktop ready: Super+Z to talk (again to send), Super+Y = yes, Super+Shift+J = web UI, Super+Shift+R =\n"
          "the answer reader (change them in Settings -> Shortcuts); the Jarvis\n"
          "icon is in your bar (click it for the panel), and \"Jarvis\" is in the app launcher.")


def undo_desktop() -> None:
    """Remove the Jarvis keys and rule, the bar panel and the launcher entry (backups are kept)."""
    if HYPR_BINDINGS.exists() and BIND_MARK in HYPR_BINDINGS.read_text():
        backup(HYPR_BINDINGS)
        keep = remove_keys(HYPR_BINDINGS.read_text().splitlines())
        HYPR_BINDINGS.write_text("\n".join(keep).rstrip("\n") + "\n")
        run(["hyprctl", "reload"])
    if PLUGIN_LINK.is_symlink():
        backup(SHELL_JSON)
        subprocess.run(["omarchy", "plugin", "disable", "jarvis.assistant"], check=False)
        PLUGIN_LINK.unlink()
    if LAUNCHER.exists() and "X-Jarvis=1" in LAUNCHER.read_text():
        LAUNCHER.unlink()
    print("Removed the Jarvis keys, the no-screen-share rule, the bar panel and the launcher entry.")


# ---------- the WhatsApp extension's Native Messaging host (v1.19, D103) ----------

# the extension's ID is fixed by the "key" in extension/jarvis-whatsapp/manifest.json (same on every computer)
WHATSAPP_EXTENSION_ID = "gfnfolfpbeanjbanjgdkmhebmakfgfai"
HOST_NAME = "com.jarvis.whatsapp"
HOST_MANIFEST = Path.home() / ".config" / "google-chrome" / "NativeMessagingHosts" / f"{HOST_NAME}.json"


def host_manifest() -> dict:
    """Chrome's description of the host: which program to start, and that ONLY the Jarvis extension may."""
    return {"name": HOST_NAME, "description": "Jarvis WhatsApp assistant (pipes the extension to the Jarvis daemon)",
            "path": str(ROOT / "extension" / "jarvis-whatsapp" / "host.py"), "type": "stdio",
            "allowed_origins": [f"chrome-extension://{WHATSAPP_EXTENSION_ID}/"]}


def install_whatsapp() -> None:
    """Register the host with Chrome, then say how to load the extension (that part is yours: Chrome asks)."""
    HOST_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    HOST_MANIFEST.write_text(json.dumps(host_manifest(), indent=2) + "\n")
    print(f"Registered the WhatsApp host with Chrome: {HOST_MANIFEST}\n"
          "Now load the extension once, in the Chrome profile WhatsApp opens in (Profile 1):\n"
          "  1. open chrome://extensions in that profile and turn on Developer mode (top right)\n"
          f"  2. Load unpacked -> {ROOT / 'extension' / 'jarvis-whatsapp'}\n"
          f"  3. check the ID is {WHATSAPP_EXTENSION_ID}, then reload the WhatsApp tab\n"
          "Check it with:  python usertests/whatsapp.py --health")


def undo_whatsapp() -> None:
    """Unregister the host (remove the extension yourself in chrome://extensions)."""
    HOST_MANIFEST.unlink(missing_ok=True)
    print("Removed the WhatsApp host. Remove the extension in chrome://extensions too.")


def ensure_venv() -> None:
    """Make sure we run inside .venv with up-to-date libraries; set up and restart if not."""
    inside = Path(sys.prefix).resolve() == VENV.resolve()
    if inside and is_ready():
        return
    if not is_ready():
        print("Setting up Jarvis (first run, or the libraries changed)…")
        install_libraries()
    os.execv(VENV_PYTHON, [str(VENV_PYTHON), *sys.argv])  # restart this same command inside .venv


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Set up Jarvis")
    parser.add_argument("--no-models", action="store_true", help="skip the speech model download")
    parser.add_argument("--service", action="store_true", help="install the systemd user service")
    parser.add_argument("--desktop", action="store_true",
                        help="add the Jarvis keys, the bar panel and the app-launcher entry")
    parser.add_argument("--undo-desktop", action="store_true", help="remove what --desktop added")
    parser.add_argument("--whatsapp", action="store_true", help="register the WhatsApp extension's host with Chrome")
    parser.add_argument("--undo-whatsapp", action="store_true", help="unregister it")
    parser.add_argument("--gesture", action="store_true", help="install hand gestures (OpenCV + MediaPipe)")
    options = parser.parse_args()
    if options.undo_desktop:
        undo_desktop()
        sys.exit(0)
    if options.undo_whatsapp:
        undo_whatsapp()
        sys.exit(0)
    setup(models=not options.no_models)
    if options.service:
        install_service()
    if options.desktop:
        install_desktop()
    if options.whatsapp:
        install_whatsapp()
    if options.gesture:
        install_gesture()
