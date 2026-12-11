"""Reading back through the WhatsApp groups once, so Jarvis learns how the owner writes (D299, 2026-12-11).

    found = await whatsapp_readback.read_back(conv)                 # the groups left: each one's last 100 messages
    found = await whatsapp_readback.run_read_back(conv, again=True)  # `python run.py style learn`: every group again
    asyncio.create_task(whatsapp_readback.read_back_loop(conv))      # started with the daemon: by itself

A new install knows none of the owner's messages, and a check reads only today's. So, by itself, Jarvis reads back
through each switched-on group once and keeps the owner's own lines (services/whatsapp_learn.keep_mine: never
Jarvis's sends, never other people's messages), until it has WARM_TARGET of them. It runs only when Jarvis is free
and WhatsApp is already open (it never opens WhatsApp for this), and skips a group with unread messages: opening it
could mark them read before a check reports them; that group is tried again later. With WhatsApp on a hidden
workspace a read gets only the few messages already drawn, and a group low in the chat list isn't found (F130); such
a group counts as tried, not done, and is read again later (TRIES times), so a look at WhatsApp finishes it.

Everything stays on this computer: the messages in ~/.jarvis/data/whatsapp/mine.jsonl, which groups were read back
in read-back.json, by a hash of the name (both 0600). Logs give counts only, never a name or a message.
"""

import asyncio
import hashlib
import json
import time
from pathlib import Path

from jarvis.core import log, paths
from jarvis.services import whatsapp, whatsapp_learn, whatsapp_reply
from jarvis.whatsapp import channel, community

logger = log.get("whatsapp")
WARM_TARGET = 150  # with this many of the owner's messages the card is steady: no more reading back by itself
READ_BACK = 100  # messages read back per group (the most the extension reads at once)
WARM_FIRST_S = 180  # the first try waits for start-up, WhatsApp opening and the first check
WARM_EVERY_S = 1800  # then every 30 minutes, until every group has been read back once
FULL_READ = 50  # a read this long went far back: the group is done. A shorter one may be WhatsApp out of sight
TRIES = 3  # ... (Chrome draws nothing there, F130: ~14 messages came back on 12-11), so it is tried again, 3 times


def read_back_file() -> Path:
    """~/.jarvis/data/whatsapp/read-back.json: how often each group was read back, by a hash of its name."""
    return paths.folder("data") / "whatsapp" / "read-back.json"


def _group_hash(name: str) -> str:
    """A group's name as a short hash: the file never shows a group's name (like whatsapp_notes)."""
    return hashlib.sha256(community.key(name).encode()).hexdigest()[:16]


def _tries() -> dict:
    """{group hash: tries so far (TRIES = done)}; {} when the file is missing or damaged."""
    try:
        found = json.loads(read_back_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def read_back_left(again: bool = False) -> list[str]:
    """The switched-on groups not read back yet ([] once WARM_TARGET messages are kept). again: all of them."""
    groups = [g["name"] for g in community.load()["groups"] if g["mode"] != "off"]
    if again:
        return groups
    if whatsapp_learn.count_mine() >= WARM_TARGET:
        return []
    tries = _tries()
    return [name for name in groups if tries.get(_group_hash(name), 0) < TRIES]


async def read_back(conv, again: bool = False) -> dict:
    """Read back through the groups left (each one's last READ_BACK messages) and keep the owner's own lines.
    A group with unread messages is skipped for now: opening it could mark them read before a check reports them.
    Returns {"groups": read, "skipped": with unread messages, "missing": not found in WhatsApp, "kept": new
    messages, "total": kept in all}."""
    left = read_back_left(again)
    found = {"groups": 0, "skipped": 0, "missing": 0, "kept": 0}
    if left:
        # 1. which of them have unread messages (only their rows in the chat list; nothing is opened)
        rows = await conv.whatsapp.request("unread", {"only": left}, timeout=60)
        unread = {row["group"]: row["unread"] for row in rows.get("groups", [])}
        tries = _tries()
        for name in left:
            if unread.get(name, 0) > 0:
                found["skipped"] += 1
                continue
            # 2. the newest messages, oldest first; the extension closes the chat again afterwards (F237)
            try:
                read = await conv.whatsapp.request("read", {"group": name, "count": READ_BACK}, timeout=90)
            except (RuntimeError, LookupError, TimeoutError):
                # first live run (12-11): one group wasn't in the chat list and the whole read-back stopped. A group
                # WhatsApp can't find is skipped and tried again later; the others are still read
                found["missing"] += 1
                continue
            messages = read.get("messages") or []
            found["kept"] += whatsapp_learn.keep_mine(name, messages)
            found["groups"] += 1
            # a long read is done at once; a short one (maybe WhatsApp out of sight) only counts as one try
            key = _group_hash(name)
            tries[key] = TRIES if len(messages) >= FULL_READ else tries.get(key, 0) + 1
            paths.write_text_atomic(read_back_file(), json.dumps(tries))  # after each group: a stop loses none
    found["total"] = whatsapp_learn.count_mine()
    # counts only: never a group's name or a message (D94)
    logger.info("whatsapp style: read back %d groups (%d skipped, unread; %d not found), kept %d new; %d in all",
                found["groups"], found["skipped"], found["missing"], found["kept"], found["total"])
    return found


def _free(conv) -> bool:
    """May a read-back start now? WhatsApp open and connected, no check or reply loop, Jarvis free, not quiet hours:
    the same moments a check by itself may run."""
    now = time.localtime()
    if community.in_quiet_hours(community.load(), now.tm_hour, now.tm_min):
        return False
    if conv.whatsapp is None or not conv.whatsapp.connected or whatsapp.running() or whatsapp_reply.active():
        return False
    return not (conv.standby or conv.listener.listening or (conv.turn is not None and not conv.turn.done()))


async def run_read_back(conv, again: bool = False) -> dict:
    """One read-back as the WhatsApp task: "stop" stops it, and no check starts while it reads (whatsapp.RUNNING).
    It never opens WhatsApp itself (BACKGROUND, like a check nobody asked for)."""
    async def work() -> dict:
        channel.BACKGROUND.set(True)  # this task's context only
        return await read_back(conv, again)

    task = asyncio.create_task(work())
    whatsapp.RUNNING.update(task=task, periodic=True)
    return await task


async def read_back_loop(conv) -> None:
    """Runs for the daemon's life (started by the conversation): every WARM_EVERY_S, read back the groups left
    while Jarvis is free. Ends once nothing is left."""
    await asyncio.sleep(WARM_FIRST_S)
    while read_back_left():
        try:
            if _free(conv):
                await run_read_back(conv)
        except asyncio.CancelledError:
            if asyncio.current_task().cancelling():  # the daemon is stopping (not just "stop" of the read)
                raise
        except Exception as error:  # WhatsApp closed or changed: try again later, never stop the daemon
            logger.info("whatsapp style: read back failed (%s)", type(error).__name__)
        await asyncio.sleep(WARM_EVERY_S)
