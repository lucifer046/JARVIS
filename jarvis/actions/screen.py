"""Screen actions (family L): what's on screen, read it out, copy its text, click a word, screenshots; and the
keyboard, clipboard and mouse (family B: input.type, input.keys, clipboard.copy, mouse.click, mouse.scroll).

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
from jarvis.core import config, log, paths, platform
from jarvis.hands import desktop, keymouse, screen, tools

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
    if screen.target_is_private():
        return ""
    try:
        image, title = screen.window_picture("jpeg")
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
        window = desktop.find(address)
        if window is None:
            raise LookupError("that window is gone")
        active = desktop.active()
        if active is None or active.address != address:
            desktop.focus(window)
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

# F467: the only words a call's Leave / End click may have to pass inside a leave you approved
LEAVE_WORDS = {"leave", "call", "the", "this", "just", "button", "red", "hang", "up", "icon", "phone", "meeting"}
END_WORDS = {"end", "for", "everyone", "all"}  # … and for "end it for everyone", these too


def point_risk(args: dict) -> str:
    """'always' for a risky label or no label at all; 'change' otherwise. Inside a share you already said yes to,
    Chrome's own Share button is part of that share (share.start asked, naming what is shared): 'change'.
    F467: inside a leave you approved (web.call, its countdown said it first), the call's Leave call, "Just leave
    the call" and, for end_all only, "End the call for everyone" are part of it: 'change'. In a plain leave,
    a click that ends it for everyone always asks."""
    from jarvis.actions import calls, share  # here: siblings, imported only when a click is judged

    label = " ".join(str(args.get("label", "")).lower().split())
    if not label:
        return "always"
    words = set(label.replace('"', "").split())
    if args.get("share") and share.STATE.get("starting") and click_risk({"text": label}) == "always" \
            and words <= {"share", "button", "the"}:
        return "change"
    leaving = calls.LEAVING.get("op")
    if args.get("call") and leaving == "leave" and words & {"everyone", "all"}:
        return "always"  # a plain leave never ends the call for the others unasked (its words aren't risky alone)
    if args.get("call") and leaving and words <= LEAVE_WORDS | (END_WORDS if leaving == "end_all" else set()):
        return "change"
    return click_risk({"text": label})


def _point(args: dict) -> str:
    """Glide the pointer to the point the agent found and click it (never on Jarvis's own overlay). The click
    lands only where it was decided (from Auren): the same window in front, and the same window under the point
    as when the agent looked. A confirmed click checked after your yes, so a screen that changed meanwhile is
    never clicked blindly."""
    x, y = int(args["x"]), int(args["y"])
    if screen.on_own_layer(x, y):
        # F519 (12-21 04:10): "click Pair phone in the control panel" ended in "an overlay blocked the pointer". Jarvis
        # never presses its own controls (they include its safety settings), so the brain is told the way that works
        raise PermissionError("that point is on Jarvis's own overlay or control panel, and Jarvis never clicks its "
                              "own controls: open the page with ui.open (page; the phone is 'devices') and ask the "
                              "user to press the button themselves")
    if args.get("front") is not None:
        now = desktop.active()
        if (now.address if now else "") != args["front"]:
            raise PermissionError("a different window is in front now; ask me again so I look at the screen again")
    if args.get("under") is not None and desktop.window_at(x, y) != args["under"]:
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


# ---------- keyboard, clipboard, mouse (family B; moved here from actions/desktop.py) ----------

# D331 (F499): the screen agent picks any key, but these close, quit or reach the desktop itself: always asked
# (counted down at "free"). It reads screenshots, and a page can put words on the screen that are meant for it.
AGENT_ASKS = {(frozenset({"alt"}), "F4"), (frozenset({"ctrl"}), "q"), (frozenset({"ctrl"}), "w"),
              (frozenset({"ctrl", "shift"}), "q"), (frozenset({"ctrl", "shift"}), "w"),
              (frozenset({"ctrl", "alt"}), "Delete"), (frozenset({"ctrl", "alt"}), "BackSpace")}


def keys_risk(args: dict) -> str:
    """'always' for a screen agent's shortcut on AGENT_ASKS or with Super (the desktop's own keys), else 'change'.
    A key press you or the brain asked for keeps 'change' (only the agent's own choice is judged here)."""
    if not args.get("agent"):
        return "change"
    try:
        mods, key = keymouse.parse_keys(str(args.get("keys", "")))
    except ValueError:
        return "change"  # it won't run anyway: press_keys refuses an unknown key
    if "logo" in mods or key.startswith("Super"):
        return "always"
    return "always" if (frozenset(mods), key) in AGENT_ASKS else "change"


def _type(args: dict) -> str:
    """Type text into the focused app. replace=true selects everything in the field or editor first (F500: the
    agent's code went under the editor's starter code, and the function was there twice)."""
    if args.get("replace"):
        keymouse.press_keys("cmd+a" if platform.system() == "macos" else "ctrl+a")
    return keymouse.type_text(str(args.get("text", "")))


register(Spec(
    kind="input.type", title="Type text into the focused app", risk="change",
    # D331: text the screen agent wrote itself (not your words) counts down first at "free", asks at the others
    risk_of=lambda a: "loss" if a.get("written") else "change",
    run=_type,
    describe=lambda a: f"{'replace everything with' if a.get('replace') else 'type'} \"{_short(a.get('text', ''))}\"",
    args={"text": "what to type", "replace": "optional: true = select everything first, then type"},
    example={"text": "hello from Jarvis"},
))

def _press(args: dict) -> str:
    """Press one shortcut. F497 (12-21 00:42): one Ctrl+W meant for YouTube reached another window, the brain took
    "Pressed ctrl+w." for "YouTube is closed", and nobody could tell from the log which keys went where. The log and
    the result now name the keys and the window in front, and the result says a key press confirms nothing."""
    keys = str(args.get("keys", ""))
    try:
        front = desktop.active()
    except (tools.Unavailable, RuntimeError):
        front = None  # no desktop to ask (a Mac without permission, a test): the keys still go
    where = f" in \"{front.title[:50]}\"" if front is not None else ""
    logger.info("pressing %s%s", keys, where)  # the keys only: typed text never reaches the log
    keymouse.press_keys(keys)
    return (f"Pressed {keys}{where}. A key press doesn't show what it did: check the result (or use the action "
            "made for it, e.g. browser close_tab) before saying it worked.")


register(Spec(
    kind="input.keys", title="Press a keyboard shortcut", risk="change", risk_of=keys_risk,
    run=_press,
    describe=lambda a: f"press {a.get('keys')}",
    args={"keys": "e.g. ctrl+c, alt+tab, f5, enter"},
    example={"keys": "shift"},  # a lone Shift press changes nothing on screen
))


def _restore_clipboard(_args: dict, before: str) -> None:
    """Undo a copy: put the earlier clipboard text back."""
    keymouse.copy(before)


CLIPBOARD_MAX = 100_000  # characters: more is refused (a pasted book, not a copy)


def _copy(args: dict) -> str:
    """Put text on the PC's clipboard, at most CLIPBOARD_MAX."""
    text = str(args.get("text", ""))
    if len(text) > CLIPBOARD_MAX:
        raise ValueError(f"that text is too long for the clipboard (over {CLIPBOARD_MAX:,} characters)")
    return keymouse.copy(text)


register(Spec(
    kind="clipboard.copy", title="Copy text to the clipboard", risk="change",
    run=_copy,
    describe=lambda a: f"copy \"{_short(a.get('text', ''))}\" to the clipboard",
    verify=lambda a, _: tools.DRY_RUN is not None or tools.wait_for(lambda: keymouse.clipboard() == a.get("text"), 1.0),
    snapshot=lambda a: keymouse.clipboard(), undo=_restore_clipboard,
    args={"text": "the text"},
    example={"text": "copied by the Jarvis usertest"},
))

register(Spec(
    kind="mouse.click", title="Click the mouse", risk="change",
    run=lambda a: keymouse.click(str(a.get("button", "left")), _int(a.get("x")), _int(a.get("y")),
                                 bool(a.get("double"))),
    describe=lambda a: f"{'double-' if a.get('double') else ''}click {a.get('button', 'left')}"
                       + (f" at {a.get('x')}, {a.get('y')}" if a.get("x") is not None else ""),
    args={"button": "left | right | middle", "x": "screen x (optional)", "y": "screen y (optional)",
          "double": "true for a double click"},
    example={"button": "left"},
))

register(Spec(
    kind="mouse.scroll", title="Scroll with the mouse wheel", risk="change",
    run=lambda a: keymouse.scroll(str(a.get("direction", "down")), int(a.get("steps", 3))),
    describe=lambda a: f"scroll {a.get('direction', 'down')}",
    args={"direction": "up | down", "steps": "wheel notches (default 3)"},
    example={"direction": "down", "steps": 1},
))


def _short(text) -> str:
    """The first 40 characters of a text, for a question."""
    text = str(text)
    return text if len(text) <= 40 else text[:40] + "…"


def _int(value) -> int | None:
    """An int from an argument that may be missing or a string."""
    return None if value in (None, "") else int(value)
