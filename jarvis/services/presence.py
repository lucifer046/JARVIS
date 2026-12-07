"""Leaving and arriving with your phone (v1.36 part 20, D198; kind `presence`), from your home Wi-Fi.

    presence.seen(device_id, address)     # proactive's bus listener: the phone app connected ("phone_seen")
    await presence.check(conv, away)      # services/proactive.py, every look (30 s)

The phone app runs only while it is open (D192), so its connection can't say whether you are home. Instead, when the
app connects over your home network, that phone's Wi-Fi address is kept (~/.jarvis/data/presence.json: the
address and when, nothing else). While you are away from the PC, each look sends the address one quiet probe
(`ping -c 1`: its own answer doesn't matter, it makes the PC look for the phone on the network) and reads the PC's
neighbour table (`ip neigh`): a phone that answers there is at home, with the app closed and the screen off too.

  left   no phone answering for GONE_S while you are away from the PC and it is unlocked (and No-lock is off: then
         you keep it unlocked on purpose, D188): the PC is locked through the gate, and the phone's bell says "Jarvis
         locked your PC". F352, D267: it used to ASK "Shall I lock the PC?", shown on the PC that nobody was at; the
         one who could answer had just left. At a safety level that asks for a lock, the gate's question still goes
         to the phone's bell. Once per leaving.
  home   a phone answering again after HOME_AFTER_S away: what was held is said as a welcome home ("Welcome home,
         sir. While you were out: …"), so the welcome back at the PC doesn't repeat it.

Never the phone's location, nothing about the network but that one address. An address from outside the home
network (Tailscale's 100.64.0.0/10, or a public one) is not kept: the app connecting from there isn't "home".
"""

import asyncio
import ipaddress
import json
import re
import time

from jarvis.actions.registry import Action
from jarvis.core import config, log, paths
from jarvis.hands import hyprland, system, tools
from jarvis.services import delivery

logger = log.get("presence")
GONE_S = 10 * 60  # a phone asleep may miss a probe or two; ten minutes without an answer = gone
HOME_AFTER_S = 3600  # back after an hour or more away = "welcome home" (a walk to the shop isn't)
TAILSCALE = ipaddress.ip_network("100.64.0.0/10")  # the app connecting through Tailscale: not on the home network
HERE_STATES = ("REACHABLE", "STALE", "DELAY", "PROBE", "PERMANENT")  # ip neigh states of a device that answered
# in memory: when a phone last answered, when they all went quiet, whether you left (and when), asked this leaving
STATE: dict = {"answered_at": 0.0, "quiet_since": 0.0, "left_at": 0.0, "asked": False}


def _on() -> bool:
    """Is the presence kind switched on (and the proactive Jarvis at all)? Off: no address is even kept."""
    return bool(config.get("routines.proactive")) and "presence" in (config.get("proactive.kinds") or [])


def _file():
    """~/.jarvis/data/presence.json: {device id: {"address", "at"}}."""
    return paths.folder("data") / "presence.json"


def phones() -> dict:
    """The kept home addresses, per paired phone."""
    try:
        return dict(json.loads(_file().read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}


def home_address(address: str) -> bool:
    """Is this an address on a home network (private IPv4, not Tailscale, not this PC itself)?"""
    try:
        found = ipaddress.ip_address(address)
    except ValueError:
        return False
    return found.version == 4 and found.is_private and not found.is_loopback and found not in TAILSCALE


def seen(device_id: str, address: str) -> None:
    """The phone app connected from `address`: keep it when it is a home-network address."""
    if not _on() or not device_id or not home_address(address):
        return
    kept = phones()
    if kept.get(device_id, {}).get("address") != address:
        logger.info("phone home address learned")  # never the address itself in the log
    kept[device_id] = {"address": address, "at": round(time.time())}
    paths.write_text_atomic(_file(), json.dumps(kept, indent=1))


def answers(address: str) -> bool:
    """Does the phone answer on the home network now? One quiet probe, then the PC's neighbour table."""
    try:
        tools.read(["ping", "-c", "1", "-W", "1", "-q", address], timeout=3)
    except (tools.Unavailable, RuntimeError):
        pass  # phones often ignore ping; the probe still makes the PC look for it on the network
    try:
        table = tools.read(["ip", "neigh", "show", address], timeout=3)
    except (tools.Unavailable, RuntimeError):
        return False
    return any(state in table.split() for state in HERE_STATES) and bool(re.search(r"\blladdr\b", table))


def any_answers() -> bool | None:
    """True when a kept phone answers, False when none does, None when no address is kept (unavailable)."""
    kept = phones()
    if not kept:
        return None
    return any(answers(str(entry.get("address") or "")) for entry in kept.values())


async def _left(conv, now: float) -> None:
    """You left with the phone: lock the PC (through the gate), unless it is locked already or No-lock is on.
    D267 (F352, 12-07 21:26): asking first put the question on the PC, which nobody was at. A locked PC loses
    nothing (your password opens it again), so it is locked and the phone is told; if your safety level makes the
    gate ask, that question reaches the phone's bell as before."""
    loop = asyncio.get_running_loop()
    STATE["asked"] = True
    if await loop.run_in_executor(None, hyprland.locked) or system.no_lock_until() > now:
        return
    outcome = await conv.gate.submit(Action("session.lock", {}, "proactive"))
    if outcome.status == "done":
        logger.info("left with the phone: locked the PC")
        conv.bus.publish("nudge_phone", title=delivery.LOCKED_TITLE)  # the phone's bell, title only (D179)
    else:
        logger.info("left with the phone: the lock was %s (%s)", outcome.status, outcome.message)


async def _home(conv, now: float) -> None:
    """Back home: what was held, said as a welcome home (nothing when nothing was held)."""
    held = delivery.take(now)
    if not held:
        return
    words, page = delivery.summary(held, "While you were out")
    if page:
        conv.bus.publish("answer", text=page)
    await delivery.deliver(conv, delivery.Item("presence", f"Welcome home, sir. {words}", "normal", keep_s=600))


async def check(conv, away: bool, now: float | None = None) -> None:
    """While you are away from the PC: is the phone still home? Left -> the PC is locked; back -> welcome home."""
    now = now or time.time()
    if not _on():
        return
    if not away:
        STATE.update(answered_at=now, quiet_since=0.0, left_at=0.0, asked=False)  # at the PC = home
        return
    here = await asyncio.get_running_loop().run_in_executor(None, any_answers)
    if here is None:
        return  # no home address kept yet: unavailable (the app has to connect over the home Wi-Fi once)
    if here:
        if STATE["left_at"] and now - STATE["left_at"] >= HOME_AFTER_S:
            await _home(conv, now)
        STATE.update(answered_at=now, quiet_since=0.0, left_at=0.0, asked=False)
        return
    STATE["quiet_since"] = STATE["quiet_since"] or now
    if now - STATE["quiet_since"] >= GONE_S and not STATE["left_at"]:
        STATE["left_at"] = STATE["quiet_since"]  # you left when it went quiet, not ten minutes later
        if not STATE["asked"]:
            await _left(conv, now)
