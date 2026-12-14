"""v1.36 parts 4-8 (D198): things running in the background, watched; Jarvis speaks only when one of them changes.
Part 4: the coding agent supervisor (waiting too long, stuck, finished while you were busy or away). The agents, their
files' change times and the conversation are fakes; nothing real is read, started or spoken."""

import asyncio

import pytest

from jarvis.actions import agents, sysadmin
from jarvis.core import config
from jarvis.hands.coding_agents import Agent
from jarvis.services import delivery, watch_jobs
from tests.test_delivery import Conv

REAL_FAILED_UNLOCKS = watch_jobs.failed_unlocks  # taken at import, before conftest's fake replaces it in each test


@pytest.fixture
def desk(monkeypatch):
    """Agents as the supervisor sees them: a list you change between looks, and each one's file time."""
    config.set_value("routines.proactive", True)
    state = {"agents": [], "edited": {}, "answer": ("", "")}
    monkeypatch.setattr(agents, "live", lambda: list(state["agents"]))
    monkeypatch.setattr(watch_jobs, "changed_at", lambda agent: state["edited"].get(agent.pid, 0.0))
    monkeypatch.setattr(agents, "exchange", lambda agent: state["answer"])
    return state


def look(conv, now, away=False):
    """One look of the supervisor at time `now`."""
    asyncio.run(watch_jobs.agents_check(conv, away, now))


def claude(status="working", waiting_for=""):
    return Agent("", "claude", status, "/home/me/Documents/Jarvis", pid=101, waiting_for=waiting_for)


def test_an_agent_waiting_three_minutes_is_urgent_once(desk):
    conv = Conv()
    desk["agents"] = [claude("blocked", "permission")]
    look(conv, 1000)
    look(conv, 1000 + 120)
    assert conv.said == []  # two minutes: not yet
    look(conv, 1000 + 180)
    assert conv.said == ["Claude Code in Jarvis has been waiting for your answer for three minutes, sir."]
    look(conv, 1000 + 600)
    assert len(conv.said) == 1  # once per wait


def test_two_sessions_waiting_to_be_trusted_say_one_plain_line(desk):
    """F230: two terminals in one folder read the same; the trust wait is said in plain English, once."""
    conv = Conv()
    twin = Agent("", "claude", "blocked", "/home/me", pid=102, waiting_for="trust")
    desk["agents"] = [Agent("", "claude", "blocked", "/home/me", pid=101, waiting_for="trust"), twin]
    look(conv, 1000)
    look(conv, 1000 + 180)
    assert conv.said == ["Claude Code in me has been waiting three minutes for you to trust its folder, sir."]


def test_a_waiting_agent_reaches_the_phone_when_you_are_away(desk):
    conv = Conv()
    desk["agents"] = [claude("blocked")]
    look(conv, 1000, away=True)
    look(conv, 1200, away=True)
    assert conv.said == [] and [e["title"] for e in conv.published("nudge_phone")] == ["A coding agent needs you"]


def test_a_working_agent_with_nothing_new_for_fifteen_minutes_seems_stuck(desk):
    conv = Conv()
    desk["agents"], desk["edited"] = [claude("working")], {101: 1000.0}
    look(conv, 1000)
    look(conv, 1000 + 14 * 60)
    assert conv.said == []
    look(conv, 1000 + 15 * 60)
    assert conv.said == ["Claude Code in Jarvis seems stuck, sir: nothing new for fifteen minutes."]
    look(conv, 1000 + 20 * 60)
    assert len(conv.said) == 1
    desk["edited"][101] = 2300.0  # it moved again: a new stretch
    look(conv, 2300)
    look(conv, 2300 + 15 * 60)
    assert len(conv.said) == 2


def test_finished_while_you_were_busy_is_held_with_failures_noticed(desk):
    conv = Conv("in a call")
    desk["agents"] = [claude("working")]
    look(conv, 1000)
    desk["agents"], desk["answer"] = [claude("idle")], ("run the tests", "Done. 2 tests failed in test_api.py.")
    look(conv, 1030)
    conv.why = ""
    asyncio.run(delivery.tick(conv, away=False))
    assert conv.said == ["While you were in the call: Claude Code in Jarvis finished, and its answer mentions "
                         "failures."]


def test_finished_at_the_pc_or_followed_says_nothing(desk, monkeypatch):
    conv = Conv()
    desk["agents"] = [claude("working")]
    look(conv, 1000)
    desk["agents"] = [claude("idle")]
    look(conv, 1030)
    assert conv.said == [] and delivery.STATE["held"] == []  # free at the PC: you saw it
    busy = Conv("in a call")
    desk["agents"] = [claude("working")]
    look(busy, 1060)
    monkeypatch.setattr(watch_jobs, "_following", lambda key: True)  # Jarvis sent the prompt: the follower says it
    desk["agents"] = [claude("idle")]
    look(busy, 1090)
    assert delivery.STATE["held"] == []


def test_the_supervisor_is_off_with_its_kind(desk):
    config.set_value("proactive.kinds", ["welcome"])
    conv = Conv()
    desk["agents"] = [claude("blocked")]
    for _ in range(2):
        asyncio.run(watch_jobs.check(conv, False))
    assert conv.said == [] and watch_jobs.AGENTS == {}


# ---------- part 5: long jobs finished ----------

@pytest.fixture
def folder(monkeypatch):
    """The (temporary) Downloads folder, with the jobs kind on."""
    config.set_value("routines.proactive", True)
    path = watch_jobs.downloads()
    path.mkdir(parents=True, exist_ok=True)
    return path


def big(path, mb=60, age=60.0):
    """A file of `mb` megabytes (sparse: no real disk used), last written `age` seconds ago."""
    import os
    import time
    with path.open("wb") as stream:
        stream.truncate(mb * 1024 * 1024)
    os.utime(path, (time.time() - age, time.time() - age))


def jobs(conv, now=None):
    asyncio.run(watch_jobs.jobs_check(conv, False, now))


def test_a_big_download_is_said_once_when_it_stops_growing(folder):
    import time
    big(folder / "old.iso")  # there before: never announced
    conv = Conv()
    jobs(conv)
    (folder / "ubuntu.iso.crdownload").write_bytes(b"x")
    big(folder / "ubuntu.iso")
    jobs(conv)
    assert conv.said == []  # its .crdownload is still there: being written
    (folder / "ubuntu.iso.crdownload").unlink()
    jobs(conv)
    assert conv.said == []  # first look at its size
    jobs(conv, time.time())
    assert conv.said == ["The download of ubuntu.iso finished, sir."]
    jobs(conv)
    assert len(conv.said) == 1


def test_small_files_and_growing_ones_are_not_said(folder):
    conv = Conv()
    jobs(conv)
    (folder / "photo.jpg").write_bytes(b"x" * 1000)
    big(folder / "film.mkv", mb=80)
    jobs(conv)
    big(folder / "film.mkv", mb=90)  # still growing
    jobs(conv)
    assert conv.said == []


def test_a_sysadmin_terminal_is_said_when_its_command_ends(monkeypatch):
    """actions/sysadmin.py's wrapper: bash -c 'echo "Jarvis: $0"; …' <title> <command>; its child is the command."""
    from jarvis.actions import sysadmin
    from jarvis.hands import coding_agents
    config.set_value("routines.proactive", True)
    script = 'echo "Jarvis: $0"; "$@"; echo; read -rp "Done. Press Enter to close." _'
    import inspect
    assert f"script = '{script}'" in inspect.getsource(sysadmin._terminal) and script.startswith(watch_jobs.WRAPPER)
    procs = [{"pid": 500, "comm": "bash", "args": ["bash", "-c", script, "updating the system", "omarchy-update"]},
             {"pid": 501, "comm": "omarchy-update", "args": ["omarchy-update"]}]
    monkeypatch.setattr(coding_agents, "processes", lambda: list(procs))
    monkeypatch.setattr(coding_agents, "parent", lambda pid: 500 if pid == 501 else 1)
    conv = Conv()
    jobs(conv)
    assert conv.said == []  # still updating
    procs.pop()  # the update ended; the terminal waits for Enter
    jobs(conv)
    assert conv.said == ["Updating the system has finished, sir. Its terminal is still open."]
    jobs(conv)
    assert len(conv.said) == 1


# ---------- part 6: battery by time ----------

@pytest.fixture
def bat():
    """A fake /sys/class/power_supply/BAT1 that reports charge and current, like this ASUS."""
    from jarvis.actions import routines
    config.set_value("routines.proactive", True)
    folder = routines.POWER_SUPPLY / "BAT1"
    folder.mkdir(parents=True)

    def set_to(status="Discharging", charge=3_000_000, current=1_000_000):
        (folder / "status").write_text(status + "\n")
        (folder / "charge_now").write_text(f"{charge}\n")
        (folder / "current_now").write_text(f"{current}\n")
    set_to()
    return set_to


def battery(conv):
    asyncio.run(watch_jobs.battery_check(conv, False))


def test_the_minutes_left_are_said_at_thirty_and_ten(bat):
    from jarvis.actions import routines
    assert routines.battery_drain() == (3_000_000.0, 1_000_000.0)  # three hours at this rate
    conv = Conv()
    battery(conv)
    battery(conv)
    assert conv.said == []
    bat(charge=450_000)  # 27 minutes left
    battery(conv)
    battery(conv)
    assert conv.said == ["About twenty-five minutes of battery left at this rate, sir."]
    bat(charge=150_000)  # 9 minutes
    battery(conv)
    assert conv.said[-1] == "About nine minutes of battery left at this rate, sir. Plug in now, please."
    battery(conv)
    assert len(conv.said) == 2


def test_one_spike_does_not_change_the_minutes_and_plugging_in_starts_again(bat):
    conv = Conv()
    for _ in range(4):
        bat(charge=900_000, current=1_000_000)  # 54 minutes
        battery(conv)
    bat(charge=900_000, current=4_000_000)  # one heavy moment: 13.5 minutes if taken alone
    battery(conv)
    assert conv.said == []  # the average is still well over thirty minutes
    bat(status="Charging")
    battery(conv)
    assert watch_jobs.BATTERY == {"rates": [], "said": set()}


def test_the_percent_alert_stays_only_where_no_rate_is_known(bat, monkeypatch):
    from collections import namedtuple

    from jarvis.actions import routines
    monkeypatch.setattr(routines, "battery", lambda: (12, True))
    # F227: never this PC's own CPU heat or disk (a hot CPU during the test run once added a heat alert)
    monkeypatch.setattr(routines, "cpu_hot", lambda: 50)
    usage = namedtuple("Usage", "total used free")(100, 40, 60)
    monkeypatch.setattr(routines.shutil, "disk_usage", lambda _path: usage)
    assert routines.alerts({}) == []  # the rate is known: the watcher says minutes instead
    bat(current=0)
    assert routines.alerts({})[0].startswith("The battery is at 12 percent")


# ---------- part 7: Jarvis's own health ----------

@pytest.fixture
def health(monkeypatch):
    """The internet as a switch, the health kind on."""
    config.set_value("routines.proactive", True)
    net = {"up": True}
    monkeypatch.setattr(watch_jobs, "online", lambda: net["up"])
    return net


def healthy(conv, now):
    asyncio.run(watch_jobs.health_check(conv, False, now))


def test_the_internet_going_and_coming_back_is_said_once_each(health):
    conv = Conv()
    healthy(conv, 1000)
    health["up"] = False
    healthy(conv, 1000 + 120)
    assert conv.said == []  # one miss could be a blip
    healthy(conv, 1000 + 240)
    assert conv.said == ["We've lost the internet, sir. I can still do things on this PC, but I can't hear you "
                         "until it's back."]
    healthy(conv, 1000 + 270)  # checked every look while down; not said again
    health["up"] = True
    healthy(conv, 1000 + 300)
    assert conv.said[-1] == "The internet is back, sir." and len(conv.said) == 2


def test_a_long_brain_rest_and_its_end_are_said_but_a_short_one_is_not(health):
    import time

    from jarvis.brain import router
    conv = Conv()
    router.failed("claude", "timeout", "slow")  # a minute's rest
    healthy(conv, time.time())
    assert conv.said == []
    router.failed("claude", "limited", "usage limit reached")  # thirty minutes
    healthy(conv, time.time())
    assert conv.said[0].startswith("My brain is resting until ") and "instant commands still work" in conv.said[0]
    router.reset()
    healthy(conv, time.time())
    assert conv.said[-1] == "My brain is back, sir."


# ---------- part 8: the security watch ----------

@pytest.fixture
def machine():
    """A fake USB folder and TCP tables, the security kind on."""
    config.set_value("routines.proactive", True)
    watch_jobs.USB.mkdir(parents=True)
    for table in sysadmin.NET_TABLES:
        table.write_text("  sl  local_address rem_address   st ...\n")
    return watch_jobs


def plug(name, vendor="0781", product="5583", serial="4C53", folder="2-1"):
    device = watch_jobs.USB / folder
    device.mkdir()
    for field, value in (("idVendor", vendor), ("idProduct", product), ("product", name), ("serial", serial)):
        (device / field).write_text(value + "\n")
    return device


def listen(address, port, inode, table=0):
    line = f"   0: {address}:{port:04X} 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1000 0 {inode} 1\n"
    with sysadmin.NET_TABLES[table].open("a") as stream:
        stream.write(line)


def secure(conv, away=False, now=None):
    asyncio.run(watch_jobs.security_check(conv, away, now))


def test_a_new_usb_device_is_said_and_a_known_one_coming_back_is_not(machine):
    import shutil
    plug("ITE Device", vendor="0b05", product="19b6", folder="1-4")  # there at the first look
    plug("xHCI Host Controller", vendor="1d6b", product="0002", folder="usb1")  # a root hub: never
    conv = Conv()
    secure(conv)
    stick = plug("Ultra Fit")
    secure(conv)
    assert conv.said == ["A new USB device was plugged in, sir: Ultra Fit."]
    shutil.rmtree(stick)
    secure(conv)
    plug("Ultra Fit", folder="2-2")  # the same stick again (same serial)
    secure(conv)
    assert len(conv.said) == 1


def test_a_usb_device_seen_before_a_restart_is_not_new_after_it(machine):
    """F442: the same keyboard was announced after every restart of Jarvis (11-30, 12-11, 12-14)."""
    import shutil
    conv = Conv()
    secure(conv)
    plug("Gaming Keyboard", vendor="1a2c", product="0e24", serial="")
    secure(conv)
    assert conv.said == ["A new USB device was plugged in, sir: Gaming Keyboard."]
    shutil.rmtree(watch_jobs.USB / "2-1")
    watch_jobs.SECURITY.update(usb=None)  # Jarvis restarts, then the keyboard is plugged in again
    secure(conv)
    plug("Gaming Keyboard", vendor="1a2c", product="0e24", serial="", folder="2-3")
    secure(conv)
    assert len(conv.said) == 1


def test_a_usb_device_while_you_are_away_is_urgent_and_reaches_the_phone(machine):
    conv = Conv()
    secure(conv, away=True)
    plug("Unknown Keyboard", vendor="1234", product="0001", serial="")
    secure(conv, away=True)
    assert conv.said == [] and delivery.STATE["held"][0].urgency == "urgent"
    assert [e["title"] for e in conv.published("nudge_phone")] == ["Jarvis has an alert"]


def test_failed_unlocks_while_away_are_urgent_once_per_new_try(machine, monkeypatch):
    tries = {"n": 0}
    monkeypatch.setattr(watch_jobs, "failed_unlocks", lambda since: tries["n"])
    conv = Conv()
    secure(conv, away=True, now=1000)
    tries["n"] = 2
    secure(conv, away=True, now=1000 + 120)
    assert delivery.STATE["held"][-1].text == "Someone tried to unlock the PC twice while you were away, sir."
    secure(conv, away=True, now=1000 + 240)
    assert len(delivery.STATE["held"]) == 1  # no new try: not again


def test_a_new_port_open_to_the_network_is_said_but_localhost_is_not(machine, monkeypatch):
    monkeypatch.setattr(sysadmin, "owner", lambda inode: (4242, "python"))
    listen("0100007F", 5432, 11)  # 127.0.0.1: there before anyway
    conv = Conv()
    secure(conv)
    listen("3500007F", 3000, 12)  # 127.0.0.53: localhost
    listen("00000000000000000000000001000000", 5173, 13, table=1)  # ::1: a dev server
    listen("00000000", 8080, 14)  # 0.0.0.0: open to the network
    secure(conv)
    assert conv.said == ["Something new is listening on port 8080, sir: python."]


def test_jarvis_own_ports_are_never_said(machine, monkeypatch):
    import os
    monkeypatch.setattr(sysadmin, "owner", lambda inode: (os.getpid(), "python"))
    conv = Conv()
    secure(conv)
    listen("00000000", 8765, 21)
    secure(conv)
    assert conv.said == []


@pytest.mark.linux_only
def test_a_port_owner_is_named_by_its_script_and_folder(tmp_path, monkeypatch):
    """F259: node's thread name "node-MainThread" told the owner nothing; the script and folder do."""
    import os
    name = sysadmin.program(os.getpid())  # this test process: python running pytest, in the project folder
    assert name and "MainThread" not in name and " in " in name


def test_system_ports_says_who_listens_on_one_port_or_all(machine, monkeypatch):
    """F259: "what is listening on port 5173?" had no action, so the brain tried a web search."""
    monkeypatch.setattr(sysadmin, "owner", lambda inode: (4211, "node vite in ~/Documents/Jarvis/ui/web"))
    listen("00000000", 5173, 31)  # 0.0.0.0: open to the network
    listen("0100007F", 5432, 32)  # 127.0.0.1: this computer only
    assert sysadmin._ports({"port": "5173"}) == (
        "Port 5173: node vite in ~/Documents/Jarvis/ui/web, process 4211, open to your network.")
    assert sysadmin._ports({"port": "5432"}).endswith("on this computer only.")
    assert sysadmin._ports({"port": "9999"}) == "Nothing is listening on port 9999 now."
    assert sysadmin._ports({}) == "Listening to your network: 5173 (node vite in ~/Documents/Jarvis/ui/web)."


def test_the_journal_is_asked_only_for_the_lock_screen_failures(monkeypatch):
    """The real reader (conftest fakes watch_jobs.failed_unlocks), with a fake journal."""
    from jarvis.hands import tools
    asked = []
    monkeypatch.setattr(tools, "read", lambda args, timeout=0: asked.append(args) or
                        "pam_unix(hyprlock:auth): authentication failure; user=me\n" * 3)
    assert REAL_FAILED_UNLOCKS(1000) == 3
    assert asked[0][:4] == ["journalctl", "-q", "--no-pager", "-o"] and "--since=@1000" in asked[0]
