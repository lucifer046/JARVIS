"""The answer reader (D214): the saved answers it lists, opening and docking its window, and its page's headers."""

import asyncio
import os
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from jarvis.core import paths
from jarvis.hands import hyprland
from jarvis.ipc import reader, web
from tests.test_web import run_with_web, session


def save(name: str, request: str, text: str, at: float) -> None:
    """One saved answer, as brain_turn writes it ("# request", a blank line, the answer)."""
    file = paths.folder("data") / "answers" / f"answer-{name}.md"
    paths.write_text_atomic(file, f"# {request}\n\n{text}\n")
    os.utime(file, (at, at))


def test_the_reader_lists_the_newest_answers_first():
    save("20261130-120000", "explain jensen", "## Idea\n$$f(\\mathbb{E}[X]) \\le \\mathbb{E}[f(X)]$$", 1000)
    save("20261201-090000", "solve question 3", "**Answer:** $x = 2$", 2000)
    found = reader.answers()
    assert [a["request"] for a in found] == ["solve question 3", "explain jensen"]
    assert found[0] == {"name": "answer-20261201-090000.md", "at": 2000, "request": "solve question 3",
                        "text": "**Answer:** $x = 2$"}
    assert found[1]["text"].endswith("\\mathbb{E}[f(X)]$$")  # the LaTeX is kept exactly
    assert len(reader.answers(1)) == 1


def test_an_open_reader_is_left_alone(monkeypatch):
    """A second answer shows in the window already open (it loads it over /ws): no new window, no rule."""
    sent = []
    monkeypatch.setattr(hyprland, "ask", lambda what: [{"address": "0x1", "class": reader.CLASS + "-Profile_1"}])
    monkeypatch.setattr(hyprland, "SEND", sent.append)
    monkeypatch.setattr(reader, "LAUNCH", lambda args: sent.append(args))
    assert reader.open_window().startswith("The reader is open")
    assert sent == []


def test_without_the_bot_a_new_reader_opens_on_the_right(monkeypatch):
    """The window rule goes to Hyprland first (floating, on the right, no focus), then Chrome opens the page."""
    steps = []
    monkeypatch.setattr(hyprland, "ask", lambda w: [{"address": "0x1", "class": "chrome-jarvis.localhost__-Profile_1"}])
    monkeypatch.setattr(hyprland, "SEND", lambda command: steps.append(command) or "ok")
    monkeypatch.setattr(reader, "LAUNCH", steps.append)
    monkeypatch.setattr(web, "reader_url", lambda: "http://jarvis.localhost:8765/reader#token=t")
    assert reader.open_window() == "The reader is opening on the right of the screen."
    rule, command = steps
    assert rule.startswith("eval hl.window_rule(") and 'name = "jarvis-reader"' in rule
    assert all(part in rule for part in ("float = true", "no_initial_focus = true", 'size = "420 560"',
                                         '"1.0 override 1.0 override"'))  # opaque even without focus
    assert command[-1].endswith("http://jarvis.localhost:8765/reader#token=t")  # Chrome's --app=… or xdg-open


def test_without_the_web_ui_the_reader_says_unavailable(monkeypatch):
    def not_running():
        raise ConnectionError("Jarvis is not running")
    monkeypatch.setattr(web, "reader_url", not_running)
    assert reader.open_window() == "The reader is unavailable: Jarvis's web UI isn't running."


def test_the_reader_page_alone_may_use_style_attributes():
    """KaTeX places formulas with style attributes (D214): only /reader allows them; scripts stay locked everywhere."""
    async def check(base):
        async with session() as s:
            heads = {}
            for path in ("/", "/reader"):
                async with s.get(f"{base}{path}") as r:
                    heads[path] = (r.status, r.headers.get("Content-Security-Policy"))
            return heads

    heads = run_with_web(check)
    assert "style-src 'self';" in heads["/"][1] and "unsafe-inline" not in heads["/"][1]
    assert "style-src 'self' 'unsafe-inline'" in heads["/reader"][1] and "script-src 'self';" in heads["/reader"][1]
    assert heads["/reader"][0] == 200


def test_the_reader_scrolls_without_a_scrollbar():
    """The owner (12-03): "I don't need a scroll bar. My touchpad and mouse are enough to scroll." The answer's page
    still scrolls (overflow-y: auto) but draws no bar (scrollbar-width: none, Chrome 121+)."""
    from pathlib import Path
    vue = (Path(__file__).parent.parent / "ui" / "web" / "src" / "Reader.vue").read_text(encoding="utf-8")
    page = next(line for line in vue.splitlines() if line.startswith(".page {"))
    assert "overflow-y: auto" in page and "scrollbar-width: none" in page


def test_the_answers_command_needs_the_login():
    async def check(base):
        async with session() as s:
            async with s.post(f"{base}/api/answers", json={}, headers={"X-Jarvis": "1"}) as r:
                return r.status

    assert run_with_web(check) == 401


@pytest.mark.parametrize("style", ["web", "quickshell"])
def test_a_full_answer_opens_the_reader_ui_reader_picks(monkeypatch, style):
    """The watcher opens the reader for a full worked answer (reader=True), not for other long texts. ui.reader
    (D229): "web" opens the Chrome window (D214); "quickshell" publishes reader_show (Reader.qml shows itself) and
    opens no window."""
    from jarvis.core import config
    from jarvis.core.events import Bus

    config.set_value("ui.reader", style)
    opened, shown = [], []

    async def scenario():
        bus = Bus()
        seen = bus.subscribe()
        task = asyncio.create_task(reader.watch(bus))
        await asyncio.sleep(0)
        bus.publish("answer", text="a weekly summary")  # care.py, proactive.py …: Chat page only
        bus.publish("answer", text="## Working", file="x.md", reader=True)
        for _ in range(50):
            while not seen.empty():
                event = seen.get_nowait()["event"]
                shown.extend([event] if event == "reader_show" else [])
            if opened or shown:
                break
            await asyncio.sleep(0.01)
        task.cancel()

    monkeypatch.setattr(reader, "open_window", lambda: opened.append(time.time()) or "opened")
    monkeypatch.setattr(reader, "start_following", lambda: None)
    asyncio.run(scenario())
    assert (len(opened), len(shown)) == ((1, 0) if style == "web" else (0, 1))


def test_the_reader_key_toggles_the_quickshell_reader_and_an_answer_only_opens(monkeypatch):
    """D236 (the owner, 12-05: "like Super+Z, one click starts and the other stops"): the reader key sends
    reader_show with toggle (Reader.qml closes itself when it is open); a new answer or `ctl reader` never closes."""
    from jarvis.core import config
    from jarvis.core.events import Bus
    from jarvis.ipc.commands import Commands

    config.set_value("ui.reader", "quickshell")
    bus = Bus()
    seen = bus.subscribe()
    commands = SimpleNamespace(conv=SimpleNamespace(bus=bus))
    asyncio.run(Commands.cmd_reader(commands, {"toggle": True}, "cli"))
    asyncio.run(Commands.cmd_reader(commands, {}, "cli"))
    sent = [seen.get_nowait() for _ in range(seen.qsize())]
    assert [(e["event"], e["toggle"]) for e in sent] == [("reader_show", True), ("reader_show", False)]
    shell = Path(__file__).parent.parent / "ui" / "quickshell"
    qml = (shell / "Reader.qml").read_text()
    assert "function onReaderShow(toggle) { if (toggle && reader.open) reader.hide(); else reader.show(toggle) }" in qml
    assert "readerShow(!!e.toggle)" in (shell / "JarvisLink.qml").read_text()


def test_the_quickshell_reader_opens_again_where_you_left_it():
    """F468 (the owner, 12-18): closing the Quickshell reader and opening it again always showed the top of the newest
    answer. The reader key now opens the same answer scrolled where it was; a new answer or "show the answer" keeps
    your place only when the newest is the answer you were reading. When newer answers came meanwhile (the answer's
    file is no longer the one asked for), the newest shows from the top."""
    qml = (Path(__file__).parent.parent / "ui" / "quickshell" / "Reader.qml").read_text(encoding="utf-8")
    show = qml.split("function show(toggle) {")[1].split("function hide()")[0]
    assert "if (wasOpen || !page.name) load(0)" in show  # the first page, or already open: the newest, from the top
    assert "else if (toggle) load(index, true, null, page.name)" in show  # the key: the same answer, same scroll
    assert "else load(0, index === 0, null, page.name)" in show  # a new answer: your place only on the same one
    load = qml.split("function load(at, keep, then, was) {")[1].split("function show(")[0]
    assert "var moved = !!was && result.name !== was" in load
    assert "if (moved && result.index !== 0) { load(0); return }" in load
    assert "if (!keep || moved) flick.jump(0)" in load
    # nothing resets the scroll on closing: the Flickable keeps its place while the reader is hidden
    hide = qml.split("function hide() {")[1].split("Connections {")[0]
    assert "jump(" not in hide and "contentY" not in hide


def test_the_reader_key_closes_an_open_web_reader_and_opens_a_closed_one(monkeypatch):
    """D236 for ui.reader = web: the key closes the open Chrome reader window; with none open it opens one."""
    from jarvis.core import config
    from jarvis.core.events import Bus

    config.set_value("ui.reader", "web")
    windows, closed, opened = [SimpleNamespace(selector="address:0x1")], [], []
    monkeypatch.setattr(reader, "_reader_window", lambda: windows[0] if windows else None)
    monkeypatch.setattr(hyprland, "close", lambda window: closed.append(window) or windows.clear())
    monkeypatch.setattr(reader, "open_window", lambda: opened.append(1) or "opened")
    monkeypatch.setattr(reader, "start_following", lambda: None)
    assert asyncio.run(reader.show(Bus(), toggle=True)) == "The reader is closed."
    assert asyncio.run(reader.show(Bus(), toggle=True)) == "opened"  # nothing open now: the key opens it
    assert asyncio.run(reader.show(Bus())) == "opened"  # an answer never closes it
    assert (len(closed), len(opened)) == (1, 2)


def test_with_sonnet_paused_haiku_writes_the_full_answer_itself():
    """F262 (12-01): "How to calculate a discriminator loss in GAN?" got a spoken answer only. Sonnet was paused
    (brain.sonnet = false), Haiku was told to escalate, escalation wasn't possible, and only Sonnet's prompt asked
    for the full answer, so the reader never opened."""
    from jarvis.brain.claude.prompts import FULL_MARK, system_prompt
    from jarvis.core import config
    config.set_value("brain.question_model", "haiku")
    paused = system_prompt(False)
    assert FULL_MARK in paused and "escalate tool" not in paused and "answer it yourself" in paused
    config.set_value("brain.question_model", "sonnet")
    normal = system_prompt(False)
    assert "escalate tool" in normal and FULL_MARK not in normal  # Sonnet writes it then
    assert FULL_MARK in system_prompt(True)


def test_every_study_question_gets_the_full_answer_and_a_reminder():
    """F263 (12-01 12:05): "Explain the concept of current question on my screen … concept only" was answered in
    speech alone; the prompt said "if a full worked answer helps", so Haiku skipped it. It is now required for study
    questions, with the depth asked for, and the words themselves bring a per-turn reminder."""
    from jarvis.brain import orchestrator
    from jarvis.brain.claude.prompts import FULL_ANSWER
    assert "Never skip it for a study question" in FULL_ANSWER and "worked example" in FULL_ANSWER
    assert "concept, not the solution" in FULL_ANSWER
    for said in ("Explain the concept of current question on my screen. Just tell me the concept only",
                 "How the variance of pixels in generated image and real image matters?",
                 "How to calculate a discrimination loss in GAN?", "what is the difference between SGD and Adam"):
        assert orchestrator.is_study(said), said
    for said in ("open whatsapp", "what time is it", "turn up the volume", "play some music"):
        assert not orchestrator.is_study(said), said



# ---------- D216: beside the hover bot, moved and resized with the pointer ----------

SCREEN = (0, 0, 1280, 800)  # the owner's laptop in layout points (2880 x 1800 at scale 2.25)


def test_the_reader_opens_beside_the_bot_on_the_side_with_room():
    """The owner: "where the hover bot is, the panel should open … just like the bubble"."""
    assert reader.placement(SCREEN, (0, 0, 144, 114), (420, 560)) == (156, 48, 420, 560)  # top-left bot: to its right
    assert reader.placement(SCREEN, (1100, 650, 144, 114), (420, 560)) == (668, 228, 420, 560)  # bottom-right: left
    assert reader.placement(SCREEN, None, (420, 560)) == (848, 48, 420, 560)  # no bot: on the right
    assert reader.placement(SCREEN, (0, 0, 144, 114), (2000, 2000)) == (12, 48, 1256, 740)  # never off the screen


def test_a_new_reader_is_placed_beside_the_bot_with_the_size_you_picked(monkeypatch):
    import json
    paths.write_text_atomic(paths.folder("data") / "reader.json", json.dumps({"w": 300, "h": 200}))
    answers = {"clients": [], "cursorpos": {"x": 0, "y": 0},
               "monitors": [{"name": "eDP-2", "x": 0, "y": 0, "width": 2880, "height": 1800, "scale": 2.25,
                             "focused": True}],
               "layers": {"eDP-2": {"levels": {"3": [{"namespace": "jarvis-overlay", "x": 1100, "y": 650,
                                                      "w": 144, "h": 114}]}}}}
    steps = []
    monkeypatch.setattr(hyprland, "ask", answers.__getitem__)
    monkeypatch.setattr(hyprland, "SEND", lambda command: steps.append(command) or "ok")
    monkeypatch.setattr(reader, "LAUNCH", steps.append)
    monkeypatch.setattr(web, "reader_url", lambda: "http://jarvis.localhost:8765/reader#token=t")
    assert reader.open_window() == "The reader is opening beside the hover bot."
    assert 'size = "300 200"' in steps[0] and 'move = "788 588"' in steps[0]  # kept on the screen


def test_the_grip_resizes_with_the_pointer_and_the_size_is_remembered(monkeypatch):
    """The page's corner grip starts a resize; Jarvis sizes the window with the pointer until the release."""
    window = hyprland.Window("0x1", reader.CLASS + "-Default", "Answers", "1", True, 0, False, 0, (156, 48, 420, 560))
    pointer = iter([(500, 300), (300, 100), (420, 400), (420, 400)])  # where it began, shrink past the smallest, grow
    placed = []
    monkeypatch.setattr(reader, "_reader_window", lambda: window)
    monkeypatch.setattr(reader, "_cursor", lambda: next(pointer))
    monkeypatch.setattr(reader, "DRAG_HZ", 1000)

    def place(win, kind, box):
        placed.append((kind, box))
        if len(placed) == 2:
            reader.end_resize()  # the page: the button was let go
    monkeypatch.setattr(reader, "place_window", place)
    assert asyncio.run(reader.resize()) == "ok"
    assert placed == [("size", (156, 48, 260, 360)), ("size", (156, 48, 340, 660))]
    assert reader.saved_size() == (340, 660)  # opened at this size next time


def test_the_reader_moves_with_the_bot_and_only_with_the_bot(monkeypatch):
    """D217 (the owner): "I can move the hover part and the panel should follow … the movement can be done by only
    hoverbot". A resize (the window's size changing, the bot still) never moves it."""
    window = hyprland.Window("0x1", reader.CLASS + "-Default", "Answers", "1", True, 0, False, 0, (156, 48, 420, 560))
    bots = iter([(0, 0, 144, 114), (0, 0, 144, 114), (1100, 650, 144, 114), (1100, 650, 144, 114)])
    moved = []
    monkeypatch.setattr(reader, "_screen_and_bot", lambda: (SCREEN, next(bots)))
    monkeypatch.setattr(reader, "FOLLOW_HZ", 1000)

    def look():
        if len(moved) >= 1:  # after the move the reader is closed: the loop ends GONE_S later
            return None
        return window
    monkeypatch.setattr(reader, "_reader_window", look)
    monkeypatch.setattr(reader, "GONE_S", 0.0)
    monkeypatch.setattr(reader, "place_window", lambda win, kind, box: moved.append((kind, box)))
    reader.follow()
    assert moved == [("move", (668, 228, 420, 560))]  # once, when the bot went to the bottom-right


def test_the_reader_follows_fast_while_the_bot_moves_and_slowly_otherwise(monkeypatch):
    """F283 (the owner, 12-02): the bot moved smoothly (120 Hz) and the reader in steps: it was placed ~28 times a
    second. While the bot moves the follow loop runs at MOVE_HZ, more than the screen draws; once it has been still
    for SETTLE_S it goes back to FOLLOW_HZ, so a still bot costs next to nothing."""
    window = hyprland.Window("0x1", reader.CLASS + "-Default", "Answers", "1", True, 0, False, 0, (156, 48, 420, 560))
    clock, pauses = {"now": 100.0}, []

    def sleep(seconds):
        """Time passes; after the bot has been still long enough the reader is closed."""
        pauses.append(seconds)
        clock["now"] += seconds
    monkeypatch.setattr(reader.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(reader.time, "sleep", sleep)
    monkeypatch.setattr(reader, "place_window", lambda win, kind, box: None)
    monkeypatch.setattr(reader, "_reader_window", lambda: window if clock["now"] < 103 else None)
    # the bot is dragged from 101.0 to 101.5, and stands still before and after
    monkeypatch.setattr(reader, "_screen_and_bot", lambda: (
        SCREEN, (int(100 * (min(max(clock["now"], 101.0), 101.5) - 101.0) * 2), 0, 96, 76)))
    reader.follow()
    assert reader.MOVE_HZ >= 240 and reader.FOLLOW_HZ <= 60
    slow, fast = 1 / reader.FOLLOW_HZ, 1 / reader.MOVE_HZ
    assert pauses[0] == slow and pauses[-1] == slow  # still: before the drag and after it
    assert 0.5 * reader.MOVE_HZ <= pauses.count(fast) <= (0.5 + 2 * reader.SETTLE_S) * reader.MOVE_HZ


def test_only_one_follow_thread_runs_and_it_never_holds_up_a_stop(monkeypatch):
    """F283: the loop has its own daemon thread, so a busy event loop can't make the reader stutter, and Jarvis's stop
    never waits for it."""
    import threading

    running, go = [], threading.Event()

    def follow():
        """A follow loop that runs until the test ends."""
        running.append(threading.current_thread())
        go.wait(5)
    monkeypatch.setattr(reader, "follow", follow)
    monkeypatch.setitem(reader.FOLLOW, "thread", None)
    reader.start_following()
    reader.start_following()
    time.sleep(0.05)
    go.set()
    assert len(running) == 1 and running[0].daemon


def test_over_a_fullscreen_window_the_reader_takes_focus_when_the_pointer_moves_onto_it(monkeypatch):
    """F295 (the owner, 12-03): over the fullscreen course page the reader showed a scroll a second late, in one
    jump, because Hyprland doesn't redraw a floating window over a fullscreen one without focus. The pointer moving
    onto it gives it focus (what follow_mouse does for other windows), once per entry; never when nothing is
    fullscreen, when it has the focus already, or when the fullscreen window is on another workspace."""
    window = hyprland.Window("0x1", reader.CLASS + "-Default", "Answers", "1", True, 0, False, 1, (800, 100, 360, 500))
    focused, pointer, active = [], {"at": (100, 100)}, {"address": "0x9", "fullscreen": 2, "workspace": {"name": "1"}}
    monkeypatch.setattr(reader, "_cursor", lambda: pointer["at"])
    monkeypatch.setattr(hyprland, "ask", lambda what: active)
    monkeypatch.setattr(hyprland, "focus", lambda win: focused.append(win.address))

    inside = reader.hover_focus(window, False)  # the pointer on the course page
    assert (inside, focused) == (False, [])
    pointer["at"] = (900, 300)  # it moves onto the reader: focused once
    inside = reader.hover_focus(window, inside)
    inside = reader.hover_focus(window, inside)  # resting there (you clicked the page and typed): left alone
    assert (inside, focused) == (True, ["0x1"])
    pointer["at"] = (100, 100)
    inside = reader.hover_focus(window, inside)
    pointer["at"] = (900, 300)  # out and back in: focused again
    assert reader.hover_focus(window, inside) and focused == ["0x1", "0x1"]

    focused.clear()
    for case in ({"fullscreen": 0, "workspace": {"name": "1"}}, {"fullscreen": 2, "workspace": {"name": "3"}}):
        active.clear()
        active.update(case)  # nothing fullscreen (follow_mouse does it), or fullscreen elsewhere
        assert reader.hover_focus(window, False) and focused == []
    active.update({"fullscreen": 2, "workspace": {"name": "1"}})
    already = hyprland.Window("0x1", reader.CLASS, "Answers", "1", True, 0, False, 0, (800, 100, 360, 500))
    assert reader.hover_focus(already, False) and focused == []  # it has the focus already

    def gone(what):
        """Hyprland left (or the window closed between two looks)."""
        raise hyprland.tools.Unavailable("Hyprland isn't reachable")
    monkeypatch.setattr(reader, "_cursor", lambda: gone("cursorpos"))
    assert reader.hover_focus(window, True) is True  # nothing changes, nothing raises


def test_resizing_a_closed_reader_says_so(monkeypatch):
    monkeypatch.setattr(reader, "_reader_window", lambda: None)
    monkeypatch.setattr(reader, "_cursor", lambda: (0, 0))
    assert asyncio.run(reader.resize()) == "The reader isn't open."


def test_an_answer_written_only_for_the_screen_still_gets_a_spoken_line():
    """F265 (12-01 12:21-12:41): three answers in a row were only "The full answer is on your screen."; the owner
    never heard which option was right. The prompt asks for the spoken part first; the gist is the safety net."""
    from jarvis.brain.claude.prompts import FULL_ANSWER
    from jarvis.services.brain_turn import gist
    assert "never with the mark" in FULL_ANSWER and "which option is right" in FULL_ANSWER
    full = ("## The concept: latent space\n\nA **latent space** is a compressed space, $z \\in \\mathbb{R}^{100}$.\n\n"
            "## Summary\n\nOption C is right: latent dimensions are learned control knobs. The rest are wrong. "
            "A third sentence.")
    assert gist(full) == "Option C is right: latent dimensions are learned control knobs. The rest are wrong."
    assert gist("**Answer:** $x = 2$, since the slope is zero.\n\n## Why\n\nBecause.") == \
        "Answer: x = 2, since the slope is zero."
    assert gist("## Idea\n\nA latent space is compressed, $z \\in \\mathbb{R}$.") == \
        "A latent space is compressed, z R."
    assert gist("```python\nprint(1)\n```") == ""


def test_the_reader_is_told_to_show_the_whole_question_and_the_owner_s_marks():
    """F279 (12-02): the reader described the code in prose, left the options out and never said what was marked."""
    from jarvis.brain.claude.prompts import FULL_ANSWER

    for part in ("## Question", "word for word", "code block", "## Options", "marked", "can't read"):
        assert part in FULL_ANSWER, part


# ---------- tables in a narrow reader (F281), by the page's real renderer ----------

def rendered(markdown: str) -> str:
    """The reader's HTML for this Markdown (ui/web/src/answer.js, run by Node)."""
    import json
    import shutil
    import subprocess
    from pathlib import Path

    web = Path(__file__).resolve().parents[1] / "ui" / "web"
    node = shutil.which("node")
    if not node or not (web / "node_modules" / "markdown-it").exists():
        pytest.skip("needs Node.js and the web UI's packages")
    script = ("import('./src/answer.js').then((m) => process.stdout.write(m.render(JSON.parse(process.argv[1]))))")
    return subprocess.run([node, "-e", script, json.dumps(markdown)], cwd=web, capture_output=True, text=True,
                          timeout=30, check=True).stdout


def test_every_cell_of_a_table_knows_its_column():
    """F281 (12-02 14:50): "Letter" was broken into "Lett / er". A narrow reader shows a table of three columns or
    more as one block per row, so each cell carries its column's name; two columns stay a table."""
    html = rendered("| Option | Text | Verdict |\n|---|---|---|\n| A | Matched | **Right** |\n")
    assert '<table class="many">' in html
    assert '<td data-label="Option">A</td>' in html and 'data-label="Verdict"><strong>Right</strong>' in html
    small = rendered("| Letter | Option |\n|---|---|\n| A | Saving |\n")
    assert '<table class="many">' not in small and '<td data-label="Letter">A</td>' in small


def test_a_column_s_name_can_never_become_html():
    """The name goes into an attribute: quotes and tags are escaped, and a formula in it is left out (its markers would
    be replaced by HTML inside the attribute)."""
    html = rendered('| "><img src=x> | $x^2$ | **Why** |\n|---|---|---|\n| a | b | c |\n')
    assert "<img" not in html and 'data-label="&quot;&gt;&lt;img src=x&gt;"' in html
    assert 'data-label=""' in html and 'data-label="Why"' in html
    assert "katex" in html  # the heading itself still shows its formula


# ---------- the Quickshell reader (D229, trial) ----------

# MathJax's answer for "x" (trimmed): baseline at y = 0, a space drawn as an empty path, coloured currentColor
MATHJAX_X = ('<svg style="vertical-align: -0.025ex;" xmlns="http://www.w3.org/2000/svg" width="1.294ex" '
             'height="1.025ex" role="img" focusable="false" viewBox="0 -442 572 453"><g stroke="currentColor" '
             'fill="currentColor"><path data-c="20" d="" transform="translate(500,0)"></path>'
             '<path d="M52 289Q59 331 106 386Z"></path></g></svg>')


def joined(blocks: list[dict]) -> str:
    """The Quickshell reader's blocks (reader_qt.to_html) as one HTML string, for tests that read the whole page."""
    return "".join(block["html"] for block in blocks)


def test_formulas_come_out_of_prose_but_never_out_of_code_or_money():
    """Like answer.js: $…$, $$…$$, \\(…\\), \\[…\\] are formulas; `$x$` in code and "$5 and $10" are not."""
    from jarvis.ipc import reader_qt
    text, formulas = reader_qt.take_formulas("Take $x^2$ and \\(y\\).\n\n$$a=b$$\n\n`$z$` costs $5 and $10.")
    assert formulas == [("a=b", True), ("y", False), ("x^2", False)]  # the forms in answer.js's order
    assert "`$z$`" in text and "$5 and $10" in text


def test_the_qt_page_shows_html_as_text_and_centres_display_formulas():
    """Raw HTML in an answer is shown as text (markdown-it-py, html off); a display formula, even in the middle of a
    paragraph, becomes its own centred paragraph; inline ones stay in the line; tables get Qt's cell attributes."""
    from jarvis.ipc import reader_qt

    def draw(formulas):
        """Each formula as a visible tag, so the test can see where it landed."""
        return [f"[{'D' if display else 'i'}:{tex}]" for tex, display in formulas]
    page = joined(reader_qt.to_html("The product:\n$$P = \\prod p$$\nso $x$ wins. <script>alert(1)</script>\n\n"
                                    "| a | b |\n|---|---|\n| 1 | 2 |", draw))
    assert '<p>The product:</p><p align="center">[D:P = \\prod p]</p><p>so [i:x] wins.' in page
    assert "<script>" not in page and "&lt;script&gt;" in page
    assert '<table width="100%" border="1" cellspacing="0" cellpadding="7">' in page


def test_a_formula_picture_sits_on_the_text_s_baseline_by_qt_s_rule():
    """Qt draws an align="middle" picture centred in its line, adding (h + x-height/2) / 2 above the baseline; padded
    to be the tallest thing on the line, the formula's baseline lands on the text's (its x-height MATH_SCALE of the
    text's, like the web reader's KaTeX). Coloured with the ink, drawn 3x
    larger than shown (sharp on a 2.25x screen), and a space's empty path is dropped (Qt logged it as invalid)."""
    import re as regex

    from jarvis.ipc import reader_qt
    ex, ascent = 8.0, 14.4
    svg, w, h = reader_qt.fit(MATHJAX_X, ex, "#e8ecef", ascent)
    assert h >= 2 * ascent - ex / 2 - 0.01  # the tallest thing on any line of text
    assert round(w, 1) == round(1.294 * ex * reader_qt.MATH_SCALE, 1)  # maths a little smaller than the text
    _, y, _, vh = (float(v) for v in regex.search(r'viewBox="([^"]+)"', svg).group(1).split())
    below = (y + vh) / vh * h  # px from the formula's baseline (y = 0) down to the picture's bottom
    assert abs(below - (h - ex / 2) / 2) < 0.05  # where Qt puts the text's baseline in a middle picture
    assert f'width="{w * 3:.1f}"' in svg and "#e8ecef" in svg and "currentColor" not in svg and 'd=""' not in svg


def test_formula_pictures_are_made_once_and_shown_as_latex_when_mathjax_is_unavailable(monkeypatch):
    """One MathJax run makes an answer's new formulas; the next time they come from ~/.jarvis/cache/formulas. Without
    Node or MathJax a formula is shown as its LaTeX in code style (never a guess), and the reader still opens."""
    from jarvis.ipc import reader_qt
    runs = []

    def mathjax(formulas):
        """A stand-in for the Node run: every formula drawn as the "x" picture."""
        runs.append(len(formulas))
        return [{"svg": MATHJAX_X} for _ in formulas]
    monkeypatch.setattr(reader_qt, "_mathjax", mathjax)
    first = joined(reader_qt.page({"text": "Since $x$ and $$y$$"}, 8.2, "#e8ecef", 300, 14.5))
    again = joined(reader_qt.page({"text": "Since $x$ and $$y$$"}, 8.2, "#e8ecef", 300, 14.5))
    assert runs == [2] and first == again and first.count('align="middle"') == 2
    assert "/cache/formulas/" in first and str(paths.home()) in first  # Jarvis's own files, never anything else

    def broken(formulas):
        """Node is missing."""
        raise OSError("Node or the formula script is missing")
    monkeypatch.setattr(reader_qt, "_mathjax", broken)
    assert "<code>z^2 &lt; 1</code>" in joined(reader_qt.page({"text": "Then $z^2 < 1$."}, 8.2, "#e8ecef", 300, 14.5))


def test_the_quickshell_reader_pages_through_answers_and_keeps_its_size(monkeypatch):
    """reader_page gives one answer (0 = newest, clamped) with its blocks and the saved size; reader_size saves the
    size, never below 260 x 180. An empty answers folder gives count 0."""
    from jarvis.ipc import reader_qt
    monkeypatch.setattr(reader_qt, "page",
                        lambda answer, ex, ink, width, ascent, char: [{"kind": "text",
                                                                       "html": f"<p>{answer['text']}</p>"}])
    commands = reader.ReaderCommands()
    empty = asyncio.run(commands.cmd_reader_page({}, "test"))
    assert empty["count"] == 0
    save("20261201-090000", "first question", "Old answer", time.time() - 100)
    save("20261202-090000", "second question", "New answer", time.time())
    newest = asyncio.run(commands.cmd_reader_page({"index": 0, "ex": 8, "ascent": 14}, "test"))
    older = asyncio.run(commands.cmd_reader_page({"index": 9}, "test"))  # past the end: the oldest
    assert (newest["count"], newest["request"]) == (2, "second question")
    assert newest["blocks"] == [{"kind": "text", "html": "<p>New answer</p>"}]
    assert (older["index"], older["request"]) == (1, "first question")
    assert asyncio.run(commands.cmd_reader_size({"w": 100, "h": 700}, "test")) == "ok"
    assert reader.saved_size() == (260, 700)
    assert asyncio.run(commands.cmd_reader_page({}, "test"))["size"] == [260, 700]


def test_the_qt_page_sizes_its_headings_and_stacks_a_table_too_wide_for_the_reader():
    """The owner (12-03, "fix the responsiveness"): Qt ignored the style sheet's size on <h2> (a giant "Intuition"),
    so headings are classed paragraphs Reader.qml sizes; a table whose words don't fit the reader is one block per row,
    like the web reader's narrow tables (F281): the first cell as the row's title and each other cell beside its
    column's name (F298: a name and a value on lines of their own made the table four times as tall). A width not
    known yet (0 or below: a reader not laid out) gives a real table, never a stacked one (F298)."""
    from jarvis.ipc import reader_qt
    text = ("## Intuition\n\n| Option | Text | Verdict | Why |\n|---|---|---|---|\n"
            "| A | one | Wrong | why not |\n| B | two | Right | |")
    narrow = joined(reader_qt.to_html(text, lambda formulas: [], 180, 7.0))
    wide = joined(reader_qt.to_html(text, lambda formulas: [], 330, 7.0))
    assert '<p class="h2">Intuition</p>' in narrow and "<h2>" not in narrow
    assert 'border="1"' not in narrow and narrow.count('<p class="rowtitle">') == 2
    assert '<p class="rowtitle">B</p>' in narrow and ">Option<" not in narrow  # the first cell is the title
    assert '<td class="label" width="34%">Verdict</td><td class="cell">Right</td>' in narrow
    assert ">Why</td><td class=\"cell\"></td>" not in narrow  # an empty cell is left out
    assert '<table width="100%" border="1"' in wide  # room enough: a real table
    for unknown in (0, -40):
        assert '<table width="100%" border="1"' in joined(reader_qt.to_html(text, lambda formulas: [], unknown))


def test_a_table_of_short_words_stays_a_table_in_a_narrow_reader():
    """F299 (the owner, 12-04, two screenshots of one BLEU answer): at 331 px of text a 4-column table of short words
    came one block per row with half the reader empty, while a wider reader showed it as a table. The old rule wanted
    120 px a column whatever was in it; now a table is measured by its words: column names may wrap at their spaces,
    a column of sentences needs about COMFORT_CHARS a line, a word never breaks."""
    from jarvis.ipc import reader_qt
    bleu = ("| Word | In candidate | In reference | Clipped count |\n|---|---|---|---|\n"
            "| the | 2 | 2 | 2 |\n| cat | 1 | 1 | 1 |\n| mat | 1 | 1 | 1 |")
    prose = ("| Step | What it does | Why it matters | Example |\n|---|---|---|---|\n"
             "| Clip | Limits each word's count to the most times it is in a reference | Stops a candidate from "
             "gaming precision by repeating words | the the the |")
    for width in (331, 562):  # the owner's two readers: both a real table now
        assert '<table width="100%" border="1"' in joined(reader_qt.to_html(bleu, lambda formulas: [], width, 7.0))
    assert 'border="1"' not in joined(reader_qt.to_html(bleu, lambda formulas: [], 237, 7.0))  # the smallest reader
    assert 'border="1"' not in joined(reader_qt.to_html(prose, lambda formulas: [], 331, 7.0))  # sentences: stacked
    assert 'border="1"' in joined(reader_qt.to_html(prose, lambda formulas: [], 562, 7.0))
    # a formula's picture is measured by its own width: one wider than the reader stacks the table
    wide_formula = '<img src="file:///f.svg" width="400" height="20" align="middle">'
    shown = joined(reader_qt.to_html("| a | b | c |\n|---|---|---|\n| $x$ | 1 | 2 |", lambda formulas: [wide_formula],
                                     331, 7.0))
    assert 'border="1"' not in shown
    from pathlib import Path
    qml = (Path(__file__).parent.parent / "ui" / "quickshell" / "Reader.qml").read_text(encoding="utf-8")
    assert "char: charWidth" in qml and "averageCharacterWidth" not in qml.split("readonly property real charWidth")[1]


def test_the_quickshell_reader_scrolls_naturally_without_a_glide():
    """F296 (the owner, 12-03): the Quickshell reader's touchpad scrolling felt accelerated; it should be "smooth and
    natural". The page moves a fixed number of px per finger px and stops when the fingers stop: no glide after a
    swipe (a fast swipe went further than a slow one of the same length) and no "fingers lifted" timer. The per-frame
    easing that makes it smooth stays."""
    from pathlib import Path
    qml = (Path(__file__).parent.parent / "ui" / "quickshell" / "Reader.qml").read_text(encoding="utf-8")
    assert "glideSpeed" not in qml and "id: lift" not in qml
    assert "flick.wheel(event.pixelDelta.y * reader.touchGain)" in qml  # linear: the same at any speed
    assert "FrameAnimation" in qml  # still eased each frame


def test_a_code_block_is_a_coloured_box_of_its_own():
    """F297 (the owner, 12-03): code in the Quickshell reader wrapped onto the left edge, had no colours, no rounded
    corners and no room inside its box. Qt's rich text can't round or pad a block, so each code block comes apart
    (Reader.qml draws the box), coloured by Pygments per kind of word; code that looks like HTML stays text; an unknown
    language is plain, never guessed; a code block inside a list stays in its text (cutting there cuts the list)."""
    from jarvis.ipc import reader_qt
    blocks = reader_qt.to_html("Before.\n\n```python\ndef f(x):\n    return x + 1  # one\n```\n\nAfter <b>.\n\n"
                               "```nosuchlanguage\nif a < b:\n```", lambda formulas: [])
    assert [block["kind"] for block in blocks] == ["text", "code", "text", "code"]
    code = blocks[1]
    assert code["language"] == "python" and code["html"].startswith("<pre>") and code["html"].endswith("</pre>")
    assert '<span class="k">def</span> <span class="f">f</span>' in code["html"]
    assert '<span class="n">1</span>' in code["html"] and '<span class="c"># one</span>' in code["html"]
    assert "\n    <span" in code["html"]  # the indentation is kept as written
    assert blocks[2]["html"] == "<p>After &lt;b&gt;.</p>"
    assert blocks[3]["html"] == "<pre>if a &lt; b:</pre>"  # unknown language: plain, still escaped
    nested = reader_qt.to_html("1. Run:\n\n   ```bash\n   ls\n   ```\n\n2. Done.", lambda formulas: [])
    assert [block["kind"] for block in nested] == ["text"] and "<pre>" in nested[0]["html"]
    assert nested[0]["html"].count("<li>") == 2  # the list is still whole
