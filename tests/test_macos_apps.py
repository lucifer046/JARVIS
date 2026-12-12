"""Apps and the browser on a Mac (platforms P3 part 4, D303): app bundles, open and quit, out of sight, Chrome
started with its flags, the web UI and reader windows, area screenshots, the Meet share and calls.

The Mac's app folders are made in a temporary folder (real Info.plist files), its windows come from
test_macos_desktop.py's fake Mac, and every program is written down instead of run, so these tests run on any
machine. Every app, title and name here is made up.
"""

import plistlib
import time

import pytest

from jarvis.actions import calls, day_look, gate
from jarvis.actions import desktop as desktop_actions
from jarvis.actions import share as machine
from jarvis.browser import obu, profiles
from jarvis.browser import share as web
from jarvis.core import paths, platform
from jarvis.hands import apps, desktop, hyprland, keymouse, macos, macos_apps, media, tools
from jarvis.ipc import web as web_ui
from jarvis.services import delivery, whatsapp_window
from tests.test_macos_desktop import FakeMac

REAL_CALL_WITH = delivery.call_with  # conftest fakes it for every test (F271); the call test uses the real one

BUNDLES = {  # folder -> [(bundle folder name, bundle id, more Info.plist keys)]
    "Applications": [("Safari", "com.apple.Safari", {}), ("Calculator", "com.apple.calculator", {}),
                     ("Notes", "com.apple.Notes", {}), ("Google Chrome", "com.google.Chrome", {}),
                     ("Visual Studio Code", "com.microsoft.VSCode", {}),
                     ("Sync Helper", "com.example.synchelper", {"LSBackgroundOnly": True})],
    "Applications/Utilities": [("Terminal", "com.apple.Terminal", {})],
    "home/Applications": [("Notes", "com.apple.Notes", {})],  # your own copy wins
    "home/Applications/Chrome Apps.localized": [("WhatsApp Web", "com.google.Chrome.app.abcdef", {})],
}


def make_bundle(folder, name: str, bundle_id: str, extra: dict):
    """A minimal .app bundle: its Info.plist (binary, as most apps ship it)."""
    contents = folder / f"{name}.app" / "Contents"
    contents.mkdir(parents=True)
    (contents / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": bundle_id, **extra},
                                                         fmt=plistlib.FMT_BINARY))
    return contents.parent


@pytest.fixture
def mac(monkeypatch, tmp_path):
    """A fake Mac: its windows (FakeMac), its app folders, and every program written down in `ran`."""
    fake = FakeMac().install(monkeypatch)
    for folder, bundles in BUNDLES.items():
        for name, bundle_id, extra in bundles:
            make_bundle(tmp_path / folder, name, bundle_id, extra)
    finder = make_bundle(tmp_path / "CoreServices", "Finder", "com.apple.finder", {})
    folders = ("home/Applications", "home/Applications/Chrome Apps.localized", "Applications", "Applications/Utilities")
    monkeypatch.setattr(macos_apps, "FOLDERS", tuple(str(tmp_path / folder) for folder in folders))
    monkeypatch.setattr(macos_apps, "EXTRA", (str(finder),))
    monkeypatch.setattr(macos_apps, "_CACHE", {"stamp": None, "apps": {}})
    monkeypatch.setattr(macos_apps, "_default_browser", lambda: "com.google.Chrome")
    monkeypatch.setattr(macos, "UI_PIDS", {})
    monkeypatch.setattr(macos, "_command_of", lambda pid: "")
    fake.ran, fake.home = [], tmp_path / "home"

    def change(args, timeout=0, stdin=None):
        """A program that changes something: written down, and its effect on the fake Mac's windows."""
        fake.ran.append(args)
        if args[:2] == ["open", "-b"] and args[2] == "com.apple.calculator":  # the app starts with one window
            fake.listed.insert(0, {"id": 80, "app": "com.apple.calculator", "title": "Calculator", "pid": 800,
                                   "box": (300, 300, 230, 400), "layer": 0, "onscreen": True})
        if args[0] == "osascript" and "quit" in " ".join(args):  # the app quits: its windows go
            fake.listed[:] = [w for w in fake.listed if w["app"].lower() != args[-1].lower()]
        return ""

    monkeypatch.setattr(tools, "change", change)
    monkeypatch.setattr(apps, "launch", lambda args: change(args))
    return fake


# ---------- apps ----------

def test_apps_are_the_bundles_found_by_their_names_and_the_macs_aliases(mac):
    """Bundles by folder name and bundle id; your own copy wins; background helpers are left out; the Mac's
    aliases (files = Finder, browser = your default, terminal = Terminal) and Chrome's web apps by their first word."""
    found = apps.installed()
    assert "com.example.synchelper" not in found and len(found) == 8  # Notes once
    assert apps.find("notes").exec.startswith(str(mac.home))  # ~/Applications before /Applications
    assert apps.find("safari").id == "com.apple.Safari"
    assert apps.find("files").name == "Finder" and apps.find("the browser").name == "Google Chrome"
    assert apps.find("terminal").id == "com.apple.Terminal" and apps.find("vs code").name == "Visual Studio Code"
    assert apps.find("whatsapp").id == "com.google.Chrome.app.abcdef"  # "WhatsApp Web" by its first word
    assert apps.find("github") is None  # never a guess


def test_iterm_is_the_terminal_when_it_is_installed(mac, tmp_path):
    make_bundle(tmp_path / "Applications", "iTerm", "com.googlecode.iterm2", {})
    macos_apps._CACHE.update(stamp=None)
    assert apps.find("terminal").name == "iTerm"


def test_open_starts_the_app_with_open_b_and_waits_for_its_window(mac):
    assert apps.open_app(apps.find("calculator")) == "Calculator is open."
    assert mac.ran[0] == ["open", "-b", "com.apple.calculator"]


def test_close_quits_the_app_the_way_cmd_q_does(mac):
    """Closing its windows would leave a Mac app running in the Dock: it is asked to quit (it may still ask to
    save), and the bundle id is an argument of the script, never written into it."""
    assert apps.close_app(apps.find("notes")) == "Closed Notes."
    assert mac.ran == [["osascript", "-e", "on run argv", "-e", "tell application id (item 1 of argv) to quit",
                        "-e", "end run", "com.apple.Notes"]]
    assert not [w for w in mac.listed if w["app"] == "com.apple.Notes"]


def test_a_terminal_running_claude_code_is_never_quit_with_its_app(mac):
    """F26 on a Mac: quitting Terminal would end the protected session too, so only the other windows close."""
    mac.listed[:0] = [{"id": 90, "app": "com.apple.Terminal", "title": "claude — 80x24", "pid": 900,
                       "box": (0, 30, 700, 500), "layer": 0, "onscreen": True},
                      {"id": 91, "app": "com.apple.Terminal", "title": "zsh", "pid": 900,
                       "box": (40, 60, 700, 500), "layer": 0, "onscreen": True}]
    mac.elements[900] = [{"AXPosition": (0, 30), "AXSize": (700, 500), "AXCloseButton": {}},
                         {"AXPosition": (40, 60), "AXSize": (700, 500), "AXCloseButton": {}}]
    with pytest.raises(RuntimeError):  # the fake window doesn't go away; what matters is what was asked
        apps.close_app(apps.find("terminal"))
    assert not [args for args in mac.ran if args[0] == "osascript"]
    assert mac.elements[900][1]["AXCloseButton"].get("pressed") == ["AXPress"]
    assert "pressed" not in mac.elements[900][0]["AXCloseButton"]


def test_out_of_sight_is_minimised_on_a_mac(mac, monkeypatch):
    """WhatsApp at start (D204) asks for a far workspace, quietly: a Mac can't move a window to a Space, so the new
    window is minimised instead, and an app already open is left as it is (F131)."""
    def minimise(window, name):
        assert name == apps.MINIMIZED
        next(w for w in mac.listed if str(w["id"]) == window.address)["onscreen"] = False

    monkeypatch.setattr(macos, "move_to_workspace", minimise)
    assert apps.open_app(apps.find("calculator"), "5", quiet=True) == "Calculator is open, minimised, out of sight."
    assert apps.open_app(apps.find("notes"), "5", quiet=True) == "Notes is already open."


def test_another_workspace_switches_desktop_first_on_a_mac(mac):
    """"Open Calculator on workspace 3": desktop 3 first (Mission Control's Ctrl+3), then the app opens there."""
    assert apps.open_app(apps.find("calculator"), "3") == "Calculator is open on desktop 3."
    assert ("key", 20, True, ["ctrl"]) in mac.events  # Ctrl+3 (the 3 key is code 20)
    assert mac.ran[0][:2] == ["open", "-b"]


def test_waiting_for_an_app_to_exit_asks_the_process_on_a_mac(mac, monkeypatch):
    """No /proc on a Mac: an app's process is looked at with signal 0."""
    monkeypatch.setattr(macos_apps, "running", lambda pid: pid == 300)
    gone = desktop.Window("41", "com.apple.Notes", "", "", True, 0, False, 0, pid=300)
    left = desktop.Window("52", "com.google.Chrome", "", "", True, 0, False, 0, pid=401)
    mac.listed[:] = []
    assert apps.wait_exited([gone, left], 0.1) == [gone]



# ---------- the first real Mac run (12-12): Finder, hidden windows, no Accessibility ----------

FINDER_WINDOW = {"id": 95, "app": "com.apple.finder", "title": "Recents", "pid": 950, "box": (60, 60, 800, 500),
                 "layer": 0, "onscreen": True}


def test_closing_finder_closes_its_windows_and_never_quits_it(mac, monkeypatch):
    """F388: "close Finder" quit Finder (macOS starts it again, your Finder windows gone). Its windows close; no
    quit is sent, and close everything then shutdown never waits for Finder or ends it."""
    mac.listed.insert(0, dict(FINDER_WINDOW))
    mac.elements[950] = [{"AXPosition": (60, 60), "AXSize": (800, 500), "AXCloseButton": {}}]
    with pytest.raises(RuntimeError):  # the fake window doesn't go away; what matters is what was asked
        apps.close_app(apps.find("finder"))
    assert not [args for args in mac.ran if args[0] == "osascript"]
    assert mac.elements[950][0]["AXCloseButton"].get("pressed") == ["AXPress"]
    finder = desktop.Window("95", "com.apple.finder", "", "", True, 0, False, 0, pid=950)
    ended = []
    monkeypatch.setattr(apps.os, "kill", lambda pid, sig: ended.append(pid))
    monkeypatch.setattr(macos_apps, "running", lambda pid: True)
    mac.listed[:] = []
    assert apps.wait_exited([finder], 0.1) == []
    apps.end_gently([finder])
    assert ended == []


def test_a_minimised_app_is_open_and_comes_back_instead_of_starting_again(mac):
    """F393: TextEdit's only window is minimised (not on screen): it is open; "open TextEdit" brings it back."""
    textedit = apps.App("com.apple.TextEdit", "TextEdit", "/Applications/TextEdit.app", {"com.apple.textedit"})

    def raised(element, attribute, value):
        """Un-minimising puts the window back on screen, in front."""
        element[attribute] = value
        mac.listed[-1]["onscreen"], mac.front = True, 600
        return True

    mac.elements[600][0]["AXMinimized"] = True
    macos._ax_set = raised  # the fixture's monkeypatch puts the real one back after the test
    assert [w.address for w in apps.windows_of(textedit)] == ["70"]
    assert apps.open_app(textedit) == "TextEdit is in front."
    assert not [args for args in mac.ran if args[:2] == ["open", "-b"]]


def test_without_accessibility_an_open_app_comes_forward_with_open_b(mac):
    """F394: "open Finder" failed for an open Finder without the Accessibility permission. `open -b` needs none."""
    mac.listed.insert(0, dict(FINDER_WINDOW))
    mac.trusted, mac.front = False, 300

    def change(args, timeout=0, stdin=None):
        mac.ran.append(args)
        mac.front = 950  # the app comes forward

    apps.launch = change  # the fixture's monkeypatch puts the real one back after the test
    assert apps.open_app(apps.find("finder")) == "Finder is in front."
    assert mac.ran == [["open", "-b", "com.apple.finder"]]


# ---------- Jarvis's own windows, pictures, the clipboard ----------

def test_the_web_ui_and_reader_are_jarvis_own_windows_on_a_mac(mac, monkeypatch):
    """Both are app windows of the UI's own Chrome profile (D250): never listed among yours, the reader by title."""
    ui_profile = f"--user-data-dir={paths.ui_chrome_dir()}"
    monkeypatch.setattr(macos, "_command_of", lambda pid: f"/Applications/Google Chrome {ui_profile}" if pid == 700
                        else "/Applications/Google Chrome --profile-directory=Default")
    mac.listed[:0] = [{"id": 95, "app": "com.google.Chrome", "title": "Jarvis answer", "pid": 700,
                       "box": (900, 60, 420, 560), "layer": 0, "onscreen": True},
                      {"id": 96, "app": "com.google.Chrome", "title": "Jarvis", "pid": 700,
                       "box": (0, 30, 1420, 860), "layer": 0, "onscreen": True}]
    own = {w.address: w.app for w in desktop.own_windows()}
    assert own["95"] == desktop.READER_CLASS and own["96"] == macos.UI_APP
    assert {"95", "96"}.isdisjoint(w.address for w in desktop.windows())
    assert any(w.app == "com.google.Chrome" for w in desktop.windows())  # your own Chrome window stays yours


def test_an_area_screenshot_uses_macs_own_crosshair(mac, monkeypatch, tmp_path):
    """screencapture -i -s gives the picture, never the box: the area is chosen and saved in one step; Escape
    writes nothing, which is said."""
    file = tmp_path / "area.png"
    monkeypatch.setattr(tools, "change", lambda args, timeout=0, stdin=None: mac.ran.append(args))
    with pytest.raises(RuntimeError, match="no area was chosen"):
        desktop.screenshot_picked(file)
    assert mac.ran[-1] == ["screencapture", "-i", "-s", "-x", "-t", "png", str(file)]


def test_hyprland_area_screenshot_is_still_slurp_then_grim(monkeypatch, tmp_path):
    """Arch unchanged: you drag with slurp, then grim takes that box."""
    taken = []
    monkeypatch.setattr(hyprland, "pick_area", lambda: (10, 20, 300, 200))
    monkeypatch.setattr(hyprland, "screenshot", lambda box, file, *args, **kwargs: taken.append((box, kwargs)))
    hyprland.screenshot_picked(tmp_path / "a.png")
    assert taken == [((10, 20, 300, 200), {"saving": True})]


def test_a_picture_goes_on_the_clipboard_with_applescript_on_a_mac(mac, monkeypatch, tmp_path):
    picture = tmp_path / "shot.png"
    picture.write_bytes(b"\x89PNG")
    monkeypatch.setattr(tools, "change", lambda args, timeout=0, stdin=None: mac.ran.append((args, stdin)))
    keymouse.copy_image(picture)
    args, stdin = mac.ran[-1]
    assert args[0] == "osascript" and args[-1] == str(picture) and stdin is None
    monkeypatch.setattr(platform, "system", lambda: "linux")
    keymouse.copy_image(picture)
    assert mac.ran[-1] == (["wl-copy", "--type", "image/png"], b"\x89PNG")  # Arch: as before


# ---------- the browser ----------

@pytest.fixture
def chrome(mac, monkeypatch, tmp_path):
    """Google Chrome installed in ~/Applications on the fake Mac; its program's path."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    program = tmp_path / "home/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    program.parent.mkdir(parents=True)
    program.write_text("")
    program.chmod(0o755)
    return str(program)


def test_jarvis_starts_chrome_with_its_flags_on_a_mac(chrome, monkeypatch):
    """No chrome-flags.conf on a Mac: Jarvis starts Chrome's own program with the switch (F119)."""
    started = []
    monkeypatch.setattr(obu, "LAUNCH", started.append)
    assert platform.mac_browser() == chrome
    obu.launch("Profile 1", urls=["https://example.com"])
    assert started == [[chrome, "--silent-debugger-extension-api", "--profile-directory=Profile 1",
                        "https://example.com"]]


def test_chrome_missing_on_a_mac_is_said(mac, monkeypatch, tmp_path):
    # no Chrome anywhere (a real Mac, GitHub's too, may have one in /Applications)
    monkeypatch.setattr(platform, "mac_browser", lambda browser="chrome": "")
    with pytest.raises(obu.Unavailable, match="isn't installed"):
        obu.launch("Default")
    assert web_ui.open_command("http://jarvis.localhost:8765/") == ["open", "http://jarvis.localhost:8765/"]


def test_the_web_ui_opens_in_its_own_chrome_app_window_on_a_mac(chrome, monkeypatch):
    monkeypatch.delenv("INVOCATION_ID", raising=False)  # not inside a systemd unit (a Mac has none)
    command = web_ui.open_command("http://jarvis.localhost:8765/reader")
    assert command[0] == chrome and f"--user-data-dir={paths.ui_chrome_dir()}" in command
    assert command[-1] == "--app=http://jarvis.localhost:8765/reader"


def test_the_debugger_bar_switch_is_read_from_the_running_chrome(chrome, monkeypatch):
    """Chrome's main process, never a helper (helpers run the same program with --type=)."""
    class Done:
        stdout = (f"{chrome} --type=renderer --silent-debugger-extension-api\n"
                  f"{chrome} --profile-directory=Default\n/usr/sbin/cfprefsd agent\n")

    monkeypatch.setattr(profiles.subprocess, "run", lambda *args, **kwargs: Done())
    assert not profiles.debugger_silenced()
    Done.stdout = f"{chrome} --silent-debugger-extension-api --profile-directory=Default\n"
    assert profiles.debugger_silenced()


def test_chromes_mac_windows_are_recognised_everywhere(mac):
    """Chrome's bundle id is Chrome; a Mac web app (its own bundle) is named by its title and is WhatsApp when it
    says so; WhatsApp's own Mac app is WhatsApp for the gate too."""
    chrome = desktop.Window("1", "com.google.Chrome", "Inbox", "", True, 0, False, 0)
    web_app = desktop.Window("2", "com.google.Chrome.app.abcdef", "WhatsApp", "", True, 0, False, 0)
    assert desktop_actions.app_name(chrome) == "Chrome" and desktop_actions.app_name(web_app) == "WhatsApp"
    assert day_look._app_name(chrome, "") == "Chrome" and day_look._app_name(web_app, "") == "WhatsApp"
    assert gate.is_whatsapp(web_app.app, web_app.title) and gate.is_whatsapp("net.whatsapp.WhatsApp", "Chats")
    assert not gate.is_whatsapp("com.apple.Notes", "WhatsApp ideas")
    mac.listed.append({"id": 97, "app": web_app.app, "title": "WhatsApp", "pid": 410, "box": (0, 0, 800, 600),
                       "layer": 0, "onscreen": False})
    assert whatsapp_window.whatsapp_window_open()


# ---------- the Meet share and calls ----------

def test_on_a_mac_jarvis_presses_share_and_you_pick(mac, monkeypatch, tmp_path):
    """No portal, no picker Jarvis can answer: Share is pressed in the call and you choose in Chrome's dialog."""
    from tests.test_share import FakeWorld

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    machine.STATE.update(sharing=None, dnd_set=False, starting=False, stop=False)
    assert web.picker_status() == "you-pick" and web.precheck() == [] and web.restart_portal()
    assert web.setup() == web.MAC_SETUP and web.remove() == web.MAC_SETUP
    world = FakeWorld(after_click="nothing")
    began = time.monotonic()
    said = machine.run(machine.Target("screen"), "Default", 7, world)
    assert said == "Choose what to share in Chrome's dialog, then press Share."
    assert world.clicked == ["Share screen"] and world.released == 1 and time.monotonic() - began < 2
    assert machine._check({}).startswith("you choose what to share in Chrome's dialog")


def test_a_call_is_named_by_its_tab_when_the_mac_says_only_an_app(mac, monkeypatch):
    """CoreAudio says something records, not what: an open Meet tab names the call; with none, it's "an app"."""
    monkeypatch.setattr(delivery, "call_with", REAL_CALL_WITH)
    monkeypatch.setattr(media, "mic_user", lambda: media.UNNAMED)
    monkeypatch.setattr(delivery, "_call_site", lambda: "Meet")
    assert delivery.call_with() == "Meet"
    monkeypatch.setattr(delivery, "_call_site", lambda: "")
    assert delivery.call_with() == "an app"
    assert calls._chrome_took_mic("")  # right after Join: the call took the mic
    monkeypatch.setattr(media, "mic_user", lambda: "")
    assert calls._chrome_let_go(media.UNNAMED)
