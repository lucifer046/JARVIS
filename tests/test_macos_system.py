"""The Mac's system controls (platforms P3 part 3, D303): volume, the microphone, players, brightness, Wi-Fi,
Bluetooth, power, No-lock, the machine's numbers and the sound devices.

The tests make the system say "macos" and answer every program from a fake Mac: each macOS tool's real output
(osascript, networksetup, blueutil, pmset, vm_stat, sysctl, ps) is given back as text, and the ctypes and PyObjC
calls are replaced. They go through the same public functions Linux uses (hands/media.py, hands/system.py,
audio/devices.py), so they also show the Mac switch in each. The last test runs only on a real Mac. Every name
here is made up.
"""

import asyncio
import sys
import time

import pytest

from jarvis.audio import capture, devices, macos_audio
from jarvis.core import platform
from jarvis.hands import macos_input, macos_media, macos_system, media, system, tools

VOLUME = "output volume:40, input volume:75, alert volume:100, output muted:false"
VM_STAT = """Mach Virtual Memory Statistics: (page size of 16384 bytes)
Pages free:                               100000.
Pages active:                             300000.
Pages inactive:                           150000.
Pages speculative:                         50000.
Pages purgeable:                           20000.
"""


class FakeMac:
    """Each macOS tool's answer, and every command run or changed, written down."""

    def __init__(self):
        self.answers = {
            "osascript -e get volume settings": VOLUME,
            'osascript -e application "Spotify" is running': "true",
            'osascript -e application "Music" is running': "false",
            'osascript -e tell application "Spotify" to player state as string': "playing",
            "networksetup -listallhardwareports": "Hardware Port: Ethernet\nDevice: en1\n\nHardware Port: Wi-Fi\n"
                                                  "Device: en0\nEthernet Address: aa:bb",
            "networksetup -getairportpower en0": "Wi-Fi Power (en0): On",
            "networksetup -getairportnetwork en0": "Current Wi-Fi Network: Campus Guest",
            "blueutil -p": "1",
            "blueutil --connected --format json": '[{"name": "Rekha\'s AirPods", "address": "aa-bb"}]',
            "pmset -g batt": "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=123)\t80%; discharging; "
                             "4:12 remaining present: true",
            "sysctl -n hw.memsize": str(16 * 2**30),
            "vm_stat": VM_STAT,
            "sysctl -n kern.boottime": f"{{ sec = {int(time.time()) - 2 * 3600 - 5 * 60}, usec = 0 }} Thu Dec 11",
            "ps -A -o %cpu=": "120.0\n40.0\n0.0",
            "ps -A -c -o %cpu,comm -r": " %CPU COMMAND\n 85.3 Google Chrome Helper\n 12.0 WindowServer",
        }
        self.ran, self.changed = [], []

    def install(self, monkeypatch):
        """This machine is a Mac whose tools are these answers."""
        monkeypatch.setattr(platform, "system", lambda: "macos")
        monkeypatch.setattr(macos_system, "WIFI", {"device": ""})
        monkeypatch.setattr(macos_media, "MIC_SAVED", {"level": 75})
        monkeypatch.setattr(tools, "read", self.read)
        monkeypatch.setattr(tools, "change", self.change)
        monkeypatch.setattr(tools, "have", lambda program: True)
        monkeypatch.setattr(macos_input, "_ax_trusted", lambda: True)
        monkeypatch.setattr(macos_input, "_post_key", lambda code, down, mods: self.changed.append(
            f"key {code} {'down' if down else 'up'} {'+'.join(mods)}"))
        monkeypatch.setattr(macos_media, "_media_key", lambda key: self.changed.append(f"media key {key}"))
        return self

    def read(self, args, timeout=0, stdin=None):
        """A tool that only looks: its answer (RuntimeError when the fake Mac has none, as a failing tool would)."""
        line = " ".join(args)
        self.ran.append(line)
        if line not in self.answers:
            raise RuntimeError(f"{args[0]} failed")
        return self.answers[line]

    def change(self, args, timeout=0, stdin=None):
        """A tool that changes something: written down; a volume change is also kept, so a read sees it."""
        line = " ".join(args)
        self.changed.append(line)
        volume = line.removeprefix("osascript -e set volume output volume ").split(" ")[0]
        if volume.isdigit():
            now = VOLUME.replace("output volume:40", f"output volume:{volume}")
            self.answers["osascript -e get volume settings"] = now
        return ""


@pytest.fixture
def mac(monkeypatch):
    return FakeMac().install(monkeypatch)


# ---------- volume and the microphone ----------

def test_volume_and_mute_through_applescript(mac):
    assert media.audio() == (40, False) and media.audio(media.MIC) == (75, False)
    assert media.set_volume("+10") == 50
    assert mac.changed[-1] == "osascript -e set volume output volume 50 without output muted"
    assert media.audio()[0] == 50
    media.set_mute(True)
    assert mac.changed[-1] == "osascript -e set volume with output muted"


def test_the_microphone_mutes_to_zero_and_comes_back(mac):
    media.set_mute(True, media.MIC)
    assert mac.changed[-1] == "osascript -e set volume input volume 0"
    mac.answers["osascript -e get volume settings"] = VOLUME.replace("input volume:75", "input volume:0")
    assert media.audio(media.MIC) == (0, True)
    media.set_mute(False, media.MIC)
    assert mac.changed[-1] == "osascript -e set volume input volume 75"  # the level it had before


def test_who_has_the_microphone(mac, monkeypatch):
    monkeypatch.setattr(macos_audio, "input_running", lambda: True)
    assert media.mic_user() == "an app" and media.mic_in_use()
    monkeypatch.setattr(capture, "OPEN", {"mics": 1})  # Jarvis records itself: another app can't be told apart
    assert media.mic_user() == ""
    monkeypatch.setattr(capture, "OPEN", {"mics": 0})
    monkeypatch.setattr(macos_audio, "input_running", lambda: False)
    assert media.mic_user() == ""


# ---------- players ----------

def test_spotify_through_applescript_and_anything_else_through_the_media_keys(mac):
    assert media.players() == ["Spotify", macos_media.KEYS]
    assert media.pick_player("pause") == "Spotify" and media.status("Spotify") == "Playing"
    media.player_command("pause")
    assert mac.changed[-1] == 'osascript -e tell application "Spotify" to pause'
    mac.answers['osascript -e application "Spotify" is running'] = "false"
    assert media.pick_player("pause") == macos_media.KEYS and media.status(macos_media.KEYS) == "Unknown"
    media.player_command("toggle")
    media.player_command("next")
    assert mac.changed[-2:] == ["media key 16", "media key 17"]


def test_what_is_playing(mac):
    mac.answers['osascript -e tell application "Spotify" to (name of current track) & "\\n" & '
                '(artist of current track)'] = "Night Drive\nThe Made Up Band"
    assert media.now_playing() == "Playing in Spotify: Night Drive by The Made Up Band."
    assert media.playing_track() == ("Night Drive", "The Made Up Band") and media.playing()
    mac.answers['osascript -e application "Spotify" is running'] = "false"
    assert media.now_playing() == "Nothing is playing in Music or Spotify." and not media.playing()


def test_brightness_on_the_macs_own_screen(mac, monkeypatch):
    level = {"now": 0.6}
    monkeypatch.setattr(macos_media, "_display_brightness", lambda: level["now"])
    monkeypatch.setattr(macos_media, "_set_display_brightness", lambda value: level.update(now=value))
    assert media.brightness() == 60
    assert media.set_brightness("-60") == media.MIN_BRIGHTNESS and level["now"] == pytest.approx(0.05)


# ---------- Wi-Fi, Bluetooth, power ----------

def test_wifi_and_bluetooth(mac):
    assert system.wifi_on() and system.info("wifi") == "You're connected to Campus Guest."
    system.set_wifi(False)
    assert mac.changed[-1] == "networksetup -setairportpower en0 off"
    mac.answers["networksetup -getairportnetwork en0"] = "You are not associated with an AirPort network."
    mac.answers["ipconfig getifaddr en0"] = "192.168.1.20"  # connected, but macOS hides the name
    assert "macOS shows Jarvis the network's name only with the Location permission" in system.info("wifi")
    assert system.info("bluetooth") == "Connected: Rekha's AirPods."
    system.set_bluetooth(False)
    assert mac.changed[-1] == "blueutil -p 0"


def test_power_on_a_mac(mac):
    assert system.power("lock") == "Locked."
    assert mac.changed[-2:] == ["key 12 down ctrl+logo", "key 12 up ctrl+logo"]  # Ctrl+Cmd+Q
    assert system.power("sleep") == "Going to sleep." and mac.changed[-1] == "pmset sleepnow"
    assert system.power("restart") == "Restarting."
    assert mac.changed[-1] == 'osascript -e tell application "System Events" to restart'
    with pytest.raises(tools.Unavailable, match="administrator"):
        system.info("cpu_temp")


def test_no_lock_runs_caffeinate_and_ends_only_its_own(mac, monkeypatch):
    started = []

    class Block:
        pid = 4321

        def wait(self, timeout=0):
            return 0

    monkeypatch.setattr(system, "LAUNCH", lambda args, **kw: started.append(args) or Block())
    until = system.set_no_lock(True, 1)
    assert started == [["caffeinate", "-d", "-i", "-t", "3600"]] and until > time.time()
    killed = []
    monkeypatch.setattr(system.os, "killpg", lambda pid, sig: killed.append(pid))
    mac.answers["ps -p 4321 -o command="] = "caffeinate -d -i -t 3600"
    system.set_no_lock(False)
    assert killed == [4321] and system.no_lock_until() == 0.0
    system.set_no_lock(True, 1)
    mac.answers["ps -p 4321 -o command="] = "/Applications/Some.app/Contents/MacOS/Some"  # the id was reused
    killed.clear()
    system.set_no_lock(False)
    assert killed == []  # never a process that isn't ours


# ---------- the machine's numbers ----------

def test_battery_memory_uptime_and_cpu(mac):
    assert system.info("battery") == "Battery is at 80 %, discharging. About 4 hours 12 minutes left."
    assert system.info("memory") == "Using 11.1 of 16 GB of memory."  # 16 GB less 320000 free pages of 16 kB
    assert system.info("uptime") == "Up for 2 hours 5 minutes."
    with pytest.raises(ValueError):  # v1.48 (D334): which app uses the most is the terminal's (ps), not a topic
        system.info("top_cpu")
    numbers = system.numbers()
    assert numbers["battery"] == 80 and numbers["charging"] is False and numbers["heat"] is None
    assert numbers["memory"] == 69
    mac.answers["pmset -g batt"] = "Now drawing from 'AC Power'"  # a Mac with no battery
    assert system.info("battery") == "This computer has no battery." and system.numbers()["charging"] is None


# ---------- sound devices ----------

def test_devices_headphones_or_speakers(mac, monkeypatch):
    names = {"output": "MacBook Pro Speakers", "input": "MacBook Pro Microphone"}
    monkeypatch.setattr(macos_audio, "_switch", lambda direction: names[direction])
    assert devices.defaults() == ("MacBook Pro Speakers", "MacBook Pro Microphone")
    assert devices.output_kind("MacBook Pro Speakers") == "speakers"
    assert devices.output_kind("Rekha's AirPods Pro") == "headphones"
    assert devices.is_bluetooth("Rekha's AirPods Pro") and not devices.is_bluetooth("MacBook Pro Microphone")
    assert devices.media_playing() is False  # hands-free on a Mac means headphones: nothing reaches the mic
    devices.cleanup()  # nothing to put back on a Mac


def test_a_device_change_is_noticed_by_polling(mac, monkeypatch):
    seen = iter([("Speakers", "Mic"), ("Speakers", "Mic"), ("AirPods", "Mic")])
    monkeypatch.setattr(macos_audio, "defaults", lambda: next(seen))
    monkeypatch.setattr(macos_audio, "POLL_S", 0)
    changes = []

    async def changed():
        changes.append(1)
        raise asyncio.CancelledError  # one change is enough: stop watching

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(devices.watch_devices(changed))
    assert changes == [1]


# ---------- on a real Mac only (GitHub's macos-latest runner) ----------

@pytest.mark.real_mac
@pytest.mark.skipif(sys.platform != "darwin", reason="reads the real macOS")
def test_the_real_mac_answers_its_numbers(monkeypatch):
    """Read-only: the real tools answer in the shapes parsed above. Nothing is changed."""
    monkeypatch.setattr(tools, "EXEC", tools._exec)  # conftest blocks programs; these only read
    assert system.info("memory").startswith("Using ") and system.info("uptime").startswith("Up for ")
    assert system.info("battery")  # a runner may have no battery: then it says so
    assert 0 <= system.numbers()["cpu"] <= 100
    level, _muted = media.audio()
    assert 0 <= level <= 100


# ---------- the testers' report (usertests/macos.py) ----------

def test_the_testers_report_runs_clean_on_a_fake_mac(mac, monkeypatch, capsys, tmp_path):
    """usertests/macos.py --report on the fake Macs of this file, test_macos_desktop.py and test_macos_apps.py
    (its app folders): every check answers (PASS or a SKIP for a permission, or Chrome not installed), none breaks;
    and nothing personal goes into its lines."""
    from jarvis.browser import profiles
    from jarvis.core import paths as paths_module
    from jarvis.hands import macos, macos_apps
    from tests.test_macos_apps import BUNDLES, make_bundle
    from tests.test_macos_desktop import FakeMac as DesktopMac
    from usertests import macos as tester

    DesktopMac().install(monkeypatch)
    for folder, bundles in BUNDLES.items():  # part 4: the Mac's apps (and Finder, outside the app folders)
        for name, bundle_id, extra in bundles:
            make_bundle(tmp_path / folder, name, bundle_id, extra)
    finder = make_bundle(tmp_path / "CoreServices", "Finder", "com.apple.finder", {})
    folders = tuple(str(tmp_path / folder) for folder in ("Applications", "Applications/Utilities"))
    monkeypatch.setattr(macos_apps, "FOLDERS", folders)
    monkeypatch.setattr(macos_apps, "EXTRA", (str(finder),))
    monkeypatch.setattr(macos_apps, "_CACHE", {"stamp": None, "apps": {}})
    monkeypatch.setattr(macos_apps, "_default_browser", lambda: "com.google.Chrome")
    monkeypatch.setattr(profiles, "_mac_chrome_command", lambda: "")  # no real `ps` from a test
    monkeypatch.setattr(macos, "_screen_trusted", lambda: False)  # pictures: a SKIP, as without the permission
    monkeypatch.setattr(macos_audio, "_switch", lambda direction: {"output": "Rekha's AirPods",
                                                                    "input": "MacBook Pro Microphone"}[direction])
    monkeypatch.setattr(macos_audio, "input_running", lambda: False)
    monkeypatch.setattr(macos_media, "_display_brightness", lambda: 0.5)
    monkeypatch.setattr(tester, "_bridge", lambda: "darwin-arm64 (not downloaded in a test)")
    mac.answers['osascript -e tell application "Spotify" to (name of current track) & "\\n" & '
                '(artist of current track)'] = "Night Drive\nThe Made Up Band"
    monkeypatch.setattr(tester, "LINES", [])
    # the socket check measures the Mac's own short temporary folder, not the test's long one (conftest sets it)
    monkeypatch.delenv("XDG_RUNTIME_DIR")
    monkeypatch.setattr(paths_module.tempfile, "gettempdir", lambda: "/var/folders/ab/cdefgh/T")
    tester.report()
    lines = tester.LINES
    assert not [line for line in lines if line.startswith("FAIL")], "\n".join(lines)
    assert any("desktop backend: macos" in line for line in lines)
    assert any(line.startswith("SKIP") and "pictures" in line for line in lines)
    report = "\n".join(lines)
    for private in ("Campus Guest", "Rekha", "AirPods", "Shopping", "Inbox", "Google Chrome Helper", "Night Drive"):
        assert private not in report  # a network, a person's device, window titles, a program's name
