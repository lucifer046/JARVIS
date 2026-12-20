"""One inbox (v1.26 part 4, owner's choice: a spoken summary only): "who messaged me anywhere?" in one line.

    inbox.all {}    "WhatsApp: Robotics Club (4), Asha (1). Gmail: 12 unread. Telegram: Ana, Ravi."

Three sources, each read only where it is already open (reading an inbox never opens an app; Kayra's rule):
  1. WhatsApp: the unread chats, when the WhatsApp extension is connected (asked through actions/whatsapp.py);
  2. Gmail: the unread count in an open Gmail tab's title ("Inbox (12) - …") in every connected Chrome profile;
  3. other apps (Telegram, Slack, Discord, Signal, Teams …): desktop notifications seen in the last 6 hours.

The notification log is a `dbus-monitor` process started by the daemon (start()/stop() from main.py): it watches
the desktop's Notify calls and keeps only the app, the sender (the notification's title) and the time, in memory.
A message's text is never logged or saved. The body's first line tells which website a Chrome notification came from;
with proactive.read_messages on (D325) the start of the message (TEXT_CHARS) is kept in memory too, for the
proactive mind to judge whether it matters (it goes to Claude as untrusted text). Off: only who and when. Replying
stays with each app's own tools (WhatsApp send asks first; Gmail compose).
"""

import collections
import re
import subprocess
import threading
import time
from collections.abc import Iterator

from jarvis.actions import whatsapp
from jarvis.actions.registry import Spec, register
from jarvis.browser import obu, profiles
from jarvis.core import config, log, platform
from jarvis.hands import tools

logger = log.get("inbox")
RECENT_S = 6 * 3600  # "anywhere" looks at the last six hours of notifications
KEEP = 300  # notifications remembered at most (app, sender, time only)
SHOWN = 5  # chats or senders named per app
WHATSAPP_S = 30  # the unread check through the extension
# (word in the app name or the website, the app as Jarvis says it); first match wins
MESSAGING = (("whatsapp", "WhatsApp"), ("telegram", "Telegram"), ("signal", "Signal"), ("slack", "Slack"),
             ("discord", "Discord"), ("teams", "Teams"), ("instagram", "Instagram"), ("messenger", "Messenger"),
             ("linkedin", "LinkedIn"), ("thunderbird", "email"), ("geary", "email"), ("evolution", "email"),
             ("mail.google.com", "Gmail"), ("gmail", "Gmail"))
WATCH = ["dbus-monitor", "--session", "interface='org.freedesktop.Notifications',member='Notify'"]
NOTES: collections.deque = collections.deque(maxlen=KEEP)  # {"at", "app", "who", "text"}; newest last
TEXT_CHARS = 200  # the start of a message kept (in memory only) for the mind: enough to tell what it is about
LAUNCH = subprocess.Popen  # how the watcher is started (tests replace it: they never start desktop programs)
_WATCHER: dict = {"proc": None}


# ---------- the notification log (dbus-monitor) ----------

def app_of(app_name: str, body_start: str = "") -> str | None:
    """Which messaging app a notification is from ("Telegram"), or None. Chrome's own notifications name the
    website on the first line of their text ("web.whatsapp.com"), so that line is looked at too."""
    text = f"{app_name} {body_start}".lower()
    return next((label for needle, label in MESSAGING if needle in text), None)


def _value(line: str) -> str:
    """The text of a one-line dbus-monitor `string "…"` line: between the first and the last quote."""
    start = line.find('"') + 1
    end = line.rfind('"')
    return line[start:end] if end >= start else line[start:].rstrip("\n")


def _opened(line: str) -> bool:
    """Does this `string "…` line open a text whose closing quote comes on a later line (a text of several lines)?"""
    return line.lstrip().startswith("string") and line.find('"') == line.rstrip("\n").rfind('"')


def parse(lines) -> Iterator[tuple[str, str, str]]:
    """(app name, title, the start of the text) for each Notify call in dbus-monitor's output. Notify's arguments
    come in order: app name, replaces id, icon, title, text, … (only the top-level ones, three spaces in). A text of
    several lines is printed over several lines (Chrome's: the website, then the message): they are joined."""
    args: list[str] | None = None
    open_text: list[str] | None = None  # the lines of a text still waiting for its closing quote
    for line in lines:
        if open_text is not None and args is not None:
            end = line.rstrip("\n")
            open_text.append(end[:-1] if end.endswith('"') else end)
            if not end.endswith('"'):
                continue
            args.append("\n".join(open_text))
            open_text = None
        elif line.startswith("method call") and "member=Notify" in line:
            args = []
            continue
        elif args is not None and re.match(r"^ {3}\S", line):
            if _opened(line):
                open_text = [line[line.find('"') + 1:].rstrip("\n")]
                continue
            args.append(_value(line) if line.lstrip().startswith("string") else "")
        else:
            continue
        if args is not None and len(args) == 5:
            yield args[0], args[3], args[4][:TEXT_CHARS + 80]
            args = None


def _read(proc: subprocess.Popen) -> None:
    """The watcher thread: record each messaging notification until dbus-monitor ends."""
    for app_name, title, body in parse(proc.stdout):
        first_line = body.split("\n")[0][:80]
        app = app_of(app_name, first_line)
        if app and app_name.lower() != "jarvis" and title.strip():
            NOTES.append({"at": time.time(), "app": app, "who": re.sub(r"\s+", " ", title).strip()[:40],
                          "text": message_text(body) if config.get("proactive.read_messages") else ""})


def message_text(body: str) -> str:
    """The start of a message from a notification's text, on one line. Chrome's own notifications begin with the
    website's name ("web.whatsapp.com"): that line is not the message."""
    lines = [line.strip() for line in body.split("\n") if line.strip()]
    if lines and re.fullmatch(r"[\w.-]+\.[a-z]{2,}", lines[0]):
        lines = lines[1:]
    return " ".join(" ".join(lines).split())[:TEXT_CHARS]


def start() -> bool:
    """Start watching desktop notifications (the daemon calls this once). False when dbus-monitor is missing."""
    if _WATCHER["proc"] is not None:
        return True
    if platform.system() == "macos":  # F405: a Linux feature; macOS lets no app read other apps' notifications
        logger.info("notification log: not on a Mac (macOS doesn't let apps read other apps' notifications)")
        return False
    if not tools.have("dbus-monitor"):
        logger.info("notification log unavailable: dbus-monitor isn't installed")
        return False
    # a long-running watcher has no timeout by nature: it is stopped by its own handle at shutdown (never by name)
    try:
        proc = LAUNCH(WATCH, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    except (OSError, tools.Unavailable) as error:
        logger.info("notification log unavailable: %s", error)
        return False
    _WATCHER["proc"] = proc
    threading.Thread(target=_read, args=(proc,), daemon=True, name="notification-log").start()
    return True


def stop() -> None:
    """Stop the watcher (the daemon's shutdown path)."""
    proc, _WATCHER["proc"] = _WATCHER["proc"], None
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()


# ---------- the sources ----------

def _join(items: list[str]) -> str:
    """The first SHOWN items, and how many more."""
    more = f", and {len(items) - SHOWN} more" if len(items) > SHOWN else ""
    return ", ".join(items[:SHOWN]) + more


def whatsapp_part() -> tuple[str | None, str]:
    """("WhatsApp: …" or None, a note when it couldn't be read). Only when the extension is already connected."""
    channel = whatsapp._LINK.get("channel")
    if channel is None or not channel.connected:
        return None, "WhatsApp isn't open, so I didn't look there."
    try:
        found = whatsapp._ask("unread", {}, WHATSAPP_S)
    except Exception as error:  # the inbox goes on without WhatsApp
        return None, f"I couldn't read WhatsApp ({str(error)[:60]})."
    chats = sorted((c for c in found.get("groups", []) if int(c.get("unread") or 0) > 0),
                   key=lambda c: -int(c["unread"]))
    if not chats:
        return None, ""
    seen = " (only the recent chats were in view)" if found.get("partial") else ""
    return "WhatsApp: " + _join([f"{c['group']} ({c['unread']})" for c in chats]) + seen, ""


def gmail_part() -> str | None:
    """"Gmail: 12 unread" from the open Gmail tabs' titles (never opens Gmail; a tab title holds the count)."""
    names = {p.directory: p.name for p in profiles.every()}
    counts = []
    for row in obu.connected():
        directory = row["directory"]
        try:
            tabs = obu.session_tabs(directory) + obu.user_tabs(directory)
        except RuntimeError:
            continue  # that Chrome went away between the two calls
        for tab in tabs:
            found = re.search(r"\((\d[\d,]*)\)", str(tab.get("title") or ""))
            if "mail.google.com" in str(tab.get("url") or "") and found:
                counts.append((names.get(directory, directory), int(found.group(1).replace(",", ""))))
                break  # one count per profile (Jarvis's tab and yours show the same inbox)
    if not counts:
        return None
    if len(counts) == 1:
        return f"Gmail: {counts[0][1]} unread"
    return "Gmail: " + ", ".join(f"{n} unread ({name})" for name, n in counts)


def notification_part(skip: set[str]) -> list[str]:
    """"Telegram: Ana, Ravi" per app, newest sender first, from the last RECENT_S of notifications."""
    since, by_app = time.time() - RECENT_S, {}
    for note in reversed(NOTES):
        if note["at"] >= since and note["app"] not in skip and note["who"] not in by_app.setdefault(note["app"], []):
            by_app[note["app"]].append(note["who"])
    return [f"{app}: {_join(people)}" for app, people in by_app.items() if people]


# ---------- the action ----------

def _all(_args: dict) -> str:
    """One line across WhatsApp, Gmail and other apps' notifications; says which source couldn't be read."""
    parts, notes = [], []
    chats, note = whatsapp_part()
    parts += [chats] if chats else []
    notes += [note] if note else []
    mail = gmail_part()
    parts += [mail] if mail else []
    skip = {"WhatsApp"} if chats else set()
    parts += notification_part(skip | ({"Gmail"} if mail else set()))
    if _WATCHER["proc"] is None:
        notes.append("Other apps' notifications aren't being watched (dbus-monitor isn't running).")
    head = ". ".join(parts) + "." if parts else "Nothing new in WhatsApp, Gmail or your notifications."
    return " ".join([head, *notes])


register(Spec(kind="inbox.all", title="Who messaged me anywhere (one inbox)", risk="read", run=_all,
              describe=lambda a: "check who messaged you anywhere"))
