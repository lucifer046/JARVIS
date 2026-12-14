"""Things running in the background, watched (v1.36 parts 4-8, D198): Jarvis speaks only when one of them changes.

    await watch_jobs.check(conv, away)      # services/proactive.py, every look (30 s); each part on its own kind

Part 4, the coding agent supervisor (kind `agents`), for every agent actions/agents.py lists:
  waiting   waiting for your answer for proactive.agent_wait_minutes (3): urgent, once per wait, and the phone gets
            "A coding agent needs you" when you are away: "Claude Code in Jarvis has been waiting for your answer
            for three minutes, sir."
  stuck     working, but its own file (transcript, rollout, conversation) unchanged for proactive.agent_stuck_minutes
            (15): "Antigravity in site seems stuck, sir: nothing new for fifteen minutes." (once per stretch)
  finished  it stopped working while Jarvis wasn't following it (the follower in services/coding.py already says
            the answer after a prompt Jarvis sent) and you are busy or away: held for the summary ("Codex finished
            in site"); at the PC and free you saw it yourself, so nothing is said. If the start of its answer
            mentions failures or errors, the summary says so: only that yes / no is taken from its words.
An agent's words are never spoken here and never decide anything (they are untrusted).

Part 5, long jobs finished (kind `jobs`):
  downloads  a new file in ~/Downloads of proactive.download_mb (50) or more, once it has stopped growing and has
             no .crdownload / .part beside it: "The download of ubuntu.iso finished, sir." Files there before Jarvis
             started, and small ones, are never announced.
  terminals  the terminal Jarvis opened for "update my system" / "install …" / "remove …" (actions/sysadmin.py
             runs the command under a small bash wrapper that waits for Enter): when the command itself has ended,
             "Updating the system has finished, sir. Its terminal is still open." Whether it worked is in that
             terminal; Jarvis can't see its exit status.
  research   finished deep research already goes out through the router (services/routines.py).

Part 6, battery by time (kind `system`, with v1.35's disk and heat warnings): while it discharges, the rate is
averaged over the last BATTERY_LOOKS looks (one spike doesn't change the minutes), and at BATTERY_WARN minutes left
Jarvis says "About twenty-five minutes of battery left at this rate, sir." (normal), at BATTERY_LAST minutes
(urgent: it cuts through focus and films). Each once per discharge; plugging in starts again. This replaces v1.35's
"Battery's at 15 percent" where the battery says its rate.

Part 7, Jarvis's own health (kind `health`):
  internet  every NET_EVERY_S a TCP connection to the speech service Jarvis listens through (nothing is sent):
            after two failures in a row "We've lost the internet, sir. I can still do things on this PC, but I
            can't hear you until it's back."; when it answers again "The internet is back, sir."
  brain     Claude resting for more than BRAIN_LONG_S (its usage limit, a refused key): "My brain is resting until
            16:30, sir. The instant commands still work."; then "My brain is back, sir."
A part of Jarvis restarting by itself is not said: nothing in Jarvis restarts its parts and counts it yet.

Part 8, the security watch (kind `security`), each read only:
  usb      a USB device not seen before (by vendor, product and serial, so one that comes back after a suspend or a
           restart is not new; the ids seen are kept in ~/.jarvis/data/usb-seen.json, F442): "A new USB device was
           plugged in, sir: Ultra Fit." Urgent while you are away (phone title).
  unlocks  while you are away, the journal's failed unlocks of the lock screen (pam_unix(hyprlock:auth) failures)
           since you left, every NET_EVERY_S: "Someone tried to unlock the PC twice while you were away, sir."
           (urgent; the phone gets "Jarvis has an alert")
  ports    a port newly open to the network (bound to all addresses or a LAN address; localhost is left out, it is
           every dev server), with the program holding it (its script and folder, F259), Jarvis's own excepted:
           "Something new is listening on port 8080, sir: python." "What is on that port?" is answered by the
           system.ports action.
Security updates are not said: Arch's update list doesn't mark which updates are security fixes.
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


def _on(kind: str) -> bool:
    """Is this proactive kind switched on (and the proactive Jarvis at all)?"""
    return bool(config.get("routines.proactive")) and kind in (config.get("proactive.kinds") or [])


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
    told: str = ""  # what was said for this stretch ("waiting", "stuck"): each once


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
    """One look at every agent: waiting too long, stuck, or finished while you were busy or away."""
    now = now or time.time()
    loop = asyncio.get_running_loop()
    running = await loop.run_in_executor(None, agents.live)
    wait_s = float(config.get("proactive.agent_wait_minutes") or 3) * 60
    stuck_s = float(config.get("proactive.agent_stuck_minutes") or 15) * 60
    for key in set(AGENTS) - {agents.key(a) for a in running}:
        AGENTS.pop(key)  # closed: forgotten
    said: set[str] = set()  # the lines said at this look (one line for two sessions that read the same)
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
            if seen.told == "stuck":
                seen.told = ""  # it moved again: a new stretch
        if agent.status == "blocked" and seen.told != "waiting" and now - seen.since >= wait_s:
            seen.told = "waiting"
            # F230: "waiting for whether you trust its folder" wasn't English; and two sessions with one name (two
            # terminals in the same folder) said the same line twice in one look
            waited = _spoken_minutes((now - seen.since) / 60)
            if agent.waiting_for == "trust":
                text, what = (f"{agent.label} has been waiting {waited} for you to trust its folder, sir.",
                              "for you to trust its folder")
            else:
                text, what = f"{agent.label} has been waiting for your answer for {waited}, sir.", "for your answer"
            if text in said:
                continue
            said.add(text)
            await delivery.deliver(conv, delivery.Item("agents", text, "urgent", phone=delivery.AGENT_TITLE,
                                                       brief=f"{agent.spoken} is waiting {what}"), away)
        elif agent.status == "working" and seen.told != "stuck" and seen.changed and now - seen.changed >= stuck_s:
            seen.told = "stuck"
            await delivery.deliver(conv, delivery.Item(
                "agents", f"{agent.label} seems stuck, sir: nothing new for "
                f"{_spoken_minutes((now - seen.changed) / 60)}.", "normal",
                brief=f"{agent.spoken} seems stuck"), away)
        elif was == "working" and agent.status == "idle" and not _following(key):
            await _finished(conv, agent, away)


async def _finished(conv, agent, away: bool) -> None:
    """An agent you weren't being told about finished: held for the summary when you are busy or away."""
    why = await delivery.why_not(conv, away)
    if not why:
        return  # at the PC and free: you saw it
    _prompt, answer = await asyncio.get_running_loop().run_in_executor(None, agents.exchange, agent)
    failing = bool(FAILURES.search(answer[:ANSWER_CHARS]))
    brief = f"{agent.spoken} finished" + (", and its answer mentions failures" if failing else "")
    delivery.STATE["why"] = why
    delivery.hold(conv, delivery.Item("agents", f"{brief[:1].upper()}{brief[1:]}.", "low", brief=brief), why)


# ---------- part 5: long jobs finished ----------

PARTIAL = (".crdownload", ".part", ".tmp", ".download", ".opdownload")  # a browser still writing it
SETTLE_S = 10  # a download unchanged this long (and over two looks) is done
WRAPPER = 'echo "Jarvis: $0"'  # how actions/sysadmin.py's terminal script starts: its bash is found by it
JOBS: dict = {"files": None, "pending": {}, "terminals": {}}  # name -> (size, mtime) known; waiting; pid -> title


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
    least = float(config.get("proactive.download_mb") or 50) * 1024 * 1024
    done = []
    for name in sorted(names - JOBS["files"]):
        size, mtime = listing[name]
        writing = name.endswith(PARTIAL) or any(f"{name}{suffix}" in names for suffix in PARTIAL)
        if writing or size < least:
            continue  # still being written (asked again next look), or too small to mention (never)
        if JOBS["pending"].get(name) == size and now - mtime >= SETTLE_S:
            JOBS["files"].add(name)
            JOBS["pending"].pop(name, None)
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
        short = name if len(name) <= 60 else name[:57] + "…"
        await delivery.deliver(conv, delivery.Item("jobs", f"The download of {short} finished, sir.", "normal",
                                                   brief=f"the download of {short} finished"), away)
    for title in await loop.run_in_executor(None, ended_terminals):
        said = title[:1].upper() + title[1:]
        await delivery.deliver(conv, delivery.Item(
            "jobs", f"{said} has finished, sir. Its terminal is still open.", "normal",
            brief=f"{title} finished"), away)


# ---------- part 6: battery by time ----------

BATTERY_LOOKS = 5  # the rate is the average of the last five looks (2.5 minutes)
BATTERY_WARN, BATTERY_LAST = 30, 10  # minutes left that are said
BATTERY: dict = {"rates": [], "said": set()}


def battery_minutes() -> float | None:
    """Minutes of battery left at the averaged rate, or None while charging / on mains (which starts again)."""
    found = routines.battery_drain()
    if found is None:
        BATTERY.update(rates=[], said=set())
        return None
    left, rate = found
    BATTERY["rates"] = (BATTERY["rates"] + [rate])[-BATTERY_LOOKS:]
    return left / (sum(BATTERY["rates"]) / len(BATTERY["rates"])) * 60


def _about(minutes: float) -> str:
    """25.4 -> 'twenty-five minutes', 9 -> 'nine minutes' (to the nearest five above ten)."""
    n = round(minutes) if minutes < 10 else int(5 * round(minutes / 5))
    words = {1: "a minute", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine",
             10: "ten", 15: "fifteen", 20: "twenty", 25: "twenty-five", 30: "thirty"}
    said = words.get(max(1, n), str(n))
    return said if n == 1 else f"{said} minutes"


async def battery_check(conv, away: bool, now: float | None = None) -> None:
    """The battery's minutes left, at BATTERY_WARN and at BATTERY_LAST."""
    minutes = await asyncio.get_running_loop().run_in_executor(None, battery_minutes)
    if minutes is None or len(BATTERY["rates"]) < 2:  # one look is not a rate yet
        return
    for mark, urgency in ((BATTERY_LAST, "urgent"), (BATTERY_WARN, "normal")):
        if minutes <= mark and mark not in BATTERY["said"]:
            BATTERY["said"] |= {m for m in (BATTERY_LAST, BATTERY_WARN) if m >= mark}  # the last one says both
            text = f"About {_about(minutes)} of battery left at this rate, sir." + (
                " Plug in now, please." if urgency == "urgent" else "")
            await delivery.deliver(conv, delivery.Item("system", text, urgency,
                                                       brief=f"the battery had about {_about(minutes)} left"), away)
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
        await delivery.deliver(conv, delivery.Item(
            "security", f"A new USB device was plugged in, sir: {devices[key]}.", "urgent" if away else "normal",
            brief=f"a new USB device was plugged in ({devices[key]})", phone=delivery.ALERT_TITLE,
            terms=("USB",)), away)
    if away:
        SECURITY["away_since"] = SECURITY["away_since"] or now
        if now - SECURITY["checked"] >= NET_EVERY_S:
            SECURITY["checked"] = now
            tries = await loop.run_in_executor(None, failed_unlocks, SECURITY["away_since"])
            if tries > SECURITY["unlocks"]:
                SECURITY["unlocks"] = tries
                times = {1: "once", 2: "twice"}.get(tries, f"{tries} times")
                await delivery.deliver(conv, delivery.Item(
                    "security", f"Someone tried to unlock the PC {times} while you were away, sir.", "urgent",
                    brief=f"someone tried to unlock the PC {times}", phone=delivery.ALERT_TITLE), away)
    else:
        SECURITY.update(away_since=0.0, checked=0.0, unlocks=0)
    for port, name in await loop.run_in_executor(None, _new_ports):
        await delivery.deliver(conv, delivery.Item(
            "security", f"Something new is listening on port {port}, sir: {name}.", "normal",
            brief=f"port {port} opened ({name})", terms=("port", str(port))), away)  # F258: "ports", not "boards"


# ---------- the look ----------

async def check(conv, away: bool) -> None:
    """Every look: each part on its own kind; one failing never stops the others."""
    for kind, part in (("agents", agents_check), ("jobs", jobs_check), ("system", battery_check),
                       ("health", health_check), ("security", security_check)):
        if _on(kind):
            try:
                await part(conv, away)
            except Exception as error:  # a bad look at one part must never stop the watcher
                logger.warning("watch %s: %s", kind, error)
