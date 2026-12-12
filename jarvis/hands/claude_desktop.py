"""The Claude Desktop app (v1.34 part 4, D191): read its open chat with OCR, and type a prompt into it.

    claude_desktop.read()          -> "…the last lines of the open chat…"   (its window comes up a moment, then back)
    claude_desktop.ask("Summarise this")                                      (its window stays in front)

Claude Desktop is an Electron app with no way in for Jarvis except its window: its accessibility tree needs a flag
at start and a new library, and a debug port would let any program drive your Claude account (both ruled out in
docs/planning/coding-agents.md §7). So Jarvis looks at the window (Tesseract, hands/screen.py) and types like you.

How a prompt is sent: the window to the front (checked), its message box found by the words written in it while
empty ("Reply to Claude…", "How can I help you today?"), a click there, the text pasted (keymouse: Electron apps
lose letters when typed), Enter. A box with a draft in it shows no such words, so Jarvis refuses instead of adding
to your draft. Every step checks Claude Desktop is still in front, so the words never land in another window.

F348: the Code tab's box says other words ("Ctrl+Enter to queue" while Claude works), so when no known words are
seen the box is found by the model line just under it ("Opus 5.5  Medium"), and it is checked empty by selecting
all in it (a draft, or a click that missed the box, selects text, and Jarvis refuses). While Claude works the
prompt is queued with Ctrl+Enter, as the box says, never sent over the running reply.
"""

import re
import time
from contextlib import contextmanager

from jarvis.hands import desktop, keymouse, screen, tools

# its window class on Linux, and (F423, 12-12) its bundle id on a Mac: the Mac app was never found with the first alone
CLASSES = ("com.anthropic.Claude", "com.anthropic.claudefordesktop")
# what Claude Desktop's message box says while it is empty (a new chat, a reply, older wording), lowercased
EMPTY_BOX = ("reply to claude", "how can i help you today", "how can i help", "write your prompt", "chat with claude",
             "ctrl+enter to queue", "type a message", "describe a task", "ask claude")
BUSY_BOX = "ctrl+enter to queue"  # the Code tab while Claude works: Enter would not queue, Ctrl+Enter does
BUSY_WORDS = re.compile(r"enter\s+to\s+queue", re.I)  # the same hint read from the box alone (OCR: "Ctri+Enter")
STRIP_H = 40  # the height read around the box's click point
# the model line under the Code tab's box (F348): a model name in the lower part of the window
MODEL_WORD = re.compile(r"^(?:opus|sonnet|haiku|fable)$", re.I)
MODEL_LOW_SHARE = 0.7  # the model line is in the window's lowest 30%
BOX_ABOVE_MODEL = 3.0  # the box's middle is about three text heights above the model line's top (measured 12-07)
# lines that are the app's own frame, not the chat: the box, the disclaimer, the sidebar's headings
CHROME = re.compile(r"^(?:reply to claude|how can i help|claude can make mistakes|new chat|chats|projects|recents|"
                    r"starred|artifacts|upgrade|free plan|pro plan|max plan|share|search)\b", re.I)
SIDEBAR_SHARE = 0.24  # the sidebar takes about the left quarter of the window when it is open
FRONT_WAIT_S = 1.5  # how long the window gets to come to the front
TYPE_SETTLE_S = 0.15  # after the click, before pasting: the box takes the focus


# Chrome's small bar while a call shares the whole screen ("meet.google.com is sharing your screen."); a shared
# window or tab is not the screen, so Claude Desktop coming up is not seen on the call then
SHARING_SCREEN = re.compile(r"is sharing your (?:entire )?screen", re.I)


def screen_shared() -> bool:
    """Is a browser sharing the whole screen right now, even one you started yourself (not only Jarvis's)?"""
    try:
        return any(SHARING_SCREEN.search(w.title) for w in desktop.windows(hidden=True))
    except (tools.Unavailable, RuntimeError):
        return False


def window() -> desktop.Window:
    """Claude Desktop's window; LookupError when it isn't open (its tray icon alone has no window)."""
    found = [w for w in desktop.windows(hidden=True) if w.app in CLASSES]
    if not found:
        raise LookupError("Claude Desktop isn't open")
    return found[0]  # the one used most recently


def _front_is(target: desktop.Window) -> bool:
    """Is this window the one in front?"""
    active = desktop.active()
    return bool(active and active.address == target.address)


@contextmanager
def in_front(stay: bool = False):
    """Claude Desktop's window in front for the block; the window you had comes back after unless `stay`.
    Raises RuntimeError when it can't be brought up (a minimized window is first unhidden by focusing it)."""
    target, before = window(), desktop.active()
    if not _front_is(target):
        desktop.focus(target)
        if not tools.wait_for(lambda: _front_is(target), FRONT_WAIT_S):
            raise RuntimeError("Claude Desktop didn't come to the front")
    try:
        yield target
    finally:
        if not stay and before and before.address != target.address:
            desktop.focus(before)


# ---------- reading ----------

def chat_lines(words: list[screen.Word], target: desktop.Window) -> list[str]:
    """The open chat's text from the window's words: the sidebar (when open), the message box and the app's own
    labels left out, top to bottom."""
    x, _y, w, _h = target.box
    edge = x + w * SIDEBAR_SHARE
    # 1. the sidebar is open when its headings are in the window's left part
    sidebar = any(word.text.lower() in ("recents", "chats", "starred") and word.x < edge for word in words)
    # 2. everything from the empty message box down is the app's frame (the box, the model picker, the disclaimer)
    box = [word.y for word in words if _is_box_word(words, word)]
    bottom = min(box) if box else None
    kept = [word for word in words
            if not (sidebar and word.x + word.w < edge) and (bottom is None or word.y < bottom - 4)]
    return [line for line in screen.lines(kept) if line.strip() and not CHROME.match(line.strip())]


def _is_box_word(words: list[screen.Word], word: screen.Word) -> bool:
    """Is this word the start of the empty message box's words?"""
    line = " ".join(w.text for w in words if w.line == word.line and w.x >= word.x).lower()
    return any(line.startswith(phrase) for phrase in EMPTY_BOX)


def read() -> str:
    """The open chat as text, oldest of what is on screen first; "" when nothing can be read. Only what the window
    shows (the end of a long reply when it is scrolled there), never the whole conversation."""
    with in_front() as target:
        words, _title = screen.read_window(paragraphs=False)
    return "\n".join(chat_lines(words, target)).strip()


# ---------- asking ----------

def ask(text: str) -> str:
    """Type `text` into Claude Desktop's message box and send it. The window stays in front so you can watch."""
    text = text.strip()
    if not text:
        raise ValueError("there's nothing to send")
    with in_front(stay=True) as target:
        words, _title = screen.read_window()
        # 1. the box by its empty-box words; 2. else (the Code tab, F348) by the model line under it
        found = next(((phrase, point) for phrase in EMPTY_BOX for point in screen.find(words, phrase)), None)
        spot = found[1] if found else _above_model_line(words, target)
        if spot is None:
            raise LookupError("I can't find Claude Desktop's message box "
                              "(is there a draft in it, or another page open?)")
        busy = found[0] == BUSY_BOX if found else _says_busy(spot, target)  # read before the click moves anything
        keymouse.click(x=spot[0], y=spot[1])
        time.sleep(TYPE_SETTLE_S)
        if not _front_is(target):  # never paste into whatever came up instead
            raise RuntimeError("Claude Desktop left the front before I could type")
        if found is None and _has_text():  # found by place only: make sure it is the box, and empty
            raise LookupError("Claude Desktop's message box has a draft in it (or I couldn't click into it), "
                              "so I didn't add to it")
        keymouse.type_text(text)
        if not _front_is(target):
            raise RuntimeError("Claude Desktop left the front before I could send")
        keymouse.press_keys(f"{keymouse.primary()}+enter" if busy else "enter")
    return "Queued in Claude Desktop: it sends when Claude finishes." if busy else "Sent to Claude Desktop."


def _above_model_line(words: list[screen.Word], target: desktop.Window) -> tuple[int, int] | None:
    """F348: a click point in the message box from the model line under it (the lowest model name in the window's
    lower part), or None when there is no such line."""
    _x, y, _w, h = target.box
    names = [word for word in words if MODEL_WORD.match(word.text) and word.y > y + h * MODEL_LOW_SHARE]
    if not names:
        return None
    name = max(names, key=lambda word: word.y)
    return int(name.x + name.w / 2), int(name.y - name.h * BOX_ABOVE_MODEL)


def _says_busy(spot: tuple[int, int], target: desktop.Window) -> bool:
    """Does the box found by place say "Ctrl+Enter to queue" (Claude is working)? Its grey hint is read from a strip
    across the box alone; the whole-window read misses it."""
    x, _y, w, _h = target.box
    try:
        return bool(BUSY_WORDS.search(screen.read_strip(x, spot[1] - STRIP_H // 2, w, STRIP_H)))
    except (tools.Unavailable, RuntimeError):
        return False  # can't tell: Enter, as in a chat


def _has_text() -> bool:
    """Does the focused box hold any text? Select all in it and see whether anything was selected."""
    keymouse.press_keys(f"{keymouse.primary()}+a")
    held = keymouse.selection().strip()
    if not held:
        return False
    keymouse.press_keys("end")  # leave a draft as it was, only unselected
    return True
