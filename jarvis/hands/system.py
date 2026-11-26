"""Wi-Fi, Bluetooth, power and session, and questions about the machine (families D, E, G).

    system.set_wifi(False)
    system.power("lock")
    system.info("battery")   # -> "Battery is at 80 %, not charging."

Questions are answered from /sys and /proc (about 1 ms, no process started) wherever the
kernel already has the answer; only "what's using my CPU" asks `ps`.
Power: shutdown / restart / sleep ask first, or are said first at safety level free (actions/system.py, D129). Kayra's
power-target rule lives in the brain rules: "shut down" alone is never taken to mean the computer.
"""

import os
import re
import shutil
import socket
import time
from datetime import datetime
from pathlib import Path

from jarvis.hands import tools

POWER_SUPPLY = Path("/sys/class/power_supply")
HWMON = Path("/sys/class/hwmon")
CPU_SENSORS = ("k10temp", "coretemp", "zenpower", "cpu_thermal")  # AMD, Intel, AMD alt, ARM


# ---------- Wi-Fi and Bluetooth ----------

def wifi_on() -> bool:
    """Is the Wi-Fi radio on?"""
    return tools.read(["nmcli", "radio", "wifi"]).strip() == "enabled"


def set_wifi(on: bool) -> None:
    """Turn the Wi-Fi radio on or off."""
    tools.change(["nmcli", "radio", "wifi", "on" if on else "off"], timeout=10)


def wifi_network() -> str:
    """The Wi-Fi network you are connected to ('' if none)."""
    # --rescan no: without it nmcli starts a Wi-Fi scan first and can take over 5 s
    for line in tools.read(["nmcli", "-t", "-f", "active,ssid", "dev", "wifi", "list", "--rescan", "no"]).splitlines():
        if line.startswith("yes:"):
            return line[4:].replace("\\:", ":")
    return ""


def bluetooth_on() -> bool:
    """Is Bluetooth powered on?"""
    return bool(re.search(r"Powered:\s*yes", tools.read(["bluetoothctl", "show"])))


def set_bluetooth(on: bool) -> None:
    """Turn Bluetooth on or off."""
    tools.change(["bluetoothctl", "power", "on" if on else "off"], timeout=10)


def bluetooth_devices() -> list[str]:
    """Names of the connected Bluetooth devices."""
    out = tools.read(["bluetoothctl", "devices", "Connected"])
    return [line.split(" ", 2)[2] for line in out.splitlines() if line.startswith("Device ") and line.count(" ") >= 2]


# ---------- power and session ----------

def power(op: str) -> str:
    """lock | sleep | shutdown | restart. Returns what is happening, in words."""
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


PROFILES = {"performance": "performance", "balanced": "balanced", "power saver": "power-saver",
            "power-saver": "power-saver", "battery saver": "power-saver", "saver": "power-saver"}


def power_profile() -> str:
    """The current power profile: performance | balanced | power-saver."""
    return tools.read(["powerprofilesctl", "get"]).strip()


def set_power_profile(name: str) -> None:
    """Switch the power profile."""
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


def cpu_temperature() -> str:
    """CPU temperature from the kernel's hardware sensors."""
    for sensor in sorted(HWMON.glob("hwmon*")):
        if _read(sensor / "name") in CPU_SENSORS:
            milli = _read(sensor / "temp1_input")
            if milli.isdigit():
                return f"The CPU is at {int(milli) // 1000} °C."
    raise tools.Unavailable("no CPU temperature sensor found")


def memory() -> str:
    """Memory in use, from /proc/meminfo."""
    info = dict(re.findall(r"^(\w+):\s+(\d+)", _read(Path("/proc/meminfo")), re.M))
    total, free = int(info["MemTotal"]), int(info["MemAvailable"])
    return f"Using {(total - free) / 2**20:.1f} of {total / 2**20:.0f} GB of memory."


def disk() -> str:
    """Free space on the drive that holds your home folder."""
    usage = shutil.disk_usage(Path.home())
    return f"{usage.free / 2**30:.0f} GB free of {usage.total / 2**30:.0f} GB."


def uptime() -> str:
    """How long the computer has been on."""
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
    """Percent of CPU time busy over a short sample of /proc/stat (0.2 s)."""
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
    PC has no battery), CPU busy % and memory used %. Takes ~0.2 s (the CPU sample): call it off the event loop."""
    cells = sorted(POWER_SUPPLY.glob("BAT*"))
    level = _read(cells[0] / "capacity") if cells else ""
    state = _read(cells[0] / "status").lower() if cells else ""
    info = dict(re.findall(r"^(\w+):\s+(\d+)", _read(Path("/proc/meminfo")), re.M))
    total = int(info.get("MemTotal", 0))
    used = 100 * (total - int(info.get("MemAvailable", total))) / max(1, total)
    return {"battery": int(level) if level.isdigit() else None,
            # "Full" counts as charging: it is plugged in
            "charging": state in ("charging", "full") if cells else None,
            "cpu": round(_cpu_busy()), "memory": round(used)}


def top_process(by: str = "cpu") -> str:
    """The program using the most CPU or memory, from `ps`."""
    field = "%cpu" if by == "cpu" else "%mem"
    lines = tools.read(["ps", "-eo", f"comm,{field}", f"--sort=-{field}", "--no-headers"]).splitlines()
    if not lines:
        return "I couldn't see any programs."
    name, share = lines[0].rsplit(None, 1)
    return f"{name.strip()} is using the most {'CPU' if by == 'cpu' else 'memory'}: {share} %."


def wifi_info() -> str:
    """Which Wi-Fi network, in words."""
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
