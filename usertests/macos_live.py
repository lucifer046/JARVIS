"""The live steps of usertests/macos.py (v1.45, plan 03-macos.md §8): each DOES something on the Mac, so it is
run only from `python usertests/macos.py --live`, which asks before each one and writes the report.

Each step returns what it checked itself ("" when there was nothing to check), or raises; then the tester is asked
whether they saw what the step says. Everything a step changes is put back before it ends. Split from macos.py
(the report and the runner) when part 4's steps were added, to keep both files small.
"""

import subprocess
import tempfile
import time
from pathlib import Path


def expect(found, wanted):
    """The value when it is the one wanted; AssertionError (a FAIL) naming both when it isn't."""
    if found != wanted:
        raise AssertionError(f"got {found!r}, wanted {wanted!r}")
    return found


# ---------- helpers ----------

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
    return expect(found, "Jarvis clipboard test ✓") and "copied and read back"


def step_typing():
    """In a new TextEdit document, paste a line of English, Hindi and an emoji (as "type this" does), then Cmd+A and
    type an x over it key by key."""
    from jarvis.hands import keymouse

    text_edit()
    try:
        said = keymouse.type_text("Hello from Jarvis: नमस्ते 👋 1+1=2")  # pasted with Cmd+V, your clipboard put back
        time.sleep(1)
        expect(osa('tell application "TextEdit" to text of front document'), "Hello from Jarvis: नमस्ते 👋 1+1=2")
        keymouse.press_keys("cmd+a")
        keymouse._send_text("x")  # typed as a key event (terminals get this way)
        time.sleep(0.5)
        expect(osa('tell application "TextEdit" to text of front document'), "x")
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
        expect(media.audio()[0], raised)
        media.set_mute(True)
        expect(media.audio()[1], True)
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


# ---------- part 4: apps and the browser ----------

def step_app():
    """Calculator opens the way "open calculator" opens it, then closes the way "close calculator" does (it quits)."""
    from jarvis.hands import apps

    app = apps.find("calculator")
    if app is None:
        raise AssertionError("Calculator wasn't found by its spoken name")
    opened = apps.open_app(app)
    time.sleep(1)
    closed = apps.close_app(app)
    return f"{opened} {closed}"


def step_out_of_sight():
    """Calculator opens minimised, out of sight (how WhatsApp opens when Jarvis starts on a Mac), then quits."""
    from jarvis.hands import apps, desktop

    app = apps.find("calculator")
    said = apps.open_app(app, "5", quiet=True)
    try:
        if any(app.owns(w) for w in desktop.windows()):  # on screen only (windows_of counts minimised ones, F393)
            raise AssertionError("its window is on the screen")
        return said
    finally:
        apps.macos_apps.quit_app(app.id)


def step_area():
    """You drag a box with the crosshair (Escape cancels); its picture is copied and opens in Preview."""
    from jarvis.hands import desktop, keymouse

    file = Path(tempfile.gettempdir()) / "jarvis-area-test.png"
    file.unlink(missing_ok=True)
    desktop.screenshot_picked(file)
    keymouse.copy_image(file)
    subprocess.run(["open", "-a", "Preview", str(file)], check=False)
    return f"{file.stat().st_size // 1024} KB picture, copied"


def step_reader():
    """A small Chrome app window opens titled "Jarvis answer" (the reader's way), is found as Jarvis's own, and
    closes. Needs Google Chrome."""
    from jarvis.hands import desktop
    from jarvis.ipc import web

    command = web.open_command("data:text/html,<title>Jarvis answer</title><h1>Reader test</h1>")
    subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(40):  # the first start of its own Chrome profile takes a few seconds
        time.sleep(0.5)
        found = [w for w in desktop.own_windows() if w.app == desktop.READER_CLASS]
        if found:
            break
    else:
        raise AssertionError("no window of Jarvis's own Chrome was found as the reader")
    if any(w.address == found[0].address for w in desktop.windows()):
        raise AssertionError("the reader is listed among your windows (it would be counted or closed)")
    desktop.close(found[0])
    return "opened, found as Jarvis's own, closed"


def step_finder():
    """F388: "close Finder" closes a Finder window and leaves Finder running (it was quit before)."""
    from jarvis.hands import apps, desktop

    subprocess.run(["open", str(Path.home())], check=False)  # a Finder window of your home folder
    time.sleep(1.5)
    finder = apps.find("finder")
    said = apps.close_app(finder)
    time.sleep(1)
    if subprocess.run(["pgrep", "-x", "Finder"], capture_output=True, check=False).returncode != 0:
        raise AssertionError("Finder isn't running any more")
    if any(finder.owns(w) for w in desktop.windows()):
        raise AssertionError("a Finder window is still on the screen")
    return said


def step_hover_bot():
    """D306: the hover bot (Jarvis's character) shows as Jarvis's own window. With Jarvis running it is already
    there; otherwise it is started for a few seconds, greyed out (Jarvis is off), then closed."""
    import os
    import sys

    from jarvis.hands import desktop, macos
    from jarvis.ipc import socket as ipc

    def shown():
        """The hover bot's windows Jarvis can see."""
        return [w for w in desktop.own_windows() if w.app == macos.COMPANION_APP]

    started = None
    if not shown():
        script = Path(__file__).resolve().parents[1] / "macos" / "companion" / "companion.py"
        env = {**os.environ, "JARVIS_SOCKET": str(ipc.socket_path())}
        started = subprocess.Popen([sys.executable, str(script)], env=env)
        macos.OWN_PIDS.add(started.pid)
    try:
        for _ in range(20):
            time.sleep(0.5)
            if shown():
                break
        else:
            raise AssertionError("no hover bot window was found (is PySide6 installed? python setup.py)")
        if any(w.app == macos.COMPANION_APP for w in desktop.windows()):
            raise AssertionError("the hover bot is listed among your windows (it would be counted or closed)")
        time.sleep(3)  # time to look at it
        return "shown, found as Jarvis's own"
    finally:
        if started is not None:
            started.terminate()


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
         (step_lock, "the screen locked", True),
         (step_app, "Calculator opened and then quit (gone from the Dock)", False),
         (step_out_of_sight, "Calculator appeared only in the Dock, minimised, then quit", False),
         (step_area, "Preview shows the box you dragged", False),
         (step_reader, "a small window titled Jarvis answer opened and closed", False),
         (step_finder, "a Finder window opened and closed; Finder stayed in the Dock, running", False),
         (step_hover_bot, "Jarvis's character floated at the bottom right (grey if Jarvis is off)", False)]
