"""The delivery router (v1.36 part 1, D198): everything Jarvis says by itself goes out through here.

    await delivery.deliver(conv, Item("timer", "Your timer is done, sir.", "normal"))   # held at a bad moment
    await delivery.say_now(conv, Item("mind", words, "normal"), away)   # D325: the mind's words, never held
    delivery.notice("agents", "Claude Code in Jarvis is waiting for an answer", urgent=True, phone=AGENT_TITLE)
    delivery.take_notices()                  # the mind takes what the sensors noticed since its last look
    await delivery.tick(conv, away, mind_on)  # services/proactive.py, every look: a busy moment ended -> one summary
    delivery.take()                          # what was held (the mind says it in its own words when you come back)
    await delivery.polish(facts, line)       # Haiku words several facts; the written line when it can't

Each Item has an urgency, and the moment decides what happens to it:
  urgent   shown at once and spoken, unless you are in a call or sharing your screen (your words would be heard
           there) or away; then it is held, and its phone title (if it has one) goes to the phone at once
  normal   spoken now when you are free; held otherwise (a call, a share, a full-screen video, a focus session,
           standby, a turn that runs on, or away; a focus session is actions/focus.py)
  low      shown now, never spoken on its own: held for the next summary
What is held is said as ONE summary when the moment is over, saying what held it and when (F272): "While you were
in the call on Meet, 13:17 to 14:40: Claude Code finished in Jarvis, and the timer went off." Low items held for
LOW_WAIT_S while you are free get a "By the way, sir" summary. Items older than proactive.hold_max_hours, or past
their own keep_s (a break suggestion is stale after a call), are left out of the words. F503: the held queue is
saved in ~/.jarvis/data/held-items.json at every change and read again at start, so a restart never forgets it.

D325, the mind: what Jarvis says by its own idea is decided by the mind (services/mind.py), not by rules here. The
sensors (watch_jobs, care, presence, screen_errors) only NOTICE things (notice(): a plain fact, its urgency, a
phone title); the mind reads them at its next look and decides. Its words go out through say_now(): said when the
moment allows, otherwise only shown (urgent ones reach the phone while you are away), never held: the mind looks
again when the moment ends and decides afresh. When the mind can't think (offline, a usage limit), the urgent
notices are said as they are (services/mind.py's fallback). The held queue stays for the parts that speak at a
time you set (timers, the briefing, finished research, WhatsApp's own offers).

F271, a call: another app recording the mic is a call only when it really is one (`call_with`): dictating to the
Claude app never is, and a browser holding the mic is one only while a call tab (Meet, Zoom, Teams, Discord) or a
call window is open. Any other app on the mic (Zoom's own app, Discord) is the call, by its name.

F258, "said lately": what Jarvis said by itself (an alert, a summary, WhatsApp's offer: F269) is kept in
~/.jarvis/data/said-lately.json (the newest LATELY_SIZE, each text once: F270, for LATELY_KEEP_S), so a question
about it later ("what's listening on those ports?") is understood: the brain sees the lines in its snapshot, and an
Item's `terms` ("port", "5173") go to the speech engine as hints, so "ports" isn't heard as "boards". A file, not
memory: the 2026-12-01 question came after a restart.

The phone gets a TITLE only (D179), and only one of PHONE_TITLES: never a message, an agent's words or a name.
Nothing here acts on the machine.
"""

import asyncio
import contextlib
import json
import re
import time
from collections import deque
from dataclasses import asdict, dataclass, field

from jarvis.actions import focus, share
from jarvis.brain import orchestrator
from jarvis.browser.share import call_tabs
from jarvis.core import config, log, paths
from jarvis.hands import desktop, media, tools

logger = log.get("delivery")
URGENCIES = ("urgent", "normal", "low")
LOW_WAIT_S = 30 * 60  # low items wait this long for a busy moment to end before they get their own summary
SHOWN = 4  # a summary names at most this many items; the rest are on the Chat page
LATELY_SIZE = 5  # F258: the things said by itself that the brain and the speech hints hear about
LATELY_KEEP_S = 12 * 3600  # an alert at midnight is still "that port" the next morning (the 12-01 case)
FOCUS_OVER = "Focus time's over, sir."
# the phone titles Jarvis may send (title only, D179); ipc/phone_inbox.py passes on only these
AGENT_TITLE, ALERT_TITLE, OFFER_TITLE = "A coding agent needs you", "Jarvis has an alert", "Jarvis has a question"
LOCKED_TITLE = "Jarvis locked your PC"  # D267: you left with your phone, so the PC was locked (services/presence.py)
WHATSAPP_TITLE = "WhatsApp needs you"  # F502: during a call, a message only you can answer (services/whatsapp_auto.py)
PHONE_TITLES = {AGENT_TITLE, ALERT_TITLE, OFFER_TITLE, LOCKED_TITLE, WHATSAPP_TITLE}
# why now is not a good moment -> how a summary afterwards begins
OPENINGS = {"in a call": "While you were in the call", "sharing your screen": "While you were sharing your screen",
            "full screen": "While you were watching", "focus": "During your focus time",
            "away": "While you were away", "standby": "While I was on standby", "busy": "By the way, sir",
            "": "By the way, sir"}


@dataclass
class Item:
    """One thing Jarvis would like to say by itself."""
    kind: str  # its proactive kind ("agents", "system" …): for the log, "not now" and the summary
    text: str  # the sentence said when it goes out on its own
    urgency: str = "normal"  # urgent | normal | low
    brief: str = ""  # its few words inside a summary ("Claude Code finished in Jarvis"); the text when ''
    phone: str = ""  # one of PHONE_TITLES, when it should reach you away from the PC
    keep_s: float = 0.0  # stale after this long when held (0 = proactive.hold_max_hours)
    terms: tuple = ()  # F258: words you may say back about it ("port", "5173"): speech hints for a while
    at: float = field(default_factory=time.time)


# urgent cuts through these; never a call or a share (your words would be heard there), standby or away
URGENT_THROUGH = ("focus", "full screen", "busy")

# held Items; the last busy reason; a focus just ran out
STATE: dict = {"held": [], "why": "", "focus_over": False}
# D325: what the sensors noticed since the mind's last look (newest last; a slow mind never lets it grow past this)
NOTICES: deque = deque(maxlen=50)


# ---------- the moment ----------

def _fullscreen_media() -> bool:
    """The window shown full screen is the one playing (a film, a lecture): not the moment to talk. Music playing
    behind a full-screen editor doesn't count."""
    try:
        front = desktop.active()
        if not front or front.fullscreen != 2:
            return False
        found = re.match(r"Playing in (.+?):", media.now_playing())
    except Exception:  # no Hyprland or no session bus: can't tell, so not full screen
        return False
    player, app = (found.group(1).lower() if found else ""), front.app.lower()
    return bool(player) and (player in app or app in player)


# ---------- a call (F271) ----------

# apps you talk TO, not through: their mic use is never a call (dictating to the Claude app was, 12-01 17:33)
DICTATION = ("claude", "monologue", "jarvis")
BROWSERS = ("chrome", "chromium", "firefox", "brave", "vivaldi", "edge", "opera", "zen")
# a call in a window's title (the tab in front of a browser window): "Meet - abc-defg-hij", "Zoom Meeting"
CALL_WINDOW = re.compile(r"\b(meet|zoom|teams|discord|huddle|jitsi|webex|skype)\b|\b(voice|video) call\b", re.I)
# the call now, the last one, when that one began, and the app last seen on the mic
CALL: dict = {"with": "", "last": "", "since": 0.0, "user": ""}


def call_with() -> str:
    """F271: what you are in a call on ("Meet", "Zoom"), '' when you aren't in one. Another app on the mic is not
    enough: a dictation app never counts, and a browser counts only while a call tab or call window is open (today
    13:17-14:40 a Chrome tab held the mic while you talked to Jarvis). Any other app is the call, by its name.
    A call starting or ending is logged once, with what it is on. Runs in a thread (pw-dump, the browser)."""
    user = media.mic_user()
    low = user.lower()
    if not user or any(name in low for name in DICTATION):
        found = ""
    elif any(name in low for name in BROWSERS):
        found = _call_site()
    elif user == media.UNNAMED:  # P3 part 4, a Mac: the app can't be named, so an open call tab names the call
        found = _call_site() or user
    else:
        found = user
    if found != CALL["with"]:
        logger.info(f"in a call on {found} ({user} has the mic)" if found else f"call over (was {CALL['with']})")
        if found and not CALL["with"]:
            CALL.update(last=found, since=time.time())
        CALL["with"] = found
    elif user and not found and user != CALL["user"]:  # once per app: why Jarvis still speaks
        logger.info("%s has the mic, but that is not a call", user)
    CALL["user"] = user
    return found


def _call_site() -> str:
    """The call open in the browser: a call tab in a connected profile (Meet, Zoom, Teams, Discord), else a window
    whose title names one. '' when there is none."""
    with contextlib.suppress(Exception):  # the extension isn't connected: the window titles still tell
        if tabs := call_tabs():
            return tabs[0][3].title()
    try:
        windows = desktop.windows(hidden=True)
    except (tools.Unavailable, RuntimeError):
        return ""
    for window in windows:
        if found := CALL_WINDOW.search(window.title):
            return found.group(0).title()
    return ""


async def why_not(conv, away: bool = False) -> str:
    """'' when Jarvis may speak now, else why not: standby, in a call, busy (a turn ran on for a minute: the
    conversation's own check), sharing your screen, focus, full screen, away."""
    if found := await conv.may_speak_unprompted():
        return found
    if share.STATE.get("sharing") or share.STATE.get("starting"):
        return "sharing your screen"
    if focus.active():
        return "focus"
    if away:
        return "away"
    if await asyncio.get_running_loop().run_in_executor(None, _fullscreen_media):
        return "full screen"
    return ""


def may_say(why: str, urgency: str) -> bool:
    """May something of this urgency be said now, given why_not's reason ('' = free)? The one rule, also used by
    WhatsApp's checks by themselves (F255), so focus and study mode hold the same things everywhere."""
    return not why or (urgency == "urgent" and why in URGENT_THROUGH)


# ---------- the words ----------

POLISH_PROMPT = ("You are Jarvis, a calm, courteous assistant, speaking aloud to the user, whom you call \"sir\". "
                 "Use plain, simple English: no idioms, no hints, no jokes (F293). Say the facts you are given in at "
                 "most two short sentences. Keep every fact and number, add nothing, no lists, no markdown. Reply with "
                 "the sentences only.")


async def polish(facts: str, fallback: str) -> str:
    """Haiku words the facts as Jarvis would (the greeting, the welcome, the weekly review: the lines that carry
    several facts); the written line when there is no brain or the reply is odd (too long, a list, markdown)."""
    if not config.get("brain.enabled"):
        return fallback
    try:
        text = (await asyncio.wait_for(orchestrator.ask_once(POLISH_PROMPT, facts), 15)).strip()
    except Exception as error:  # resting, offline, slow: the written line is good enough
        logger.info("wording by Haiku skipped: %s", error)
        return fallback
    sentences = len(re.findall(r"[.!?](?:\s|$)", text))
    if not text or len(text) > 300 or sentences > 3 or re.search(r"[*#`\[\]<>]|\n", text):
        return fallback
    return text


# ---------- out ----------

async def deliver(conv, item: Item, away: bool = False) -> str:
    """Say, show or hold one Item, as its urgency and the moment say. Returns what happened: said | held."""
    if item.urgency not in URGENCIES:
        raise ValueError(f"unknown urgency {item.urgency!r}")
    # on the screens at once, whatever happens next; v1.39: "sir" shown as "ma'am" when you are a woman
    conv.bus.publish("caption", who="jarvis", text=config.addressed(item.text))
    if item.urgency == "low":
        return hold(conv, item, "low")
    why = await why_not(conv, away)
    if not may_say(why, item.urgency):
        if item.phone and (why == "away" or item.urgency == "urgent"):
            conv.bus.publish("nudge_phone", title=item.phone)
        STATE["why"] = why or STATE["why"]
        return hold(conv, item, why)
    if item.kind == "security":  # D269: an alert said out loud makes the character angry on your behalf
        conv.bus.publish("angry", why="security")
    await _speak(conv, item.text)
    remember([item])
    return "said"


async def say_now(conv, item: Item, away: bool = False) -> str:
    """D325: say one of the mind's Items now if the moment allows; '' when said, else why not (it was only shown,
    and an urgent one with a phone title went to the phone). Never held: the mind decides again later."""
    conv.bus.publish("caption", who="jarvis", text=config.addressed(item.text))
    why = await why_not(conv, away)
    if not may_say(why, item.urgency):
        if item.phone and (why == "away" or item.urgency == "urgent"):
            conv.bus.publish("nudge_phone", title=item.phone)
        logger.info("not said (%s): %s", why, item.text)
        return why
    await _speak(conv, item.text)
    remember([item])
    return ""


def notice(kind: str, text: str, urgent: bool = False, phone: str = "", terms: tuple = ()) -> None:
    """D325: a sensor noticed something (a plain fact: "a new USB device was plugged in: Ultra Fit"). The mind reads
    it at its next look; an urgent one also wakes it at once. Nothing is said here."""
    NOTICES.append({"kind": kind, "text": text, "urgent": urgent, "phone": phone, "terms": tuple(terms),
                    "at": time.time()})
    # what was read from the screen is never logged (services/screen_errors.py); the other notices are plain facts
    logger.info("noticed %s%s: %s", kind, " (urgent)" if urgent else "", "(not logged)" if kind == "screen" else text)


def take_notices() -> list[dict]:
    """Everything noticed since the last call (and empty the list), oldest first."""
    found = list(NOTICES)
    NOTICES.clear()
    return found


def hold(conv, item: Item, why: str) -> str:
    """Keep an Item for the next summary."""
    STATE["held"].append(item)
    save_held()
    conv.bus.publish("held", kind=item.kind, count=len(STATE["held"]))
    logger.info("held %s (%s): %s", item.kind, why, item.text)
    return "held"


async def _speak(conv, text: str) -> None:
    """The question earcon gets attention; then the words."""
    if conv.speech:
        await conv.speech.earcon("question")
    await conv.speak(text)


# ---------- the summary ----------

def take(now: float | None = None) -> list[Item]:
    """Everything held that is still worth saying (and empty the queue): oldest first, stale ones left out."""
    now = now or time.time()
    longest = float(config.get("proactive.hold_max_hours") or 3) * 3600
    held, STATE["held"] = STATE["held"], []
    if held:
        save_held()
    return [i for i in held if now - i.at <= min(i.keep_s or longest, longest)]


def _held_file():
    """~/.jarvis/data/held-items.json: the held queue (F503)."""
    return paths.folder("data") / "held-items.json"


def save_held() -> None:
    """F503 (12-21: a summary held during a call was lost to the restart at midnight): the queue as it is now."""
    try:
        paths.write_text_atomic(_held_file(), json.dumps([asdict(item) for item in STATE["held"]], ensure_ascii=False))
    except OSError as error:  # a full disk must never stop Jarvis; the queue is still in memory
        logger.warning("held items not saved: %s", error)


def load_held() -> int:
    """At start: the queue the last run held (take() leaves out what has gone stale). Returns how many."""
    file = _held_file()
    try:
        rows = json.loads(file.read_text(encoding="utf-8")) if file.exists() else []
        STATE["held"] = [Item(**{**row, "terms": tuple(row.get("terms") or ())}) for row in rows]
    except (OSError, ValueError, TypeError) as error:  # broken or from an older Item: start empty, said in the log
        logger.warning("held items not read (%s); starting with none", error)
        STATE["held"] = []
    return len(STATE["held"])


def summary(items: list[Item], opening: str) -> tuple[str, str]:
    """(the spoken summary, the whole list for the Chat page or ''). Urgent items first, at most SHOWN named."""
    ordered = sorted(items, key=lambda i: URGENCIES.index(i.urgency))
    briefs = list(dict.fromkeys((i.brief or i.text).rstrip(".") for i in ordered))  # the same thing once
    named = briefs[:SHOWN]
    more = len(briefs) - len(named)
    if more:
        named.append(f"{more} more thing{'s' if more != 1 else ''} on the Chat page")
    # briefs are written as they should sound after the colon ("Claude Code finished in Jarvis", "the timer went off")
    words = named[0] if len(named) == 1 else ", ".join(named[:-1]) + ", and " + named[-1]
    return f"{opening}: {words}.", ("\n".join(f"- {b}" for b in briefs) if more else "")


def opening_for(why: str, items: list[Item], now: float | None = None) -> str:
    """F272: how a summary begins, with what held it and from when to when: "While you were in the call on Meet,
    13:17 to 14:40". A moment with no start (busy, nothing) keeps its plain words."""
    now = now or time.time()
    words = OPENINGS.get(why, OPENINGS[""])
    if why in ("", "busy"):
        return words
    start = min((i.at for i in items), default=now)
    if why == "in a call" and CALL["last"]:
        words, start = f"While you were in the call on {CALL['last']}", min(start, CALL["since"] or start)
    begun, ended = (time.strftime("%H:%M", time.localtime(moment)) for moment in (start, now))
    return words if begun == ended else f"{words}, {begun} to {ended}"


async def release(conv, why: str, extra: list[str] | None = None, opening: str = "") -> bool:
    """Say everything held as one summary (plus `extra` briefs from the caller). False when nothing was left."""
    items = take()
    briefs = [Item("extra", b) for b in (extra or [])]
    if not items and not briefs:
        return False
    spoken, full = summary(items + briefs, opening or opening_for(why, items))
    if full:
        conv.bus.publish("answer", text=full)
    conv.bus.publish("released", count=len(items), why=why)
    logger.info("released %d held (%s)", len(items), why)
    conv.bus.publish("caption", who="jarvis", text=config.addressed(spoken))
    if any(item.kind == "security" for item in items):  # D269: held security alerts said now: angry too
        conv.bus.publish("angry", why="security")
    await _speak(conv, spoken)
    # F270: what was SAID is kept (one line, not 24 copies of "A message on WhatsApp."), with every item's hints
    remember([Item("summary", spoken, terms=tuple(dict.fromkeys(t for i in items for t in i.terms)))])
    return True


# ---------- said lately (F258) ----------

def _lately_file():
    """~/.jarvis/data/said-lately.json (0600)."""
    return paths.folder("data") / "said-lately.json"


def lately(now: float | None = None) -> list[dict]:
    """What Jarvis said by itself in the last LATELY_KEEP_S, oldest first: [{at, text, terms}]. A damaged file
    gives [] (it is only a hint)."""
    now = now or time.time()
    try:
        found = json.loads(_lately_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [e for e in found if isinstance(e, dict) and now - float(e.get("at", 0)) <= LATELY_KEEP_S][-LATELY_SIZE:]


def remember(items: list[Item]) -> None:
    """Keep the Items just said (with when they were said), the newest LATELY_SIZE."""
    if not items:
        return
    now = time.time()
    new = {i.text: {"at": now, "text": i.text, "terms": list(i.terms)} for i in items}  # F270: each text once
    kept = [e for e in lately(now) if e.get("text") not in new]  # said again: only the newest time is kept
    try:
        paths.write_text_atomic(_lately_file(), json.dumps((kept + list(new.values()))[-LATELY_SIZE:],
                                                           ensure_ascii=False))
    except OSError as error:  # a full disk never stops Jarvis speaking
        logger.warning("said-lately not saved: %s", error)


def lately_line(now: float | None = None, last: str = "") -> str:
    """The brain's snapshot line: "Jarvis said by itself lately: (00:35) Something new is listening on port …".
    '' when nothing was said. last: the words spoken last; when they are one of these, the line says so (F294: "what
    did you say? I didn't understand" was answered about the answer before the nudge)."""
    said = lately(now)
    if not said:
        return ""
    lines = "; ".join(f"({time.strftime('%H:%M', time.localtime(e['at']))}) {e['text']}" for e in said)
    return ("Jarvis said by itself lately (the user's words may be about these; speech may mishear them, e.g. "
            f"\"boards\" for \"ports\"): {lines}"
            + ('. The newest one was spoken last, after your own last answer: "what did you say" means that one.'
               if last and last == said[-1]["text"] else ""))


def lately_terms() -> list[str]:
    """The speech hints from what was said lately, newest first."""
    return list(dict.fromkeys(t for e in reversed(lately()) for t in e.get("terms") or [] if t))


async def tick(conv, away: bool, mind_on: bool = False) -> None:
    """Every look (services/proactive.py): a focus session whose time ran out is said to be over (part 2), with what
    was held during it. Otherwise what was held is the mind's to say, in its own words, when the moment allows
    (D325: it takes the held items with its report); only when it can't think now (mind_on False) is it said here,
    as one summary, when a busy moment is over (a call, a share, coming back) or after LOW_WAIT_S."""
    if focus.ran_out():
        STATE["focus_over"] = True
    if not STATE["held"] and not STATE["focus_over"]:
        STATE["why"] = ""
        return
    why = await why_not(conv, away)
    if why:
        STATE["why"] = why
        return
    was, STATE["why"] = STATE["why"], ""
    if STATE["focus_over"]:
        STATE["focus_over"] = False
        if not await release(conv, "focus", opening="Focus time's over, sir. During your focus time"):
            conv.bus.publish("caption", who="jarvis", text=FOCUS_OVER)
            await _speak(conv, FOCUS_OVER)
        return
    if mind_on:
        return  # D325: the mind takes them with its next report
    oldest = min(i.at for i in STATE["held"])
    if was or time.time() - oldest >= LOW_WAIT_S:
        await release(conv, was)
