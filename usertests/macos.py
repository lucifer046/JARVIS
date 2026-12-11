"""macOS check (v1.45, platforms P3 parts 1-3; plan 03-macos.md §8): for a tester on a real Mac.

  python usertests/macos.py --report          read only: every check that needs no answer from you, written to
                                              macos-report.txt (send that file back). Nothing on the Mac changes.
  python usertests/macos.py --live            the steps that DO something (type in TextEdit, move a window,
                                              volume, brightness …), one at a time: each asks first, then checks
                                              itself or asks what you saw, then puts things back. Adds to the report.
  python usertests/macos.py --live --step 8   only one live step (see --list)
  python usertests/macos.py --list            the live steps

What the report holds: the macOS version and chip, each check's PASS / FAIL / SKIP, the error text of a failure
and timings. Never a window title, app list, Wi-Fi or device name, picture or anything typed. Uses a throw-away
Jarvis folder; Jarvis itself doesn't need to run. Wi-Fi off, Bluetooth off and the screen lock are separate steps
that say what they do and ask twice; nothing here sleeps, restarts or shuts the Mac down.
Run it from Terminal: macOS asks Terminal for the Accessibility and Screen Recording permissions (until the Jarvis
app exists, part 5, the permissions belong to the program that started Python).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import os  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402

from usertests.harness import temp_home  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REPORT = Path.cwd() / "macos-report.txt"
LINES: list[str] = []  # what goes into the report, in order


# ---------- the report's lines ----------

def note(result: str, part: str, name: str, detail: str = "", ms: float | None = None) -> None:
    """One line of the report (and of the screen): PASS | FAIL | SKIP | INFO, the part, the check, its detail."""
    line = f"{result:<5} part {part}  {name}" + (f": {detail}" if detail else "") + (f"  ({ms:.0f} ms)" if ms else "")
    LINES.append(line)
    print(line)


def check(part: str, name: str, test) -> object:
    """Run one read-only check: test() returns a short detail (PASS), or raises (FAIL with the error's text; an
    Unavailable is a SKIP: something the Mac lacks or a permission not given). Returns what test() returned."""
    from jarvis.hands import tools

    began = time.perf_counter()
    try:
        detail = test()
    except tools.Unavailable as error:
        note("SKIP", part, name, str(error)[:200], (time.perf_counter() - began) * 1000)
        return None
    except Exception as error:  # a check that breaks is a finding, never the end of the report
        note("FAIL", part, name, f"{type(error).__name__}: {str(error)[:200]}", (time.perf_counter() - began) * 1000)
        return None
    note("PASS", part, name, str(detail if detail is not None else ""), (time.perf_counter() - began) * 1000)
    return detail


def header() -> None:
    """The first lines: when, which macOS and chip, which Python and which version of Jarvis's code."""
    import platform as python_platform

    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                            check=False).stdout.strip() or "?"
    LINES.extend([f"Jarvis macOS report, {time.strftime('%Y-%m-%d %H:%M')}",
                  f"macOS {python_platform.mac_ver()[0] or '?'}, {os.uname().machine}, Python "
                  f"{sys.version.split()[0]}, code {commit}", ""])
    print("\n".join(LINES))


def write_report() -> None:
    """Add this run's lines to macos-report.txt (a --report and a --live run go into the same file)."""
    with REPORT.open("a", encoding="utf-8") as out:
        out.write("\n".join(LINES) + "\n\n")
    print(f"\nWritten to {REPORT}. Read it, then send it back (it holds no names, titles or pictures).")


# ---------- the read-only report ----------

def report() -> None:
    """Every check that changes nothing, part by part."""
    from jarvis.audio import devices
    from jarvis.core import config, paths, platform
    from jarvis.hands import desktop, keymouse, media, system
    from jarvis.tts import engine

    # part 1: the Mac's places, tools, keys
    check("1", "system", lambda: f"{platform.system()}, {platform.distro()}, macOS {platform.mac_version()}")
    check("1", "socket folder", lambda: _short_socket(paths.runtime_dir()))
    check("1", "Chrome folder", lambda: "found" if paths.browser_dir().exists() else "not found (Chrome not used yet)")
    check("1", "tools", lambda: ", ".join(f"{name} {'yes' if where else 'MISSING'}"
                                          for name, where in platform.tools().items()))
    check("1", "Keychain lookup", lambda: f"answered ({'a key' if config._from_keyring('JARVIS_NONE') else 'none'})")
    check("1", "app shortcut key", lambda: _expect(keymouse.primary(), "cmd"))
    check("1", "voice model", lambda: "{} ({})".format(*engine.pick(engine.machine())))
    check("1", "browser bridge program", _bridge)
    # part 2: windows, the screen, the pointer
    check("2", "desktop backend", lambda: _expect(desktop.name(), "macos"))
    allowed = check("2", "permissions", _permissions) or ""
    check("2", "windows", lambda: f"{len(desktop.windows())} shown, front app known: {desktop.active() is not None}")
    check("2", "window titles readable", lambda: _titles(desktop))
    check("2", "screens", lambda: _screens(desktop))
    check("2", "pointer", lambda: f"at a position: {desktop.cursor_pos() is not None}")
    check("2", "screen locked", lambda: _expect(desktop.locked(), False))
    if "screen_recording yes" in allowed:
        check("2", "picture of an area (PPM)", lambda: _picture(desktop))
    else:
        note("SKIP", "2", "pictures", "Screen Recording isn't allowed for Terminal")
    check("2", "key names", lambda: _expect(keymouse.parse_keys("command+option+f"), (["logo", "alt"], "f")))
    # part 3: the system (read only: levels, states and numbers, no names)
    check("3", "volume", lambda: "output {}%, muted {}".format(*media.audio()))
    check("3", "microphone level", lambda: "{}%, muted {}".format(*media.audio(media.MIC)))
    check("3", "players", lambda: f"{len(media.players()) - 1} of Music/Spotify running, media keys always")
    check("3", "what's playing", lambda: "answered" if media.now_playing() else "empty")
    check("3", "brightness", lambda: f"{media.brightness()}%")
    check("3", "who has the microphone", lambda: media.mic_user() or "nobody")
    check("3", "Wi-Fi", lambda: _wifi(system))
    check("3", "Bluetooth", lambda: f"on {system.bluetooth_on()}, {len(system.bluetooth_devices())} connected")
    check("3", "battery", lambda: system.info("battery"))
    check("3", "memory", lambda: system.info("memory"))
    check("3", "uptime", lambda: system.info("uptime"))
    check("3", "CPU", lambda: system.info("cpu"))
    check("3", "top program", lambda: "answered" if system.info("top_cpu").endswith("%.") else "odd answer")
    check("3", "phone's numbers", lambda: ", ".join(f"{k} {v}" for k, v in system.numbers().items()))
    check("3", "CPU temperature (unavailable on a Mac)", lambda: _unavailable(lambda: system.info("cpu_temp")))
    check("3", "sound devices", lambda: _devices(devices))


def _expect(found, wanted):
    """The value when it is the one wanted; AssertionError (a FAIL) naming both when it isn't."""
    if found != wanted:
        raise AssertionError(f"got {found!r}, wanted {wanted!r}")
    return found


def _short_socket(folder: Path) -> str:
    """The socket folder must leave room for a socket's name (a Mac allows 104 characters for the whole path)."""
    length = len(str(folder / "jarvis.sock"))
    if length >= 104:
        raise AssertionError(f"the socket path is {length} characters, more than a Mac allows")
    return f"{length} characters, room enough"


def _bridge() -> str:
    """Download the pinned browser bridge, check its checksum, take this Mac's program and start it once: macOS may
    stop a downloaded program that isn't signed (it is killed at once). Only into a temporary folder."""
    import platform as python_platform

    arch = setup.OBU_ARCH.get(python_platform.machine())
    if not arch:
        raise AssertionError(f"no program for a {python_platform.machine()} processor")
    with tempfile.TemporaryDirectory(prefix="jarvis-bridge-") as folder:
        program = Path(folder) / "open-browser-use"
        setup.download_obu(program, arch)
        done = subprocess.run([str(program), "--help"], stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
                              check=False)
    if done.returncode < 0:
        raise AssertionError(f"macOS stopped it (signal {-done.returncode}): it needs signing")
    return f"darwin-{arch} downloaded, checked and started (exit code {done.returncode})"


def _permissions() -> str:
    """Which window permissions Terminal has."""
    from jarvis.hands import macos

    return ", ".join(f"{name} {'yes' if given else 'no'}" for name, given in macos.permissions().items())


def _titles(desktop) -> str:
    """How many windows show a title (none at all = Screen Recording isn't working)."""
    found = desktop.windows()
    titled = sum(1 for window in found if window.title)
    return f"{titled} of {len(found)} have a title"


def _screens(desktop) -> str:
    """Each screen's size and scale, and that its usable area lies inside it."""
    found = desktop.monitors()
    for screen in found:
        x, y, w, h = screen["visible"]
        if not (screen["x"] <= x and screen["y"] <= y and w <= screen["width"] and h <= screen["height"]):
            raise AssertionError(f"usable area {screen['visible']} outside its screen")
    return "; ".join(f"{s['width']}x{s['height']} at {s['scale']:g}x, {s['refresh']:g} Hz" for s in found)


def _picture(desktop) -> str:
    """A 200x100 picture of the top-left corner, as a PPM (what screen reading uses); checked, then deleted."""
    with tempfile.TemporaryDirectory(prefix="jarvis-shot-") as folder:
        file = Path(folder) / "corner.ppm"
        desktop.screenshot((0, 0, 200, 100), file, 1.0)
        head = file.read_bytes()[:20].split(b"\n")
        if head[0] != b"P6" or head[1] != b"200 100":
            raise AssertionError(f"not a 200x100 PPM: {head[:2]}")
    return "200x100 PPM written and read"


def _wifi(system) -> str:
    """Wi-Fi's state in words without the network's name."""
    if not system.wifi_on():
        return "off"
    if system.wifi_network():
        return "on, connected, name readable"
    return "on, " + ("connected, name hidden" if "Location" in system.info("wifi") else "not connected")


def _unavailable(ask) -> str:
    """PASS when asking says unavailable (what a Mac should answer); a FAIL when it answers anything."""
    from jarvis.hands import tools

    try:
        found = ask()
    except tools.Unavailable as error:
        return f"says: {error}"
    raise AssertionError(f"answered {found!r}")


def _devices(devices) -> str:
    """Output and input, as kinds (never their names)."""
    output, source = devices.defaults()
    return f"output {devices.output_kind(output)}, microphone bluetooth {devices.is_bluetooth(source)}"


# ---------- the live steps ----------
# Each step returns what it checked itself ("" when there was nothing to check), or raises; then the tester is
# asked whether they saw what the step says. Everything a step changes is put back before it ends.

def ask(question: str) -> str:
    """y, n or q from the tester (Enter = n)."""
    answer = input(f"  {question} [y/N/q] ").strip().lower()[:1]
    if answer == "q":
        raise KeyboardInterrupt
    return "y" if answer == "y" else "n"


def osa(script: str) -> str:
    """One line of AppleScript (TextEdit is used as a safe place to type)."""
    return subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=15,
                          check=True).stdout.strip()


def text_edit() -> None:
    """A new, empty TextEdit document in front."""
    osa('tell application "TextEdit" to make new document')
    osa('tell application "TextEdit" to activate')
    time.sleep(1)


def text_edit_close() -> None:
    """Close the test document without saving."""
    subprocess.run(["osascript", "-e", 'tell application "TextEdit" to close front document saving no'],
                   capture_output=True, timeout=15, check=False)


def step_clipboard():
    """Copy a line and read it back; your clipboard is put back."""
    from jarvis.hands import keymouse

    before = keymouse.clipboard()
    keymouse.copy("Jarvis clipboard test ✓")
    found = keymouse.clipboard()
    keymouse.copy(before)
    return _expect(found, "Jarvis clipboard test ✓") and "copied and read back"


def step_typing():
    """In a new TextEdit document, paste a line of English, Hindi and an emoji (as "type this" does), then Cmd+A and
    type an x over it key by key."""
    from jarvis.hands import keymouse

    text_edit()
    try:
        said = keymouse.type_text("Hello from Jarvis: नमस्ते 👋 1+1=2")  # pasted with Cmd+V, your clipboard put back
        time.sleep(1)
        _expect(osa('tell application "TextEdit" to text of front document'), "Hello from Jarvis: नमस्ते 👋 1+1=2")
        keymouse.press_keys("cmd+a")
        keymouse._send_text("x")  # typed as a key event (terminals get this way)
        time.sleep(0.5)
        _expect(osa('tell application "TextEdit" to text of front document'), "x")
        return f"{said} Cmd+A and a typed x worked"
    finally:
        text_edit_close()


def step_windows():
    """TextEdit's window: found in front, maximized and back, moved, minimised and brought back."""
    from jarvis.hands import desktop

    text_edit()
    try:
        window = desktop.active()
        if window is None or "textedit" not in window.app.lower():
            raise AssertionError("TextEdit isn't the front window")
        desktop.window_state(window, "maximize")
        time.sleep(1)
        big = desktop.find(window.address)
        if not desktop.state_of(big, "maximize"):
            raise AssertionError(f"not maximized: {big.box}")
        desktop.window_state(big, "maximize")  # back
        time.sleep(1)
        desktop.place(desktop.find(window.address), (120, 120, 640, 420))
        time.sleep(1)
        moved = desktop.find(window.address)
        if abs(moved.box[0] - 120) > 4 or abs(moved.box[2] - 640) > 4:
            raise AssertionError(f"not where it was put: {moved.box}")
        desktop.move_to_workspace(moved, "special:minimized")
        time.sleep(1.5)
        if window.address in {shown.address for shown in desktop.windows()}:
            raise AssertionError("still on screen after minimising")
        desktop.focus(desktop.find(window.address))
        time.sleep(1.5)
        if desktop.active() is None or desktop.active().address != window.address:
            raise AssertionError("not back in front after focusing")
        return "maximized, restored, moved, minimised, brought back"
    finally:
        text_edit_close()


def step_pointer():
    """The pointer moves to the middle of the main screen (gliding), then back where it was."""
    from jarvis.hands import desktop, keymouse

    start = desktop.cursor_pos()
    screen = desktop.monitors()[0]
    middle = (screen["x"] + screen["width"] // 2, screen["y"] + screen["height"] // 2)
    keymouse.glide(*middle)
    time.sleep(0.3)
    there = desktop.cursor_pos()
    if start:
        desktop.move_cursor(*start)
    if not there or abs(there[0] - middle[0]) > 3 or abs(there[1] - middle[1]) > 3:
        raise AssertionError(f"pointer at {there}, wanted {middle}")
    return "moved to the middle and back"


def step_picture():
    """A picture of TextEdit's window alone opens in Preview (look at it, then close Preview)."""
    from jarvis.hands import desktop

    text_edit()
    file = Path(tempfile.gettempdir()) / "jarvis-window-test.png"
    try:
        window = desktop.active()
        desktop.screenshot_window(window.ident, file, None, "png")
        subprocess.run(["open", "-a", "Preview", str(file)], check=False)
        return "written; opened in Preview"
    finally:
        text_edit_close()


def step_volume():
    """The volume goes up 10, mutes and unmutes, then goes back to what it was."""
    from jarvis.hands import media

    level, muted = media.audio()
    try:
        raised = media.set_volume("+10")
        _expect(media.audio()[0], raised)
        media.set_mute(True)
        _expect(media.audio()[1], True)
        media.set_mute(False)
        return f"{level}% -> {raised}% -> muted -> back"
    finally:
        media.set_volume(level)
        media.set_mute(muted)


def step_brightness():
    """The screen dims by 20 for two seconds, then comes back."""
    from jarvis.hands import media

    before = media.brightness()
    try:
        media.set_brightness("-20")
        time.sleep(2)
        return f"{before}% -> {media.brightness()}% -> back"
    finally:
        media.set_brightness(before)


def step_media_keys():
    """Start any music or a YouTube video first. Play/pause is pressed (it should pause), then again (it plays)."""
    from jarvis.hands import macos_media, media

    media.player_command("toggle", macos_media.KEYS)
    time.sleep(2)
    media.player_command("toggle", macos_media.KEYS)
    return ""


def step_workspace():
    """Switches to desktop 2 and back to 1 (needs two desktops and Mission Control's "Switch to Desktop" keys on)."""
    from jarvis.hands import desktop

    desktop.go_to_workspace("2")
    time.sleep(2)
    desktop.go_to_workspace("1")
    return ""


def step_no_lock():
    """No-lock mode starts caffeinate for a minute, then ends it again."""
    from jarvis.hands import system

    system.set_no_lock(True, 1 / 60)
    running = subprocess.run(["pgrep", "-f", "caffeinate -d -i -t"], capture_output=True, check=False).returncode == 0
    system.set_no_lock(False)
    time.sleep(0.5)
    gone = subprocess.run(["pgrep", "-f", "caffeinate -d -i -t"], capture_output=True, check=False).returncode != 0
    if not (running and gone):
        raise AssertionError(f"caffeinate running {running}, ended {gone}")
    return "caffeinate started and ended"


def step_wifi():
    """Wi-Fi goes OFF for five seconds and comes back on (you are offline meanwhile)."""
    from jarvis.hands import system

    system.set_wifi(False)
    time.sleep(5)
    off = not system.wifi_on()
    system.set_wifi(True)
    return f"off {off}, on again {system.wifi_on()}"


def step_bluetooth():
    """Bluetooth goes OFF for five seconds (a Bluetooth keyboard or mouse stops meanwhile) and comes back on."""
    from jarvis.hands import system

    system.set_bluetooth(False)
    time.sleep(5)
    off = not system.bluetooth_on()
    system.set_bluetooth(True)
    return f"off {off}, on again {system.bluetooth_on()}"


def step_lock():
    """The screen LOCKS (Ctrl+Cmd+Q): unlock it with your password, then answer."""
    from jarvis.hands import system

    return system.power("lock")


# (step, what you should see, needs a second yes: it disconnects or locks)
STEPS = [(step_clipboard, "", False), (step_typing, "the line appeared in TextEdit, then became a single x", False),
         (step_windows, "TextEdit filled the screen, came back, moved, went to the Dock and came back", False),
         (step_pointer, "the pointer glided to the middle and jumped back", False),
         (step_picture, "Preview shows TextEdit's window, and nothing on top of it", False),
         (step_volume, "the volume went up, muted, came back", False),
         (step_brightness, "the screen dimmed for two seconds", False),
         (step_media_keys, "your music or video paused, then played again", False),
         (step_workspace, "the screen slid to desktop 2 and back", False),
         (step_no_lock, "", False), (step_wifi, "the Wi-Fi icon went off and came back", True),
         (step_bluetooth, "the Bluetooth icon went off and came back", True),
         (step_lock, "the screen locked", True)]


def live(only: int | None) -> None:
    """Run the live steps (or one), asking before each, recording what it checked and what the tester saw."""
    for number, (step, seen, careful) in enumerate(STEPS, 1):
        if only and number != only:
            continue
        print(f"\nStep {number}: {step.__doc__}")
        if ask("Run it?") == "n" or (careful and ask("Sure? It really does this.") == "n"):
            note("SKIP", "live", f"step {number} {step.__name__}", "not run")
            continue
        began = time.perf_counter()
        try:
            checked = step()
        except Exception as error:  # a step that breaks is a finding; the next one still runs
            note("FAIL", "live", f"step {number} {step.__name__}", f"{type(error).__name__}: {str(error)[:200]}",
                 (time.perf_counter() - began) * 1000)
            continue
        ms = (time.perf_counter() - began) * 1000
        if seen and ask(f"Did you see this: {seen}?") == "n":
            note("FAIL", "live", f"step {number} {step.__name__}", f"checked: {checked or '-'}; you didn't see it", ms)
        else:
            note("PASS", "live", f"step {number} {step.__name__}", checked or "you saw it", ms)


def main() -> None:
    """Parse the options, refuse anything that isn't a Mac, and run the report and/or the live steps."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--report", action="store_true", help="the read-only checks (the default)")
    parser.add_argument("--live", action="store_true", help="the steps that do something, each asked first")
    parser.add_argument("--step", type=int, help="only this live step")
    parser.add_argument("--list", action="store_true", help="list the live steps")
    options = parser.parse_args()
    if options.list:
        for number, (step, _seen, careful) in enumerate(STEPS, 1):
            print(f"{number:>2}. {step.__doc__}{'  (asks twice)' if careful else ''}")
        return
    if sys.platform != "darwin":
        sys.exit("This check is for a Mac (it tests Jarvis's macOS parts on the real thing).")
    from jarvis.core import config, paths

    with temp_home():
        paths.ensure()
        config.write_default_file()
        header()
        try:
            if options.report or not options.live:
                report()
            if options.live:
                live(options.step)
        except KeyboardInterrupt:
            note("INFO", "live", "stopped", "you stopped the run")
        finally:
            write_report()


if __name__ == "__main__":
    main()
