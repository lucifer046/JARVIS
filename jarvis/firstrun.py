"""`jarvis doctor` and `jarvis first-run` (v1.29, D240): is this computer ready for Jarvis, and the first setup.

    python run.py doctor        every check, each with its fix; exit code 1 when one failed
    python run.py first-run     the wizard after install.sh, few questions (D252): doctor, Claude (only if it isn't
                                ready), the hearing keys, the microphone, your name (only if your account has none),
                                then Jarvis starts. Voice and safety level keep their defaults (changed in Settings)
    python run.py first-run --full   every step with its question: also your words, the voice and the safety level;
                                each step can be skipped or done again

Split out of cli.py (its size limit); cli.py runs these. The wizard's questions go through `ask` and `secret`
(input and getpass), so tests answer them; nothing in it changes the machine except what each step says.
"""

import getpass
import json
import os
import pwd
import shutil
import subprocess
import sys
import time
from pathlib import Path

from jarvis import __version__
from jarvis.core import config, log, paths, platform

OK, WARN, BAD = "ok  ", "warn", "FAIL"
ROOT = Path(__file__).resolve().parents[1]  # the project folder (code only): ui/web/dist is checked here
MIN_FREE_GB = 2  # under this, models, backups and the cache may not fit
HEARING_KEYS = ("ASSEMBLYAI_API_KEY", "GROQ_API_KEY")
# F331: where the desktop portal reads which program shows file pickers (yours first, then the system's)
PORTAL_CONFIGS = (Path.home() / ".config" / "xdg-desktop-portal", Path("/usr/share/xdg-desktop-portal"))
PORTALS = Path("/usr/share/xdg-desktop-portal/portals")  # one <name>.portal file per installed backend


# ---------- doctor ----------

def _default_profile_check(add, profiles) -> None:
    """F391 (12-12, a Mac): the profile Jarvis uses when you name none must have Open Browser Use, or every web
    request fails there. Says which profiles have it (F390 uses one of them instead, saying so)."""
    chosen = profiles.default()
    if chosen is None:
        return  # no Chrome profiles at all: the lines above already say browser control is unavailable
    having = [p.name for p in profiles.every() if p.browser == "chrome" and p.obu]
    detail = "yes" if chosen.obu else (f"{chosen.name} doesn't have it; " + (
        f"these do: {', '.join(having)}" if having else "install it from the Chrome Web Store"))
    add(chosen.obu, f"Open Browser Use in your default profile ({chosen.name})", detail, WARN)


def _low_power_check(add) -> None:
    """F400 (12-12, a Mac): with Low Power Mode on, speech came 3-8 s late with pauses between sentences, and the
    event loop froze for up to 14 s. `pmset -g` says "lowpowermode 1" while it is on."""
    from jarvis.hands import tools

    try:
        settings = tools.read(["pmset", "-g"], timeout=5)  # through tools: the tests' guard sees it
    except (tools.Unavailable, RuntimeError, OSError):
        return
    on = any(line.split() == ["lowpowermode", "1"] for line in settings.splitlines())
    add(not on, "Low Power Mode", "on: speech will be slow and pause between sentences; turn it off in System "
        "Settings > Battery, or set voice steps to 4 in Settings" if on else "off", WARN)


def doctor_checks() -> list[tuple[str, str, str]]:
    """Every check as (status, what, detail). Used by `doctor`, the first-run wizard and the usertest."""
    checks = []
    info = platform.detect()

    def add(good: bool, what: str, detail: str, bad: str = BAD) -> None:
        """Record one check as ok, or as `bad` (FAIL by default, or WARN) when `good` is false."""
        checks.append((OK if good else bad, what, detail))

    mac = info["system"] == "macos"  # P3: a Mac has no Wayland, Hyprland, PipeWire, session bus or /dev/uinput
    add(info["os"] == "Linux" or mac, "system kind", f"{info['os']} {info['kernel']}")
    add(sys.version_info >= (3, 13), "Python 3.13+", info["python"])
    add(sys.prefix != sys.base_prefix, "running inside the project venv", sys.prefix, WARN)
    if not mac:
        add(info["wayland"], "Wayland session", info["desktop"], WARN)
        add(info["hyprland"], "Hyprland", "running" if info["hyprland"] else "not found", WARN)
    # P0 (D301): what Jarvis runs on, and which desktop backend it uses for windows and the screen
    add(bool(info["distro"]), "system", f"{info['system']} ({info['distro'] or 'unknown distribution'})"
        + (", Omarchy" if info["omarchy"] else ""), WARN)
    from jarvis.hands import desktop  # late: doctor's other checks don't need the hands

    add(desktop.name() != "none" and desktop.available(), "desktop backend",
        f"{desktop.name()} (session: {info['session']})", WARN)
    if not mac:
        add(info["pipewire"], "PipeWire", "socket found" if info["pipewire"] else "socket not found", WARN)

    home = paths.home()
    private = home.exists() and (home.stat().st_mode & 0o077) == 0
    add(private, "data folder is private (0700)", str(home))
    missing = [name for name in paths.FOLDERS if not paths.folder(name).is_dir()]
    add(not missing, "data sub-folders", "all present" if not missing else f"missing: {', '.join(missing)}")
    add(paths.config_file().exists(), "config.toml", str(paths.config_file()))
    add(config.secrets_file_is_private(), "secrets.env is 0600 (or absent)", str(paths.secrets_file()))
    try:
        config.load()
        add(True, "config.toml parses", "ok")
    except Exception as error:  # a broken file should be reported, not crash doctor
        add(False, "config.toml parses", str(error))

    for name, where in platform.tools().items():
        step, fix = platform.wanted()[name][0], platform.install_hint(name)
        add(where is not None, f"tool {name}", where or f"missing (needed from {step}): {fix}", WARN)
    if not mac:  # D305: on a Mac the Jarvis app shows notifications
        _notification_check(add)
    else:
        _low_power_check(add)
    from jarvis.browser import obu  # v1.20: browser control needs Open Browser Use (setup.py installs it)

    try:
        add(True, "Open Browser Use (browser control)", obu.binary())
    except obu.Unavailable as error:
        add(False, "Open Browser Use (browser control)", str(error), WARN)
    problem = obu.link_problem()  # F363: a link to a missing program blocks every profile
    add(not problem, "Chrome linked to Open Browser Use", problem or "yes", WARN)
    from jarvis.browser import profiles  # F95: OBU's WebMCP scripts load into every page unless switched off

    _default_profile_check(add, profiles)

    for profile in [p for p in profiles.every() if p.obu]:
        off = profiles.webmcp_off(profile)
        add(off, f"OBU page scripts off ({profile.name})",
            "off" if off else "on: Open Browser Use runs code in every tab you open (see browser.md, F95)", WARN)
    # F119 (D155): Chrome's debugger bar flashes on every Jarvis page command unless this switch is set; with it,
    # Chrome warns for no extension at all, so the ones that can use the debugger are listed for the owner
    silenced = profiles.debugger_silenced()
    users = sorted({name for p in profiles.every() if p.browser == "chrome"
                    for name in profiles.debugger_extensions(p)})
    add(silenced, "Chrome debugger bar hidden",
        f"on; extensions that can use the debugger: {', '.join(users) or 'none'}" if silenced
        else "off: quit Chrome, and Jarvis starts it with the switch the next time it opens Chrome (F119)"
        if platform.system() == "macos"
        else f"off: add {profiles.SILENT_FLAG} to ~/.config/chrome-flags.conf and restart Chrome (F119)", WARN)
    from jarvis.browser import share  # v1.21: the screen-share picker helper

    picker = share.picker_status()  # "you-pick" on a Mac: nothing to set up there (P3 part 4)
    add(picker in ("installed", "you-pick"), "screen-share picker helper",
        {"installed": "set", "you-pick": "not needed on a Mac: you choose in Chrome's dialog"}.get(
            picker, "not set: `python run.py share setup` (you'd pick by hand)"), WARN)
    from jarvis.tts import engine  # D237: Supertonic or Phonon, whichever setup.py installed for this computer

    voice = engine.current()
    if voice is None:
        add(False, "voice model", "no voice library installed: run python setup.py", WARN)
    else:
        module = engine.module(voice)
        ready = module.model_ready(module.model_dir())
        add(ready, "voice model", f"{voice} (setting voice.engine = {engine.saved()})" if ready
            else f"{voice}: model not downloaded yet (python setup.py)", WARN)
    mouse = platform.uinput_writable() or mac  # a Mac's clicks are Quartz events (the Accessibility permission)
    add(mouse, "mouse control (/dev/uinput)" if not mac else "mouse control",
        "can write" if mouse else "no permission: clicks and scrolling unavailable (run install.sh, then log out "
        "and in)", WARN)
    ship_checks(add)  # v1.29: the brain, the ears, the mic, the web UI, the service, space, memory, updates
    return checks


def cmd_doctor() -> int:
    """Print every doctor check and a summary. Exit code 1 if any check failed."""
    checks = doctor_checks()
    print(f"jarvis {__version__} doctor — data folder {paths.home()}\n")
    for status, what, detail in checks:
        print(f"  [{status}] {what:<34} {detail}")
    failed = sum(status == BAD for status, _, _ in checks)
    warned = sum(status == WARN for status, _, _ in checks)
    print(f"\n{len(checks)} checks: {failed} failed, {warned} warnings")
    # v1.40 (D272): how to update and how to remove Jarvis, always shown (doctor only prints them, never runs them)
    print("\n  Update:     jarvis update       (or Check for updates, then Install, in the web UI or the bar panel)")
    print(f"  Uninstall:  jarvis uninstall    (you type \"uninstall jarvis\" and your password; keeps {paths.home()})")
    log.get("cli").info("doctor: %d failed, %d warnings", failed, warned)  # the name the log has always had
    return 1 if failed else 0


def _notification_check(add) -> None:
    """F29: without a notification service (mako, dunst, swaync …) timers can only be spoken (Linux)."""
    try:
        names = subprocess.run(["busctl", "--user", "--no-pager", "--no-legend", "list"], capture_output=True,
                               text=True, timeout=5, check=False).stdout
        add("org.freedesktop.Notifications" in names, "desktop notifications",
            "a notification service is running" if "org.freedesktop.Notifications" in names
            else "no notification service: timers are only spoken (start mako, dunst or swaync)", WARN)
    except (OSError, subprocess.TimeoutExpired):
        add(False, "desktop notifications", "couldn't ask the session bus (busctl missing)", WARN)


def ship_checks(add) -> None:
    """The checks a fresh install needs (v1.29): the brain, the ears, a microphone, the web UI, the service, free
    space, the memory model and the updates. `add(good, what, detail, bad)` is doctor_checks' recorder."""
    # 1. the brain: Claude Code, signed in (Jarvis runs `claude -p` with your own plan, D181)
    claude, signed_in = shutil.which("claude"), claude_signed_in()
    add(bool(claude and signed_in), "Claude (the brain)", "installed and signed in" if claude and signed_in
        else "signed out: run  claude  once and sign in" if claude
        else "not installed: npm install -g @anthropic-ai/claude-code, then run  claude  and sign in")
    # 2. the ears: at least one of the two speech engines' keys (both is best: D132's two ears)
    keys = [name for name in HEARING_KEYS if config.secret(name)]
    if len(keys) == len(HEARING_KEYS):
        add(True, "hearing keys", "both set")
    else:  # one key still hears (one ear: a warning); none can't hear at all (a failure)
        add(False, "hearing keys", f"only {keys[0]}: the other ear is off (jarvis first-run)" if keys
            else "none: Jarvis can't hear you (jarvis first-run asks for them)", WARN if keys else BAD)
    # 3. a microphone PipeWire offers
    mics = microphones()
    add(bool(mics), "microphone", mics[0] if mics else "no input device found (plug one in, or check PipeWire)")
    # 3b. F331: the program that shows file pickers (Chrome's "Load unpacked" uses it)
    good, detail = file_picker()
    add(good, "file picker", detail, WARN)
    # 4. the web UI, built by setup.py (needs npm)
    built = (ROOT / "ui" / "web" / "dist" / "index.html").exists()
    add(built, "web UI built", "yes" if built else "not built: install npm, then python setup.py", WARN)
    # 5. the service: starts with your session, restarts after a crash (watchdog and memory limits, D59); on a Mac
    #    the Jarvis app does that job (D305)
    if platform.system() == "macos":
        from macos.launcher import build  # standard library only

        add(build.up_to_date(ROOT), "Jarvis app", "built, up to date" if build.up_to_date(ROOT)
            else "missing or older than this code: python setup.py --launcher", WARN)
        return _rest_of_ship_checks(add)
    unit = Path.home() / ".config" / "systemd" / "user" / "jarvis.service"
    state = _systemctl("is-active", "jarvis") if unit.exists() else "not installed"
    add(state == "active", "Jarvis service", state if unit.exists() else "not installed: python setup.py --service",
        WARN)
    _rest_of_ship_checks(add)


def _rest_of_ship_checks(add) -> None:
    """ship_checks' last three: free space, the memory model and updates (the same on every system)."""
    # 6. space for models, backups and the cache
    free = shutil.disk_usage(paths.home() if paths.home().exists() else Path.home()).free / 2**30
    add(free >= MIN_FREE_GB, "free disk space", f"{free:.0f} GB", WARN)
    # 7. the memory model (memory search works without it, less well)
    from jarvis.core import embed

    add(embed.model_ready(), "memory model", "ready" if embed.model_ready() else "missing: python setup.py", WARN)
    # 8. updates (D238): what the last fetch knows (doctor never waits for the network)
    from jarvis.actions import update

    found = update.check(fetch=False)
    detail = (found.get("why") or "") if not found.get("ok") else \
        f"version {found.get('new_version')} is ready: jarvis update" if found.get("behind") else \
        f"{found.get('version')}, up to date"
    add(found.get("ok") or "branch" in str(found.get("why")) or "commit" in str(found.get("why")),
        "updates", detail, WARN)  # a developer's checkout is fine; a broken check is a warning


def claude_signed_in() -> bool:
    """Is Claude Code signed in? Its login is a file on Linux; on a Mac it is a Keychain item instead (only its
    presence is asked for, never its contents)."""
    if (Path.home() / ".claude" / ".credentials.json").exists():
        return True
    if platform.system() != "macos":
        return False
    try:
        found = subprocess.run(["security", "find-generic-password", "-s", "Claude Code-credentials"],
                               capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):  # no keychain tool answering: not known to be signed in
        return False
    return found.returncode == 0


def file_picker() -> tuple[bool, str]:
    """F331: can the desktop show a file picker? (good, detail with the fix). Read only.
    On another computer the portal config still named a file manager that had been removed (FileChooser=folio),
    so Chrome's "Load unpacked" dialog never opened. The portal uses the first config file it finds, yours first;
    the first backend it names must be installed. The GNOME picker also refuses to work while GDK_BACKEND is set."""
    desktop = (os.environ.get("XDG_CURRENT_DESKTOP") or "").split(":")[0].lower()
    names = [f"{desktop}-portals.conf", "portals.conf"] if desktop else ["portals.conf"]
    found = next((folder / name for folder in PORTAL_CONFIGS for name in names if (folder / name).is_file()), None)
    if found is None:
        return True, "no portal settings (the desktop's default is used)"
    # 1. the backends named for file pickers ([preferred] FileChooser=…, or default=…), in order
    lines = dict(line.split("=", 1) for line in found.read_text().splitlines() if "=" in line)
    named = lines.get("org.freedesktop.impl.portal.FileChooser", lines.get("default", ""))
    backends = [b.strip() for b in named.split(";") if b.strip() and b.strip() not in ("*", "none")]
    if not backends:
        return True, f"the default ({found})"
    first = backends[0]
    # 2. the first one must be installed
    if not (PORTALS / f"{first}.portal").is_file():
        return False, (f"{found} names '{first}', which isn't installed: change that line to "
                       f"org.freedesktop.impl.portal.FileChooser=gtk, then: systemctl --user restart "
                       f"xdg-desktop-portal")
    # 3. the GNOME picker shows no dialogs while GDK_BACKEND is set (Omarchy sets it for every program)
    if first == "gnome" and os.environ.get("GDK_BACKEND"):
        return False, ("the GNOME picker won't open while GDK_BACKEND is set: add UnsetEnvironment=GDK_BACKEND "
                       "under [Service] in ~/.config/systemd/user/xdg-desktop-portal-gnome.service.d/override.conf")
    return True, first


def microphones() -> list[str]:
    """The names of the input devices PipeWire offers (the default first); [] when there are none or no sound
    library."""
    try:
        import sounddevice

        devices = sounddevice.query_devices()
        default = sounddevice.default.device[0]
    except Exception:  # no PortAudio, no PipeWire: the check says "none"
        return []
    found = [d["name"] for i, d in enumerate(devices) if d.get("max_input_channels", 0) > 0 and i == default]
    return found + [d["name"] for i, d in enumerate(devices) if d.get("max_input_channels", 0) > 0 and i != default]


def _systemctl(*args: str) -> str:
    """One `systemctl --user` query's answer ("" when systemctl isn't there)."""
    try:
        return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=10,
                              check=False).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


# ---------- the first-run wizard ----------

# D252: the wizard asks only what Jarvis can't work without or can't find out itself (about 4 questions instead of
# about 17). Everything else keeps a sensible default, said in one line, and is changed in Settings or with --full
STEPS = ("doctor", "claude", "keys", "microphone", "name", "defaults", "start")
FULL_STEPS = ("doctor", "claude", "keys", "microphone", "you", "voice", "safety", "start")
TITLES = {"doctor": "Checking this computer", "claude": "Claude, Jarvis's brain",
          "keys": "Hearing: the two speech services' keys", "microphone": "Your microphone",
          "name": "Your name", "defaults": "Voice and safety level",
          "you": "Your name and the words Jarvis must hear right", "voice": "Jarvis's voice",
          "safety": "How often Jarvis asks first", "start": "Starting Jarvis"}
KEY_HELP = {"ASSEMBLYAI_API_KEY": "AssemblyAI (live captions; free key at assemblyai.com/dashboard)",
            "GROQ_API_KEY": "Groq (Hindi and Hinglish; free key at console.groq.com/keys)"}
LEVELS = {"ask": "asks before every change", "task": "asks only for risky steps (the default)",
          "free": "says it first and does it; \"stop\" cancels"}
MIC_SECONDS = 4
SAMPLE = "Hello, I'm Jarvis. This is how I sound."


def done_file() -> Path:
    """~/.jarvis/data/first-run.json: step -> when it was done."""
    return paths.folder("data") / "first-run.json"


def load_done() -> dict:
    """The steps done before ({} when none, or the file can't be read)."""
    try:
        return dict(json.loads(done_file().read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return {}


def cmd_first_run(ask=input, secret=getpass.getpass, steps=None, full: bool = False) -> int:
    """Walk through the steps. `ask` / `secret` read an answer (input / getpass; tests give their own).
    The short wizard (D252) goes straight through and passes over steps done before; `full` asks before each step
    whether to do it (s skips, q stops) and offers done steps again."""
    steps = steps or (FULL_STEPS if full else STEPS)
    print(f"Jarvis {__version__}: first run. " + ("Enter goes on, s skips a step, q stops." if full else
          "Only a few questions; Enter keeps what is shown, Ctrl+C stops. (jarvis first-run --full asks about "
          "everything.)"))
    done = load_done()
    for number, step in enumerate(steps, 1):
        print(f"\n[{number}/{len(steps)}] {TITLES[step]}")
        if not full:
            # 1. short: no "Enter to start" before each step; a step done before is passed over (doctor and start
            #    always run: they only check and start)
            if step in done and step not in ("doctor", "start"):
                print("  done before (jarvis first-run --full to change it)")
                continue
        else:
            prompt = "  Done before: again? [y/N] " if step in done else "  Enter to start, s to skip: "
            answer = ask(prompt).strip().lower()
            if answer == "q":
                break
            if (step in done and answer != "y") or answer == "s":
                continue
        try:
            finished = WIZARD[step](ask, secret)
        except (KeyboardInterrupt, EOFError):
            print("\n  stopped")
            return 1
        if finished:
            done[step] = time.time()
            paths.write_text_atomic(done_file(), json.dumps(done, indent=1))
    if platform.system() == "macos":  # D305: no `jarvis` command and no Super key on a Mac (yet: part 6)
        print("\nThat's it. Talk with Cmd+Option+Z (again to send), or type in the web UI: the Jarvis menu's "
              "Open the web UI (or: uv run python run.py ui)")
    else:
        print("\nThat's it. Talk with Super+Z (again to send), or type in the web UI:  jarvis ui")
    return 0


def _doctor(ask, secret) -> bool:
    """The checks; only what needs you is printed, each with its fix."""
    checks = doctor_checks()
    for status, what, detail in checks:
        if status != OK:
            print(f"  [{status}] {what}: {detail}")
    failed = sum(status == BAD for status, _, _ in checks)
    print(f"  {len(checks)} checks: {failed} failed (the next steps fix most of them)" if failed
          else f"  {len(checks)} checks: nothing failed")
    return True


def _claude(ask, secret) -> bool:
    """Claude Code installed and signed in: Jarvis's brain uses your own plan (D181)."""
    while True:
        installed, signed_in = shutil.which("claude"), claude_signed_in()
        if installed and signed_in:
            print("  Claude Code is installed and signed in.")
            return True
        print("  Install Claude Code:  npm install -g @anthropic-ai/claude-code" if not installed
              else "  Open a terminal, run  claude  and sign in (your Claude plan pays for Jarvis's thinking).")
        if ask("  Enter when done, s to skip: ").strip().lower() == "s":
            return False


def _keys(ask, secret) -> bool:
    """The two hearing keys, typed hidden and saved to secrets.env (0600). Enter keeps a key that is set.
    F330: with no key at all Jarvis can't hear anything, so the step asks again until one is set or you skip
    on purpose (on another computer the wizard went on and every turn was "heard nothing")."""
    while True:
        for name in HEARING_KEYS:
            have = bool(config.secret(name))
            value = secret(f"  {KEY_HELP[name]}{' [set: Enter keeps it]' if have else ''}: ").strip()
            if value:
                try:
                    config.set_secret(name, value)
                    print("  saved")
                except ValueError as error:  # F342: a key with spaces or line breaks inside is refused
                    print(f"  not saved: {error}")
        if any(config.secret(name) for name in HEARING_KEYS):
            return True
        print("  Without at least one of these keys Jarvis can't hear you.")
        if ask("  Enter to type a key, s to skip (Jarvis will be deaf): ").strip().lower() == "s":
            return False


def _microphone(ask, secret) -> bool:
    """Four seconds of your voice: how loud, any clipping, and what the speech service heard."""
    import asyncio

    try:
        import numpy as np
        import sounddevice

        from jarvis.audio import capture
    except Exception as error:  # no sound library: say so
        print(f"  unavailable: {error}")
        return False
    ask(f"  Press Enter, then say a sentence ({MIC_SECONDS} seconds): ")
    try:
        audio = sounddevice.rec(MIC_SECONDS * capture.RATE, samplerate=capture.RATE, channels=1, dtype="int16")
        sounddevice.wait()
    except Exception as error:  # no device, busy device
        print(f"  the microphone didn't open: {error}")
        return False
    pcm = np.asarray(audio).reshape(-1).tobytes()
    health = capture.health(pcm)
    print(f"  loudness: peak {health['peak_db']} dB, {health['verdict']}")
    key = config.secret("GROQ_API_KEY")
    if key:
        from jarvis.stt import whisper

        try:
            heard = asyncio.run(whisper.transcribe(pcm, key, timeout=15))["text"]
            print(f"  heard: \"{heard}\"" if heard else "  heard nothing: speak closer, or raise the mic gain")
        except Exception as error:  # a refused key, no network
            print(f"  the speech service didn't answer ({type(error).__name__}): check the Groq key")
    return health["verdict"] == "ok"


def account_name() -> str:
    """The full name on your Linux account ("Rekha Verma"), or "" when it has none (only a login name)."""
    try:
        return pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0].strip()
    except (KeyError, OSError):
        return ""


def _name(ask, secret) -> bool:
    """D252: your name for greetings, taken from your account when it has one; asked only when it hasn't."""
    if config.get("user.name"):
        print(f"  Hello, {config.user_name()}.")
        return True
    if found := account_name():
        config.set_value("user.name", found)
        print(f"  Hello, {found} (from your account; change it in Settings).")
        return True
    name = ask(f"  Your name (Enter keeps \"{config.user_name()}\"): ").strip()
    if name:
        config.set_value("user.name", name)
    return True


def _defaults(ask, secret) -> bool:
    """D252: the voice and the safety level keep their defaults; one line says what they are and where to change
    them, instead of three or more questions a new user can't answer yet."""
    from jarvis.tts import engine

    model = engine.current()
    sound = ("Supertonic 3" if model == "supertonic" else "Phonon 31M") if model else "no voice model yet"
    print(f"  Voice: {config.get('voice.name')} ({sound}), speed {config.get('voice.speed')}. Safety level: "
          f"{config.get('safety.level')} ({LEVELS.get(str(config.get('safety.level')), '')}).")
    print("  Change them any time in the web UI's Settings, or with: jarvis first-run --full")
    return True


def _you(ask, secret) -> bool:
    """How Jarvis greets you, and names it must hear right (contacts, chats, apps: stt/repair.py's vocabulary)."""
    from jarvis.stt import repair

    name = ask(f"  Your name (Enter keeps \"{config.user_name()}\"): ").strip()
    if name:
        config.set_value("user.name", name)
    words = [w.strip() for w in ask("  Names Jarvis must hear right, with commas (Enter: none): ").split(",")]
    if any(words):
        repair.save_vocabulary(repair.vocabulary() + [w for w in words if w])
        print(f"  {len([w for w in words if w])} added")
    return True


def _voice(ask, secret) -> bool:
    """The voice model this computer got (D237) and why; hear voices, keep one, pick a speed."""
    from jarvis.tts import engine

    name = engine.current()
    if name is None:
        print("  unavailable: no voice model is installed (python setup.py)")
        return False
    why = engine.pick(engine.machine())[1]
    print(f"  This computer speaks with {'Supertonic 3' if name == 'supertonic' else 'Phonon 31M'} ({why}).")
    voice = None
    while True:
        slot = ask(f"  A voice to hear ({' '.join(engine.VOICES)}), Enter keeps {config.get('voice.name')}: ")
        slot = slot.strip().upper()
        if not slot:
            break
        if slot not in engine.VOICES:
            print("  not a voice: F1-F5 are female, M1-M5 male")
            continue
        try:
            import sounddevice

            voice = voice or engine.module(name).Voice(slot, int(config.get("voice.steps")), 1.0)
            voice.configure(name=slot)
            sounddevice.play(voice.synth(SAMPLE), voice.rate)
            sounddevice.wait()
        except Exception as error:  # no speakers, a broken model
            print(f"  couldn't play it: {error}")
        if ask(f"  Keep {slot}? [y/N] ").strip().lower() == "y":
            config.set_value("voice.name", slot)
            break
    speed = ask(f"  Speed 0.8-1.4 (Enter keeps {config.get('voice.speed')}): ").strip()
    try:
        if speed:
            config.set_value("voice.speed", max(0.8, min(1.4, float(speed))))
    except ValueError:
        print("  not a number: speed kept")
    return True


def _safety(ask, secret) -> bool:
    """ask, task or free (the safety level is only ever changed by you: here, Settings, or a control word)."""
    for level, words in LEVELS.items():
        print(f"  {level:<5} {words}")
    chosen = ask(f"  Level (Enter keeps {config.get('safety.level')}): ").strip().lower()
    if chosen in LEVELS:
        config.set_value("safety.level", chosen)
    elif chosen:
        print("  not a level: kept")
    return True


OPEN_APP = subprocess.run  # F397: opens the Jarvis app on a Mac; the test setup blocks it, so no test starts it


def _start(ask, secret) -> bool:
    """Start Jarvis as the service (and at every login); without one, say how to start it. On a Mac: open the
    Jarvis app, which starts Jarvis and starts itself at every login (D305)."""
    if platform.system() == "macos":
        from macos.launcher import build

        if not build.APP.exists():
            print("  The Jarvis app isn't built yet: python setup.py --launcher, then open it from ~/Applications.")
            return False
        OPEN_APP(["open", str(build.APP)], capture_output=True, timeout=30, check=False)
        print("  Jarvis is starting from its menu-bar icon, and starts with every login (switch that in its menu).")
        return True
    unit = Path.home() / ".config" / "systemd" / "user" / "jarvis.service"
    if not unit.exists():
        print("  No service installed here: start Jarvis with  jarvis  (or python run.py).")
        return False
    done = subprocess.run(["systemctl", "--user", "enable", "--now", "jarvis"], capture_output=True, text=True,
                          timeout=60, check=False)
    print("  Jarvis is running, and starts with every login." if done.returncode == 0
          else f"  couldn't start it: {done.stderr.strip()[:200]}")
    return done.returncode == 0


WIZARD = {"doctor": _doctor, "claude": _claude, "keys": _keys, "microphone": _microphone, "name": _name,
          "defaults": _defaults, "you": _you, "voice": _voice, "safety": _safety, "start": _start}
