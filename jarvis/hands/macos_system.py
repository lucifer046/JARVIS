"""Wi-Fi, Bluetooth, power and questions about the machine on a Mac (platforms P3 part 3, D303; plan 03-macos.md §4).

    macos_system.set_wifi(False)          # networksetup
    macos_system.power("lock")            # Ctrl+Cmd+Q, macOS's own Lock Screen shortcut
    macos_system.battery()                # "Battery is at 80 %, discharging. About 4 hours 12 minutes left."

hands/system.py calls these on a Mac (its `_mac()` switch); its answers keep the same words as on Linux. Every
tool is one macOS ships, except `blueutil` (Homebrew) for Bluetooth. No admin password is ever needed, which is
why a Mac has no CPU temperature (powermetrics) and no power modes (Low Power Mode) here.
No-lock mode runs `caffeinate`, which ends by itself at the set time like Linux's sleep block. A Mac still sleeps
when its lid is closed (only an administrator can change that).
"""

import json
import os
import re
import time

from jarvis.core import paths
from jarvis.hands import macos_input, tools

WIFI: dict = {"device": ""}  # the Wi-Fi interface (en0 on most Macs), found once


# ---------- notifications (D305) ----------

def notify(title: str, text: str) -> None:
    """Show a notification on a Mac. Started by the Jarvis app (JARVIS_LAUNCHER): a file in the runtime folder's
    notify/, which the app shows as "Jarvis" within a second and deletes. Run from a terminal (a tester): through
    AppleScript, shown as Script Editor's. The words are arguments, never written into the script."""
    if os.environ.get("JARVIS_LAUNCHER"):
        # written whole, then renamed (the app reads only finished *.json files)
        file = paths.runtime_dir() / "notify" / f"{time.time_ns()}.json"
        paths.write_text_atomic(file, json.dumps({"title": title, "text": text}))
        return
    tools.change(["osascript", "-e", "on run argv", "-e",
                  "display notification (item 2 of argv) with title (item 1 of argv)", "-e", "end run", title, text])


# ---------- Wi-Fi and Bluetooth ----------

def wifi_device() -> str:
    """The Wi-Fi interface's name, from the list of hardware ports."""
    if not WIFI["device"]:
        ports = tools.read(["networksetup", "-listallhardwareports"])
        found = re.search(r"Hardware Port: (?:Wi-Fi|AirPort)\s*\nDevice: (\S+)", ports)
        if not found:
            raise tools.Unavailable("this Mac has no Wi-Fi")
        WIFI["device"] = found.group(1)
    return WIFI["device"]


def wifi_on() -> bool:
    """Is the Wi-Fi radio on? ("Wi-Fi Power (en0): On")"""
    return tools.read(["networksetup", "-getairportpower", wifi_device()]).strip().endswith("On")


def set_wifi(on: bool) -> None:
    """Turn the Wi-Fi radio on or off."""
    tools.change(["networksetup", "-setairportpower", wifi_device(), "on" if on else "off"], timeout=10)


def wifi_network() -> str:
    """The network's name, '' when not connected or when macOS hides it (it needs the Location permission)."""
    found = re.search(r"Current Wi-Fi Network: (.+)", tools.read(["networksetup", "-getairportnetwork", wifi_device()]))
    return found.group(1).strip() if found else ""


def wifi_info() -> str:
    """Which Wi-Fi network, in words. Connected with a hidden name says so instead of "not connected"."""
    if not wifi_on():
        return "Wi-Fi is off."
    if network := wifi_network():
        return f"You're connected to {network}."
    try:
        tools.read(["ipconfig", "getifaddr", wifi_device()])  # fails when the interface has no address
    except RuntimeError:
        return "Wi-Fi is on but not connected."
    return "You're connected to Wi-Fi (macOS shows Jarvis the network's name only with the Location permission)."


def bluetooth_on() -> bool:
    """Is Bluetooth powered on? (blueutil -p: 1 or 0)"""
    return tools.read(["blueutil", "-p"]).strip() == "1"


def set_bluetooth(on: bool) -> None:
    """Turn Bluetooth on or off."""
    tools.change(["blueutil", "-p", "1" if on else "0"], timeout=10)


def bluetooth_devices() -> list[str]:
    """Names of the connected Bluetooth devices."""
    found = json.loads(tools.read(["blueutil", "--connected", "--format", "json"]) or "[]")
    return [str(device.get("name") or "a device") for device in found]


# ---------- power and No-lock ----------

def power(op: str) -> str:
    """lock | sleep | shutdown | restart, in the same words as on Linux. Shut down and restart ask macOS, which
    lets apps ask to save first."""
    if op == "lock":
        macos_input.press(["ctrl", "logo"], "q")  # Ctrl+Cmd+Q: macOS's Lock Screen
        return "Locked."
    if op == "sleep":
        tools.change(["pmset", "sleepnow"])
        return "Going to sleep."
    verb, words = {"shutdown": ("shut down", "Shutting down."), "restart": ("restart", "Restarting.")}[op]
    tools.change(["osascript", "-e", f'tell application "System Events" to {verb}'], timeout=10)
    return words


def no_lock_command(seconds: int) -> list[str]:
    """No-lock's block on a Mac: no idle sleep of the computer or the display, ending by itself after `seconds`."""
    return ["caffeinate", "-d", "-i", "-t", str(seconds)]


def command_of(pid: int) -> str:
    """A running process's command line ('' when it is gone): a Mac has no /proc."""
    try:
        return tools.read(["ps", "-p", str(pid), "-o", "command="])
    except RuntimeError:
        return ""


# ---------- questions about the machine (read-only) ----------

def _battery() -> tuple[int | None, str, str]:
    """(percent, state, time left "4:12") from `pmset -g batt`; (None, "", "") without a battery."""
    found = re.search(r"(\d+)%;\s*([^;]+);\s*([\d:]+)?", tools.read(["pmset", "-g", "batt"]))
    if not found:
        return None, "", ""
    return int(found.group(1)), found.group(2).strip().lower(), found.group(3) or ""


def battery() -> str:
    """Battery level, state, and time left when macOS can tell."""
    level, state, left = _battery()
    if level is None:
        return "This computer has no battery."
    text = f"Battery is at {level} %, {state}."
    if state == "discharging" and re.fullmatch(r"\d+:\d\d", left) and left != "0:00":
        hours, minutes = left.split(":")
        text += f" About {int(hours)} hours {int(minutes)} minutes left."
    return text


def _memory() -> tuple[int, int]:
    """(bytes in use, bytes in all): free, inactive, speculative and purgeable pages count as available."""
    total = int(tools.read(["sysctl", "-n", "hw.memsize"]))
    stats = tools.read(["vm_stat"])
    page = int((re.search(r"page size of (\d+)", stats) or [0, 4096])[1])
    pages = {name: int(count) for name, count in re.findall(r"Pages (\w+):\s+(\d+)", stats)}
    available = sum(pages.get(kind, 0) for kind in ("free", "inactive", "speculative", "purgeable")) * page
    return max(0, total - available), total


def memory() -> str:
    """Memory in use, in the words Linux uses."""
    used, total = _memory()
    return f"Using {used / 2**30:.1f} of {total / 2**30:.0f} GB of memory."


def uptime() -> str:
    """How long the Mac has been on (sysctl kern.boottime: "{ sec = 1765500000, usec = 0 } …")."""
    booted = int(re.search(r"sec = (\d+)", tools.read(["sysctl", "-n", "kern.boottime"])).group(1))
    seconds = time.time() - booted
    hours, minutes = int(seconds // 3600), int(seconds % 3600 // 60)
    return f"Up for {hours} hours {minutes} minutes." if hours else f"Up for {minutes} minutes."


def cpu_busy() -> float:
    """Percent of all CPU time in use: every process's share from `ps`, over the number of cores."""
    shares = tools.read(["ps", "-A", "-o", "%cpu="]).split()
    return min(100.0, sum(float(share) for share in shares) / max(1, os.cpu_count() or 1))


def numbers() -> dict:
    """The phone's status card numbers, as system.numbers() gives them on Linux; no CPU heat on a Mac."""
    level, state, _left = _battery()
    used, total = _memory()
    plugged = state in ("charging", "charged", "finishing charge")  # "charged" counts as charging: it is plugged in
    return {"battery": level, "charging": None if level is None else plugged,
            "cpu": round(cpu_busy()), "memory": round(100 * used / max(1, total)), "heat": None}


def top_process(by: str = "cpu") -> str:
    """The program using the most CPU or memory (ps sorts with -r by CPU, -m by memory; the first line is a header)."""
    field, order = ("%cpu", "-r") if by == "cpu" else ("%mem", "-m")
    lines = tools.read(["ps", "-A", "-c", "-o", f"{field},comm", order]).splitlines()[1:]
    if not lines:
        return "I couldn't see any programs."
    share, name = lines[0].strip().split(None, 1)
    return f"{name.strip()} is using the most {'CPU' if by == 'cpu' else 'memory'}: {share} %."
