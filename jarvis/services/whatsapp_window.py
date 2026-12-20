"""WhatsApp's own window (F17, F131, D204): open it when the extension needs a page, and at start out of sight.

    await whatsapp_window.open_app(conv)       # no WhatsApp window anywhere: start the app (through the gate)
    await whatsapp_window.open_at_start(conv)  # at start (and when "Watch my groups" is switched on, F244): open it
                                               # on a far, empty workspace, unseen
    await whatsapp_window.reopen_if_closed(conv)  # F376, once a minute: closed later while watching? open it again

An open WhatsApp window is never moved or brought forward: that switched the owner's workspace once (F131).
Split from services/whatsapp.py (the checks), which uses open_app and reopen_if_closed. Reading WhatsApp in a window
you can't see works, with one limit (F130, F482): nothing is drawn there, so WhatsApp loads no search results or
older messages. On Hyprland a `render_unfocused` window rule for this window keeps it drawn (README troubleshooting).
"""

import asyncio
import time

from jarvis.actions.registry import Action
from jarvis.core import config, paths
from jarvis.hands import desktop
from jarvis.hands import tools as hand_tools
from jarvis.whatsapp import community
from jarvis.whatsapp.channel import Unavailable


def whatsapp_window_open() -> bool:
    """Is the WhatsApp web app's window open anywhere (any workspace, minimized too)? False without Hyprland.
    On a Mac (P3) the web app is a bundle of its own (com.google.Chrome.app.<id>), named in its window's title."""
    try:
        return any("web.whatsapp.com" in w.app.lower() or
                   (w.app.lower().startswith("com.google.chrome.app.") and "whatsapp" in w.title.lower())
                   for w in desktop.windows(hidden=True))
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
    taken = {w.workspace for w in desktop.windows(hidden=True)}
    return next((str(n) for n in range(max(2, start), 11) if str(n) not in taken), "10")


async def open_at_start(conv, page_missing: bool = False) -> str:
    """D204 (owner, 2026-11-29): when Jarvis starts, the WhatsApp assistant is set up and "Watch my groups" is on
    (F244), open the WhatsApp app out of sight on a far, empty workspace, so the extension has its page without
    WhatsApp on your main screens. Also used when "Watch my groups" is switched on. An open WhatsApp window is left
    where it is (a restart of Jarvis moves nothing). Returns what happened, for the log. It goes through the gate
    like any app.open, so at safety level ask you are asked first. page_missing (F376): the extension is connected
    but found no WhatsApp page, so a connection alone doesn't mean WhatsApp is open."""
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
    # F466 (12-17 22:01): after a fresh install the extension had no way to reach Jarvis for 16 minutes, and the log
    # said only "already open"; opening WhatsApp can't help then, so say what is missing, once here and in the UI
    if not host_registered():
        said = "WhatsApp can't reach Jarvis: its link with Chrome isn't set up (Settings → WhatsApp)"
        conv.bus.publish("log", level="warning", text=said)
        return said
    # already open (a tab, say); F440: the extension connects from Chrome with no WhatsApp page too, so it is asked
    if conv.whatsapp is not None and conv.whatsapp.connected and not page_missing and await has_page(conv.whatsapp):
        return "already connected"
    try:
        if await asyncio.to_thread(whatsapp_window_open):
            # F466: open but not connected is not "fine": the checks can't run until the extension connects
            linked = conv.whatsapp is not None and conv.whatsapp.connected
            return "already open" if linked else "already open, but its extension hasn't connected yet"
        where = await asyncio.to_thread(far_workspace, int(config.get("whatsapp.start_workspace_from") or 5))
    except (hand_tools.Unavailable, RuntimeError, OSError) as error:  # no Hyprland: nothing to place it on
        return f"unavailable: {error}"
    outcome = await conv.gate.submit(Action("app.open", {"name": "WhatsApp", "workspace": where, "quiet": True},
                                            "whatsapp"))
    return outcome.message if outcome.status == "done" else f"{outcome.status}: {outcome.message}"


def host_registered() -> bool:
    """F466: is the WhatsApp extension's host registered with Chrome (`setup.py --whatsapp` or the setup button)?
    Without it the extension can never connect to Jarvis."""
    return (paths.hosts_dir("chrome") / "com.jarvis.whatsapp.json").is_file()


async def has_page(link) -> bool:
    """F440: has the connected extension a WhatsApp page? Asked with the read-only `fresh`, which never opens the app;
    only "WhatsApp isn't open" (Unavailable) means no page. Still loading or slow still means a page is there."""
    try:
        await link.request("fresh", timeout=10, open_if_needed=False)
    except Unavailable:
        return False
    except Exception:  # loading, slow, a changed page: there is a page, so nothing is opened over it
        return True
    return True


# F376: wait this long after WhatsApp was found gone (F38: reopened seconds after the owner closed it, many times,
# was the complaint), then try at most once in REOPEN_EVERY_S, so a refused or failed open isn't asked every minute
REOPEN_AFTER_S = 300
REOPEN_EVERY_S = 600
REOPENED: dict = {"at": 0.0, "gone": 0.0}  # when the last try started; when WhatsApp was first found gone (memory)


async def reopen_if_closed(conv) -> str:
    """F376 (owner, 2026-12-11): while "Watch my groups" is on, a WhatsApp closed after the start is opened again out
    of sight, as at start, or the checks by themselves would stop without a word (a check nobody asked for never
    opens it, F38). Called once a minute by the periodic loop. Only when WhatsApp is really gone: the extension isn't
    connected (Chrome closed), or it is but the last command found no WhatsApp page. Only after it has been gone
    REOPEN_AFTER_S, not in standby or quiet hours (no check would run then), and at most once in REOPEN_EVERY_S.
    Returns what happened, "" when nothing was tried."""
    # 1. is WhatsApp gone? A connected extension that last answered from a page means it is open (a tab, say)
    link = conv.whatsapp
    if link is None or (link.connected and not link.no_page):
        REOPENED["gone"] = 0.0
        return ""
    now = time.time()
    REOPENED["gone"] = REOPENED["gone"] or now
    if now - REOPENED["gone"] < REOPEN_AFTER_S or now - REOPENED["at"] < REOPEN_EVERY_S or conv.standby:
        return ""
    # 2. would a check run now? (open_at_start checks the rest: the setting, groups switched on, watching on)
    settings = community.load()
    clock = time.localtime()
    if not settings["periodic"].get("enabled") or community.in_quiet_hours(settings, clock.tm_hour, clock.tm_min):
        return ""
    # 3. open it out of sight, through the gate, like at start
    REOPENED["at"] = now
    return await open_at_start(conv, page_missing=True)
