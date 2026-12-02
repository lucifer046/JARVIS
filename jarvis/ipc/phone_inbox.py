"""The inbox under the phone app's bell (v1.32, D179), and the alerts that fill it.

    server.alerts = Alerts(server)               # ipc/phone.py: watches the bus, the timers and the tasks
    phone_inbox.add("timer", "Reminder")          # keep one item (any thread)
    phone_inbox.after(last_id)                    # the `inbox {after}` command: newer items, oldest first

Each alert (a question, a reminder, a background task ending, a phone pairing) is kept here, sent at once to every
phone app that is connected (an "inbox" message: the open app shows it and counts it seen, a backgrounded one adds
it to the bell), and pushed through ntfy when no phone is connected and a topic is set.

The owner chose this instead of push notifications (those need the ntfy app on the phone). Each item is
{id, at, kind, title}: a TITLE ONLY ("Reminder", "Task finished", "Jarvis needs your yes"), never a reminder's words,
a task's name, a file name or message text. One exception (D207, the owner 2026-11-30): a question ("confirm") also
keeps what Jarvis asked in `detail` ("Close 3 windows on workspace 2?"), so the phone's inbox can say it. The ntfy
push stays title only. The newest 50 are kept in ~/.jarvis/data/phone-inbox.json, so a restart
loses nothing, and the ids keep growing across restarts (the phone remembers the last id it showed).
"""

import asyncio
import contextlib
import json
import threading
import time

from jarvis.actions import notes
from jarvis.core import config, log, paths
from jarvis.ipc import devices
from jarvis.services import delivery

logger = log.get("phone")
KEEP = 50  # items kept; older ones fall off
ALERT_GAP_S = 30  # at most one push of each kind this often
# bus event -> title; v1.35: the work limit reached (services/proactive.py publishes "worklimit" once per limit)
ALERTS = {"confirm": "Jarvis needs your yes", "phone_pairing": "A new phone is pairing",
          "worklimit": "Your work time is up"}
_LOCK = threading.Lock()  # the alert hooks run on worker threads (timers, tasks) as well as the daemon's loop
_ITEMS: list[dict] | None = None  # loaded from the file on first use


def title_of(event: dict) -> str | None:
    """The inbox title for a bus event, or None. D198: the delivery router's "nudge_phone" carries its title, and
    only one of its fixed titles is passed on (title only: never a message, a name or an agent's words)."""
    name = str(event.get("event", ""))
    if name == "nudge_phone":
        return event.get("title") if event.get("title") in delivery.PHONE_TITLES else None
    return ALERTS.get(name)


def _file():
    """~/.jarvis/data/phone-inbox.json."""
    return paths.folder("data") / "phone-inbox.json"


def _items() -> list[dict]:
    """The items, read from the file the first time (a broken file starts empty, logged)."""
    global _ITEMS
    if _ITEMS is None:
        try:
            _ITEMS = list(json.loads(_file().read_text(encoding="utf-8")))
        except FileNotFoundError:
            _ITEMS = []
        except (OSError, ValueError) as error:
            logger.info("phone inbox unreadable, starting empty: %s", error)
            _ITEMS = []
    return _ITEMS


def forget_loaded() -> None:
    """Drop what is in memory, so the next use reads the file again (as after a restart; for tests)."""
    global _ITEMS
    with _LOCK:
        _ITEMS = None


def add(kind: str, title: str, detail: str = "") -> dict:
    """Keep one item ({id, at, kind, title}, plus `detail` when given) and write the file; returns it. Titles only,
    except a question's own words in `detail` (see the module note)."""
    with _LOCK:
        items = _items()
        item = {"id": (items[-1]["id"] + 1) if items else 1, "at": round(time.time(), 3), "kind": kind,
                "title": title}
        if detail:
            item["detail"] = detail
        items.append(item)
        del items[:-KEEP]
        # write a new file and swap it in: a crash mid-write never leaves half a file
        temp = _file().with_suffix(".tmp")
        temp.write_text(json.dumps(items), encoding="utf-8")
        temp.chmod(0o600)
        temp.replace(_file())
        return item


def after(last_id: int) -> list[dict]:
    """The items newer than last_id, oldest first."""
    with _LOCK:
        return [dict(item) for item in _items() if item["id"] > last_id]


# ---------- the alerts ----------

class Alerts:
    """Questions, reminders, finished tasks and pairings -> the inbox, the connected apps and (no app connected)
    a title-only push. One per phone listener; its hooks run on the daemon's loop and on worker threads."""

    def __init__(self, server):
        self.server = server  # the PhoneServer: its links, its loop, its Bus
        self.sent: dict[str, float] = {}  # alert kind -> when it was last pushed

    async def watch(self) -> None:
        """The bus: a question waiting for a yes, or a phone pairing."""
        events = self.server.bus.subscribe()
        try:
            while True:
                event = await events.get()
                if title := title_of(event):
                    # D207: a question keeps what was asked, for the phone's inbox; the push below stays title only
                    detail = str(event.get("question") or "") if event["event"] == "confirm" else ""
                    self.keep(event["event"], title, detail)
                    await self.push(event["event"], title)  # on the loop already: no hand-over needed
        finally:
            self.server.bus.unsubscribe(events)

    def timer_due(self, timer) -> None:
        """timers.ON_DUE hook (the timer's thread): a timer or reminder is due -> "Reminder", never its words."""
        self.alert("timer", "Reminder")

    def task_finished(self, view: dict) -> None:
        """tasks.ON_FINISH hook (a worker thread): a background task ended -> its outcome, never its name."""
        if view.get("status") in ("done", "failed"):
            self.alert("task", "Task finished" if view.get("status") == "done" else "Task failed")

    def keep(self, kind: str, title: str, detail: str = "") -> None:
        """Keep it in the inbox and send it at once to the apps that are connected (any thread)."""
        item = add(kind, title, detail)
        self.server.send(None, {"event": "inbox", "item": item})  # live test 11-25: an open app showed nothing

    def alert(self, kind: str, title: str) -> None:
        """From a worker thread: keep it, send it, and hand the push to the daemon's loop."""
        self.keep(kind, title)
        if self.server.loop:
            with contextlib.suppress(RuntimeError):  # the loop is gone (shutdown)
                asyncio.run_coroutine_threadsafe(self.push(kind, title), self.server.loop)

    async def push(self, kind: str, title: str) -> bool:
        """Send one alert through ntfy: TITLE ONLY (never message text, names or page content). Sent only when a
        confirmed phone exists, none is connected, the topic is set, and not the same kind in the last 30 s."""
        if self.server.links or not any(d["confirmed"] for d in devices.listing()) \
                or not config.secret("NTFY_TOPIC"):
            return False
        if time.monotonic() - self.sent.get(kind, -ALERT_GAP_S) < ALERT_GAP_S:
            return False
        self.sent[kind] = time.monotonic()
        try:
            await asyncio.get_running_loop().run_in_executor(None, notes.send_push, title, "Jarvis")
        except Exception as error:  # no network: the app shows the question when it next connects
            logger.info("phone alert not sent: %s", error)
            return False
        return True
