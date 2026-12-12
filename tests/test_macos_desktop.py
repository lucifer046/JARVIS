"""The Mac desktop backend (platforms P3 part 2, D303): windows, workspaces, the screen, the pointer and keys.

hands/macos.py and hands/macos_input.py keep every call into macOS in small functions at their end; these tests
replace them with a fake Mac (windows, Accessibility elements as dicts, screens, events written down), so they run
on any machine. The last test runs only on a real Mac (GitHub's macos-latest runner), with the real PyObjC.
Every app, title and name here is made up.
"""

import sys

import pytest

from jarvis.core import config, platform
from jarvis.hands import desktop, keymouse, macos, macos_input, tools

SCREEN = {"name": "Built-in Retina Display", "focused": True, "x": 0, "y": 0, "width": 1440, "height": 900,
          "scale": 2.0, "refresh": 120.0, "visible": (0, 25, 1440, 800)}


class FakeMac:
    """A Mac with three apps' windows: what the window server lists, the Accessibility elements, the events posted."""

    def __init__(self):
        self.listed = [  # front to back, as the window server gives them
            {"id": 41, "app": "com.apple.Notes", "title": "Shopping", "pid": 300, "box": (100, 80, 600, 400),
             "layer": 0, "onscreen": True},
            {"id": 7, "app": "com.apple.dock", "title": "", "pid": 90, "box": (0, 860, 1440, 40), "layer": 20,
             "onscreen": True},  # the Dock: not a window you work in
            {"id": 52, "app": "com.google.Chrome", "title": "Inbox", "pid": 400, "box": (0, 25, 1440, 800),
             "layer": 0, "onscreen": True},
            {"id": 53, "app": "com.google.Chrome", "title": "", "pid": 400, "box": (5, 5, 10, 10), "layer": 0,
             "onscreen": True},  # a tiny helper window
            {"id": 60, "app": "local.jarvis.launcher", "title": "Jarvis", "pid": 500, "box": (10, 10, 300, 200),
             "layer": 0, "onscreen": True},  # Jarvis's own
            {"id": 70, "app": "com.apple.TextEdit", "title": "Draft", "pid": 600, "box": (200, 200, 500, 300),
             "layer": 0, "onscreen": False},  # minimised
        ]
        self.elements = {
            300: [{"AXPosition": (100, 80), "AXSize": (600, 400), "AXTitle": "Shopping", "AXMinimized": False,
                   "AXFullScreen": False, "AXCloseButton": {}}],
            400: [{"AXPosition": (0, 25), "AXSize": (1440, 800), "AXTitle": "Inbox", "AXMinimized": False,
                   "AXFullScreen": False, "AXCloseButton": {}}],
            600: [{"AXPosition": (200, 200), "AXSize": (500, 300), "AXTitle": "Draft", "AXMinimized": True,
                   "AXCloseButton": {}}],
        }
        self.front, self.trusted, self.activated, self.events = 300, True, [], []
        self.pointer = (50.0, 60.0)

    def install(self, monkeypatch):
        """Put this fake Mac behind both files' own calls, and make it the desktop backend."""
        monkeypatch.setattr(desktop, "BACKEND", {"module": macos, "name": "macos"})
        monkeypatch.setattr(platform, "system", lambda: "macos")
        monkeypatch.setattr(macos, "SAVED_BOX", {})
        fakes = {
            "_window_list": lambda everything: [w for w in self.listed if everything or w["onscreen"]],
            "_front_pid": lambda: self.front, "_activate": self.activated.append,
            "_ax_windows": lambda pid: self.elements.get(pid, []), "_ax_get": lambda e, a: e.get(a),
            "_ax_set": lambda e, a, v: e.__setitem__(a, v) or True,
            "_ax_press": lambda e, action: e.setdefault("pressed", []).append(action) or True,
            "_screens": lambda: [dict(SCREEN)], "_session": lambda: {"CGSSessionScreenIsLocked": False},
        }
        for name, fake in fakes.items():
            monkeypatch.setattr(macos, name, fake)
        inputs = {
            "_ax_trusted": lambda: self.trusted, "_mouse_pos": lambda: self.pointer,
            "_post_mouse": lambda kind, x, y, button="left", clicks=1: self.events.append(("mouse", kind, x, y,
                                                                                            button, clicks)),
            "_post_scroll": lambda notches: self.events.append(("wheel", notches)),
            "_post_key": lambda code, down, mods: self.events.append(("key", code, down, list(mods))),
            "_post_text": lambda chunk: self.events.append(("text", chunk)),
        }
        for name, fake in inputs.items():
            monkeypatch.setattr(macos_input, name, fake)
        return self


@pytest.fixture
def mac(monkeypatch):
    return FakeMac().install(monkeypatch)


# ---------- which backend ----------

def test_a_mac_gets_the_macos_backend(monkeypatch):
    """`desktop.backend = macos` (or a Mac with no Hyprland) loads hands/macos.py; PyObjC is imported only inside
    its own calls, so loading it on Linux needs nothing."""
    monkeypatch.setattr(desktop, "BACKEND", {"module": None, "name": ""})
    config.set_value("desktop.backend", "macos")
    assert desktop.backend() is macos and desktop.name() == "macos"
    assert not desktop.can("workspaces") and not desktop.can("overlay")


# ---------- windows ----------

def test_windows_come_front_to_back_without_helpers_or_jarvis(mac):
    found = desktop.windows()
    assert [(w.address, w.app, w.title, w.recent) for w in found] == [
        ("41", "com.apple.Notes", "Shopping", 0), ("52", "com.google.Chrome", "Inbox", 1)]
    assert found[0].box == (100, 80, 600, 400) and found[0].pid == 300 and found[0].ident == "41"
    assert found[0].workspace == "" and found[0].floating  # no named Spaces; every Mac window floats
    assert [w.address for w in desktop.windows(hidden=True)] == ["41", "52", "70"]  # the minimised one too
    assert [w.app for w in desktop.own_windows()] == ["local.jarvis.launcher"]
    assert desktop.active().title == "Shopping"
    mac.front = 400
    assert desktop.active().title == "Inbox"
    assert desktop.find("70").title == "Draft" and desktop.find("999") is None
    assert desktop.window_at(150, 100) == "41" and desktop.window_at(1000, 500) == "52"


def test_focus_brings_a_minimised_window_back_and_raises_it(mac):
    draft = desktop.find("70")
    desktop.focus(draft)
    element = mac.elements[600][0]
    assert element["AXMinimized"] is False and mac.activated == [600] and element["pressed"] == ["AXRaise"]


def test_close_presses_the_close_button(mac):
    desktop.close(desktop.windows()[0])
    assert mac.elements[300][0]["AXCloseButton"]["pressed"] == ["AXPress"]
    mac.elements[300] = []  # the app has no such window any more
    with pytest.raises(LookupError):
        desktop.close(desktop.windows()[0])


def test_without_accessibility_jarvis_says_so(mac):
    mac.trusted = False
    with pytest.raises(tools.Unavailable, match="Accessibility"):
        desktop.focus(desktop.windows()[0])
    with pytest.raises(tools.Unavailable, match="Accessibility"):
        keymouse.press_keys("cmd+c")


def test_maximize_fills_the_usable_screen_and_goes_back(mac):
    notes = desktop.windows()[0]
    assert not desktop.state_of(notes, "maximize")
    desktop.window_state(notes, "maximize")
    element = mac.elements[300][0]
    assert (element["AXPosition"], element["AXSize"]) == ((0, 25), (1440, 800))  # no menu bar, no Dock
    mac.listed[0]["box"] = (0, 25, 1440, 800)
    notes = desktop.windows()[0]
    assert desktop.state_of(notes, "maximize")
    desktop.window_state(notes, "maximize")  # again: back where it was
    assert (element["AXPosition"], element["AXSize"]) == ((100, 80), (600, 400))


def test_fullscreen_toggles_and_float_or_pin_are_unavailable(mac):
    notes = desktop.windows()[0]
    desktop.window_state(notes, "fullscreen")
    assert mac.elements[300][0]["AXFullScreen"] is True and desktop.state_of(notes, "fullscreen")
    assert desktop.state_of(notes, "float") and not desktop.state_of(notes, "pin")
    for op in ("float", "pin"):
        with pytest.raises(tools.Unavailable, match="isn't available on a Mac"):
            desktop.window_state(notes, op)


# ---------- workspaces (Spaces) ----------

def test_workspaces_switch_with_mission_control_keys_and_minimise_stands_in(mac):
    desktop.go_to_workspace("3")
    assert mac.events == [("key", 20, True, ["ctrl"]), ("key", 20, False, ["ctrl"])]  # Ctrl+3
    with pytest.raises(tools.Unavailable):
        desktop.go_to_workspace("10")
    assert desktop.current_workspace() == ""
    desktop.move_to_workspace(desktop.windows()[0], "special:minimized")  # how Jarvis minimises on Hyprland
    assert mac.elements[300][0]["AXMinimized"] is True
    with pytest.raises(tools.Unavailable, match="isn't possible on a Mac"):
        desktop.move_to_workspace(desktop.windows()[0], "5")
    with pytest.raises(tools.Unavailable):
        desktop.empty_workspace()


# ---------- the screen ----------

def test_screens_the_lock_and_waking_the_display(mac, monkeypatch):
    assert desktop.monitors() == [{**SCREEN, "workspace": "", "special": ""}]
    assert desktop.focused_monitor()["name"] == "Built-in Retina Display"
    assert not desktop.locked()
    ran = []
    monkeypatch.setattr(tools, "change", lambda args, timeout=0: ran.append(args))
    assert desktop.wake_screen() is False and ran == [["caffeinate", "-u", "-t", "2"]]  # no screensaver closed


def test_pictures_come_from_screencapture_in_the_size_and_format_asked(mac, monkeypatch, tmp_path):
    ran, made = [], []

    def capture(args, timeout=0):
        ran.append(args)
        open(args[-1], "wb").close()  # screencapture wrote its PNG
        return ""

    monkeypatch.setattr(tools, "read", capture)
    monkeypatch.setattr(macos, "_image", lambda src, dst, size, fmt, quality: made.append((dst, size, fmt, quality)))
    desktop.screenshot((10, 20, 300, 200), tmp_path / "a.ppm", 0.5)
    assert ran[-1][:6] == ["screencapture", "-x", "-t", "png", "-R", "10,20,300,200"]
    assert made[-1] == (str(tmp_path / "a.ppm"), (150, 100), "ppm", 0)
    desktop.screenshot_window("41", tmp_path / "w.jpg", None, "jpeg", 70)
    assert ran[-1][:7] == ["screencapture", "-x", "-o", "-t", "png", "-l", "41"]
    assert made[-1] == (str(tmp_path / "w.jpg"), None, "jpeg", 70)  # its own scale
    desktop.screenshot(None, tmp_path / "s.png", None, None, output="Built-in Retina Display")
    assert "-D" in ran[-1] and ran[-1][ran[-1].index("-D") + 1] == "1" and made[-1][2] == "png"
    monkeypatch.setattr(tools, "read", lambda args, timeout=0: "")  # nothing written: no Screen Recording
    with pytest.raises(tools.Unavailable, match="Screen Recording"):
        desktop.screenshot((0, 0, 10, 10), tmp_path / "b.ppm")
    with pytest.raises(tools.Unavailable):
        desktop.pick_area()


# ---------- the pointer and the keyboard (through hands/keymouse.py) ----------

def test_keys_use_mac_key_codes_and_cmd(mac):
    keymouse.press_keys(f"{keymouse.primary()}+v")  # Cmd+V
    keymouse.press_keys("ctrl+shift+t")
    keymouse.press_keys("cmd+2")  # a digit with a modifier: no uinput on a Mac, the same Quartz key
    keymouse.press_keys("escape")
    assert mac.events == [("key", 9, True, ["logo"]), ("key", 9, False, ["logo"]),
                          ("key", 17, True, ["ctrl", "shift"]), ("key", 17, False, ["ctrl", "shift"]),
                          ("key", 19, True, ["logo"]), ("key", 19, False, ["logo"]),
                          ("key", 53, True, []), ("key", 53, False, [])]
    assert keymouse.parse_keys("option+command+f") == (["alt", "logo"], "f")


def test_text_is_typed_in_whole_characters_of_at_most_20_units(mac):
    text = "नमस्ते दोस्तों, " + "👋" * 12 + " see you at 5"
    keymouse._send_text(text)
    chunks = [event[1] for event in mac.events if event[0] == "text"]
    assert "".join(chunks) == text
    assert all(len(c.encode("utf-16-le")) // 2 <= 20 for c in chunks)  # an emoji is 2 units: never split


def test_clicks_the_wheel_and_the_pointer(mac):
    keymouse.click("left", 300, 400, double=True)
    keymouse.scroll("down", 2)
    assert mac.events == [("mouse", "move", 300, 400, "left", 1),
                          ("mouse", "down", 50.0, 60.0, "left", 1), ("mouse", "up", 50.0, 60.0, "left", 1),
                          ("mouse", "down", 50.0, 60.0, "left", 2), ("mouse", "up", 50.0, 60.0, "left", 2),
                          ("wheel", -2)]
    assert desktop.cursor_pos() == (50, 60)
    tools.DRY_RUN = []
    try:  # a dry run only records
        keymouse.press_keys("cmd+c")
        assert tools.DRY_RUN == ["quartz keys logo+c"]
    finally:
        tools.DRY_RUN = None


# ---------- on a real Mac only (GitHub's macos-latest runner) ----------

@pytest.mark.real_mac
@pytest.mark.skipif(sys.platform != "darwin", reason="needs a real Mac and PyObjC")
def test_the_real_mac_answers(monkeypatch):
    """The real PyObjC calls run: screens, windows (titles may be empty without Screen Recording), the pointer and
    the lock. Nothing is moved, typed or clicked."""
    monkeypatch.setattr(desktop, "BACKEND", {"module": macos, "name": "macos"})
    screens = desktop.monitors()
    assert screens and screens[0]["width"] > 0 and screens[0]["scale"] >= 1
    assert isinstance(desktop.windows(), list) and isinstance(desktop.locked(), bool)
    assert desktop.cursor_pos() is None or len(desktop.cursor_pos()) == 2
    assert isinstance(macos_input._ax_trusted(), bool)
