"""Screen actions (family L): what's on screen, read it out, copy its text, click a word, screenshots.

Importing this module registers them with the gate. Everything is read from the focused window
with OCR (hands/screen.py), so it works in any app — and stays on this computer. Claude reads the window
from its picture instead when pictures may be sent (F278): OCR loses code, options and what is marked.

Clicking by visible text (Kayra's rules): the whole phrase, a fresh look every time (never an old
picture), exactly one match or you say which one ("the second Save"), never Jarvis's own overlay,
and a click on a risky word ("Send", "Delete", "Pay" …) always asks first, at every safety level.

screen.peek (v1.32, D177) takes a picture of a workspace or one window for services/screen_peek.py: risk "read"
because the screen ends exactly as it was (it switches there and straight back), so it never asks, at any level.
The picture stays in memory (PEEKS, collected once by the service) and never reaches the audit log.

screen.point (v1.30, D141) is the screen agent's click: a point the agent found by looking at the screen. The
pointer glides there so you can see it, then clicks. It names what it presses (the agent's label), so the same
risky-word rule applies; a point with no label always asks. Only the screen agent (services/screen_agent.py)
makes these; Claude's run_action can't (brain/claude/tools.py).
"""

import time

from jarvis.actions.registry import Spec, register
from jarvis.browser import look
from jarvis.core import config, log, paths
from jarvis.hands import hyprland, keymouse, screen, tools

logger = log.get("screen")

SPOKEN_WORDS = 80  # "read this to me" (an instant rule, spoken as it is) reads at most this many words
FULL_WORDS = 1500  # F122: a brain gets this many (it picks the part asked for, e.g. the chat, and says that)
# A click on one of these can't be taken back (Kayra's risky-word list, safety.md §2): always ask.
RISKY = {"send", "delete", "remove", "pay", "buy", "purchase", "order", "submit", "post", "publish", "confirm",
         "transfer", "uninstall", "install", "format", "erase", "discard", "reset", "share", "accept", "allow",
         "unsubscribe", "leave", "sign out", "log out", "end call", "empty trash", "place order", "checkout"}
ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "last": -1}


def _read(paragraphs: bool = False) -> tuple[list[str], str]:
    """(lines of text, window title) of the focused window; paragraphs=True reads columns and paragraphs in
    reading order (F122), for a brain that asked for the whole text."""
    words, title = screen.read_window(paragraphs)
    return [line for line in screen.lines(words, reading_order=paragraphs) if len(line) > 1], title


def _describe(_args: dict) -> str:
    """'In Claude: …the first few real lines…' — a short look, not the whole window."""
    found, title = _read()
    lines = [line for line in found if _real_words(line) >= 3][:3]  # skip icons and lone labels
    if not lines:
        return f"That's {title}, but I can't read any text in it."
    return f"That's {title}. It says: " + " … ".join(lines)


def _real_words(line: str) -> int:
    """How many real words a line has (two or more letters): OCR reads icons as "B & D" or "<>"."""
    return sum(1 for word in line.split() if sum(ch.isalpha() for ch in word) >= 2)


def _read_out(args: dict) -> str:
    """The window's text: up to SPOKEN_WORDS words when it is spoken as it is, or (full=true, a brain asked) up to
    FULL_WORDS, one line per line so a side panel's paragraphs stay together. F122 (11-22 19:50): Claude got only
    the first 80 words of a whole Meet window and said the chat was "cut off"."""
    if args.get("picture") and (seen := _picture()):
        return seen
    found, _title = _read(paragraphs=bool(args.get("full")))
    if not found:
        return "I can't read any text there."
    if args.get("full"):
        text, kept = [], 0
        for line in found:
            kept += len(line.split())
            if kept > FULL_WORDS:
                return "\n".join(text) + "\n… and more."
            text.append(line)
        return "\n".join(text)
    words = " ".join(found).split()
    return " ".join(words[:SPOKEN_WORDS]) + (" … and more." if len(words) > SPOKEN_WORDS else "")


def _picture() -> str:
    """F278: the focused window as a picture for Claude: "[image: …]" at the end, the marker the MCP server turns
    into an image (as for browser look). '' = read its text instead: pictures aren't set to "always"
    (privacy.screen_to_cloud), the window is private (password manager, bank, sign-in …), or no picture came."""
    if str(config.get("privacy.screen_to_cloud")) != "always":
        return ""
    window = screen._target() or {}
    title = str(window.get("title", ""))
    if screen.PRIVATE_WINDOW.search(f"{window.get('class', '')} {title}"):
        return ""
    try:
        image, _title = screen.window_picture("jpeg")
    except (tools.Unavailable, RuntimeError, OSError) as error:
        logger.warning("no window picture, reading its text instead: %s", error)
        return ""
    path = look.image_file(image, paths.runtime_dir() / "looks")
    return f"A picture of the window \"{title[:80]}\" is attached. Read it exactly, small text and marks too." \
           f"\n[image: {path}]"


def _copy_text(_args: dict) -> str:
    """Put the window's text on the clipboard, one line per line."""
    found, _title = _read()
    if not found:
        raise LookupError("I can't read any text there")
    keymouse.copy("\n".join(found))
    return f"Copied {len(found)} lines."


register(Spec(
    kind="screen.describe", title="Say what's on the screen", risk="read",
    run=_describe, describe=lambda a: "look at the screen", example={},
))

register(Spec(
    kind="screen.read", title="Read the screen's text aloud", risk="read",
    run=_read_out, describe=lambda a: "read the screen", args={"full": "optional: true = all the text (for a brain)",
                                                                "picture": "optional: true = its picture instead, "
                                                                           "when allowed (for Claude)"},
    example={},
))

register(Spec(
    kind="screen.copy_text", title="Copy the text on the screen", risk="change",
    run=_copy_text, describe=lambda a: "copy the text on the screen to the clipboard",
    snapshot=lambda a: keymouse.clipboard(), undo=lambda a, before: keymouse.copy(before),
    example={},
))


# ---------- clicking by visible text ----------

def click_risk(args: dict) -> str:
    """'always' (asks at every level, free too: money, posting, deleting outside Jarvis) for a risky word, else
    'change'."""
    text = " ".join(str(args.get("text", "")).lower().split())
    return "always" if any(f" {risky} " in f" {text} " for risky in RISKY) else "change"


def _click(args: dict) -> str:
    """Find the phrase in the bound (or focused) window right now and click it."""
    phrase = str(args.get("text", "")).strip()
    if not phrase:
        raise ValueError("what should I click?")
    address = args.get("address")
    if address:  # target binding: the window the request was about, brought forward if needed
        window = hyprland.find(address)
        if window is None:
            raise LookupError("that window is gone")
        active = hyprland.active()
        if active is None or active.address != address:
            hyprland.focus(window)
    points = screen.find(screen.read_window()[0], phrase)
    ordinal = int(args.get("ordinal") or 0)
    if not points:
        raise LookupError(f"I can't see \"{phrase}\" on the screen")
    if len(points) > 1 and not ordinal:
        raise LookupError(f"I see \"{phrase}\" {len(points)} times. Say the first, second … or last one")
    if ordinal > len(points):
        raise LookupError(f"I only see \"{phrase}\" {len(points)} times")
    index = ordinal - 1 if ordinal > 0 else (-1 if ordinal < 0 else 0)  # -1 = the last one
    x, y = points[index]
    keymouse.click(str(args.get("button", "left")), x, y, bool(args.get("double")))
    return "Clicked." if tools.DRY_RUN is None else f"Would click at {x}, {y}."


def _click_words(args: dict) -> str:
    """'click "Send" in WhatsApp' — for the question, so you know exactly what will be clicked."""
    which = {v: k for k, v in ORDINALS.items()}.get(int(args.get("ordinal") or 0), "")
    kind = {"right": "right-click", "middle": "middle-click"}.get(str(args.get("button")), "click")
    where = f" in {args['title']}" if args.get("title") else ""
    double = "double-" if args.get("double") else ""
    which = f"{which} " if which else ""
    return f"{double}{kind} {which}\"{args.get('text')}\"{where}"


register(Spec(
    kind="screen.click", title="Click a word or button by its text", risk="change", risk_of=click_risk,
    run=_click, describe=_click_words,
    args={"text": "the words on the button or link", "ordinal": "1, 2, 3 … or -1 for the last (optional)",
          "button": "left | right | middle (optional)", "double": "true for a double click (optional)",
          "address": "the window (optional: the focused one)", "title": "its title, for the question (optional)"},
    example={"text": "Jarvis usertest button that does not exist"},
))


# ---------- the screen agent's click (v1.30) ----------

def point_risk(args: dict) -> str:
    """'always' for a risky label or no label at all; 'change' otherwise. Inside a share you already said yes to,
    Chrome's own Share button is part of that share (share.start asked, naming what is shared): 'change'."""
    from jarvis.actions import share  # here: share.py is a sibling, imported only when a click is judged

    label = " ".join(str(args.get("label", "")).lower().split())
    if not label:
        return "always"
    if args.get("share") and share.STATE.get("starting") and click_risk({"text": label}) == "always" \
            and set(label.replace('"', "").split()) <= {"share", "button", "the"}:
        return "change"
    return click_risk({"text": label})


def _point(args: dict) -> str:
    """Glide the pointer to the point the agent found and click it (never on Jarvis's own overlay). The click
    lands only where it was decided (from Auren): the same window in front, and the same window under the point
    as when the agent looked. A confirmed click checked after your yes, so a screen that changed meanwhile is
    never clicked blindly."""
    x, y = int(args["x"]), int(args["y"])
    if screen.on_own_layer(x, y):
        raise PermissionError("that point is on Jarvis's own overlay")
    if args.get("front") is not None:
        now = hyprland.active()
        if (now.address if now else "") != args["front"]:
            raise PermissionError("a different window is in front now; ask me again so I look at the screen again")
    if args.get("under") is not None and hyprland.window_at(x, y) != args["under"]:
        raise PermissionError("that spot shows another window now; ask me again so I look at the screen again")
    keymouse.glide(x, y)
    time.sleep(0.12)  # let the page see the pointer arrive (hover styles, tooltips) before the press
    keymouse.click(str(args.get("button", "left")), x, y, bool(args.get("double")))
    return "Clicked." if tools.DRY_RUN is None else f"Would click at {x}, {y}."


register(Spec(
    kind="screen.point", title="Click a point the screen agent found", risk="change", risk_of=point_risk,
    run=_point, describe=lambda a: f"click \"{a.get('label') or 'an unnamed spot'}\" on the screen",
    args={"x": "screen x (layout points)", "y": "screen y", "label": "the words on what is clicked",
          "button": "left | right (optional)", "double": "true for a double click (optional)",
          "front": "the window in front when the agent looked (optional; re-checked)",
          "under": "the window under the point when the agent looked (optional; re-checked)"},
    example={"x": 1, "y": 1, "label": ""},  # no label = it always asks first (the usertest never clicks unasked)
))


# ---------- screenshots you ask for ----------

register(Spec(
    kind="screenshot.take", title="Take a screenshot", risk="change",
    run=lambda a: f"Screenshot saved as {screen.save_screenshot(str(a.get('what', 'screen'))).name} and copied.",
    describe=lambda a: f"take a screenshot of the {a.get('what', 'screen')}",
    args={"what": "screen | window | region (you drag a box)"},
    example={"what": "window"},
))


# ---------- screen peek (v1.32, D177) ----------

PEEKS: dict = {}  # ticket -> screen.Peek, collected once by services/screen_peek.py (the gate returns only words)


def _peek(args: dict) -> str:
    """Take the picture (hands/screen.peek); keep it under the caller's ticket; say what was taken."""
    from jarvis.actions import share  # a sibling module; only asked whether a share is running

    sharing = bool(share.STATE.get("sharing") or share.STATE.get("starting"))
    found = screen.peek(str(args.get("workspace") or ""), str(args.get("app") or ""),
                        "png" if args.get("fmt") == "png" else "jpeg", sharing)
    if args.get("ticket"):
        PEEKS[str(args["ticket"])] = found
    if not found.image:
        return f"{found.caption[:1].upper() + found.caption[1:]} is empty."
    return f"Took a picture of {found.caption} ({len(found.image) // 1024} KB)."


def _peek_words(args: dict) -> str:
    """'look at workspace 2' / 'look at Chrome' / 'look at the screen', for the audit and the companion."""
    if args.get("app"):
        return f"look at {args['app']}"
    return f"look at workspace {args['workspace']}" if args.get("workspace") else "look at the screen"


register(Spec(
    kind="screen.peek", title="Look at a workspace or a window", risk="read",
    run=_peek, describe=_peek_words,
    args={"workspace": "1-10 (optional)", "app": "a window's app or title words (optional)",
          "fmt": "optional: jpeg (the phone) | png (Claude)",
          "ticket": "optional: where the picture is kept for the caller"},
    example={},  # the screen as it is now: nothing switches, the picture is dropped
))
