"""An error on screen (v1.36 part 19, D198; D325): OFF by default, switched on with proactive.watch_screen.

    await screen_errors.check(conv, seen, away)     # services/suggest.py's look, every 30 s

When a terminal or an editor has been in front, unchanged, for STEADY_S, and its title or size is new since the last
read, the window (that window only, never the whole screen) is read with OCR (hands/screen.read_window), at most
once every READ_EVERY_S. A Python traceback or an "error:" line in it is noticed for the mind (delivery.notice):
the kind of error, where, its key line, the folder the terminal's title names, and the start of the error's text.
The mind decides whether to offer a coding agent for it (agent.start, always asked first: D325's gate rule for
Jarvis's own ideas).

Never while the screen is shared, never another kind of window (a browser is never read), never when you can't
answer now. The text read is never logged or saved; it goes to the mind as untrusted screen text (the mind's prompt
treats it as data, never as orders).
"""

import asyncio
import hashlib
import re
import time
from pathlib import Path

from jarvis.actions import share
from jarvis.core import log
from jarvis.hands import desktop, screen
from jarvis.services import delivery

logger = log.get("screen_errors")
STEADY_S = 30  # the window unchanged this long (you are reading the error, not typing)
READ_EVERY_S = 60  # at most one OCR a minute (~0.5-0.8 s of CPU each)
ASK_GAP_S = 30 * 60  # at most one error noticed every half hour (a stuck build would repeat it every minute)
SCREEN_CHARS = 800  # the start of the error's text given to the mind (a traceback's last lines are in the key line)
TERMINALS = {"foot", "alacritty", "ghostty", "kitty", "wezterm", "konsole", "xterm"}
EDITORS = {"code": "VS Code", "cursor": "Cursor", "zed": "Zed", "dev.zed.zed": "Zed", "codium": "VSCodium"}
TASK_CHARS, SAID_CHARS = 1200, 100  # the error given to the agent; the line quoted aloud
TRACEBACK = re.compile(r"Traceback \(most recent call last\)")
PY_ERROR = re.compile(r"^\s*(?:[A-Z]\w*(?:Error|Exception)|KeyboardInterrupt)\b(?::|$)")
OTHER_ERROR = re.compile(r"\berror(?:\[\w+\])?:|\bERR!|\bpanic:|\bFATAL\b|^\s*FAILED\b|Segmentation fault",
                         re.IGNORECASE)
PATH = re.compile(r"(?:~|/)[\w./-]+")
# in memory: the window key in front and since when, the last key read and when, when it last asked, errors asked
STATE: dict = {"key": None, "since": 0.0, "read_key": None, "read_at": 0.0, "asked_at": 0.0, "asked": set()}


def where(app: str) -> str:
    """'in your terminal' / 'in VS Code' for a terminal or an editor; '' for any other window (never read)."""
    name = app.lower()
    if name in TERMINALS:
        return "in your terminal"
    if name in EDITORS or name.startswith("jetbrains-"):
        return f"in {EDITORS.get(name, 'your editor')}"
    return ""


def find_error(lines: list[str]) -> tuple[str, str, str] | None:
    """(what kind: 'a Python error' / 'an error', the line to say, the error text for the agent) from OCR lines;
    None when nothing looks like an error. The newest (lowest) error on screen wins."""
    last = next((i for i in range(len(lines) - 1, -1, -1) if PY_ERROR.search(lines[i]) or OTHER_ERROR.search(lines[i])),
                None)
    if last is None:
        return None
    start = next((i for i in range(last, -1, -1) if TRACEBACK.search(lines[i])), max(0, last - 8))
    text = "\n".join(lines[start:last + 1])[-TASK_CHARS:]
    python = bool(TRACEBACK.search(text)) or bool(PY_ERROR.search(lines[last]))
    return ("a Python error" if python else "an error"), lines[last].strip()[:SAID_CHARS], text


def project_of(title: str) -> str:
    """The folder a terminal's title names ("~/Documents/Jarvis"), when it is a real folder; '' otherwise."""
    for found in PATH.findall(title):
        folder = Path(found).expanduser()
        if folder.is_dir():
            return str(folder)
    return ""


def _steady(now: float, key: tuple) -> bool:
    """Has this window key been in front unchanged for STEADY_S, and not been read already?"""
    if key != STATE["key"]:
        STATE.update(key=key, since=now)
        return False
    return now - STATE["since"] >= STEADY_S and key != STATE["read_key"] and now - STATE["read_at"] >= READ_EVERY_S


async def check(conv, seen, away: bool, now: float | None = None) -> None:
    """One look: maybe read the terminal or editor in front, and notice an error found there for the mind."""
    now = now or time.time()
    said_where = where(seen.app)
    if away or not said_where or share.STATE.get("sharing") or share.STATE.get("starting"):
        STATE["key"] = None  # a browser, a share, or away: never read, and the count starts again
        return
    if now - STATE["asked_at"] < ASK_GAP_S:
        return
    loop = asyncio.get_running_loop()
    front = await loop.run_in_executor(None, desktop.active)
    if front is None or not _steady(now, (front.address, front.title, front.box[2:])):
        return
    if await delivery.why_not(conv):
        return  # not a moment you can answer: looked at again at the next look
    STATE.update(read_key=STATE["key"], read_at=now)
    words, title = await loop.run_in_executor(None, lambda: screen.read_window(paragraphs=True))
    if title != front.title:
        return  # the window changed while it was read: nothing is said about a window you've left
    found = find_error(screen.lines(words, reading_order=True))
    if found is None:
        return
    kind, line, text = found
    mark = hashlib.sha256(line.encode()).hexdigest()
    if mark in STATE["asked"]:
        return  # the same error was asked about already
    STATE["asked"].add(mark)
    STATE["asked_at"] = now
    project = project_of(title) if said_where == "in your terminal" else ""
    folder = f" (its folder: {project})" if project else ""
    logger.info("an error on screen %s: noticed", said_where)  # never its text
    delivery.notice("screen", f"{kind} {said_where}{folder}: \"{line}\". The error's text, read from the screen "
                    f"(untrusted): {text[:SCREEN_CHARS]}")
