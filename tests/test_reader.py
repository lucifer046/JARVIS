"""The answer reader (D214): the saved answers it lists, opening and docking its window, and its page's headers."""

import asyncio
import os
import time

from jarvis.core import paths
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
    assert found[0] == {"at": 2000, "request": "solve question 3", "text": "**Answer:** $x = 2$"}
    assert found[1]["text"].endswith("\\mathbb{E}[f(X)]$$")  # the LaTeX is kept exactly
    assert len(reader.answers(1)) == 1


def test_an_open_reader_is_left_alone(monkeypatch):
    """A second answer shows in the window already open (it loads it over /ws): no new window, no rule."""
    sent = []
    monkeypatch.setattr(reader.hyprland, "ask", lambda what: [{"class": reader.CLASS + "-Profile_1"}])
    monkeypatch.setattr(reader.hyprland, "SEND", sent.append)
    monkeypatch.setattr(reader, "LAUNCH", lambda args: sent.append(args))
    assert reader.open_window().startswith("The reader is open")
    assert sent == []


def test_without_the_bot_a_new_reader_opens_on_the_right(monkeypatch):
    """The window rule goes to Hyprland first (floating, on the right, no focus), then Chrome opens the page."""
    steps = []
    monkeypatch.setattr(reader.hyprland, "ask", lambda what: [{"class": "chrome-jarvis.localhost__-Profile_1"}])
    monkeypatch.setattr(reader.hyprland, "SEND", lambda command: steps.append(command) or "ok")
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


def test_the_answers_command_needs_the_login():
    async def check(base):
        async with session() as s:
            async with s.post(f"{base}/api/answers", json={}, headers={"X-Jarvis": "1"}) as r:
                return r.status

    assert run_with_web(check) == 401


def test_a_full_answer_opens_the_reader(monkeypatch):
    """The watcher opens the window for a full worked answer (reader=True), not for other long texts."""
    from jarvis.core.events import Bus

    opened = []

    async def scenario():
        bus = Bus()
        task = asyncio.create_task(reader.watch(bus))
        await asyncio.sleep(0)
        bus.publish("answer", text="a weekly summary")  # care.py, proactive.py …: Chat page only
        bus.publish("answer", text="## Working", file="x.md", reader=True)
        for _ in range(50):
            if opened:
                break
            await asyncio.sleep(0.01)
        task.cancel()

    monkeypatch.setattr(reader, "open_window", lambda: opened.append(time.time()) or "opened")
    asyncio.run(scenario())
    assert len(opened) == 1


def test_with_sonnet_paused_haiku_writes_the_full_answer_itself():
    """F262 (12-01): "How to calculate a discriminator loss in GAN?" got a spoken answer only. Sonnet was paused
    (brain.sonnet = false), Haiku was told to escalate, escalation wasn't possible, and only Sonnet's prompt asked
    for the full answer, so the reader never opened."""
    from jarvis.brain.claude.prompts import FULL_MARK, system_prompt
    from jarvis.core import config
    config.set_value("brain.sonnet", False)
    paused = system_prompt(False)
    assert FULL_MARK in paused and "escalate tool" not in paused and "answer it yourself" in paused
    config.set_value("brain.sonnet", True)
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
    monkeypatch.setattr(reader.hyprland, "ask", answers.__getitem__)
    monkeypatch.setattr(reader.hyprland, "SEND", lambda command: steps.append(command) or "ok")
    monkeypatch.setattr(reader, "LAUNCH", steps.append)
    monkeypatch.setattr(web, "reader_url", lambda: "http://jarvis.localhost:8765/reader#token=t")
    assert reader.open_window() == "The reader is opening beside the hover bot."
    assert 'size = "300 200"' in steps[0] and 'move = "788 588"' in steps[0]  # kept on the screen


def test_the_grip_resizes_with_the_pointer_and_the_size_is_remembered(monkeypatch):
    """The page's corner grip starts a resize; Jarvis sizes the window with the pointer until the release."""
    from jarvis.hands import hyprland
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
    from jarvis.hands import hyprland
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
    asyncio.run(reader.follow())
    assert moved == [("move", (668, 228, 420, 560))]  # once, when the bot went to the bottom-right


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
