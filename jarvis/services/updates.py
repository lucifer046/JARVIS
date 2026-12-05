"""Updates by themselves (v1.29, D238): check GitHub now and then, ask when a new version is ready, and say how
the last update went.

    updates_task = asyncio.create_task(updates.run(conv))   # main.py, at start

FIRST_CHECK_S after start, then every CHECK_EVERY_S, while updates.check is on: actions/update.check() (update.py
fetches from GitHub). When the version on main is newer and this install can take it (not a developer's checkout),
Jarvis asks once, through the delivery router so a call or a focus session is never interrupted:
  "Sir, a Jarvis update is ready: version 0.1.30, 3 changes. Shall I install it?"
A yes is the action jarvis.update (it restarts Jarvis). No answer, or "not now": asked again after ASK_AGAIN_S.
At start, the last update's result is said once ("Updated to 0.1.30, sir."), whether it worked or went back.
"""

import asyncio
import time

from jarvis.actions import day
from jarvis.actions import update as update_actions
from jarvis.actions.registry import Action
from jarvis.core import config, log
from jarvis.services import delivery

logger = log.get("update")
FIRST_CHECK_S = 120  # after start: Jarvis settles first (and the network after a login)
CHECK_EVERY_S = 6 * 3600
ASK_AGAIN_S = 24 * 3600  # the same version is offered again a day later if it wasn't installed


async def run(conv) -> None:
    """The background loop: say the last update's result, then check now and then. Never raises."""
    await asyncio.sleep(FIRST_CHECK_S)
    try:
        await announce(conv)
    except Exception:  # a broken record must not stop the checks
        logger.exception("saying the last update's result failed")
    while True:
        if config.get("updates.check"):
            try:
                found = await asyncio.to_thread(update_actions.check)
                await offer(conv, found, time.time())
            except Exception:  # a failed check waits for the next one
                logger.exception("the update check failed")
        await asyncio.sleep(CHECK_EVERY_S)


def words(run: dict) -> str:
    """How an update went, in one sentence (the run recorded by update.py)."""
    to, back = run.get("to_version") or "the new version", run.get("from_version") or "the old version"
    if run.get("result") == "updated":
        return f"Updated to {to}, sir."
    if run.get("result") == "undone":
        return f"I'm back on version {to}, sir, as you asked."
    return f"The update to {to} didn't work ({run.get('why')}), so I went back to {back}, sir."


async def announce(conv) -> None:
    """Say the newest run once (it happened while Jarvis restarted), and mark it as said."""
    found = await asyncio.to_thread(update_actions.history)
    runs = found.get("runs") or []
    if not runs or runs[-1].get("said"):
        return
    runs[-1]["said"] = True
    await asyncio.to_thread(update_actions.save_history, found)
    logger.info("last update: %s", runs[-1].get("result"))
    await delivery.deliver(conv, delivery.Item("update", words(runs[-1]), "normal", keep_s=12 * 3600))


def due(found: dict, offered: dict, now: float) -> str:
    """The question to ask, or '' when there is nothing to ask: not installable here, up to date, or this
    version was offered less than ASK_AGAIN_S ago."""
    if not found.get("ok") or not found.get("behind"):
        return ""
    if offered.get("remote") == found.get("remote") and now - float(offered.get("at") or 0) < ASK_AGAIN_S:
        return ""
    count = found.get("count") or found["behind"]
    version = f"version {found['new_version']}" if found.get("new_version") else "a new version"
    return f"Sir, a Jarvis update is ready: {version}, {count} change{'s' if count != 1 else ''}. Shall I install it?"


async def offer(conv, found: dict, now: float) -> bool:
    """Ask about the update when one is due. True when it was asked (or held for a better moment)."""
    record = await asyncio.to_thread(update_actions.history)
    text = due(found, record.get("offered") or {}, now)
    if not text:
        return False
    record["offered"] = {"remote": found.get("remote"), "at": now}
    await asyncio.to_thread(update_actions.save_history, record)
    day.LAST_SAID.update(kind="update", at=time.time())  # "not now" answers this one
    logger.info("update offered: %s", found.get("new_version"))
    if await delivery.why_not(conv):  # a call, a focus session …: held as a plain line, the page has the button
        await delivery.deliver(conv, delivery.Item("update", text.split(" Shall I")[0] + " Say \"update Jarvis\" to "
                                                   "install it.", "normal", keep_s=ASK_AGAIN_S))
        return True
    action = Action("jarvis.update", {}, "proactive")
    await conv.report(conv.gate.ask([action], text, "proactive", "a Jarvis update is ready (D238)"))
    return True
