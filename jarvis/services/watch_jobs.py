"""Things running in the background, watched (v1.36 parts 4-8, D198; D325): sensors for the proactive mind.

    await watch_jobs.check(conv, away)      # services/proactive.py, every look (30 s)

Since D325 these parts decide nothing about what to say: each only NOTICES a change (delivery.notice: a plain fact,
whether it is urgent, a phone title) and keeps its state for the mind's report (services/senses.py). The mind
decides whether and how to tell you; when it can't think (offline, a usage limit), the urgent notices are said as
they are (services/mind.py). The one exception is Jarvis's own health, which speaks for itself: the mind is a cloud
brain and can't say that the internet or the brain is gone.

Part 4, coding agents, for every agent actions/agents.py lists: waiting for your answer (noticed at once, urgent
after AGENT_WAIT_S with the phone's "A coding agent needs you"), working with no new output for AGENT_QUIET_S, and
finished while Jarvis wasn't following it (with a yes / no whether the start of its answer mentions failures; its
words are never passed on: they are untrusted).
Part 5, long jobs: a new file in ~/Downloads of DOWNLOAD_MB or more once it has stopped growing (no .crdownload /
.part beside it); the terminal Jarvis opened for "update my system" / "install …" / "remove …" when its command
ended (whether it worked is in that terminal).
Part 6, the battery: while it discharges, the minutes left at the rate averaged over BATTERY_LOOKS looks (kept in
BATTERY["minutes"] for the report), noticed at BATTERY_WARN and (urgent) at BATTERY_LAST minutes, once per
discharge.
Part 7, Jarvis's own health (said here, see above): the internet (a TCP connection to the speech service every
NET_EVERY_S, nothing sent; two misses = down) and Claude resting for more than BRAIN_LONG_S.
Part 8, the security watch, each read only: a USB device not seen before on this PC (ids in
~/.jarvis/data/usb-seen.json, F442); failed unlocks of the lock screen while you are away (the journal's
pam_unix(hyprlock:auth) failures, urgent); a port newly open to the network with the program holding it (F259),
Jarvis's own and localhost left out.
Part 9 (v1.48, F510): an app the system killed for memory (systemd-oomd or the kernel, from the journal), urgent.
"""

import asyncio
import json
import os
import re
import socket
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from jarvis.actions import agents, files, routines, sysadmin
from jarvis.brain import orchestrator
from jarvis.core import config, log, paths
from jarvis.hands import codex_sessions, coding_agents, tools
from jarvis.services import coding, delivery

logger = log.get("watch")
FAILURES = re.compile(r"\b(?:fail(?:s|ed|ing|ure|ures)?|errors?|broken)\b", re.IGNORECASE)
ANSWER_CHARS = 600  # only the start of an answer is looked at for failure words
AGENT_WAIT_S = 3 * 60  # an agent waiting this long for your answer is urgent (it reaches your phone)
AGENT_QUIET_S = 15 * 60  # a working agent with no new output this long is noticed (it may be stuck)
DOWNLOAD_MB = 20  # smaller finished downloads are not noticed (every saved picture would be one)


def _spoken_minutes(minutes: float) -> str:
    """3 -> 'three minutes', 15 -> 'fifteen minutes', 42 -> '42 minutes'."""
    words = {1: "a minute", 2: "two minutes", 3: "three minutes", 4: "four minutes", 5: "five minutes",
             10: "ten minutes", 15: "fifteen minutes", 20: "twenty minutes", 30: "half an hour", 60: "an hour"}
    n = round(minutes)
    return words.get(n, f"{n} minutes")


# ---------- part 4: the coding agent supervisor ----------

@dataclass
class Seen:
    """What the supervisor remembers of one agent between looks (in memory)."""
    status: str  # its state at the last look
    since: float  # when it got into that state
    changed: float  # its file's last change when last looked at
    told: str = ""  # what was noticed for this stretch ("waiting", "quiet"): each once


AGENTS: dict[str, Seen] = {}  # agent key -> what was seen of it


def changed_at(agent) -> float:
    """When the agent's own file last changed (0 when it has none): Claude Code's transcript, Antigravity's
    conversation (its -wal file first), Codex's rollout for its folder."""
    files = [Path(agent.session), Path(agent.session + "-wal")] if agent.session else []
    if agent.kind == "codex" and agent.folder and (rollout := codex_sessions.rollout_for(agent.folder)):
        files.append(rollout)
    return max((f.stat().st_mtime for f in files if f.exists()), default=0.0)


def _following(key: str) -> bool:
    """Is the follower (services/coding.py) following this agent right now? Then it says the answer itself."""
    task = coding._FOLLOWING.get(key)
    return bool(task) and not task.done()


async def agents_check(conv, away: bool, now: float | None = None) -> None:
    """One look at every agent: started waiting, waiting long, quiet long, or finished while not followed."""
    now = now or time.time()
    loop = asyncio.get_running_loop()
    running = await loop.run_in_executor(None, agents.live)
    for key in set(AGENTS) - {agents.key(a) for a in running}:
        AGENTS.pop(key)  # closed: forgotten
    noticed: set[str] = set()  # F230: two sessions with one name (two terminals in a folder) are noticed once
    for agent in running:
        key, edited = agents.key(agent), await loop.run_in_executor(None, changed_at, agent)
        seen = AGENTS.get(key)
        if seen is None:  # first look: nothing to compare with yet
            AGENTS[key] = Seen(agent.status, now, edited)
            continue
        was = seen.status
        if agent.status != was:
            seen.status, seen.since, seen.told = agent.status, now, ""
        if edited != seen.changed:
            seen.changed = edited
            if seen.told == "quiet":
                seen.told = ""  # it moved again: a new stretch
        what = "you to trust its folder" if agent.waiting_for == "trust" else "your answer"
        line = ""
        if agent.status == "blocked" and agent.status != was:
            line, urgent = f"{agent.label} is waiting for {what}", False
        elif agent.status == "blocked" and seen.told != "waiting" and now - seen.since >= AGENT_WAIT_S:
            seen.told = "waiting"
            waited = _spoken_minutes((now - seen.since) / 60)
            line, urgent = f"{agent.label} has been waiting {waited} for {what}, sir.", True
        elif (agent.status == "working" and seen.told != "quiet" and seen.changed
              and now - seen.changed >= AGENT_QUIET_S):
            seen.told = "quiet"
            line, urgent = (f"{agent.label} is working but has had no new output for "
                            f"{_spoken_minutes((now - seen.changed) / 60)}"), False
        elif was == "working" and agent.status == "idle" and not _following(key):
            _prompt, answer = await loop.run_in_executor(None, agents.exchange, agent)
            failing = bool(FAILURES.search(answer[:ANSWER_CHARS]))
            line, urgent = f"{agent.label} finished" + (", and its answer mentions failures" if failing else ""), False
        if line and line not in noticed:
            noticed.add(line)
            delivery.notice("agents", line, urgent, delivery.AGENT_TITLE if urgent else "")


# ---------- part 5: long jobs finished ----------

PARTIAL = (".crdownload", ".part", ".tmp", ".download", ".opdownload")  # a browser still writing it
SETTLE_S = 10  # a download unchanged this long (and over two looks) is done
WRAPPER = 'echo "Jarvis: $0"'  # how actions/sysadmin.py's terminal script starts: its bash is found by it
JOBS: dict = {"files": None, "pending": {}, "terminals": {}, "sizes": {}}  # known; waiting; pid -> title; done sizes


def downloads() -> Path:
    """Your Downloads folder (files.home(), which tests point at a temporary folder)."""
    return files.home() / "Downloads"


def _listing(folder: Path) -> dict[str, tuple[int, float]]:
    """name -> (size, last change) of the files directly in a folder ({} when it can't be read)."""
    found = {}
    try:
        for entry in folder.iterdir():
            if entry.is_file():
                stat = entry.stat()
                found[entry.name] = (stat.st_size, stat.st_mtime)
    except OSError:
        return {}
    return found


def finished_downloads(now: float) -> list[str]:
    """Big downloads that finished since the last look (each once). The first look only learns what is there."""
    listing = _listing(downloads())
    names = set(listing)
    if JOBS["files"] is None:
        JOBS["files"] = names
        return []
    least = DOWNLOAD_MB * 1024 * 1024
    done = []
    for name in sorted(names - JOBS["files"]):
        size, mtime = listing[name]
        writing = name.endswith(PARTIAL) or any(f"{name}{suffix}" in names for suffix in PARTIAL)
        if writing or size < least:
            continue  # still being written (asked again next look), or too small to mention (never)
        if JOBS["pending"].get(name) == size and now - mtime >= SETTLE_S:
            JOBS["files"].add(name)
            JOBS["pending"].pop(name, None)
            JOBS["sizes"][name] = size
            done.append(name)
        else:
            JOBS["pending"][name] = size
    JOBS["files"] &= names | set(JOBS["pending"])  # deleted files are forgotten
    small = {n for n in names - JOBS["files"] if listing[n][0] < least and not n.endswith(PARTIAL)}
    JOBS["files"] |= small  # small files are known at once: never looked at again
    return done


def ended_terminals() -> list[str]:
    """The titles of Jarvis's own sysadmin terminals whose command ended since the last look (each once)."""
    procs = coding_agents.processes()
    wrappers = {p["pid"]: p["args"][3] for p in procs if p["comm"] == "bash" and len(p["args"]) > 3
                and p["args"][1] == "-c" and p["args"][2].startswith(WRAPPER)}
    if not wrappers and not JOBS["terminals"]:
        return []
    busy = {coding_agents.parent(p["pid"]) for p in procs} if wrappers else set()  # a wrapper with a child: running
    ended = []
    for pid, title in list(JOBS["terminals"].items()):
        if pid not in wrappers or pid not in busy:
            ended.append(title)
            JOBS["terminals"].pop(pid)
    for pid, title in wrappers.items():
        if pid in busy:
            JOBS["terminals"][pid] = title
    return ended


async def jobs_check(conv, away: bool, now: float | None = None) -> None:
    """One look at the downloads folder and Jarvis's own sysadmin terminals."""
    now = now or time.time()
    loop = asyncio.get_running_loop()
    for name in await loop.run_in_executor(None, finished_downloads, now):
        size = JOBS["sizes"].pop(name, 0) / 2**20
        delivery.notice("jobs", f"the download of \"{name[:80]}\" finished ({size:.0f} MB, in Downloads)")
    for title in await loop.run_in_executor(None, ended_terminals):
        delivery.notice("jobs", f"{title[:1].upper()}{title[1:]} has ended; its terminal is still open (the result is "
                        "shown there)")


# ---------- part 6: battery by time ----------

BATTERY_LOOKS = 5  # the rate is the average of the last five looks (2.5 minutes)
BATTERY_WARN, BATTERY_LAST = 30, 10  # minutes left that are noticed (the last one urgent)
BATTERY: dict = {"rates": [], "said": set(), "minutes": None}  # minutes: the latest estimate (the mind's report)


def battery_minutes() -> float | None:
    """Minutes of battery left at the averaged rate, or None while charging / on mains (which starts again)."""
    found = routines.battery_drain()
    if found is None:
        BATTERY.update(rates=[], said=set(), minutes=None)
        return None
    left, rate = found
    BATTERY["rates"] = (BATTERY["rates"] + [rate])[-BATTERY_LOOKS:]
    BATTERY["minutes"] = left / (sum(BATTERY["rates"]) / len(BATTERY["rates"])) * 60
    return BATTERY["minutes"]


def _about(minutes: float) -> str:
    """25.4 -> 'twenty-five minutes', 9 -> 'nine minutes' (to the nearest five above ten)."""
    n = round(minutes) if minutes < 10 else int(5 * round(minutes / 5))
    words = {1: "a minute", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine",
             10: "ten", 15: "fifteen", 20: "twenty", 25: "twenty-five", 30: "thirty"}
    said = words.get(max(1, n), str(n))
    return said if n == 1 else f"{said} minutes"


async def battery_check(conv, away: bool, now: float | None = None) -> None:
    """The battery's minutes left, noticed at BATTERY_WARN and (urgent) at BATTERY_LAST."""
    minutes = await asyncio.get_running_loop().run_in_executor(None, battery_minutes)
    if minutes is None or len(BATTERY["rates"]) < 2:  # one look is not a rate yet
        return
    for mark, urgent in ((BATTERY_LAST, True), (BATTERY_WARN, False)):
        if minutes <= mark and mark not in BATTERY["said"]:
            BATTERY["said"] |= {m for m in (BATTERY_LAST, BATTERY_WARN) if m >= mark}  # the last one says both
            delivery.notice("system", f"About {_about(minutes)} of battery left at this rate"
                            + (", sir. Plug in now, please." if urgent else "."), urgent)
            return


# ---------- part 7: Jarvis's own health ----------

NET_HOST = ("streaming.assemblyai.com", 443)  # the speech service (stt/cloud.py): without it Jarvis can't hear you
NET_EVERY_S, NET_DOWN_AFTER = 120, 2  # a check every two minutes (each look while it is down); two misses = down
BRAIN_LONG_S = 10 * 60  # a rest longer than this is said (a minute's rest after a timeout is not)
HEALTH: dict = {"checked": 0.0, "misses": 0, "down": False, "brain": 0.0}


def online() -> bool:
    """Can the speech service be reached? A TCP connection only, closed at once: nothing of yours is sent."""
    try:
        socket.create_connection(NET_HOST, timeout=3).close()
        return True
    except OSError:
        return False


async def health_check(conv, away: bool, now: float | None = None) -> None:
    """The internet going and coming back; the brain resting for long and coming back. Each change said once."""
    now = now or time.time()
    if HEALTH["down"] or now - HEALTH["checked"] >= NET_EVERY_S:
        HEALTH["checked"] = now
        up = await asyncio.get_running_loop().run_in_executor(None, online)
        HEALTH["misses"] = 0 if up else HEALTH["misses"] + 1
        if not up and not HEALTH["down"] and HEALTH["misses"] >= NET_DOWN_AFTER:
            HEALTH["down"] = True
            await delivery.deliver(conv, delivery.Item(
                "health", "We've lost the internet, sir. I can still do things on this PC, but I can't hear you "
                "until it's back.", "normal", brief="the internet went down"), away)
        elif up and HEALTH["down"]:
            HEALTH["down"] = False
            await delivery.deliver(conv, delivery.Item("health", "The internet is back, sir.", "normal",
                                                       brief="the internet came back"), away)
    until = orchestrator.resting_until()
    if until - now > BRAIN_LONG_S and not HEALTH["brain"]:
        HEALTH["brain"] = until
        clock = datetime.fromtimestamp(until).strftime("%H:%M")
        await delivery.deliver(conv, delivery.Item(
            "health", f"My brain is resting until {clock}, sir. The instant commands still work.", "normal",
            brief=f"my brain is resting until {clock}"), away)
    elif not until and HEALTH["brain"]:
        HEALTH["brain"] = 0.0
        await delivery.deliver(conv, delivery.Item("health", "My brain is back, sir.", "normal",
                                                   brief="my brain came back"), away)


# ---------- part 8: the security watch ----------

USB = Path("/sys/bus/usb/devices")  # tests point it at a fake folder
ROOT_HUB = "1d6b"  # the Linux Foundation's vendor id: the controllers' own root hubs, never "plugged in"
SECURITY: dict = {"usb": None, "ports": None, "away_since": 0.0, "checked": 0.0, "unlocks": 0}


def usb_devices() -> dict[str, str]:
    """vendor:product:serial -> the device's name ("Ultra Fit", or its maker), for every USB device but root hubs."""
    found = {}
    for device in USB.glob("*"):
        try:
            vendor = (device / "idVendor").read_text().strip()
            product = (device / "idProduct").read_text().strip()
        except OSError:
            continue  # an interface, not a device
        if vendor == ROOT_HUB:
            continue
        name = ""
        for field in ("product", "manufacturer"):
            try:
                name = name or (device / field).read_text().strip()
            except OSError:
                pass
        try:
            serial = (device / "serial").read_text().strip()
        except OSError:
            serial = ""
        found[f"{vendor}:{product}:{serial}"] = name[:40] or "an unnamed device"
    return found


def _usb_file() -> Path:
    """~/.jarvis/data/usb-seen.json: the vendor:product:serial ids of the USB devices seen on this PC (no names)."""
    return paths.folder("data") / "usb-seen.json"


def usb_seen() -> set[str]:
    """The USB devices seen before (F442: a keyboard plugged in after a restart was "new" every time)."""
    try:
        found = json.loads(_usb_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {str(key) for key in found} if isinstance(found, list) else set()


def remember_usb(keys: set[str]) -> None:
    """Keep the devices seen, so a restart of Jarvis doesn't call them new again."""
    paths.write_text_atomic(_usb_file(), json.dumps(sorted(keys)))


def failed_unlocks(since: float) -> int:
    """Failed unlocks of the lock screen in the journal since `since` (read only; 0 when it can't be read)."""
    try:
        text = tools.read(["journalctl", "-q", "--no-pager", "-o", "cat", f"--since=@{int(since)}",
                           "--grep", r"pam_unix\(hyprlock:auth\): authentication failure"], timeout=10)
    except (tools.Unavailable, RuntimeError, OSError):
        return 0
    return sum(1 for line in text.splitlines() if "authentication failure" in line)


def _new_ports() -> list[tuple[int, str]]:
    """(port, program) newly open to the network since the last look, Jarvis's own left out."""
    ports = sysadmin.open_ports()  # the helpers live with the system.ports action (F259)
    if SECURITY["ports"] is None:
        SECURITY["ports"] = set(ports)
        return []
    new = sorted(set(ports) - SECURITY["ports"])
    SECURITY["ports"] = set(ports)
    found = []
    for port in new:
        pid, name = sysadmin.owner(ports[port])  # a readable name: "vite (node) in ~/…", F259
        if pid == os.getpid():
            continue  # Jarvis's own (the web UI, the phone listener)
        found.append((port, name or "a program I can't see"))
    return found


async def security_check(conv, away: bool, now: float | None = None) -> None:
    """New USB devices, failed unlocks while you are away, new ports open to the network."""
    now = now or time.time()
    loop = asyncio.get_running_loop()
    devices = await loop.run_in_executor(None, usb_devices)
    if SECURITY["usb"] is None:
        # what is plugged in at the first look, and (F442) every device seen on this PC before a restart
        SECURITY["usb"] = set(devices) | usb_seen()
        remember_usb(SECURITY["usb"])
    for key in sorted(set(devices) - SECURITY["usb"]):
        SECURITY["usb"].add(key)  # known from now on, even after it is unplugged
        remember_usb(SECURITY["usb"])
        delivery.notice("security", f"A new USB device was plugged in, sir: {devices[key]}.", away,
                        delivery.ALERT_TITLE if away else "", ("USB",))
    if away:
        SECURITY["away_since"] = SECURITY["away_since"] or now
        if now - SECURITY["checked"] >= NET_EVERY_S:
            SECURITY["checked"] = now
            tries = await loop.run_in_executor(None, failed_unlocks, SECURITY["away_since"])
            if tries > SECURITY["unlocks"]:
                SECURITY["unlocks"] = tries
                times = {1: "once", 2: "twice"}.get(tries, f"{tries} times")
                delivery.notice("security", f"Someone tried to unlock the PC {times} while you were away, sir.",
                                True, delivery.ALERT_TITLE)
    else:
        SECURITY.update(away_since=0.0, checked=0.0, unlocks=0)
    for port, name in await loop.run_in_executor(None, _new_ports):  # F258: "ports", not "boards"
        delivery.notice("security", f"Something new is listening on port {port}: {name}.",
                        terms=("port", str(port)))


# ---------- part 9: an app killed for memory (v1.48, F510) ----------

# F510 (12-21 03:06): systemd-oomd killed the Claude app (memory and swap over 90 %) and the mind saw nothing new. The
# journal says it: systemd-oomd's "Marked …/app-<name>-1234.scope for killing" or the kernel's "Killed process 123
# (name)". Only noticed here (urgent, so the mind looks at once); the mind decides what to say.
KILLS_EVERY_S = 30  # the journal is read at most this often (one journalctl, a few milliseconds)
KILLED: dict = {"since": 0.0}
OOMD = re.compile(r"Marked (\S+) for killing")
KERNEL = re.compile(r"Killed process \d+ \(([^)]+)\)")


def app_of(unit: str) -> str:
    """A cgroup path's app, as people name it: ".../app-com.anthropic.Claude-6658.scope" -> "Claude",
    ".../app-firefox@a1b2.service" -> "firefox"."""
    name = unit.rsplit("/", 1)[-1]
    name = re.sub(r"(?:[-@][0-9a-f]+)?\.(?:scope|service)$", "", name).removeprefix("app-")
    name = re.sub(r"^(?:flatpak-|snap\.)", "", name)
    return name.rsplit(".", 1)[-1] if name.count(".") >= 2 else name  # com.anthropic.Claude -> Claude


def memory_kills(since: float) -> list[str]:
    """The apps killed for memory since `since`, from the journal (read only; [] when it can't be read)."""
    try:
        text = tools.read(["journalctl", "-q", "--no-pager", "-o", "cat", f"--since=@{int(since)}",
                           "_COMM=systemd-oomd", "+", "_TRANSPORT=kernel", "--grep", "for killing|Killed process"],
                          timeout=10)
    except (tools.Unavailable, RuntimeError, OSError):
        return []
    found = [app_of(m.group(1)) for m in OOMD.finditer(text)] + [m.group(1) for m in KERNEL.finditer(text)]
    return list(dict.fromkeys(name for name in found if name))


async def kills_check(conv, away: bool, now: float | None = None) -> None:
    """Notice each app the system killed for memory since the last read (none from before Jarvis started)."""
    now = now or time.time()
    if not KILLED["since"]:
        KILLED["since"] = now
        return
    if now - KILLED["since"] < KILLS_EVERY_S:
        return
    since, KILLED["since"] = KILLED["since"], now
    for name in await asyncio.get_running_loop().run_in_executor(None, memory_kills, since):
        delivery.notice("system", f"The system closed {name} because memory ran out (it was killed to free memory; "
                                  "any unsaved work in it is lost).", True)


# ---------- the look ----------

async def check(conv, away: bool) -> None:
    """Every look, while the proactive Jarvis is on (routines.proactive): each part; one failing never stops the
    others."""
    if not config.get("routines.proactive"):
        return
    for part in (agents_check, jobs_check, battery_check, health_check, security_check, kills_check):
        try:
            await part(conv, away)
        except Exception as error:  # a bad look at one part must never stop the watcher
            logger.warning("watch %s: %s", part.__name__, error)
