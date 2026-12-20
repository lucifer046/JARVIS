"""The desktop layer (P0, D301): which backend is picked, that the Hyprland backend has every function the layer
forwards, that a desktop without a backend says "unavailable" plainly, and that the commands Jarvis runs on Arch are
exactly the ones it ran before the layer (the promise that Arch never breaks)."""

import inspect

import pytest

from jarvis.core import config, platform
from jarvis.hands import desktop, hyprland, keymouse, system, tools


@pytest.fixture
def fresh(monkeypatch):
    """No backend picked yet, so desktop.backend() chooses again (conftest pins Hyprland for every other test)."""
    monkeypatch.setattr(desktop, "BACKEND", {"module": None, "name": ""})
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)
    monkeypatch.delenv("XDG_CURRENT_DESKTOP", raising=False)
    return monkeypatch


def test_hyprland_s_signature_always_wins(fresh):
    """The promise: with Hyprland running, Hyprland is picked whatever else the session says."""
    fresh.setenv("HYPRLAND_INSTANCE_SIGNATURE", "abc")
    fresh.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    fresh.setattr(platform, "system", lambda: "macos")
    assert desktop.backend() is hyprland and desktop.name() == "hyprland"


def test_gnome_and_macos_have_no_backend_yet_and_say_so(fresh):
    """Before P2 and P3 a GNOME or Mac session gets the "none" backend: Jarvis runs, and window work is refused
    plainly instead of failing halfway."""
    fresh.setenv("XDG_CURRENT_DESKTOP", "ubuntu:GNOME")
    assert desktop.name() == "gnome" and not desktop.available() and not desktop.can("workspaces")
    with pytest.raises(tools.Unavailable, match="aren't available on this desktop"):
        desktop.windows()
    with pytest.raises(tools.Unavailable, match="the night light isn't available on this desktop"):
        desktop.need("night_light", "the night light")
    assert desktop.locked() is False and desktop.cursor_pos() is None and desktop.wake_screen() is False
    fresh.setattr(desktop, "BACKEND", {"module": None, "name": ""})
    fresh.delenv("XDG_CURRENT_DESKTOP")
    fresh.setattr(platform, "system", lambda: "macos")
    assert desktop.name() == "macos"


def test_nothing_found_keeps_hyprland_as_before_and_the_setting_overrides(fresh):
    """A terminal, a test or CI (no session at all) gets Hyprland, whose calls say it isn't reachable, as before P0;
    the setting desktop.backend picks one by hand."""
    assert desktop.name() == "hyprland"
    fresh.setattr(desktop, "BACKEND", {"module": None, "name": ""})
    config.set_value("desktop.backend", "none")
    assert desktop.name() == "none" and not desktop.can("overlay")


def test_the_hyprland_backend_has_every_function_the_layer_forwards():
    """Every function in desktop.py that hands work to the backend exists in hyprland.py with the same parameters,
    so a backend can never miss one (P2 and P3 add their own backends against the same list)."""
    forwarded = [name for name, function in inspect.getmembers(desktop, inspect.isfunction)
                 if function.__module__ == desktop.__name__ and "backend()." in inspect.getsource(function)
                 and name not in ("name", "need", "focused_monitor")]
    assert len(forwarded) > 30
    for name in forwarded:
        assert hasattr(hyprland, name), name
        mine = list(inspect.signature(getattr(desktop, name)).parameters)
        theirs = list(inspect.signature(getattr(hyprland, name)).parameters)
        assert mine == theirs, name
    assert all(hyprland.can(feature) for feature in desktop.FEATURES)  # Arch has everything


def test_the_commands_on_arch_are_the_ones_from_before_the_layer(monkeypatch, tmp_path):
    """Typing, a key press, the clipboard, screenshots and Wi-Fi run exactly the command lines they ran before P0."""
    ran = []
    monkeypatch.setattr(tools, "change", lambda args, timeout=None, stdin=None: ran.append(args))
    monkeypatch.setattr(tools, "read", lambda args, timeout=None, stdin=None: ran.append(args) or "")
    keymouse._send_text("hello")
    keymouse.press_keys(f"{keymouse.primary()}+shift+t")
    keymouse.copy("note")
    keymouse.clipboard()
    picture = tmp_path / "shot.ppm"
    desktop.screenshot((10, 20, 300, 200), picture, 2)
    desktop.screenshot_window("1800000d", picture)
    desktop.screenshot(None, picture, None, None, output="eDP-1", saving=True)
    system.set_wifi(True)
    assert ran == [
        ["wtype", "-"],
        ["wtype", "-M", "ctrl", "-M", "shift", "-k", "t", "-m", "shift", "-m", "ctrl"],
        ["wl-copy", "--"],
        ["wl-paste", "--no-newline", "--type", "text"],
        ["grim", "-s", "2", "-t", "ppm", "-g", "10,20 300x200", str(picture)],
        ["grim", "-T", "1800000d", "-t", "ppm", str(picture)],
        ["grim", "-o", "eDP-1", str(picture)],
        ["nmcli", "radio", "wifi", "on"],
    ]


def test_the_monitors_are_plain_data_in_layout_points(monkeypatch):
    """Hyprland's monitors become plain data: layout points (pixels / scale), turned for a rotated screen."""
    monkeypatch.setattr(hyprland, "ask", lambda what: [
        {"name": "eDP-1", "focused": True, "x": 0, "y": 0, "width": 2880, "height": 1800, "scale": 2.0,
         "refreshRate": 120.0, "activeWorkspace": {"name": "1"}, "specialWorkspace": {"name": ""}},
        {"name": "HDMI-A-1", "x": 1440, "y": 0, "width": 1920, "height": 1080, "scale": 1.0, "transform": 1,
         "activeWorkspace": {"name": "5"}},
        {"name": "off", "disabled": True, "width": 1, "height": 1}])
    first, second = desktop.monitors()
    assert (first["width"], first["height"], first["refresh"], first["workspace"]) == (1440, 900, 120.0, "1")
    assert (second["width"], second["height"], second["focused"]) == (1080, 1920, False)  # turned 90 degrees
    assert desktop.focused_monitor()["name"] == "eDP-1"


def test_doctor_knows_the_system_and_the_package_manager(monkeypatch):
    """`doctor` names the system and distribution; a missing tool's hint is pacman's on Arch, a plain sentence on
    a system whose package names aren't known yet (P1 adds apt's)."""
    monkeypatch.setattr(platform, "distro", lambda: "arch")
    assert platform.install_hint("grim") == "pacman -S grim"
    monkeypatch.setattr(platform, "distro", lambda: "debian")
    assert platform.install_hint("grim") == "install grim with your package manager"
    assert set(platform.detect()) >= {"system", "distro", "session", "omarchy"}


# ---------- the control panel (F496) ----------

def test_close_the_control_panel_closes_only_the_web_uis_window_and_checks_it(monkeypatch):
    """F496 (12-21 00:42): Jarvis's own windows are in no window list, so "close the web UI" closed nothing."""
    from jarvis.actions import registry
    from jarvis.brain.fastpath import rules
    from jarvis.hands.hyprland import Window

    ui = Window("0x1", "chrome-jarvis.localhost__-Default", "Jarvis", "2", False, 0, False, 1)
    reader = Window("0x2", "chrome-jarvis.localhost__reader-Default", "Answer", "2", False, 0, False, 2)
    shown = [ui, reader]
    monkeypatch.setattr(desktop, "own_windows", lambda: list(shown))
    monkeypatch.setattr(desktop, "close", lambda w: shown.remove(w))
    assert rules.match("close the control panel") == ("ui.close", {})
    assert rules.match("close the web ui of jarvis") == ("ui.close", {})
    assert registry.get("ui.close").run({}) == "The control panel is closed." and shown == [reader]
    assert registry.get("ui.close").run({}) == "The control panel isn't open."
