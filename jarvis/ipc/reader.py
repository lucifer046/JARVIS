"""The answer reader (D214, D216, D217): Claude's full worked answers, well formatted and with real formulas, in a
window that sits beside the hover bot, moves with it, and can be resized.

    ctl reader                              open the reader window (it shows the newest answer)
    ctl answers {"count": 20}               the newest saved answers, newest first: [{at, request, text}]
    ctl reader_resize {"op": "start"}       the page's corner grip: the size follows the pointer ({"op": "end"})
    asyncio.create_task(reader.watch(bus))  main.py: open the window whenever a full answer arrives

brain_turn saves each full answer as ~/.jarvis/data/answers/answer-YYYYmmdd-HHMMSS.md ("# <request>", a blank line,
the answer in Markdown with LaTeX formulas) and publishes "answer" with reader=True. This opens the reader, a Chrome
app window on ui/web/reader.html, unless one is open already (an open one loads the new answer by itself over /ws).
Before the first window, Hyprland gets a window rule: floating, placed beside the hover bot (on the side with room,
like its speech bubble; D216, the owner 2026-12-01: "where the hover bot is, the panel should open"), at the size
you last chose, and it takes no focus, so your typing goes on where it was. Without the bot it opens on the right.
Moving (D217, the owner 2026-12-01: "I can move the hover part and the panel should follow … the movement can be
done by only hoverbot"): while the reader is open, `follow` watches the bot's layer ~30 times a second and, when the
bot moves, puts the reader beside it again (the same placement as when it opens). Resizing (D216): the page's corner
grip calls `reader_resize`; Jarvis follows the pointer (Hyprland's cursor position, ~60 times a second) until the
button is let go, since a Wayland page can't know where its window is. The size you pick is kept in
~/.jarvis/data/reader.json. Dragging an edge (Hyprland's resize_on_border) resizes too.
Without Hyprland the window still opens (where the browser puts it); without Jarvis's web UI it says so. Either way
the answer is also on the web UI's Chat page.
Opening Jarvis's own window changes nothing on the machine, so it is not a gate Action (like the web UI's window).
"""

import asyncio
import json
import subprocess
import time

from jarvis.core import log, paths
from jarvis.hands import hyprland, tools
from jarvis.ipc import web

logger = log.get("web")

# Chrome names an app window after its address: http://jarvis.localhost:<port>/reader -> this, then "-<profile>"
CLASS = "chrome-jarvis.localhost__reader"
SIZE = (420, 560)  # the first size, in layout points; after that the size you picked (reader.json)
SMALLEST = (260, 180)  # small enough to sit in a corner, still big enough for a line of text and the buttons
GAP, MARGIN, TOP = 12, 12, 48  # beside the bot; from the screen's edges; 48 px from the top clears the bar
DRAG_HZ, DRAG_MAX_S = 60, 60.0  # pointer follows per second; a drag whose release never came stops by itself
FOLLOW_HZ = 30  # looks at the bot's place per second while the reader is open (one socket request, ~1 ms)
GONE_S = 5.0  # the reader not seen this long (closed, or never opened): stop following
OVERLAY = "jarvis-overlay"  # the hover bot's own layer (the drawing, moved with it: companion.md)
KEEP = 20  # answers the reader can step back through


def _launch(args: list[str]) -> None:
    """Start the browser window and let it run on its own (it outlives this call, like `python run.py ui`)."""
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


LAUNCH = _launch  # tests replace it (tests/conftest.py): a test never opens a real window


# ---------- the answers on disk ----------

def answers(count: int = KEEP) -> list[dict]:
    """The newest saved full answers, newest first: {at, request, text}. A file that can't be read is skipped."""
    folder = paths.folder("data") / "answers"
    found = []
    for file in sorted(folder.glob("answer-*.md"), reverse=True)[:max(1, min(count, KEEP))]:
        try:
            content = file.read_text(encoding="utf-8")
            at = file.stat().st_mtime
        except OSError:
            continue
        # "# <request>\n\n<answer>": the request is the first line, without its "# "
        head, _, text = content.partition("\n")
        found.append({"at": round(at), "request": head.removeprefix("# ").strip(), "text": text.strip()})
    return found


# ---------- where it opens ----------

def _state_file():
    """~/.jarvis/data/reader.json (0600): the size you last gave the reader."""
    return paths.folder("data") / "reader.json"


def saved_size() -> tuple[int, int]:
    """The reader's size: the one you picked with its grip, or SIZE. A damaged file gives SIZE."""
    try:
        found = json.loads(_state_file().read_text(encoding="utf-8"))
        return max(SMALLEST[0], int(found["w"])), max(SMALLEST[1], int(found["h"]))
    except (OSError, ValueError, KeyError, TypeError):
        return SIZE


def _screen_and_bot() -> tuple[tuple, tuple | None]:
    """((x, y, w, h) of the focused monitor in layout points, the hover bot's (x, y, w, h) on it or None)."""
    monitors = hyprland.ask("monitors")
    mon = next((m for m in monitors if m.get("focused")), monitors[0])
    scale = float(mon.get("scale") or 1)
    screen = (int(mon["x"]), int(mon["y"]), round(mon["width"] / scale), round(mon["height"] / scale))
    layers = hyprland.ask("layers").get(mon["name"], {}).get("levels", {})
    bot = next(((b["x"], b["y"], b["w"], b["h"]) for level in layers.values() for b in level
                if b.get("namespace") == OVERLAY), None)
    return screen, bot


def placement(screen: tuple, bot: tuple | None, size: tuple) -> tuple[int, int, int, int]:
    """(x, y, w, h) on the monitor for the reader: beside the bot on the side with more room, its top level with the
    bot's, kept on the screen; without the bot, on the right under the bar."""
    sx, sy, sw, sh = screen
    w, h = min(size[0], sw - 2 * MARGIN), min(size[1], sh - TOP - MARGIN)
    if bot is None:
        return sw - w - MARGIN, TOP, w, h
    bx, by, bw = bot[0] - sx, bot[1] - sy, bot[2]
    x = bx - GAP - w if bx + bw / 2 > sw / 2 else bx + bw + GAP  # like the bubble: towards the middle
    return (max(MARGIN, min(x, sw - w - MARGIN)), max(TOP, min(by, sh - h - MARGIN)), w, h)


def rule(box: tuple) -> str:
    """The window rule as Lua for Hyprland's eval (named, so setting it again replaces it). Hyprland matches the WHOLE
    class, so the pattern ends in -.*$ (the profile part): "^…__reader" alone matched nothing. Fully opaque:
    Omarchy fades windows without focus, and the reader opens without focus (the text behind showed)."""
    x, y, w, h = box
    return ('hl.window_rule({ name = "jarvis-reader", match = { class = "^chrome-jarvis\\\\.localhost__reader-.*$" }, '
            f'float = true, size = "{w} {h}", move = "{x} {y}", no_initial_focus = true, '
            'opacity = "1.0 override 1.0 override" })')


# ---------- the window ----------

def is_open() -> bool:
    """True when a reader window is open (False without Hyprland: then a new one is opened each time)."""
    try:
        return any(str(c.get("class", "")).startswith(CLASS) for c in hyprland.ask("clients"))
    except (tools.Unavailable, RuntimeError):
        return False


def open_window() -> str:
    """Open the reader window, or leave the open one (it shows the new answer by itself). Returns what happened."""
    if is_open():
        return "The reader is open; it shows the newest answer."
    try:
        url = web.reader_url()
    except ConnectionError:
        return "The reader is unavailable: Jarvis's web UI isn't running."
    # 1. place it beside the hover bot: the window rule first, so the window opens in place instead of jumping there
    try:
        screen, bot = _screen_and_bot()
    except (tools.Unavailable, RuntimeError, KeyError, IndexError, TypeError, AttributeError):
        screen, bot = (0, 0, 1280, 800), None  # no Hyprland answer: the rule below is refused anyway
    reply = hyprland.SEND(f"eval {rule(placement(screen, bot, saved_size()))}")
    if (reply or "").strip() != "ok":
        logger.info("reader: Hyprland did not take the window rule (%s)", (reply or "no Hyprland").strip()[:80])
    # 2. a Chrome app window, like `python run.py ui`
    try:
        LAUNCH(web.open_command(url))
    except (tools.Unavailable, OSError) as error:  # no browser at all, or a test
        return f"The reader is unavailable: {error}"
    return "The reader is opening beside the hover bot." if bot else "The reader is opening on the right of the screen."


def _reader_window() -> hyprland.Window | None:
    """The open reader window, or None."""
    client = next((c for c in hyprland.ask("clients") if str(c.get("class", "")).startswith(CLASS)), None)
    return hyprland._window(client) if client else None


def _cursor() -> tuple[int, int]:
    """Where the pointer is, in layout points (the whole desktop)."""
    found = hyprland.ask("cursorpos")
    return int(found["x"]), int(found["y"])


def place_window(window: hyprland.Window, kind: str, box: tuple) -> None:
    """Move the reader's top-left to box[:2] (kind "move"), or give it the size box[2:] with its top-left kept at
    box[:2] (kind "size")."""
    x, y, w, h = (int(v) for v in box)
    if kind == "move":
        hyprland.dispatch(f"hl.dsp.window.move({{ x = {x}, y = {y}, window = {hyprland.lua(window.selector)} }})",
                          f"movewindowpixel exact {x} {y},{window.selector}")
    else:
        hyprland.dispatch(f"hl.dsp.window.resize({{ x = {w}, y = {h}, window = {hyprland.lua(window.selector)} }})",
                          f"resizewindowpixel exact {w} {h},{window.selector}")
        # Hyprland resizes a floating window around its centre (measured 12-01: 420x560 -> 360x420 moved it by
        # +30,+70), so the top-left corner is put back: the grip's corner is the one that follows the pointer
        place_window(window, "move", box)


DRAG: dict = {"until": 0.0}  # a resize running (until = when it stops by itself); "end" sets it to 0


async def resize() -> str:
    """Follow the pointer until the page says the button was let go: the reader's size grows and shrinks with it, its
    top-left kept. Absolute sizes from where the drag began, so nothing adds up wrong however late a step comes. The
    new size is remembered when the drag ends."""
    try:
        window = await asyncio.to_thread(_reader_window)
        start = await asyncio.to_thread(_cursor)
    except (tools.Unavailable, RuntimeError, KeyError, TypeError) as error:
        return f"Resizing the reader is unavailable: {error}"
    if window is None:
        return "The reader isn't open."
    DRAG["until"] = time.monotonic() + DRAG_MAX_S
    x0, y0, w0, h0 = window.box
    box, last = window.box, None
    while time.monotonic() < DRAG["until"]:
        try:
            cx, cy = await asyncio.to_thread(_cursor)
            box = (x0, y0, max(SMALLEST[0], w0 + cx - start[0]), max(SMALLEST[1], h0 + cy - start[1]))
            if box != last:  # only when the pointer moved: a still pointer costs nothing
                await asyncio.to_thread(place_window, window, "size", box)
                last = box
        except (tools.Unavailable, RuntimeError, KeyError, TypeError) as error:  # the window closed, Hyprland left
            logger.info("reader: resize stopped (%s)", error)
            break
        await asyncio.sleep(1 / DRAG_HZ)
    DRAG["until"] = 0.0
    paths.write_text_atomic(_state_file(), json.dumps({"w": int(box[2]), "h": int(box[3])}))
    return "ok"


def end_resize() -> str:
    """The page's button was let go: the running resize stops at its next step."""
    DRAG["until"] = 0.0
    return "ok"


# ---------- moving with the hover bot (D217) ----------

FOLLOW: dict = {"task": None}  # the running follow loop, so only one runs


async def follow() -> None:
    """While the reader is open, keep it beside the hover bot: when the bot moves (you drag it), the reader is placed
    beside it again, on the side with room, at its current size. Only a move of the BOT moves it, so a resize never
    makes it jump. Stops when the reader has been closed for GONE_S (or never appeared after opening)."""
    last_bot, seen = None, time.monotonic()
    while True:
        try:
            screen, bot = await asyncio.to_thread(_screen_and_bot)
            window = await asyncio.to_thread(_reader_window)
        except (tools.Unavailable, RuntimeError, KeyError, IndexError, TypeError, AttributeError) as error:
            logger.info("reader: stopped following the bot (%s)", error)
            return
        now = time.monotonic()
        if window is None:
            if now - seen > GONE_S:
                return
        else:
            seen = now
            if bot is not None and last_bot is not None and bot != last_bot and not DRAG["until"]:
                x, y, w, h = placement(screen, bot, window.box[2:])
                target = (x + screen[0], y + screen[1], w, h)  # placement is on the monitor; Hyprland is global
                if target[:2] != tuple(window.box[:2]):
                    try:
                        await asyncio.to_thread(place_window, window, "move", target)
                    except RuntimeError as error:  # the window closed between the look and the move
                        logger.info("reader: move skipped (%s)", error)
            last_bot = bot
        await asyncio.sleep(1 / FOLLOW_HZ)


def start_following() -> None:
    """Start the follow loop unless one is running (called when the reader opens)."""
    task = FOLLOW["task"]
    if task is None or task.done():
        FOLLOW["task"] = asyncio.get_running_loop().create_task(follow())


async def watch(bus) -> None:
    """Open the reader whenever a full worked answer is published (reader=True); runs until Jarvis stops."""
    events = bus.subscribe()
    start_following()  # a reader left open across a restart moves with the bot too (stops by itself if none)
    try:
        while True:
            event = await events.get()
            # a full worked answer, or "show the answer" by voice (D218: services/controls.py publishes reader_open)
            if (event.get("event") == "answer" and event.get("reader")) or event.get("event") == "reader_open":
                logger.info("reader: %s", await asyncio.to_thread(open_window))
                start_following()  # D217: it moves with the bot from now on
    finally:
        bus.unsubscribe(events)


# ---------- commands (mixed into ipc/commands.py's Commands) ----------

class ReaderCommands:
    """`answers` (the reader page's list), `reader` (open the window by hand) and `reader_resize` (its corner grip)."""

    async def cmd_answers(self, args: dict, origin: str) -> list:
        """the answer reader's list (D214): the newest saved full answers {count=20}, newest first"""
        return await asyncio.to_thread(answers, int(args.get("count") or KEEP))

    async def cmd_reader(self, args: dict, origin: str) -> str:
        """open the answer reader (D214): the newest full answer with its formulas, beside the hover bot"""
        said = await asyncio.to_thread(open_window)
        start_following()  # D217: it moves with the bot
        return said

    async def cmd_reader_resize(self, args: dict, origin: str) -> str:
        """resize the reader with the pointer (D216): {op: start|end}; start answers when the drag ends"""
        if args.get("op") == "end":
            return end_resize()
        return await resize()
