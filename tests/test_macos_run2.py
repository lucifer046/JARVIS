"""Tests for the bugs found by the second Mac run (2026-12-12 evening, F416 to F435 in docs/fixes/BUGS.md).

Each test names its bug. Everything runs on fakes: a fake Mac answers each macOS program with its real output (ps,
lsof, sysctl, osascript), and the Linux behaviour each fix sits next to is checked to be unchanged where it matters.
Every name, folder and title here is made up.
"""

import asyncio
import json
import subprocess
import time
from pathlib import Path

import pytest

from jarvis.core import config, platform
from jarvis.hands import tools

ROOT = Path(__file__).resolve().parents[1]


class Programs:
    """A fake machine's programs: each command line (joined with spaces) -> its output; the ones run, written down.
    A command missing from the table fails as a program that exits 1 would."""

    def __init__(self, monkeypatch, answers: dict, system: str = "macos", default: str | None = None):
        """default: the output of a command missing from the table (None: it fails, exit code 1)."""
        self.answers, self.ran, self.default = answers, [], default
        monkeypatch.setattr(platform, "system", lambda: system)
        monkeypatch.setattr(tools, "EXEC", self.exec)

    def exec(self, args, timeout, stdin):
        """Answer one command from the table."""
        line = " ".join(args)
        self.ran.append(line)
        if line in self.answers or self.default is not None:
            return subprocess.CompletedProcess(args, 0, self.answers.get(line, self.default), "")
        return subprocess.CompletedProcess(args, 1, "", "no such process")


PS_TABLE = """  101     1 ??          9000 /System/Library/CoreServices/Finder.app/Contents/MacOS/Finder
  200     1 ??         20000 /System/Applications/Utilities/Terminal.app/Contents/MacOS/Terminal
  210   200 ttys003     3000 -zsh
  220   210 ttys003    90000 claude --name dark-mode
  230   210 ttys004     8000 claude -p summarise
  300     1 ??          4000 /usr/libexec/helperd
"""


# ---------- F421, F422: coding agents on a Mac ----------

def test_a_mac_reads_processes_from_ps_and_lsof(monkeypatch):
    """F421: a Mac has no /proc; the process helpers ask ps and lsof, as Claude Code itself does."""
    from jarvis.hands import coding_agents as ca
    from jarvis.hands import macos_system

    monkeypatch.setattr(ca, "processes", lambda: macos_system.processes() if ca._mac() else [])  # conftest: none
    Programs(monkeypatch, {
        "ps -axww -o pid=,ppid=,tty=,rss=,args=": PS_TABLE,
        "ps -o ppid= -p 220": "  210",
        "ps -o args= -p 210": "-zsh",
        "env TZ=UTC ps -o lstart= -p 220": "Sat Dec 12 17:10:05 2026",
        "ps -o tty= -p 220": "ttys003",
        "ps -o tty= -p 300": "??",
        "lsof -a -p 220 -d cwd -Fn": "p220\nfcwd\nn/Users/rekha/Documents/site",
    })
    procs = {p["pid"]: p for p in ca.processes()}
    assert procs[220]["comm"] == "claude" and procs[220]["args"] == ["claude", "--name", "dark-mode"]
    assert procs[101]["comm"] == "Finder" and procs[220]["rss"] == 90000
    assert ca.parent(220) == 210 and ca.comm(210) == "-zsh"
    assert ca.started(220) == "Sat Dec 12 17:10:05 2026"
    assert ca.has_tty(220) and not ca.has_tty(300) and not ca.has_tty(999)
    assert ca.cwd(220) == "/Users/rekha/Documents/site" and ca.cwd(999) == ""


def test_a_mac_claude_code_session_is_listed_by_its_procstart(monkeypatch, tmp_path):
    """F421 (12-12 22:28): "what is my agent doing?" said no agent was running while one was. Its session file's
    procStart is matched against `TZ=UTC ps -o lstart=`; a reused pid (another start time) is still left out."""
    from jarvis.hands import claude_sessions

    monkeypatch.setattr(claude_sessions, "home", lambda: tmp_path / ".claude")
    (tmp_path / ".claude" / "sessions").mkdir(parents=True)
    for pid, start in ((220, "Sat Dec 12 17:10:05 2026"), (221, "Fri Dec 11 09:00:00 2026")):
        (tmp_path / ".claude" / "sessions" / f"{pid}.json").write_text(json.dumps({
            "pid": pid, "sessionId": f"s{pid}", "cwd": "/Users/rekha/Documents/site", "startedAt": 1,
            "procStart": start, "entrypoint": "cli", "kind": "interactive", "status": "busy", "name": "dark-mode"}))
    Programs(monkeypatch, {"env TZ=UTC ps -o lstart= -p 220": "Sat Dec 12 17:10:05 2026",
                           "env TZ=UTC ps -o lstart= -p 221": "Sat Dec 12 18:00:00 2026",
                           "ps -axww -o pid=,ppid=,tty=,rss=,args=": ""})
    assert [agent.pid for agent in claude_sessions.sessions()] == [220]


def test_a_mac_starts_an_agent_in_a_new_terminal_window(monkeypatch):
    """F422: uwsm-app and xdg-terminal-exec exist only on Linux; a Mac opens Terminal with the line as an
    argument of the script (quoted for the shell), never written into it."""
    from jarvis.hands import coding_agents as ca

    fake = Programs(monkeypatch, {}, default="")
    ca._launch("/Users/rekha/My Site", ["claude", "--name", "dark-mode", "add dark mode; rm -rf ~"])
    line = fake.ran[-1]
    assert line.startswith("osascript -e on run argv") and "uwsm-app" not in line
    assert line.endswith("cd '/Users/rekha/My Site' && claude --name dark-mode 'add dark mode; rm -rf ~'")
    assert "do script (item 1 of argv)" in line


def test_a_mac_finds_the_terminal_window_of_an_agent_by_its_tab(monkeypatch):
    """F421: Terminal draws every window from one process; it says which window's tab has the agent's tty."""
    from jarvis.hands import coding_agents as ca
    from jarvis.hands import desktop

    Programs(monkeypatch, {"ps -o tty= -p 220": "ttys003"})
    windows = [desktop.Window(str(n), "com.apple.Terminal", f"zsh {n}", "", True, 0, False, n, pid=200)
               for n in (41, 42)]
    monkeypatch.setattr(desktop, "windows", lambda hidden=False: windows)
    asked = []
    monkeypatch.setattr(ca.macos_apps, "terminal_window", lambda tty, select=False: asked.append(tty) or "42")
    assert ca.window_above({220}).address == "42" and asked == ["ttys003"]


def test_a_mac_types_nothing_when_terminal_wont_pick_the_agents_tab(monkeypatch):
    """F421: keys must never land in another tab: when Terminal can't be asked to show the agent's tab (Jarvis not
    allowed to control it yet), nothing is typed."""
    from jarvis.hands import coding_agents as ca
    from jarvis.hands import desktop

    Programs(monkeypatch, {"ps -o tty= -p 220": "ttys003"})
    window = desktop.Window("42", "com.apple.Terminal", "zsh", "", True, 0, False, 0, pid=200)
    monkeypatch.setattr(ca, "_window_of", lambda agent: window)
    monkeypatch.setattr(ca.macos_apps, "terminal_window", lambda tty, select=False: "")
    agent = ca.Agent(name="", kind="claude", status="working", folder="/Users/rekha/site", pid=220)
    with pytest.raises(RuntimeError, match="so I typed nothing"):
        ca._focus(agent)


def test_the_mac_claude_desktop_app_is_found(monkeypatch):
    """F423: the Mac app's bundle id is com.anthropic.claudefordesktop; Linux's class still matches."""
    from jarvis.hands import claude_desktop, desktop

    for app in ("com.anthropic.claudefordesktop", "com.anthropic.Claude"):
        found = desktop.Window("9", app, "Claude", "", True, 0, False, 0)
        monkeypatch.setattr(desktop, "windows", lambda hidden=False, w=found: [w])
        assert claude_desktop.window() is found


def test_jarvis_is_the_folder_jarvis_runs_from_when_no_root_has_it(tmp_path):
    """F432: "ask Claude Code to check Jarvis's logs" found no project (the checkout was outside agents.roots).
    A root that has a Jarvis folder still wins (the Arch owner's ~/Documents/Jarvis)."""
    from jarvis.actions import agent_jobs

    (tmp_path / "Documents" / "site").mkdir(parents=True)
    config.set_value("agents.roots", [str(tmp_path / "Documents")])
    assert agent_jobs.project("jarvis") == agent_jobs.CODE_DIR == ROOT
    (tmp_path / "Documents" / "Jarvis").mkdir()
    assert agent_jobs.project("jarvis") == (tmp_path / "Documents" / "Jarvis").resolve()


# ---------- F431, F433, F417, F418, F420: apps and windows on a Mac ----------

@pytest.fixture
def mac(monkeypatch):
    from tests.test_macos_desktop import FakeMac

    return FakeMac().install(monkeypatch)


def test_a_mac_counts_its_open_apps_and_their_windows(mac, monkeypatch):
    """F431 (22:50): "how many apps are running?" got "no open windows". The apps in the Dock are counted, with
    their windows: minimised ones, one on another desktop, an app with none; Jarvis's own app is left out."""
    from jarvis.actions import desktop as desktop_actions
    from jarvis.hands import macos, macos_apps

    mac.listed.append({"id": 80, "app": "com.google.Chrome", "title": "Docs", "pid": 400, "box": (0, 25, 900, 700),
                       "layer": 0, "onscreen": False})  # on another desktop: Accessibility doesn't list it
    for elements in mac.elements.values():
        for element in elements:
            element["AXSubrole"] = "AXStandardWindow"
    monkeypatch.setattr(macos_apps, "dock_apps", lambda: [
        {"pid": 400, "name": "Google Chrome", "bundle": "com.google.Chrome", "hidden": False},
        {"pid": 600, "name": "TextEdit", "bundle": "com.apple.TextEdit", "hidden": False},
        {"pid": 101, "name": "Finder", "bundle": "com.apple.finder", "hidden": False},
        {"pid": 500, "name": "Jarvis", "bundle": "local.jarvis.launcher", "hidden": False}])
    assert [(a["name"], a["windows"], a["minimized"], a["elsewhere"]) for a in macos.running_apps()] == [
        ("Google Chrome", 2, 0, 1), ("TextEdit", 1, 1, 0), ("Finder", 0, 0, 0)]
    said = desktop_actions._list_windows()
    assert said.startswith("3 apps are open, with 3 windows: Google Chrome (2 windows, 1 on another desktop)")
    assert "TextEdit (1 window, 1 minimised)" in said and "Finder (no window)" in said
    assert "Workspace" not in said


def test_linux_still_lists_windows_by_workspace(monkeypatch):
    """F431 changes nothing on Hyprland: no app list there, the workspace grouping as before."""
    from jarvis.actions import desktop as desktop_actions
    from jarvis.hands import desktop

    fake = type("Hypr", (), {"windows": staticmethod(lambda: [
        desktop.Window("0x1", "code", "main.py", "2", False, 0, False, 0)]),
        "own_windows": staticmethod(lambda: [])})  # F496: the list names the control panel when it is open
    monkeypatch.setattr(desktop, "BACKEND", {"module": fake, "name": "hyprland"})
    assert desktop_actions._list_windows() == 'Workspace 2: code "main.py".'


def test_a_mac_screenshot_is_taken_even_with_no_window_listed(mac, monkeypatch):
    """F433 (22:49): "send me a screenshot" said "your screen is empty" (the list leaves out Jarvis's own windows,
    which were all that showed); a Mac's screen always has something on it."""
    from jarvis.hands import screen

    mac.listed = []
    monkeypatch.setattr(screen.desktop, "wake_screen", lambda: False)
    monkeypatch.setattr(screen, "_switch_and_grab", lambda *a: (b"jpeg", {}))
    assert screen.peek().image == b"jpeg"


def test_a_mac_app_that_ignores_focus_is_opened_with_open_b(mac, monkeypatch):
    """F417 (22:25): System Settings "open, but I couldn't bring it to the front": macOS ignored the raise and
    focus raised nothing. Then `open -b` is tried, as a Dock click, and checked again."""
    from jarvis.hands import apps, desktop

    launched = []
    monkeypatch.setattr(apps, "launch", lambda args: launched.append(args) or setattr(mac, "front", 400))
    monkeypatch.setattr(apps, "MAC_FOCUS_WAIT_S", 0.05)
    chrome = apps.App("com.google.Chrome", "Google Chrome", "", {"com.google.chrome"})
    window = next(w for w in desktop.windows() if w.app == "com.google.Chrome")
    assert apps._mac_forward(chrome, window) == "Google Chrome is in front."  # the raise changed nothing (front 300)
    assert mac.activated == [400] and launched == [["open", "-b", "com.google.Chrome"]]


def test_a_mac_minimise_is_checked_by_the_window_state_and_undone(mac):
    """F418 (22:25): "minimize System Settings" said it didn't take effect: the check wanted Hyprland's hidden
    workspace. Now the window's own minimised state; undo brings it back from the Dock."""
    from jarvis.actions import desktop as _registers  # noqa: F401 (registers window.minimize)
    from jarvis.actions.registry import get
    from jarvis.hands import desktop

    spec, args = get("window.minimize"), {"address": "41"}
    saved = spec.snapshot(args)
    spec.run(args)
    assert mac.elements[300][0]["AXMinimized"] and spec.verify(args, None)
    assert desktop.minimized(desktop.find("41"))
    spec.undo(args, saved)
    assert mac.elements[300][0]["AXMinimized"] is False


def test_a_mac_window_whose_title_changed_or_on_another_desktop_is_still_found(mac, monkeypatch):
    """F420 (22:29): "maximize the terminal": "that window of com.apple.Terminal isn't there any more". An app's
    only window is used though its title changed; one on another desktop is looked for after its app comes
    forward; the message names the app, not its bundle id."""
    from jarvis.hands import desktop, macos, macos_apps

    monkeypatch.setattr(macos, "SPACE_WAIT_S", 0.05)
    window = desktop.find("41")
    mac.elements[300][0].update(AXPosition=(0, 0), AXTitle="claude: working")  # moved, and a new title
    assert macos._element(window) is mac.elements[300][0]
    mac.elements[300] = []  # another desktop: no Accessibility window until it shows
    monkeypatch.setattr(macos_apps, "name_of", lambda bundle: "Notes")
    with pytest.raises(LookupError, match="that window of Notes isn't there any more"):
        macos._element(window)
    assert mac.activated == [300]  # its app was brought forward first


# ---------- F424, F425, F430: other Mac gaps ----------

def test_a_mac_opens_files_with_open(monkeypatch, tmp_path):
    """F424: files.open ran xdg-open, which a Mac doesn't have."""
    from jarvis.actions import files
    from jarvis.hands import apps

    launched = []
    monkeypatch.setattr(platform, "system", lambda: "macos")
    monkeypatch.setattr(apps, "launch", launched.append)
    monkeypatch.setattr(files, "_target", lambda args: tmp_path / "notes.txt")
    files._open({})
    assert launched == [["open", str(tmp_path / "notes.txt")]]


def test_a_mac_health_check_reads_sysctl_and_names_what_it_cant_check(monkeypatch):
    """F425: "why is my computer slow?" read /proc and systemd on a Mac and found nothing. The load comes from
    sysctl, the busiest program from ps, Low Power Mode is a finding, I/O wait and services are named skipped,
    and ping gets a Mac's own timeout flag."""
    from jarvis.actions import diagnose, routines

    monkeypatch.setattr("os.cpu_count", lambda: 4)
    monkeypatch.setattr(routines, "battery", lambda: (None, False))
    monkeypatch.setattr(routines, "cpu_hot", lambda: None)
    Programs(monkeypatch, {
        "sysctl -n vm.loadavg": "{ 9.20 7.10 5.00 }",
        "ps -Aww -o %cpu=,args= -r": " 97.0 /Applications/Xcode.app/Contents/MacOS/Xcode\n  3.0 -zsh",
        "ps -Aww -o %mem=,args= -m": " 40.0 /Applications/Xcode.app/Contents/MacOS/Xcode",
        "sysctl -n hw.memsize": str(16 * 2**30),
        "vm_stat": "Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages free: 600000.\n",
        "sysctl -n vm.swapusage": "total = 2048.00M  used = 1500.00M  free = 548.00M  (encrypted)",
        "pmset -g": " lowpowermode 1\n",
        "ping -c 1 -t 2 1.1.1.1": "64 bytes from 1.1.1.1: icmp_seq=0 ttl=57 time=20.1 ms",
    })
    monkeypatch.setattr(diagnose, "CHECKS", [diagnose.check_cpu, diagnose.check_memory, diagnose.check_iowait,
                                             diagnose.check_heat_and_power, diagnose.check_services,
                                             diagnose.check_network])  # not the disk or tabs of this machine
    report = diagnose.diagnose()
    problems = [f["problem"] for f in report["findings"]]
    assert problems[0] == "the CPU is overloaded (load 9.20 on 4 cores)" and "Xcode (97 %)" in \
        report["findings"][0]["fix"]
    assert "Low Power Mode is on, which slows the Mac down" in problems
    assert "73 % of swap is in use (the Mac is paging to disk)" in problems
    assert not any("internet" in p for p in problems)
    assert {s.split(":")[0] for s in report["skipped"]} == {"check_iowait", "check_services"}


def test_a_mac_lists_its_listening_ports_from_lsof(monkeypatch):
    """F425: the port list was empty while Jarvis's own web UI listened. lsof gives the ports and their programs;
    one on this computer only is told apart from one open to the network."""
    from jarvis.actions import sysadmin

    monkeypatch.setenv("HOME", "/Users/rekha")
    Programs(monkeypatch, {
        "lsof -nP -iTCP -sTCP:LISTEN -Fpn": "p700\nf12\nn*:8766\nn127.0.0.1:5173\np701\nf3\nn[::1]:5173",
        "ps -p 700 -o command=": "/Users/rekha/.local/share/jarvis/.venv/bin/python main.py",
        "lsof -a -p 700 -d cwd -Fn": "p700\nfcwd\nn/Users/rekha/.local/share/jarvis",
    })
    assert sysadmin.listening(include_local=True) == {8766: ("pid:700", True), 5173: ("pid:701", False)}
    assert sysadmin._ports({"port": "8766"}) == \
        "Port 8766: python main.py in ~/.local/share/jarvis, process 700, open to your network."
    assert sysadmin.check_ports()[0][1].startswith("1 port is open to your network (tcp 8766")


def test_a_mac_counts_jarvis_own_memory_from_ps(monkeypatch):
    """F430: own_memory_kb read /proc ("No such file or directory" on a Mac); ps gives every parent and RSS."""
    from jarvis.ipc import commands

    Programs(monkeypatch, {"ps -axww -o pid=,ppid=,tty=,rss=,args=": (
        "  700     1 ??  300000 python main.py\n  710   700 ??   50000 claude -p\n"
        "  711   710 ??   10000 node mcp\n  800     1 ??  999999 /Applications/Other.app/Contents/MacOS/Other")})
    assert commands.own_memory_kb(700) == 360000


# ---------- F434: a long request cut off by the mic's limit ----------

class Talk:
    """Just enough of a Conversation for joining cut-off words: what it said, the kept words."""

    def __init__(self):
        self.cut_off, self.said = (0.0, "", ""), []

    async def speak(self, text):
        self.said.append(text)


def test_a_request_cut_by_the_limit_waits_for_the_rest(monkeypatch):
    """F434 (22:52): the 60 s limit cut "… after analyzing just update the" and it was acted on as if complete.
    Its words are kept, Jarvis says where it stopped, and the next request is joined on without an "and"."""
    from jarvis.services import controls

    conv = Talk()
    controls.LIMIT["cut"] = True
    assert asyncio.run(controls.join_cut_off(conv, "ask claude code to read the logs and after analyzing just "
                                                   "update the", "voice")) is None
    assert conv.said == ['I stopped listening after a minute, at "after analyzing just update the". Say the rest.']
    joined = asyncio.run(controls.join_cut_off(conv, "bugs file with what you found", "voice"))
    assert joined == ("ask claude code to read the logs and after analyzing just update the bugs file with what "
                      "you found")
    assert not controls.LIMIT["cut"] and conv.cut_off[1] == ""


def test_stop_after_a_cut_request_drops_the_kept_words():
    from jarvis.services import controls

    controls.LIMIT["cut"] = False
    conv = Talk()
    conv.cut_off = (time.monotonic(), "close chrome" + controls.LIMITED, "voice")
    assert asyncio.run(controls.join_cut_off(conv, "stop", "voice")) == "stop"


# ---------- F416: the brain is told which computer it is on ----------

def test_the_brain_is_told_it_is_on_a_mac_and_to_close_tabs_with_cmd_w(monkeypatch):
    """F416: both prompts said "Linux laptop (Arch, Omarchy, Hyprland)" and Ctrl+W on a Mac. Linux's words stay."""
    from jarvis.brain.claude import prompts

    monkeypatch.setattr(platform, "system", lambda: "macos")
    mac_prompt, mac_coding = prompts.system_prompt(hard=True), prompts.coding_prompt()
    # F497: a tab is closed with browser close_tab; the shortcut is only for the tab in front with no site named
    assert "'s Mac (macOS)." in mac_prompt and "cmd+w." in mac_prompt and "close_tab" in mac_prompt
    assert "Linux" not in mac_prompt and "'s Mac: you run their coding agents" in mac_coding
    monkeypatch.setattr(platform, "system", lambda: "linux")
    linux = prompts.system_prompt(hard=True)
    assert "'s Linux laptop (Arch, Omarchy, Hyprland)." in linux and "ctrl+w." in linux
    assert "'s Linux laptop: you run their coding agents" in prompts.coding_prompt()


# ---------- F428, F429 and Tailscale being optional ----------

def test_the_pairing_error_says_how_to_install_qrencode(monkeypatch):
    """F428 (22:38): the Phone page said only "qrencode isn't installed"; now the command that installs it."""
    from jarvis.hands import tools as hand_tools
    from jarvis.ipc import devices

    monkeypatch.setattr(platform, "system", lambda: "macos")

    def missing(args, timeout, stdin):
        raise hand_tools.Unavailable("qrencode isn't installed")

    monkeypatch.setattr(hand_tools, "EXEC", missing)
    with pytest.raises(hand_tools.Unavailable, match="qrencode isn't installed: brew install qrencode$"):
        devices.qr_rows("code")


def test_install_sh_and_setup_install_the_same_mac_tools_and_doctor_checks_qrencode():
    """F428: qrencode is in install.sh (the Mac's and Arch's lists), in setup.py's Homebrew step (it runs on every
    update, so a Mac set up before gets it), and in the doctor's tools on both systems."""
    import setup

    script = (ROOT / "install.sh").read_text(encoding="utf-8")
    mac_line = next(line for line in script.splitlines() if line.startswith("MAC_PACKAGES="))
    pairs = dict(pair.split(":") for pair in mac_line.split("=", 1)[1].strip('"').split())
    assert pairs == setup.MAC_BREW and "qrencode" in pairs
    assert " qrencode)" in script and "tailscale" not in mac_line.lower()
    assert "qrencode" in platform.TOOLS_ON_MAC and "qrencode" in platform.TOOLS_ON_ARCH


def test_setup_installs_only_the_missing_mac_tools(monkeypatch):
    import setup

    ran = []
    monkeypatch.setattr(setup.shutil, "which", lambda name: None if name in ("qrencode", "blueutil") else f"/b/{name}")
    monkeypatch.setattr(setup, "run", ran.append)
    assert setup.install_mac_tools() == "installed blueutil, qrencode"
    assert ran == [["/b/brew", "install", "blueutil", "qrencode"]]


def test_tailscale_inside_the_mac_app_is_found(monkeypatch, tmp_path):
    """F429: the Mac app keeps its command inside Tailscale.app; on Linux (and with tailscale on the PATH) the
    plain command is used as before."""
    from jarvis.ipc import devices

    app = tmp_path / "Tailscale"
    app.write_text("")
    monkeypatch.setattr(devices, "MAC_TAILSCALE", str(app))
    monkeypatch.setattr(tools, "have", lambda name: False)
    monkeypatch.setattr(platform, "system", lambda: "macos")
    assert devices.tailscale_command() == str(app)
    monkeypatch.setattr(platform, "system", lambda: "linux")
    assert devices.tailscale_command() == "tailscale"


def test_tailscale_is_optional_phone_access_says_wifi_without_a_warning():
    """Tailscale is optional on every system: without it the phone works on the same Wi-Fi, which is no problem."""
    source = (ROOT / "jarvis" / "ipc" / "phone.py").read_text(encoding="utf-8")
    assert '" It works on this Wi-Fi."' in source and "Tailscale isn't running" not in source
    page = (ROOT / "ui" / "web" / "src" / "pages" / "Devices.vue").read_text(encoding="utf-8")
    assert "optional, off: this Wi-Fi only" in page and "mobile data won't work" not in page


# ---------- shared fixes: the stop-share rule (F435), the song's title (F426), shutdown (F427), EOF (F419) ----------

@pytest.mark.parametrize("said", ["turn off the screen share in the meet", "stop presenting on this call",
                                  "stop sharing my screen", "turn off my screen share"])
def test_stopping_a_share_may_name_the_call(said):
    """F435 (a Mac): "turn off the screen share in the Meet" matched no rule and Claude refused it."""
    from jarvis.brain.fastpath import web_rules

    assert web_rules._share(said) == ("share.stop", {})


def test_the_songs_title_is_waited_for_after_the_site_name(monkeypatch):
    """F426 (22:26): "Playing YouTube Music.": the tab still had the site's own title when it was read."""
    from jarvis.actions import music

    titles = iter(["YouTube Music", "YouTube Music", "Kesariya - YouTube Music"])
    monkeypatch.setattr(music.obu, "evaluate", lambda *a, **k: next(titles))
    monkeypatch.setattr(music.time, "sleep", lambda s: None)
    assert music.title_of("Default", 1) == "Kesariya"
    monkeypatch.setattr(music.obu, "evaluate", lambda *a, **k: "YouTube Music")
    monkeypatch.setattr(music, "TITLE_WAIT_S", 0.0)
    assert music.title_of("Default", 1) == ""  # the caller then says the song as asked


def test_a_brain_that_ends_while_jarvis_shuts_down_says_nothing(monkeypatch):
    """F427 (22:24): quitting mid-answer spoke "the brain process stopped: no details; Groq is paused"."""
    from jarvis.services import brain_turn

    monkeypatch.setattr(brain_turn, "SHUTDOWN_GRACE_S", 0.0)
    state = type("State", (), {"facts": {"stopping": True}})()
    conv = type("Conv", (), {"state": state})()
    assert asyncio.run(brain_turn._shutting_down(conv))
    state.facts["stopping"] = None
    assert not asyncio.run(brain_turn._shutting_down(conv))


def test_a_browser_eof_is_a_lost_connection_tried_again(monkeypatch):
    """F419 (22:27): "browser: EOF" failed the close; it is a lost connection, so call() reconnects and retries."""
    from jarvis.browser import obu

    monkeypatch.setattr(obu, "binary", lambda: "obu")
    monkeypatch.setattr(obu, "RUN", lambda args, timeout: (1, json.dumps({"error": "EOF"}), ""))
    with pytest.raises(obu.NotConnected):
        obu.command(["finalize-tabs"])
    monkeypatch.setattr(obu, "RUN", lambda args, timeout: (1, json.dumps({"error": "tab 3 not found"}), ""))
    with pytest.raises(obu.Unavailable, match="browser: tab 3 not found"):
        obu.command(["finalize-tabs"])
