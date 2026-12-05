"""The answer reader (D214, D216, D217): Claude's full worked answers, well formatted and with real formulas, in a
window that sits beside the hover bot, moves with it, and can be resized.

    ctl reader                              open the reader window (it shows the newest answer)
    ctl reader toggle                       the reader key (D236): open it, or close it when it is open
    ctl answers {"count": 20}               the newest saved answers, newest first: [{at, request, text}]
    ctl reader_resize {"op": "start"}       the page's corner grip: the size follows the pointer ({"op": "end"})
    ctl reader_ask {"name": …, "text": …}   a follow-up about that answer, replied below it (D234, Quickshell)
    ctl reader_listen {"op": "start"}       the follow-up box's mic: words into the box ({"op": "stop"}; D235)
    asyncio.create_task(reader.watch(bus))  main.py: open the window whenever a full answer arrives

brain_turn saves each full answer as ~/.jarvis/data/answers/answer-YYYYmmdd-HHMMSS.md ("# <request>", a blank line,
the answer in Markdown with LaTeX formulas) and publishes "answer" with reader=True. This opens the reader, a Chrome
app window on ui/web/reader.html, unless one is open already (an open one loads the new answer by itself over /ws).
Before the first window, Hyprland gets a window rule: floating, placed beside the hover bot (on the side with room,
like its speech bubble; D216, the owner 2026-12-01: "where the hover bot is, the panel should open"), at the size
you last chose, and it takes no focus, so your typing goes on where it was. Without the bot it opens on the right.
Moving (D217, the owner 2026-12-01: "I can move the hover part and the panel should follow … the movement can be done
by only hoverbot"): while the reader is open, `follow` watches the bot's layer in a thread of its own and, when the
bot moves, puts the reader beside it again (the same placement as when it opens): FOLLOW_HZ looks a second while the
bot is still, MOVE_HZ while it moves, so the reader moves as smoothly as the bot does (F283). Resizing (D216): the
page's corner grip calls `reader_resize`; Jarvis follows the pointer (Hyprland's cursor position, ~60 times a second)
until the button is let go, since a Wayland page can't know where its window is. The size you pick is kept in
~/.jarvis/data/reader.json. Dragging an edge (Hyprland's resize_on_border) resizes too.
Over a fullscreen window (F295): Hyprland gives the pointer to the fullscreen window and doesn't redraw a floating
window over it without focus, so a scroll showed up late, in one jump. `follow` gives the reader focus when the
pointer moves onto it, like hovering does for every other window (follow_mouse), and then it scrolls smoothly.
Without Hyprland the window still opens (where the browser puts it); without Jarvis's web UI it says so. Either way
the answer is also on the web UI's Chat page.
Opening Jarvis's own window changes nothing on the machine, so it is not a gate Action (like the web UI's window).
"""

import asyncio
import json
import subprocess
import threading
import time

from jarvis.core import config, log, paths
from jarvis.hands import hyprland, tools
from jarvis.ipc import reader_qt, web
from jarvis.services import reader_chat

logger = log.get("web")

CLASS = hyprland.READER_CLASS
SIZE = (420, 560)  # the first size, in layout points; after that the size you picked (reader.json)
SMALLEST = (260, 180)  # small enough to sit in a corner, still big enough for a line of text and the buttons
GAP, MARGIN, TOP = 12, 12, 48  # beside the bot; from the screen's edges; 48 px from the top clears the bar
DRAG_HZ, DRAG_MAX_S = 60, 60.0  # pointer follows per second; a drag whose release never came stops by itself
FOLLOW_HZ = 60  # looks at the bot's place per second while the reader is open and the bot still (~0.15 ms each)
MOVE_HZ = 240  # … while the bot moves: twice per frame of a 120 Hz screen, so no frame shows an old place (F283)
SETTLE_S = 0.4  # the bot still this long: back to FOLLOW_HZ (a drag pauses for a moment now and then)
GONE_S = 5.0  # the reader not seen this long (closed, or never opened): stop following
OVERLAY = "jarvis-overlay"  # the hover bot's own layer (the drawing, moved with it: companion.md)
KEEP = 20  # answers the reader can step back through


def _launch(args: list[str]) -> None:
    """Start the browser window and let it run on its own (it outlives this call, like `python run.py ui`)."""
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


LAUNCH = _launch  # tests replace it (tests/conftest.py): a test never opens a real window


# ---------- the answers on disk ----------

def answers(count: int = KEEP) -> list[dict]:
    """The newest saved full answers, newest first: {name, at, request, text} (name: the file's, so a follow-up finds
    its answer even after a newer one arrived, D234). A file that can't be read is skipped."""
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
        found.append({"name": file.name, "at": round(at), "request": head.removeprefix("# ").strip(),
                      "text": text.strip()})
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


def close_window() -> str:
    """Close the open web reader window (D236: the reader key pressed again). Returns what happened, or '' when no
    reader window is open (then the key opens one). Closing Jarvis's own window changes nothing on the machine."""
    try:
        window = _reader_window()
        if window is None:
            return ""
        hyprland.close(window)
    except (tools.Unavailable, RuntimeError) as error:  # no Hyprland: it can't be found, so the key opens instead
        logger.info("reader: could not close the window (%s)", error)
        return ""
    return "The reader is closed."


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

FOLLOW: dict = {"thread": None}  # the running follow loop, so only one runs


def follow() -> None:
    """While the reader is open, keep it beside the hover bot: when the bot moves (you drag it), the reader is placed
    beside it again, on the side with room, at its current size. Only a move of the BOT moves it, so a resize never
    makes it jump. Stops when the reader has been closed for GONE_S (or never appeared after opening). Each step also
    gives the reader focus when the pointer moves onto it over a fullscreen window (hover_focus, F295).
    Runs in its own thread: F283 (12-02), on the event loop it came to ~28 steps a second beside a bot drawn at
    120 Hz, which showed as a stutter."""
    last_bot, seen, moving_until, inside = None, time.monotonic(), 0.0, False
    while True:
        try:
            screen, bot = _screen_and_bot()
            window = _reader_window()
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
                moving_until = now + SETTLE_S
                x, y, w, h = placement(screen, bot, window.box[2:])
                target = (x + screen[0], y + screen[1], w, h)  # placement is on the monitor; Hyprland is global
                if target[:2] != tuple(window.box[:2]):
                    try:
                        place_window(window, "move", target)
                    except RuntimeError as error:  # the window closed between the look and the move
                        logger.info("reader: move skipped (%s)", error)
            last_bot = bot
            inside = hover_focus(window, inside)
        time.sleep(1 / (MOVE_HZ if now < moving_until else FOLLOW_HZ))


def hover_focus(window: hyprland.Window, was_inside: bool) -> bool:
    """Give the reader focus when the pointer moves onto it while a fullscreen (or maximized) window on its workspace
    has focus. Returns whether the pointer is over the reader now (the follow loop passes it back next time).
    F295 (the owner, 12-03: "if I leave it for 1 or 2 minutes … then I start scrolling, it freezes"): Hyprland gives
    a fullscreen window the pointer and keeps a floating window over it from redrawing while it lacks focus, so the
    reader took a scroll but showed it a second or more late, in one jump (measured: no frame during the swipe, three
    frames ~1 s after it). Focused, it scrolls smoothly. follow_mouse = 1 does this hover-to-focus for every other
    window; Hyprland skips it only while a window is fullscreen. Only on entering, like follow_mouse, so a pointer
    left resting on the reader never pulls the focus back after you click elsewhere."""
    try:
        x, y = _cursor()
        bx, by, bw, bh = window.box
        inside = bx <= x < bx + bw and by <= y < by + bh
        if inside and not was_inside and window.recent != 0:  # recent 0: the reader has the focus already
            focused = hyprland.ask("activewindow") or {}
            on_same = str((focused.get("workspace") or {}).get("name", "")) == window.workspace
            if int(focused.get("fullscreen") or 0) and on_same:
                hyprland.focus(window)
                logger.info("reader: focused under the pointer (a fullscreen window had the focus)")
        return inside
    except (tools.Unavailable, RuntimeError, KeyError, TypeError, ValueError, AttributeError) as error:
        logger.debug("reader: hover focus skipped (%s)", error)  # Hyprland left, or the window just closed
        return was_inside


def start_following() -> None:
    """Start the follow loop unless one is running (called when the reader opens). A daemon thread: Jarvis's stop
    never waits for it."""
    thread = FOLLOW["thread"]
    if thread is None or not thread.is_alive():
        FOLLOW["thread"] = threading.Thread(target=follow, name="reader-follow", daemon=True)
        FOLLOW["thread"].start()


# ---------- which reader opens (D229) ----------

def quickshell() -> bool:
    """True when ui.reader picks the Quickshell reader (the D229 trial), False for the web reader (D214)."""
    return config.get("ui.reader") == "quickshell"


async def show(bus, toggle: bool = False) -> str:
    """Open the reader ui.reader picks: Quickshell's (Reader.qml shows itself on "reader_show") or the Chrome window.
    toggle (D236, the reader key, like Super+Z's press-again): an open reader closes instead. Returns what happened.
    Publishes on the event loop (the bus isn't thread-safe); only the launch runs in a thread."""
    if quickshell():
        # only Reader.qml knows whether it is open, so it decides: open, or close when toggle finds it open
        bus.publish("reader_show", toggle=toggle)
        return "The reader is opening or closing." if toggle else "The reader is opening beside the hover bot."
    if toggle and (said := await asyncio.to_thread(close_window)):
        return said
    said = await asyncio.to_thread(open_window)
    start_following()  # D217: it moves with the bot from now on
    return said


async def watch(bus) -> None:
    """Open the reader whenever a full worked answer is published (reader=True); runs until Jarvis stops."""
    events = bus.subscribe()
    start_following()  # a web reader left open across a restart moves with the bot too (stops by itself if none)
    try:
        while True:
            event = await events.get()
            # a full worked answer, or "show the answer" by voice (D218: services/controls.py publishes reader_open)
            if (event.get("event") == "answer" and event.get("reader")) or event.get("event") == "reader_open":
                logger.info("reader: %s", await show(bus))
    finally:
        bus.unsubscribe(events)


# ---------- commands (mixed into ipc/commands.py's Commands) ----------

class ReaderCommands:
    """`answers` (the web reader's list), `reader` (open the reader by hand), `reader_resize` (the web reader's grip),
    and for the Quickshell reader (D229) `reader_page` (one answer as Qt rich text), `reader_size` (its grip) and the
    follow-up chat (D234): `reader_ask`, `reader_live`, `reader_stop`, and its mic (D235): `reader_listen`."""

    async def cmd_answers(self, args: dict, origin: str) -> list:
        """the answer reader's list (D214): the newest saved full answers {count=20}, newest first"""
        return await asyncio.to_thread(answers, int(args.get("count") or KEEP))

    async def cmd_reader(self, args: dict, origin: str) -> str:
        """open the answer reader (D214): the newest full answer with its formulas, beside the hover bot;
        {toggle: true} (the reader key, D236) closes it when it is open"""
        return await show(self.conv.bus, bool(args.get("toggle")))

    async def cmd_reader_resize(self, args: dict, origin: str) -> str:
        """resize the reader with the pointer (D216): {op: start|end}; start answers when the drag ends"""
        if args.get("op") == "end":
            return end_resize()
        return await resize()

    async def cmd_reader_page(self, args: dict, origin: str) -> dict:
        """the Quickshell reader's page (D229): answer {index=0} (0 = newest) as blocks of Qt rich text (each code
        block apart, coloured: F297), formulas as pictures sized by {ex} and {ascent} (the text's x-height and ascent,
        px), coloured {ink}, no wider than {width} px; a table stacked only when its words don't fit {width} at {char}
        px a character (F299); also the saved size"""
        found = await asyncio.to_thread(answers, KEEP)
        w, h = saved_size()
        if not found:
            return {"count": 0, "index": 0, "size": [w, h]}
        index = max(0, min(int(args.get("index") or 0), len(found) - 1))
        shown = found[index]
        blocks = await asyncio.to_thread(reader_qt.page, shown, float(args.get("ex") or 8), str(args.get("ink") or ""),
                                       float(args.get("width") or 0), float(args.get("ascent") or 0),
                                       float(args.get("char") or reader_qt.CHAR_PX))
        return {"count": len(found), "index": index, "name": shown["name"], "at": shown["at"],
                "request": shown["request"], "text": shown["text"], "blocks": blocks, "size": [w, h]}

    async def cmd_reader_size(self, args: dict, origin: str) -> str:
        """remember the Quickshell reader's size (D229): {w, h} in layout points, at least 260 x 180"""
        w, h = max(SMALLEST[0], int(args.get("w") or 0)), max(SMALLEST[1], int(args.get("h") or 0))
        await asyncio.to_thread(paths.write_text_atomic, _state_file(), json.dumps({"w": w, "h": h}))
        return "ok"

    async def cmd_reader_ask(self, args: dict, origin: str) -> str:
        """a follow-up about one answer in the Quickshell reader (D234): {name: its file, as reader_page gives it,
        text}. Answered silently and added below that answer; the reader follows it through reader_chat events"""
        text = str(args.get("text", "")).strip()
        if not text:
            raise ValueError("reader_ask needs text")
        # only a file reader_page could show: the name is looked up, never used as a path
        found = await asyncio.to_thread(answers, KEEP)
        if not any(a["name"] == args.get("name") for a in found):
            raise ValueError("that answer is no longer among the last 20")
        await self.conv.cancel(origin)  # a new request replaces the one still running, as for typed `ask`
        file = paths.folder("data") / "answers" / str(args["name"])
        self.conv.begin(reader_chat.ask(self.conv, file, text), origin, "typed")
        return "started"

    async def cmd_reader_live(self, args: dict, origin: str) -> dict:
        """the follow-up being answered (D234): {phase: thinking|writing|done|stopped|failed|"", name, question, error,
        blocks}; blocks as reader_page's, for the same {ex, ascent, ink, width, char}"""
        live = dict(reader_chat.LIVE)  # a copy: the reply may grow while it is rendered
        blocks, reply = [], live.pop("reply")
        if reply:
            draw = reader_qt.drawer(float(args.get("ex") or 8), str(args.get("ink") or ""),
                                    float(args.get("width") or 0), float(args.get("ascent") or 0))
            blocks = await asyncio.to_thread(reader_qt.to_html, reply, draw,
                                             float(args.get("width") or 0),
                                             float(args.get("char") or reader_qt.CHAR_PX))
        return {**live, "blocks": blocks}

    async def cmd_reader_listen(self, args: dict, origin: str) -> dict:
        """the follow-up box's mic (D235): {op: start|stop|cancel}; the words come in reader_listen events (live ones
        as "partial"); returns {state, send}, send = ui.reader_voice_send (ending sends them by itself)"""
        op = str(args.get("op") or "start")
        if op not in ("start", "stop", "cancel"):
            raise ValueError("op is start, stop or cancel")
        return await reader_chat.listen(self.conv, op)

    async def cmd_reader_stop(self, args: dict, origin: str) -> str:
        """stop the follow-up being answered (D234); what it wrote so far stays. Any other turn is left alone"""
        if reader_chat.LIVE["phase"] not in ("thinking", "writing"):
            return "nothing to stop"
        return await self.conv.cancel(origin)
