"""Wi-Fi, Bluetooth, power and session, and questions about the machine (families D, E, G).

    system.set_wifi(False)
    system.power("lock")
    system.info("battery")   # -> "Battery is at 80 %, not charging."

Questions are answered from /sys and /proc (about 1 ms, no process started) wherever the
kernel already has the answer; only "what's using my CPU" asks `ps`.
Power: shutdown / restart / sleep ask first, or are said first at safety level free (actions/system.py, D129). Kayra's
power-target rule lives in the brain rules: "shut down" alone is never taken to mean the computer.

No-lock mode (D188, D321): system.set_no_lock(True) keeps the PC from locking by itself or sleeping for a few hours,
so Jarvis can still work while you are away. On Omarchy it turns on Omarchy's own Stay awake (no screensaver, no
automatic lock), so it needs nothing set up by hand on a new system. Every part ends by itself at the set time.

On a Mac (P3) Wi-Fi, Bluetooth, power, No-lock's block and the machine's numbers come from hands/macos_system.py
(`_mac()` below), in the same words; power profiles and the CPU temperature say unavailable there.
"""

import json
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import time
from datetime import datetime
from pathlib import Path

from jarvis.core import log, paths, platform
from jarvis.hands import desktop, timers, tools

POWER_SUPPLY = Path("/sys/class/power_supply")
HWMON = Path("/sys/class/hwmon")
CPU_SENSORS = ("k10temp", "coretemp", "zenpower", "cpu_thermal")  # AMD, Intel, AMD alt, ARM


def _mac():
    """hands/macos_system.py on a Mac (P3), else None: Linux runs the code below, as before."""
    if platform.system() != "macos":
        return None
    from jarvis.hands import macos_system

    return macos_system


# ---------- Wi-Fi and Bluetooth ----------

def wifi_on() -> bool:
    """Is the Wi-Fi radio on?"""
    if mac := _mac():
        return mac.wifi_on()
    return tools.read(["nmcli", "radio", "wifi"]).strip() == "enabled"


def set_wifi(on: bool) -> None:
    """Turn the Wi-Fi radio on or off."""
    if mac := _mac():
        return mac.set_wifi(on)
    tools.change(["nmcli", "radio", "wifi", "on" if on else "off"], timeout=10)


def wifi_network() -> str:
    """The Wi-Fi network you are connected to ('' if none)."""
    if mac := _mac():
        return mac.wifi_network()
    # --rescan no: without it nmcli starts a Wi-Fi scan first and can take over 5 s
    for line in tools.read(["nmcli", "-t", "-f", "active,ssid", "dev", "wifi", "list", "--rescan", "no"]).splitlines():
        if line.startswith("yes:"):
            return line[4:].replace("\\:", ":")
    return ""


def bluetooth_on() -> bool:
    """Is Bluetooth powered on?"""
    if mac := _mac():
        return mac.bluetooth_on()
    return bool(re.search(r"Powered:\s*yes", tools.read(["bluetoothctl", "show"])))


def set_bluetooth(on: bool) -> None:
    """Turn Bluetooth on or off."""
    if mac := _mac():
        return mac.set_bluetooth(on)
    tools.change(["bluetoothctl", "power", "on" if on else "off"], timeout=10)


def bluetooth_devices() -> list[str]:
    """Names of the connected Bluetooth devices."""
    if mac := _mac():
        return mac.bluetooth_devices()
    out = tools.read(["bluetoothctl", "devices", "Connected"])
    return [line.split(" ", 2)[2] for line in out.splitlines() if line.startswith("Device ") and line.count(" ") >= 2]


# ---------- power and session ----------

def power(op: str) -> str:
    """lock | sleep | shutdown | restart. Returns what is happening, in words.
    "lock" locks even in No-lock mode (you asked for it; only the automatic lock is skipped)."""
    if op == "sleep" and no_lock_until():  # No-lock's sleep block would refuse the sleep you asked for
        set_no_lock(False)
    if mac := _mac():
        return mac.power(op)
    if op == "lock":
        if tools.have("omarchy-system-lock"):
            tools.change(["omarchy-system-lock"])
        else:
            tools.change(["loginctl", "lock-session"])
        return "Locked."
    command, words = {"sleep": ("suspend", "Going to sleep."), "shutdown": ("poweroff", "Shutting down."),
                      "restart": ("reboot", "Restarting.")}[op]
    tools.change(["systemctl", command])
    return words


# ---------- No-lock mode (D188, D321) ----------
# Three parts, and all end by themselves at the set time, so a crash or a forgotten switch never leaves the PC open:
# 1. a flag file in the runtime folder: line 1 the end (epoch seconds), line 2 the process id of the sleep block, so
#    a restarted Jarvis can still end it. Jarvis's own presence and the phone read it.
# 2. a sleep block: `systemd-inhibit … sleep <seconds>`. Omarchy locks the screen before every suspend, so a PC that
#    sleeps wakes up locked; while the block runs the PC can't sleep and closing the lid does nothing.
# 3. D321 (owner, 2026-12-17): on Omarchy, its own Stay awake switch (`omarchy-toggle-idle`): no screensaver and no
#    automatic lock. It used to be one guard line put by hand into the desktop's idle plugin, which a new system
#    (or a plugin cloned again) didn't have. Turned on only when you hadn't turned it on yourself, and turned off by
#    a systemd timer of its own at the end (it outlives Jarvis); a marker in ~/.jarvis says Jarvis turned it on, so
#    a reboot in between is caught when Jarvis starts again (end_stay_awake_if_over).

NO_LOCK_WHO = "Jarvis No-lock"  # how the sleep block names itself (`systemd-inhibit --list` shows it)
STAY_AWAKE = "omarchy-toggle-idle"  # Omarchy's Stay awake switch: stay-awake | allow-idle | status
END_UNIT = "jarvis-no-lock-end"  # D321: the systemd timer that turns Stay awake off at the end
LAUNCH = subprocess.Popen  # tests replace it: they never start a real sleep block
_BLOCK: dict = {"proc": None}  # the block this Jarvis started (waited for when ended, so it leaves no zombie)


def no_lock_file() -> Path:
    """No-lock's flag: $XDG_RUNTIME_DIR/jarvis/no-lock (wiped at logout)."""
    return paths.runtime_dir() / "no-lock"


def _no_lock_lines() -> list[str]:
    """The flag file's lines ([] when there is none)."""
    try:
        return no_lock_file().read_text().split()
    except OSError:
        return []


def no_lock_until() -> float:
    """When No-lock mode ends (epoch seconds); 0 when it is off or its time has passed."""
    try:
        until = float(_no_lock_lines()[0])
    except (IndexError, ValueError):
        return 0.0
    return until if until > time.time() else 0.0


def set_no_lock(on: bool, hours: float = 4) -> float:
    """Turn No-lock mode on for `hours` (on again = the hours start over) or off. Returns when it ends (0 = off).
    A reminder at the end says it is over (on the desktop, aloud and on the phone)."""
    if tools.DRY_RUN is not None:
        tools.DRY_RUN.append(f"no-lock {'on for ' + format(hours, 'g') + ' h' if on else 'off'}: "
                             f"{'write' if on else 'remove'} {no_lock_file()}, "
                             f"{'start' if on else 'end'} the systemd-inhibit sleep block and Stay awake")
        return 0.0
    # 1. end what runs now: the old sleep block, Stay awake and the flag, then the old end reminder
    old = no_lock_until()
    _end_sleep_block()
    _end_stay_awake()
    no_lock_file().unlink(missing_ok=True)
    if old:
        _reminder(lambda: timers.cancel(due=old))
    if not on:
        return 0.0
    seconds = max(60, round(float(hours) * 3600))
    mac = _mac()
    # 2. D321: Omarchy's Stay awake first, so a failure leaves nothing half on
    if not mac and tools.have(STAY_AWAKE):
        _start_stay_awake(seconds)
    # 3. the sleep block, which ends by itself after `seconds` (sleep is its child; killed as one group). A Mac's is
    # caffeinate (P3): no idle sleep of the computer or the screen, for `seconds`
    command = mac.no_lock_command(seconds) if mac else [
        "systemd-inhibit", "--what=sleep:handle-lid-switch", f"--who={NO_LOCK_WHO}",
        "--why=Jarvis works while you are away", "--mode=block", "sleep", str(seconds)]
    if not tools.have(command[0]):
        raise tools.Unavailable(f"{command[0]} isn't installed")
    block = LAUNCH(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   start_new_session=True)
    _BLOCK["proc"] = block
    # 4. the flag, then the reminder at the same moment (a whole second, so the reminder can be found again by it)
    until = float(int(time.time()) + seconds)
    no_lock_file().parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    no_lock_file().write_text(f"{int(until)}\n{block.pid}\n")
    _reminder(lambda: timers.add(until, "No-lock mode is over: your PC locks and sleeps normally again"))
    log.get("hands").info("no-lock on until %s", datetime.fromtimestamp(until).strftime("%H:%M"))
    return until


def _awake_marker() -> Path:
    """D321: present while Jarvis (not you) has Omarchy's Stay awake on; holds No-lock's end (epoch seconds). In
    ~/.jarvis, not the runtime folder, so it survives a logout or a reboot in the middle."""
    return paths.folder("data") / "no-lock-awake"


def _start_stay_awake(seconds: int) -> None:
    """D321: turn Omarchy's Stay awake on for No-lock, unless you have it on already (then it is yours and left
    alone), and set a systemd timer of its own that turns it off at the end, even if Jarvis has stopped."""
    try:
        if json.loads(tools.read([STAY_AWAKE, "status"]) or "{}").get("enabled"):
            return  # your own Stay awake: never turned off by Jarvis
    except ValueError:
        pass  # an answer that isn't JSON: treat it as off
    tools.change([STAY_AWAKE, "stay-awake"])
    marker = _awake_marker()
    marker.write_text(f"{int(time.time()) + seconds}\n")
    try:  # the timer runs outside Jarvis's service, so stopping Jarvis doesn't stop it
        tools.change(["systemd-run", "--user", f"--unit={END_UNIT}", f"--on-active={seconds}", "--collect",
                      "--quiet", "sh", "-c", f"{STAY_AWAKE} allow-idle >/dev/null; rm -f {shlex.quote(str(marker))}"])
    except (tools.Unavailable, RuntimeError) as error:  # end_stay_awake_if_over still ends it at Jarvis's next start
        log.get("hands").warning("no-lock: Stay awake has no end timer: %s", error)


def _end_stay_awake() -> None:
    """D321: turn Stay awake off now, if Jarvis turned it on (the marker says so), and drop its end timer."""
    if not _awake_marker().exists():
        return
    try:
        tools.change(["systemctl", "--user", "stop", f"{END_UNIT}.timer"])
    except (tools.Unavailable, RuntimeError):
        pass  # already fired or never set
    tools.change([STAY_AWAKE, "allow-idle"])
    _awake_marker().unlink(missing_ok=True)


def end_stay_awake_if_over() -> bool:
    """At Jarvis's start: a Stay awake Jarvis turned on whose time has passed (its timer was lost to a reboot) is
    turned off. True when it was."""
    try:
        until = float(_awake_marker().read_text().split()[0])
    except (OSError, IndexError, ValueError):
        return False
    if until > time.time() or not tools.have(STAY_AWAKE):
        return False
    _end_stay_awake()
    return True


def _reminder(change) -> None:
    """Set or cancel the end reminder. Best effort: the mode itself never fails on it (the flag and the sleep
    block end by themselves anyway)."""
    try:
        change()
    except OSError as error:
        log.get("hands").warning("no-lock end reminder not changed: %s", error)


def _end_sleep_block() -> None:
    """End the sleep block named in the flag file, but only if that process id is still our systemd-inhibit (a
    number the system gave to another program since is left alone: never kill by guess)."""
    lines = _no_lock_lines()
    pid = int(lines[1]) if len(lines) > 1 and lines[1].isdigit() else 0
    if mac := _mac():  # P3: no /proc on a Mac; its block is caffeinate, which names no one
        command = mac.command_of(pid) if pid else ""
        ours = command.startswith("caffeinate -d -i -t")
    else:
        try:
            command = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            command = ""  # already gone
        ours = "systemd-inhibit" in command and NO_LOCK_WHO in command
    if pid and ours:
        try:
            os.killpg(pid, signal.SIGTERM)  # its own session (start_new_session): the block and its sleep
        except OSError:
            pass
    proc, _BLOCK["proc"] = _BLOCK["proc"], None
    if proc is not None and proc.pid == pid:
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass


PROFILES = {"performance": "performance", "balanced": "balanced", "power saver": "power-saver",
            "power-saver": "power-saver", "battery saver": "power-saver", "saver": "power-saver"}


def power_profile() -> str:
    """The current power profile: performance | balanced | power-saver."""
    desktop.need("power_profiles", "power profiles")
    return tools.read(["powerprofilesctl", "get"]).strip()


def set_power_profile(name: str) -> None:
    """Switch the power profile."""
    desktop.need("power_profiles", "power profiles")
    tools.change(["powerprofilesctl", "set", PROFILES.get(name, name)])


# ---------- questions about the machine (read-only) ----------

def _read(path: Path, default: str = "") -> str:
    """A small sysfs/proc file, stripped; `default` if it can't be read."""
    try:
        return path.read_text().strip()
    except OSError:
        return default


def battery() -> str:
    """Battery level, state, and time left when the kernel can tell."""
    if mac := _mac():
        return mac.battery()
    cells = sorted(POWER_SUPPLY.glob("BAT*"))
    if not cells:
        return "This computer has no battery."
    cell = cells[0]
    level, state = _read(cell / "capacity", "?"), _read(cell / "status", "Unknown").lower()
    text = f"Battery is at {level} %, {state}."
    # time left = charge now / current draw (µAh / µA = hours); only while discharging
    now, draw = _read(cell / "charge_now"), _read(cell / "current_now")
    if state == "discharging" and now.isdigit() and draw.isdigit() and int(draw) > 0:
        hours = int(now) / int(draw)
        text += f" About {int(hours)} hours {int(hours % 1 * 60)} minutes left."
    return text


def _cpu_milli() -> int | None:
    """The CPU sensor's reading in thousandths of a degree, or None when there is no CPU sensor."""
    for sensor in sorted(HWMON.glob("hwmon*")):
        if _read(sensor / "name") in CPU_SENSORS:
            milli = _read(sensor / "temp1_input")
            if milli.isdigit():
                return int(milli)
    return None


def cpu_temperature() -> str:
    """CPU temperature from the kernel's hardware sensors."""
    if _mac():
        raise tools.Unavailable("the CPU temperature needs an administrator on a Mac")
    milli = _cpu_milli()
    if milli is None:
        raise tools.Unavailable("no CPU temperature sensor found")
    return f"The CPU is at {milli // 1000} °C."


def memory() -> str:
    """Memory in use, from /proc/meminfo."""
    if mac := _mac():
        return mac.memory()
    info = dict(re.findall(r"^(\w+):\s+(\d+)", _read(Path("/proc/meminfo")), re.M))
    total, free = int(info["MemTotal"]), int(info["MemAvailable"])
    return f"Using {(total - free) / 2**20:.1f} of {total / 2**20:.0f} GB of memory."


def disk() -> str:
    """Free space on the drive that holds your home folder."""
    usage = shutil.disk_usage(Path.home())
    return f"{usage.free / 2**30:.0f} GB free of {usage.total / 2**30:.0f} GB."


def uptime() -> str:
    """How long the computer has been on."""
    if mac := _mac():
        return mac.uptime()
    seconds = float(_read(Path("/proc/uptime"), "0").split()[0])
    hours, minutes = int(seconds // 3600), int(seconds % 3600 // 60)
    return f"Up for {hours} hours {minutes} minutes." if hours else f"Up for {minutes} minutes."


def ip_address() -> str:
    """This computer's address on the local network (no packet is sent)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))  # a documentation address: connect() only picks the route
            return f"Your local IP address is {probe.getsockname()[0]}."
        except OSError:
            return "You're not connected to a network."


def _cpu_busy() -> float:
    """Percent of CPU time busy over a short sample of /proc/stat (0.2 s); from `ps` on a Mac."""
    if mac := _mac():
        return mac.cpu_busy()

    def sample() -> tuple[int, int]:
        """(idle, total) jiffies since boot."""
        jiffies = [int(n) for n in _read(Path("/proc/stat")).splitlines()[0].split()[1:]]
        return jiffies[3] + jiffies[4], sum(jiffies)

    idle1, total1 = sample()
    time.sleep(0.2)
    idle2, total2 = sample()
    return 100 * (1 - (idle2 - idle1) / max(1, total2 - total1))


def cpu_load() -> str:
    """CPU use over a short sample of /proc/stat (0.2 s)."""
    return f"The CPU is {_cpu_busy():.0f} % busy across {os.cpu_count()} cores."


def numbers() -> dict:
    """The PC's state as numbers for the phone's status card (v1.32, D179): battery % and charging (None when the
    PC has no battery), CPU busy % and memory used %, and (D207) heat: the CPU's temperature in whole degrees (None
    without a sensor). Takes ~0.2 s (the CPU sample): call it off the event loop."""
    if mac := _mac():
        return mac.numbers()
    cells = sorted(POWER_SUPPLY.glob("BAT*"))
    level = _read(cells[0] / "capacity") if cells else ""
    state = _read(cells[0] / "status").lower() if cells else ""
    info = dict(re.findall(r"^(\w+):\s+(\d+)", _read(Path("/proc/meminfo")), re.M))
    total = int(info.get("MemTotal", 0))
    used = 100 * (total - int(info.get("MemAvailable", total))) / max(1, total)
    return {"battery": int(level) if level.isdigit() else None,
            # "Full" counts as charging: it is plugged in
            "charging": state in ("charging", "full") if cells else None,
            "cpu": round(_cpu_busy()), "memory": round(used),
            "heat": None if (milli := _cpu_milli()) is None else round(milli / 1000)}


def top_process(by: str = "cpu") -> str:
    """The program using the most CPU or memory, from `ps`."""
    if mac := _mac():
        return mac.top_process(by)
    field = "%cpu" if by == "cpu" else "%mem"
    lines = tools.read(["ps", "-eo", f"comm,{field}", f"--sort=-{field}", "--no-headers"]).splitlines()
    if not lines:
        return "I couldn't see any programs."
    name, share = lines[0].rsplit(None, 1)
    return f"{name.strip()} is using the most {'CPU' if by == 'cpu' else 'memory'}: {share} %."


def wifi_info() -> str:
    """Which Wi-Fi network, in words."""
    if mac := _mac():
        return mac.wifi_info()
    if not wifi_on():
        return "Wi-Fi is off."
    network = wifi_network()
    return f"You're connected to {network}." if network else "Wi-Fi is on but not connected."


def bluetooth_info() -> str:
    """Bluetooth state and connected devices, in words."""
    if not bluetooth_on():
        return "Bluetooth is off."
    names = bluetooth_devices()
    return f"Connected: {', '.join(names)}." if names else "Bluetooth is on, nothing connected."


def clock() -> str:
    """The time and date."""
    now = datetime.now()
    return f"It's {now.strftime('%-I:%M %p')}, {now.strftime('%A %-d %B')}."


TOPICS = {"battery": battery, "cpu_temp": cpu_temperature, "memory": memory, "disk": disk, "uptime": uptime,
          "ip": ip_address, "cpu": cpu_load, "top_cpu": lambda: top_process("cpu"),
          "top_memory": lambda: top_process("memory"), "wifi": wifi_info, "bluetooth": bluetooth_info,
          "time": clock, "power_profile": lambda: f"The power profile is {power_profile()}."}


def info(topic: str) -> str:
    """Answer one question about the machine (see TOPICS)."""
    if topic not in TOPICS:
        raise ValueError(f"I don't know about {topic!r}; I know: {', '.join(TOPICS)}")
    return TOPICS[topic]()
