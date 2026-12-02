"""Screen share: WHAT to share, and answering Chrome's own "Choose what to share" box (D147, F97).

    target = resolve({"surface": "tab", "tab": "this"}, world, call=("Default", 7))
    note = answer_box(target)      # read Chrome's box on this computer, click the tab and Share

Split out of actions/share.py (the state machine) when that file reached 570 lines.

For now only the entire screen can be shared (D149, SURFACES): "share my screen" shares it, a window or a tab
says so. With window and tab on again, what to share is never guessed (D147): no surface named -> NeedChoice "Your
entire screen, a window, or a tab?"; "a window" with no name, or two that fit -> "Which window?"; a tab: "this" /
"my" / nothing = the Chrome tab you used last that isn't the call, else the one whose title or address has your
words.

Chrome's box opens INSIDE the call's window, so no page click and no new-window Enter reaches it (F97, 11-21
15:51-15:57: five shares stuck there). It is read with OCR on this computer (hands/screen.py, tesseract; nothing
leaves the PC, so it works with privacy.screen_to_cloud = never) and clicked with the real pointer: the tab's title
for a tab share, then the "Share" word on the same line as "Cancel" (the box's buttons; Meet's own "Share screen"
button has no Cancel beside it). Chrome already selects the screen a share asks for, so Share is all it needs; its
Cancel and Share are filled, rounded buttons OCR can't read in a whole window, so they are read one by one (F277).
"""

import itertools
import re
import time
from dataclasses import dataclass

from jarvis.core import paths
from jarvis.hands import hyprland, keymouse, screen, tools

PRIVATE = ("telegram", "signal", "whatsapp", "keepassxc", "bitwarden", "1password", "thunderbird", "discord",
           "slack", "proton", "mail")  # apps whose window on a shared screen deserves a warning
ASK_SURFACE = "Which one: your entire screen, a window, or a tab?"
# D149 (owner's choice 2026-11-21): only the entire screen for now. Window and tab sharing (D147) stay in this file
# and come back by adding them here (ASK_SURFACE is asked again once more than one is on).
SURFACES = ("screen",)
ONLY_SCREEN = "For now I can only share your entire screen. Say \"share my entire screen\" for that."
TITLE_WORDS = 3  # a tab is found in Chrome's box by the first words of its title (the box cuts long titles)
BUTTON_GAP = 400  # F100: Share is at most this far (screen points) beside Cancel, at the same height
# F277: Chrome's box, measured on a real picture (points): the button row is the one of "Choose a different screen"
ROW_WIDTH = 700  # the buttons are at most this far right of those words
EDGE_UP = 10  # this far above the middle of the row a button shows only its fill (above the text, inside the button)
TEXT_UP = 9  # the text is within this of the middle
BUTTON_MIN = 40  # a flat stretch narrower than this is no button
SAME_GREY = 8  # two greys closer than this are the same colour
REDRAW_S = 0.4  # after picking a tab, the box enables Share a moment later: read again after this


class NeedChoice(LookupError):
    """The request doesn't say exactly what to share: the message is the question to ask (nothing is shared)."""


# ---------- RESOLVE ----------

@dataclass
class Target:
    """What to share, resolved exactly."""
    surface: str  # screen | window | tab
    monitor: str = ""  # screen: the monitor's name (DP-1, eDP-1)
    window: hyprland.Window | None = None  # window: the exact window
    audio: bool = False
    tab_title: str = ""  # tab: the title of the tab to pick in Chrome's box

    def words(self) -> str:
        """'your entire screen' / 'the LM Studio window' / 'the tab "GitHub"'."""
        if self.surface == "screen":
            return "your entire screen" + (f" ({self.monitor})" if self.monitor else "")
        if self.surface == "window" and self.window:
            return f"the {self.window.app} window ({self.window.title[:40]})"
        return f'the tab "{self.tab_title[:50]}"' if self.tab_title else "a browser tab"


def resolve(args: dict, world, call: tuple[str, int] | None = None) -> Target:
    """The exact thing to share. NeedChoice when the words leave a choice open (the message is the question);
    LookupError when the named thing isn't there. call: (profile, call tab id), needed to pick a tab."""
    surface = str(args.get("surface") or ("screen" if SURFACES == ("screen",) else ""))
    if not surface:
        raise NeedChoice(ASK_SURFACE)  # D147: with a choice to make, never default to the entire screen
    if surface not in ("screen", "window", "tab"):
        raise ValueError("surface is screen, window or tab")
    if surface not in SURFACES:
        raise NeedChoice(ONLY_SCREEN)  # D149: switched off for now; nothing is shared
    target = Target(surface, audio=bool(args.get("audio")))
    if surface == "screen":
        target.monitor = _monitor(str(args.get("monitor") or "").lower(), world.monitors())
    elif surface == "window":
        target.window = _window(str(args.get("app") or "").lower(), world.windows())
    elif call is not None:  # without the call (a test, or no call open) the tab is picked in the box by Chrome
        target.tab_title = _tab(str(args.get("tab") or "").lower(), world.tabs(call[0]), call[1])
    return target


def _monitor(want: str, monitors: list[dict]) -> str:
    """The monitor's name: the focused one, "second" (another one), or by name."""
    if want in ("", "this", "focused", "main"):
        chosen = next((m for m in monitors if m.get("focused")), monitors[0] if monitors else None)
    elif want in ("second", "other", "2"):
        chosen = next((m for m in monitors if not m.get("focused")), None)
    else:
        chosen = next((m for m in monitors if str(m.get("name", "")).lower() == want), None)
    if chosen is None:
        raise LookupError(f"I don't see that monitor ({want or 'any'})")
    return str(chosen.get("name", ""))


def _window(app: str, windows: list) -> hyprland.Window:
    """Exactly one window by app name or title; "Which window?" when none is named or two fit (never a guess)."""
    if not app:
        names = ", ".join(dict.fromkeys(w.app for w in windows if w.app))
        raise NeedChoice(f"Which window? I see {names}." if names else "Which window?")
    hits = [w for w in windows if app in w.app.lower() or app in w.title.lower()]
    if not hits:
        raise LookupError(f"I don't see {app!r} open")
    if len(hits) > 1:
        raise NeedChoice("Which one? " + "; ".join(f"{w.app}: {w.title[:30]}" for w in hits[:4]))
    return hits[0]


def _tab(words: str, tabs: list[dict], call_tab: int) -> str:
    """The title of the tab meant: "this" / "my" / nothing = the most recently used web tab that isn't the call
    (getUserTabs lists them newest first); other words = the one whose title or address has all of them."""
    usable = [t for t in tabs if t.get("id") != call_tab and str(t.get("url", "")).startswith(("http", "file"))
              and str(t.get("title") or "").strip()]
    words = re.sub(r"\b(this|that|my|the|current|tab)\b", " ", words).split()
    if not words:
        if not usable:
            raise NeedChoice("Which tab? I don't see a web page open besides the call.")
        return str(usable[0]["title"])
    hits = [t for t in usable if all(w in f"{t.get('title', '')} {t.get('url', '')}".lower() for w in words)]
    if len(hits) != 1:
        names = "; ".join(str(t["title"])[:40] for t in (hits or usable)[:4])
        raise NeedChoice(f"Which tab? I see {names}." if names else "Which tab?")
    return str(hits[0]["title"])


def private_on_screen(target: Target, world) -> list[str]:
    """Private apps whose windows would be visible in a whole-screen share (named in the question)."""
    if target.surface != "screen":
        return []
    return sorted({w.app for w in world.windows() if any(p in w.app.lower() for p in PRIVATE)})


# ---------- the screen agent's goals (when OCR can't answer, and pictures are allowed) ----------

DIALOG_TABS = {"screen": "Entire screen", "window": "Window", "tab": "Chrome tab"}  # Chrome's chooser's tabs


def share_goal(target: Target) -> str:
    """The screen agent's goal for Chrome's chooser and the portal picker (F40)."""
    if target.surface == "tab":  # F99 (11-21 16:34): told "the call's own tab", the agent picked the Meet window
        tab = f"the tab \"{target.tab_title[:60]}\"" if target.tab_title else "the tab the user means (not the call)"
        return (f"Finish starting a share of {tab}. In Chrome's \"Choose what to share\" dialog pick the "
                f"\"{DIALOG_TABS['tab']}\" option, click {tab} in its list (never the call's own tab), then press the "
                f"dialog's Share button. A tab share has NO separate picker window: if one opens, close it. Say done "
                f"only after you pressed Share, or when the call page already shows that you are presenting. If no "
                f"dialog is visible and nothing shows presenting, say stuck and describe what you see.")
    what = {"screen": f"the screen {target.monitor}".strip(),
            "window": f"the window \"{target.window.title[:40]}\"" if target.window else "the window"}[target.surface]
    return (f"Finish starting a screen share of {target.words()}. In Chrome's \"Choose what to share\" dialog pick "
            f"the \"{DIALOG_TABS[target.surface]}\" option, select {what}, then press the dialog's Share button. A "
            f"separate picker window (\"Windows / Outputs / Region\") may open, even twice (once before and once after "
            f"Share): each time pick {what} there. Say done only after you pressed Share, or when the call page "
            f"already shows that you are presenting. If no dialog or picker is visible and nothing shows presenting, "
            f"say stuck and describe what you see.")


def picker_goal(target: Target) -> str:
    """The screen agent's goal for the system's own picker window ("Windows / Outputs / Region")."""
    if target.surface == "window" and target.window:
        what = f"open its \"Windows\" list and click the window \"{target.window.title[:40]}\""
    else:
        what = f"open its \"Outputs\" list and click the screen {target.monitor or 'shown'} (its preview picture)"
    return (f"A screen-share picker window with \"Windows / Outputs / Region\" is open. In it, {what}. Done when "
            "that picker window is closed.")


# ---------- Chrome's box (F97) ----------

def share_point(words: list) -> tuple[int, int] | None:
    """Where the box's Share button is: a word "Share" at the same height as a "Cancel" and close beside it.
    None if not seen. By position, not by OCR line: F100 (11-21 16:33:47) tesseract's sparse mode reads two
    separate buttons as two separate lines, so "Cancel" and "Share" never shared one."""
    shares = [w for w in words if screen._clean(w.text) == "share"]
    cancels = [w for w in words if screen._clean(w.text) == "cancel"]
    for share in shares:
        for cancel in cancels:
            same_row = abs((share.y + share.h / 2) - (cancel.y + cancel.h / 2)) <= max(share.h, cancel.h) * 0.8
            if same_row and abs(share.x - cancel.x) <= BUTTON_GAP:
                return round(share.x + share.w / 2), round(share.y + share.h / 2)
    return None


def tab_point(words: list, title: str) -> tuple[int, int] | None:
    """Where the tab's title is in the box: its first TITLE_WORDS words, then fewer (never fewer than two words
    unless the title has only one, so a lone common word elsewhere on the page can't match). Marks OCR reads as
    words of their own ("GitHub - Jarvis" -> "GitHub", "-", "Jarvis") are skipped on both sides."""
    parts = [screen._clean(p) for p in re.split(r"\s+", title) if screen._clean(p)]
    lines: dict[tuple, list] = {}
    for word in sorted(words, key=lambda w: w.x):
        if screen._clean(word.text):
            lines.setdefault(word.line, []).append(word)
    for size in range(min(TITLE_WORDS, len(parts)), min(2, len(parts)) - 1, -1):
        for line in lines.values():
            texts = [screen._clean(w.text) for w in line]
            for start in range(len(line) - size + 1):
                if texts[start:start + size] == parts[:size]:
                    first, last = line[start], line[start + size - 1]
                    return round((first.x + last.x + last.w) / 2), round(first.y + first.h / 2)
    return None


def button_words(grey, words: list, left: float, top: float, scale: float) -> list:
    """F277: the words in Chrome's filled buttons, as screen Words. Tesseract reads a filled, rounded button in a
    whole window as noise ("et", "(D)"), so each button is found by its flat colour on the row of "Choose a different
    screen" and read alone as dark text on white (either theme).
    grey: the window's picture (rows of 0-255); left, top: its corner in points; scale: pixels a point.
    [] when that row isn't in the window: nothing is guessed."""
    import numpy as np  # loaded only when reading the screen (as in hands/screen.py)

    # 1. the row: "different" and "screen" side by side
    different = next((w for w in words if screen._clean(w.text) == "different"), None)
    beside = next((w for w in words if different is not None and screen._clean(w.text) == "screen"
                   and abs(w.centre[1] - different.centre[1]) <= EDGE_UP), None)
    if beside is None:
        return []
    row = round((different.centre[1] - top) * scale)
    start = round((beside.x + beside.w - left) * scale)
    line = grey[max(0, row - round(EDGE_UP * scale)), start:start + round(ROW_WIDTH * scale)].astype(int)
    # 2. the flat stretches on it; the first is the box's own background
    edges = [0, *(np.flatnonzero(np.abs(np.diff(line)) > SAME_GREY) + 1).tolist(), len(line)]
    runs = [(a, b) for a, b in itertools.pairwise(edges) if b - a >= BUTTON_MIN * scale]
    background = int(line[0]) if len(line) else 0
    found = []
    for a, b in runs:
        fill = int(line[(a + b) // 2])
        if abs(fill - background) <= SAME_GREY:
            continue
        # 3. this button alone: how far each pixel is from the fill, as dark on white, with a white margin
        half, margin = round(TEXT_UP * scale), 20
        text = np.abs(grey[row - half:row + half, start + a:start + b].astype(int) - fill)
        page = 255 - text * 255 // max(1, int(text.max()))
        page = np.pad(page, margin, constant_values=255).astype(np.uint8)
        found += screen.parse_tsv(_read_line(page), left + (start + a - margin) / scale,
                                  top + (row - half - margin) / scale, scale)
    return found


def _read_line(page) -> str:
    """Tesseract's TSV for a picture of one line of text. The picture is deleted straight after."""
    folder = paths.folder("cache") / "screen"
    folder.mkdir(exist_ok=True)
    file = folder / f"button-{time.time_ns()}.pgm"
    try:
        file.write_bytes(b"P5\n%d %d\n255\n" % (page.shape[1], page.shape[0]) + page.tobytes())
        return tools.read(["tesseract", str(file), "stdout", "--psm", "7", "-l", "eng", "tsv"],
                          timeout=screen.OCR_TIMEOUT_S)
    finally:
        file.unlink(missing_ok=True)


def read_buttons(words: list) -> list:
    """button_words() of the focused window now. A word under Jarvis's own overlay is left out (never clicked)."""
    import numpy as np

    x, y, w, h, _title, ident = screen._area(with_id=True)
    folder = paths.folder("cache") / "screen"
    folder.mkdir(exist_ok=True)
    ppm = folder / f"buttons-{time.time_ns()}.ppm"
    try:
        own_picture = screen._grab(x, y, w, h, ppm, ident)
        _magic, size, _maxval, pixels = ppm.read_bytes().split(b"\n", 3)
    finally:
        ppm.unlink(missing_ok=True)
    width, height = map(int, size.split())
    grey = np.frombuffer(pixels, np.uint8, width * height * 3).reshape(height, width, 3).mean(axis=2)
    scale = width / w if own_picture and w else screen.SCALE
    return [word for word in button_words(grey, words, x, y, scale) if not screen._on_overlay(word)]


# the words Chrome's box is made of: only these are written to the trace (never names or chat from the call page)
BOX_VOCABULARY = {"choose", "what", "to", "share", "cancel", "entire", "screen", "window", "chrome", "tab", "also",
                  "audio", "system"}


def box_words(words: list) -> str:
    """' (read: share@812,604 cancel@702,604 …)' for the trace when Share wasn't found, or ''.
    F161 (11-24): every entire-screen share needed the screen agent; this shows what OCR did read of the box,
    so the local press can be fitted to Chrome's real layout. Positions are screen points."""
    seen = [f"{screen._clean(w.text)}@{round(w.x)},{round(w.y)}" for w in words
            if screen._clean(w.text) in BOX_VOCABULARY]
    return f" (read: {' '.join(seen[:30])})" if seen else " (read: none of the box's words)"


def answer_box(target: Target) -> str:
    """Read the focused window (the call's) and press what Chrome's box needs: the tab for a tab share, then
    Share. Returns what was done, for the trace. Clicks only words read in a Chrome window that has the focus."""
    active = hyprland.active()
    if active is None or "chrom" not in active.app.lower():
        return "Chrome's box: the call's window isn't focused"
    words, _title = screen.read_window()
    done = []
    if target.surface == "tab" and target.tab_title:
        point = tab_point(words, target.tab_title)
        if point is None:
            return f"Chrome's box: no tab \"{target.tab_title[:40]}\" in it (or no box)"
        keymouse.click("left", *point)
        done.append("picked the tab")
        time.sleep(REDRAW_S)  # Share is enabled only now; read again for its place once it is drawn
        words, _title = screen.read_window()
    point = share_point(words) or share_point(read_buttons(words))  # F277: OCR rarely reads the buttons
    if point is None:
        return "Chrome's box: " + (", ".join(done) + "; " if done else "") + "no Share button seen" + box_words(words)
    keymouse.click("left", *point)
    return "Chrome's box: " + ", ".join([*done, "pressed Share"])
