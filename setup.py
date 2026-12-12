"""Set up Jarvis: virtual environment, libraries, your data folder (~/.jarvis) and the speech models.

  python setup.py              do everything (safe to run again: only missing things are done)
                               includes building the web UI (needs Node.js/npm; skipped with a note if missing)
                               and browser control (the open-browser-use program, linked to Chrome, D221)
  python setup.py --no-models  skip the model download (the voice: 383 MB Supertonic or 66 MB Phonon; ~100 MB more)
  python setup.py --voice phonon|supertonic|auto
                               the voice model: setup picks one for this computer the first time (Supertonic 3 on a
                               strong CPU, Phonon 31M on a weak one, D237) and keeps it; this changes it (auto: check
                               the computer again)
  python setup.py --service    also install Jarvis as a systemd user service (not started automatically)
  python setup.py --desktop    add the Super+Z talk and Super+Y "yes" keys (Hyprland) and the Jarvis bar widget
  python setup.py --undo-desktop   remove both again
  python setup.py --gesture    also install hand gestures (OpenCV + MediaPipe, ~150 MB) and its hand model (v1.27)
  python setup.py --launcher   on a Mac: build, sign and place ~/Applications/Jarvis.app again (D305; the full
                               setup builds it only when it is missing or its source changed)

Works with Python 3.13 or 3.14. Uses `uv` if it is installed (fast, exact versions from uv.lock),
otherwise the standard `venv` + `pip`. Uses only the standard library, so it runs before anything is installed.
`run.py` calls ensure_venv() from here, so `python run.py` does the whole setup on a fresh clone.
"""

import argparse
import base64
import hashlib
import http.client
import io
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import webbrowser
from pathlib import Path

from jarvis.core import paths as jarvis_paths  # standard library only: Chrome's folder on this system (P3)
from jarvis.core import platform as jarvis_platform  # standard library only: linux or macos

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


def voice_engine(asked: str | None = None) -> str:
    """D237: which voice model this computer gets, "supertonic" or "phonon". asked: --voice (a name, or "auto" to
    check the computer again). Otherwise the saved setting voice.engine, or (first setup) the computer check."""
    from jarvis.tts import engine  # standard library only, so it works before anything is installed

    if asked in engine.ENGINES:
        print(f"   voice: {asked} (your choice)")
        return asked
    if asked is None and engine.saved() != "auto":
        return engine.saved()  # chosen before: kept, so an update never switches the voice by itself
    name, why = engine.pick(engine.machine())
    label = "Supertonic 3 (Hindi and English)" if name == "supertonic" else "Phonon 31M (English only, lighter)"
    print(f"   voice: {label}, because of {why}\n   (change it with: python setup.py --voice supertonic|phonon)")
    return name


def save_voice_engine(name: str) -> None:
    """Write voice.engine into config.toml with the venv's Python (tomlkit keeps the file's comments)."""
    code = f"from jarvis.core import config; config.set_value('voice.engine', {name!r})"
    subprocess.run([str(VENV_PYTHON), "-c", code], cwd=ROOT, check=True)


def install_libraries(voice: str | None = None) -> None:
    """Create .venv and install the libraries (uv sync, or venv + pip without uv), with the one voice library this
    computer uses (D237; voice: already chosen by setup(), else decided here) and gestures if you chose them."""
    python = pick_python()
    uv = shutil.which("uv")
    gesture = GESTURE_MARK.exists()
    voice = voice or voice_engine()
    extras = [voice, *(["gesture"] if gesture else [])]
    if uv:  # fast path: exact versions from uv.lock; recreates .venv if its Python version differs
        # an exact sync: the other voice's library is removed (switching from Supertonic frees its ~100 MB)
        run([uv, "sync", "--python", python, *[arg for extra in extras for arg in ("--extra", extra)]])
    else:  # no uv: standard venv + pip (pip >= 25.1 understands --group)
        if not VENV_PYTHON.exists():
            run([python, "-m", "venv", VENV])
        run([VENV_PYTHON, "-m", "pip", "install", "--quiet", "--upgrade", "pip"])
        run([VENV_PYTHON, "-m", "pip", "install", "--quiet", "-e", f".[{','.join(extras)}]", "--group", "dev",
             "--group", "eval"])
    if gesture and GESTURE_MARK.parent.exists():
        GESTURE_MARK.touch()  # uv recreates .venv when its Python changes: keep the choice
    if paths_config().exists():  # a first setup saves it after the data folder is made (setup())
        save_voice_engine(voice)
    STAMP.write_text(requirements_hash())  # lets run.py skip setup next time unless the libraries change


def paths_config() -> Path:
    """~/.jarvis/config/config.toml (or under $JARVIS_HOME), the same place jarvis/core/paths.py gives."""
    from jarvis.core import paths  # standard library only

    return paths.config_file()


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


def setup(models: bool = True, voice: str | None = None) -> None:
    """Full setup: libraries, browser control, data folder + machine check, the web UI, then the speech models.
    voice: --voice (supertonic, phonon or auto); None keeps the saved choice or checks the computer (D237)."""
    print("1/5 libraries (virtual environment in .venv)")
    engine = voice_engine(voice)
    install_libraries(engine)
    print("2/5 browser control (open-browser-use, linked to Chrome)")
    install_browser()
    print("3/5 your data folder and machine check")
    # a failed check is shown, never a reason to stop: the rest of the setup may be what fixes it
    subprocess.run([str(VENV_PYTHON), str(ROOT / "main.py"), "doctor"], cwd=ROOT, check=False)
    save_voice_engine(engine)  # the data folder exists now (doctor made it with the full default config.toml)
    if (ROOT / ".git").exists():  # D247: a clone gets the privacy check before its first commit
        run([sys.executable, str(ROOT / "privacy_check.py"), "--install"])
    print("4/5 web UI (Vue, built into ui/web/dist)")
    build_web_ui()
    if jarvis_platform.system() == "macos":  # D305: the Mac's Jarvis app starts Jarvis and holds its permissions
        print("    the Mac's tools (Homebrew)")
        print(f"    {install_mac_tools()}")
        print("    the Jarvis app (~/Applications/Jarvis.app)")
        print(f"    {install_launcher()}")
    if models:
        print("5/5 speech models into ~/.jarvis/models (only missing ones; the voice: only this computer's)")
        run([VENV_PYTHON, "-m", "eval.run", "fetch"])
    else:
        print("5/5 models skipped (--no-models)")
    print("\nDone. Start Jarvis with:  python run.py")


# F428 (12-12): a Mac's tools from Homebrew, as "brew package: the command it gives" (install.sh's MAC_PACKAGES has
# the same list; tests/test_macos_install.py checks they agree). Installed here too because setup.py runs on every
# update: a Mac set up before a tool joined the list (qrencode, which draws the phone's pairing code) gets it then.
MAC_BREW = {"git": "git", "node": "node", "uv": "uv", "tesseract": "tesseract", "blueutil": "blueutil",
            "switchaudio-osx": "SwitchAudioSource", "qrencode": "qrencode"}


def install_mac_tools() -> str:
    """`brew install` the Mac's tools that are missing. Returns what happened; no Homebrew or a failed install is
    said, never a reason to stop the rest of the setup (`jarvis doctor` names what is still missing)."""
    brew = shutil.which("brew") or ("/opt/homebrew/bin/brew" if os.access("/opt/homebrew/bin/brew", os.X_OK) else "")
    missing = [package for package, command in MAC_BREW.items() if not shutil.which(command)]
    if not missing:
        return "all there"
    if not brew:
        return f"Homebrew isn't installed, so these are missing: {', '.join(missing)} (https://brew.sh)"
    try:
        run([brew, "install", *missing])
    except (subprocess.CalledProcessError, OSError) as error:
        return f"brew couldn't install {', '.join(missing)}: {error}"
    return f"installed {', '.join(missing)}"


def install_launcher(force: bool = False) -> str:
    """Build, sign and place the Mac's Jarvis app (macos/launcher/build.py, D305). Returns what happened; a failed
    step is said, never a reason to stop the rest of the setup."""
    from macos.launcher import build  # standard library only, like this file

    try:
        return build.install(ROOT, force=force)
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        return f"Jarvis.app not built: {error}"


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
    it reads companion.show_in_shares from config.toml when Hyprland loads it, so a config reload keeps your choice:
    F355, the rule is on only when the file says "show_in_shares = false" (shown is the default; a missing file or
    setting no longer hides the character as a black dot in a share).
    pcall: before Jarvis has written keys.lua the first time, the missing file is skipped quietly."""
    return [f"pcall(dofile, {json.dumps(str(keys_lua()))})  -- Jarvis's shortcuts (Settings -> Shortcuts)",
            'JARVIS_NO_SHARE = hl.layer_rule({ match = { namespace = "^jarvis-(overlay|bubble)$" }, '
            'no_screen_share = true, enabled = (function() local f = io.open(' + json.dumps(str(config_toml()))
            + ') if not f then return false end local t = f:read("a") f:close() '
            'return t:find("show_in_shares%s*=%s*false") ~= nil end)() })']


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
HOST_MANIFEST = jarvis_paths.hosts_dir("chrome") / f"{HOST_NAME}.json"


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
          "  2. drag this folder onto that page (it is hidden, so Chrome's Load unpacked picker may not show it;\n"
          "     there: Load unpacked, Ctrl+L, paste the path, Enter):\n"
          f"     {ROOT / 'extension' / 'jarvis-whatsapp'}\n"
          f"  3. check the ID is {WHATSAPP_EXTENSION_ID}, then reload the WhatsApp tab\n"
          "Check it with:  python usertests/whatsapp.py --health")


def undo_whatsapp() -> None:
    """Unregister the host (remove the extension yourself in chrome://extensions)."""
    HOST_MANIFEST.unlink(missing_ok=True)
    print("Removed the WhatsApp host. Remove the extension in chrome://extensions too.")


# ---------- browser control: the open-browser-use program (v1.20, F275, D221) ----------

# pinned: the version Jarvis is built for, and the checksum npm publishes for it. The package holds a ready program
# for Linux and for macOS (darwin; checked for P3 on 2026-12-11), so neither npm nor Node is needed
OBU_URL = "https://registry.npmjs.org/open-browser-use/-/open-browser-use-1.1.0.tgz"
OBU_SHA512 = "09BRXu+lLzKFxpWWu8a/RbCJRrc4ieY7EBodQXbumgWAPpoMIcvhxF/DqsHVWG4kF/rtaEUsyA1ucZn530ouZA=="
OBU_ARCH = {"x86_64": "amd64", "aarch64": "arm64", "arm64": "arm64"}  # processor -> its folder (arm64: Apple Silicon)
OBU_SYSTEMS = {"linux": "linux", "macos": "darwin"}  # this system -> its folder in the package
OBU_EXTENSION_ID = "bgjoihaepiejlfjinojjfgokghnodnhd"  # the same on every computer (Chrome Web Store)
OBU_STORE = f"https://chromewebstore.google.com/detail/{OBU_EXTENSION_ID}"
OBU_HOST = "com.ifuryst.open_browser_use.extension"
CHROME = jarvis_paths.browser_dir("chrome")
OBU_MANIFEST = CHROME / "NativeMessagingHosts" / f"{OBU_HOST}.json"


def obu_program() -> Path:
    """Where the program goes: ~/.jarvis/bin (as in jarvis/core/paths.py), so no other project can take it away."""
    return config_toml().parent.parent / "bin" / "open-browser-use"


def download_obu(program: Path, arch: str) -> None:
    """Download the package, check it is exactly the pinned one, and put its program in place, runnable."""
    with urllib.request.urlopen(OBU_URL, timeout=120) as answer:
        data = answer.read()
    if base64.b64encode(hashlib.sha512(data).digest()).decode() != OBU_SHA512:
        raise ValueError("the download's checksum doesn't match, so it was not installed")
    with tarfile.open(fileobj=io.BytesIO(data)) as package:
        system = OBU_SYSTEMS[jarvis_platform.system()]
        content = package.extractfile(f"package/native/{system}-{arch}/open-browser-use").read()
    program.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    unfinished = program.with_name(program.name + ".new")  # moved into place whole: never a half-written program
    unfinished.write_bytes(content)
    unfinished.chmod(0o755)
    unfinished.replace(program)


def in_temp_folder(path: Path) -> bool:
    """True when `path` is inside the system's temporary folder (/tmp), which is emptied at every start."""
    return path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())


def install_browser() -> bool:
    """Install open-browser-use and let its Chrome extension start it. Safe to run again (only missing things are
    done). Returns False, with a note, when the program can't be installed: the rest of Jarvis works without it."""
    program = obu_program()
    fresh = not program.exists()
    # 0. F362: Chrome's own folder never gets a link into a temporary folder (a JARVIS_HOME under /tmp): /tmp is
    # emptied at every start, so browser control would break at the next one. Chrome's link is left as it is
    if in_temp_folder(program) and not in_temp_folder(OBU_MANIFEST):
        print(f"   browser control: Chrome isn't linked to {program}, which is in a temporary folder")
        return False
    # 1. the program
    if fresh:
        arch = OBU_ARCH.get(platform.machine())
        if jarvis_platform.system() not in OBU_SYSTEMS:
            print(f"   browser control is unavailable: no open-browser-use for {jarvis_platform.system()}")
            return False
        if not arch:
            print(f"   browser control is unavailable: no open-browser-use for a {platform.machine()} processor")
            return False
        try:
            download_obu(program, arch)
        except (OSError, ValueError, http.client.HTTPException) as error:
            print(f"   browser control isn't installed ({error}); run setup again to retry")
            return False
        print(f"   installed {program}")
    # 2. Chrome's link file: which program the extension may start (an older link, like Auren's, is kept as a backup)
    link = json.dumps({"name": OBU_HOST, "description": "Open Browser Use native messaging host (set up by Jarvis)",
                       "path": str(program), "type": "stdio",
                       "allowed_origins": [f"chrome-extension://{OBU_EXTENSION_ID}/"]}, indent=2) + "\n"
    if not OBU_MANIFEST.exists() or OBU_MANIFEST.read_text() != link:
        OBU_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        backup(OBU_MANIFEST)
        OBU_MANIFEST.write_text(link)
        print(f"   linked Chrome to it ({OBU_MANIFEST}); an open Chrome connects in a moment")
    # 3. the extension: Chrome lets only you add it, so its page is opened when no profile has it yet
    if not list(CHROME.glob(f"*/Extensions/{OBU_EXTENSION_ID}")):
        print(f"   add the Open Browser Use extension to the Chrome profiles Jarvis may control: {OBU_STORE}")
        if fresh:  # once, not at every setup
            webbrowser.open(OBU_STORE)
    return True


def ensure_venv() -> None:
    """Make sure we run inside .venv with up-to-date libraries; set up and restart if not. A fresh clone (no .venv)
    gets the whole setup; later, changed libraries are only re-installed."""
    # F362: never inside a test run (pytest sets PYTEST_CURRENT_TEST; programs a test starts inherit it). A test
    # that imports a usertests file comes here with its temporary JARVIS_HOME: on 12-08 that ran the whole setup
    # while .venv was being rebuilt, and pointed the real Chrome at a program in /tmp (gone after a restart)
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return
    inside = Path(sys.prefix).resolve() == VENV.resolve()
    if inside and is_ready():
        return
    if not is_ready():
        print("Setting up Jarvis (first run, or the libraries changed)…")
        if VENV_PYTHON.exists():
            install_libraries()
        else:
            setup()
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
    parser.add_argument("--launcher", action="store_true", help="on a Mac: build and sign Jarvis.app again")
    parser.add_argument("--voice", choices=["supertonic", "phonon", "auto"],
                        help="the voice model: supertonic (strong CPU, Hindi), phonon (weak CPU, English only), "
                             "auto (check this computer again)")
    options = parser.parse_args()
    if options.undo_desktop:
        undo_desktop()
        sys.exit(0)
    if options.undo_whatsapp:
        undo_whatsapp()
        sys.exit(0)
    if options.launcher:
        print(install_launcher(force=True))
        sys.exit(0)
    setup(models=not options.no_models, voice=options.voice)
    if options.service:
        install_service()
    if options.desktop:
        install_desktop()
    if options.whatsapp:
        install_whatsapp()
    if options.gesture:
        install_gesture()
