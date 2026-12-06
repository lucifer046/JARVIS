"""WhatsApp's own window (F17, F131, D204): open it when the extension needs a page, and at start out of sight.

    await whatsapp_window.open_app(conv)       # no WhatsApp window anywhere: start the app (through the gate)
    await whatsapp_window.open_at_start(conv)  # at start (and when "Watch my groups" is switched on, F244): open it
                                               # on a far, empty workspace, unseen

An open WhatsApp window is never moved or brought forward: that switched the owner's workspace once (F131).
Split from services/whatsapp.py (the checks), which re-exports these names. Reading from WhatsApp in a window you
can't see works, with one limit (F130): Chrome draws nothing there, so lists are read only as far as drawn.
"""

import asyncio

from jarvis.actions.registry import Action
from jarvis.core import config
from jarvis.hands import hyprland
from jarvis.hands import tools as hand_tools
from jarvis.whatsapp import community


def whatsapp_window_open() -> bool:
    """Is the WhatsApp web app's window open anywhere (any workspace, minimized too)? False without Hyprland."""
    try:
        return any("web.whatsapp.com" in w.app.lower() for w in hyprland.windows(hidden=True))
    except (hand_tools.Unavailable, RuntimeError, OSError):
        return False


async def open_app(conv) -> str:
    """Start the owner's WhatsApp web app so the extension has a page to work in (F17). Goes through the safety gate
    like any app.open. Returns "" when it is open, else why it is not.
    F131 (11-23 01:10): right after Jarvis restarts, the extension needs 15-25 s to connect again; a check in that gap
    called app.open, which brings an open app forward, and the owner was switched to WhatsApp's workspace. When the
    window is already open nothing is opened or focused: the channel just waits for the extension."""
    if await asyncio.to_thread(whatsapp_window_open):
        return ""
    outcome = await conv.gate.submit(Action("app.open", {"name": "WhatsApp"}, "whatsapp"))
    return "" if outcome.status == "done" else outcome.message


def far_workspace(start: int) -> str:
    """The first workspace from `start` to 10 with no window on it; "10" when all of them have one (D204)."""
    taken = {w.workspace for w in hyprland.windows(hidden=True)}
    return next((str(n) for n in range(max(2, start), 11) if str(n) not in taken), "10")


async def open_at_start(conv) -> str:
    """D204 (owner, 2026-11-29): when Jarvis starts, the WhatsApp assistant is set up and "Watch my groups" is on
    (F244), open the WhatsApp app out of sight on a far, empty workspace, so the extension has its page without
    WhatsApp on your main screens. Also used when "Watch my groups" is switched on. An open WhatsApp window is left
    where it is (a restart of Jarvis moves nothing). Returns what happened, for the log. It goes through the gate
    like any app.open, so at safety level ask you are asked first."""
    if not config.get("whatsapp.open_at_start"):
        return "off"
    settings = community.load()
    if not [g for g in settings["groups"] if g["mode"] != "off"]:
        # F327: this used to say "the WhatsApp assistant isn't set up", even with the extension connected, and sent
        # people to a setup they had already done. What it means is that no group is switched on yet
        return "no WhatsApp groups are switched on yet (Settings → WhatsApp)"
    # F244 (owner, 11-30): with "Watch my groups" off nothing checks by itself, so there is no reason to open it
    if not settings["periodic"].get("enabled"):
        return "watch my groups is off"
    if conv.whatsapp is not None and conv.whatsapp.connected:  # WhatsApp is already open (a tab, say)
        return "already connected"
    try:
        if await asyncio.to_thread(whatsapp_window_open):
            return "already open"
        where = await asyncio.to_thread(far_workspace, int(config.get("whatsapp.start_workspace_from") or 5))
    except (hand_tools.Unavailable, RuntimeError, OSError) as error:  # no Hyprland: nothing to place it on
        return f"unavailable: {error}"
    outcome = await conv.gate.submit(Action("app.open", {"name": "WhatsApp", "workspace": where, "quiet": True},
                                            "whatsapp"))
    return outcome.message if outcome.status == "done" else f"{outcome.status}: {outcome.message}"
