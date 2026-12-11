"""Screen understanding, undo rules and presence (v1.11).

No real screen is read: OCR results are built by hand, and clicks are recorded instead of sent.
"""

import asyncio
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from jarvis.actions import builtin, desktop, gate, policy, registry, screen, system  # noqa: F401  (registers them)
from jarvis.actions.gate import Gate
from jarvis.actions.registry import Action
from jarvis.brain.fastpath import control, rules
from jarvis.core import config
from jarvis.hands import hyprland, keymouse, media, tools
from jarvis.hands import screen as hands_screen

TSV_HEAD = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"


def tsv(*rows) -> str:
    """Tesseract TSV from (text, conf, left, top, width, height, line) rows (image pixels)."""
    body = "".join(f"5\t1\t1\t1\t{line}\t{n}\t{x}\t{y}\t{w}\t{h}\t{conf}\t{text}\n"
                   for n, (text, conf, x, y, w, h, line) in enumerate(rows))
    return TSV_HEAD + body


WINDOW = tsv(("Save", 95, 100, 100, 80, 30, 1), ("Saved", 95, 300, 100, 90, 30, 1),
             ("Send", 90, 100, 400, 80, 30, 2), ("message", 40, 200, 400, 120, 30, 2),
             ("Save", 92, 100, 700, 80, 30, 3), ("as", 92, 200, 700, 30, 30, 3), ("copy", 92, 250, 700, 70, 30, 3))


@pytest.fixture
def fake_screen(monkeypatch):
    """read_window() returns WINDOW at screen corner (10, 20); clicks are recorded."""
    clicks = []
    monkeypatch.setattr(hands_screen, "read_window",
                        lambda paragraphs=False: (hands_screen.parse_tsv(WINDOW, 10, 20), "Notes"))
    monkeypatch.setattr(keymouse, "click", lambda button, x, y, double=False: clicks.append((button, x, y, double)))
    return clicks


def run(coroutine):
    """Run one coroutine to the end."""
    return asyncio.run(coroutine)


# ---------- reading ----------

def test_tsv_to_screen_points_and_confidence():
    words = hands_screen.parse_tsv(WINDOW, 10, 20)
    assert "message" not in [w.text for w in words]  # confidence 40 < 50: a guess, dropped
    save = words[0]
    assert (save.x, save.y, save.w) == (60, 70, 40)  # image pixels / SCALE (2) + the window's corner


def test_lines_in_reading_order():
    assert hands_screen.lines(hands_screen.parse_tsv(WINDOW, 0, 0)) == ["Save Saved", "Send", "Save as copy"]


def test_find_whole_phrases_only():
    words = hands_screen.parse_tsv(WINDOW, 0, 0)
    assert len(hands_screen.find(words, "save")) == 2  # "Saved" is not "Save"
    assert hands_screen.find(words, "save as copy") == [(105, 358)]  # x 50-160, y 350 + half of 15
    assert hands_screen.find(words, "as copy save") == []


def test_overlay_words_are_ignored(monkeypatch):
    monkeypatch.setattr(hands_screen, "_overlay_boxes", lambda: [(50, 50, 100, 100)])
    word = hands_screen.parse_tsv(WINDOW, 10, 20)[0]  # centre (80, 85): inside the overlay
    assert hands_screen._on_overlay(word)


def test_every_jarvis_layer_is_left_out_of_the_reading(monkeypatch):
    """F35 (11-20 23:01): "what's on my screen" read Jarvis's own speech bubble ("jarvis-bubble")."""
    from jarvis.hands import hyprland

    def layer(name, x):
        return {"namespace": name, "x": x, "y": 0, "w": 10, "h": 10}

    layers = {"eDP-1": {"levels": {"2": [layer("jarvis-overlay", 0), layer("jarvis-bubble", 100),
                                         layer("jarvis-input", 200), layer("omarchy-bar", 300)]}}}
    monkeypatch.setattr(hyprland, "ask", lambda what: layers if what == "layers" else [])
    # F47 (11-21): jarvis-input is a see-through full-screen layer; counting it dropped every word on screen
    assert [box[0] for box in hands_screen._overlay_boxes()] == [0, 100]


def test_the_full_screen_input_layer_does_not_hide_the_words(monkeypatch):
    """F47 (live, 11-21 10:2x): OCR read 381 words of the Claude window and kept 0, because the full-screen
    jarvis-input layer (0,0 1440x900) made every word look like it was on Jarvis's overlay."""
    from jarvis.hands import hyprland

    layers = {"eDP-2": {"levels": {"3": [{"namespace": "jarvis-input", "x": 0, "y": 0, "w": 1440, "h": 900},
                                         {"namespace": "jarvis-overlay", "x": 1292, "y": 329, "w": 144, "h": 114}]}}}
    monkeypatch.setattr(hyprland, "ask", lambda what: layers if what == "layers" else [])
    word = hands_screen.Word("Send", 90, 600, 800, 40, 20, (1, 1, 1))
    assert not hands_screen._on_overlay(word) and not hands_screen.on_own_layer(620, 810)
    assert hands_screen.on_own_layer(1300, 340)  # the character itself is still never read or clicked


# ---------- clicking by text, through the gate ----------

def test_risky_words_always_ask():
    """Risky words ask at "task"; at "free" (D174) they only count down, except a click that spends money."""
    spec = registry.get("screen.click")
    decide = lambda text, level: policy.classify(Action("screen.click", {"text": text}, "voice"), spec, level)  # noqa: E731
    assert decide("Send", "task").decision == "CONFIRM"
    assert decide("Send", "free").decision == "COUNTDOWN"
    assert decide("Delete forever", "free").decision == "COUNTDOWN"
    assert decide("Pay now", "free").decision == "CONFIRM"  # money asks at every level
    assert decide("Place order", "free").decision == "CONFIRM"
    assert decide("Next", "task").decision == "ALLOW"
    assert decide("Sender info", "task").decision == "ALLOW"  # whole words: "Sender" isn't "Send"


def test_click_one_match(fake_screen):
    outcome = run(Gate().submit(Action("screen.click", {"text": "Saved"}, "voice")))
    assert outcome.status == "done" and fake_screen == [("left", 182, 78, False)]


def test_click_ambiguous_then_ordinal(fake_screen):
    outcome = run(Gate().submit(Action("screen.click", {"text": "save"}, "voice")))
    assert outcome.status == "failed" and "2 times" in outcome.message and fake_screen == []
    run(Gate().submit(Action("screen.click", {"text": "save", "ordinal": -1}, "voice")))  # "the last Save"
    assert fake_screen == [("left", 80, 378, False)]


def test_click_send_asks_with_the_window_name(fake_screen):
    outcome = run(Gate().submit(Action("screen.click", {"text": "Send", "title": "WhatsApp"}, "voice")))
    assert outcome.status == "asked" and outcome.message == 'Click "Send" in WhatsApp?' and fake_screen == []


def test_click_missing_word(fake_screen):
    outcome = run(Gate().submit(Action("screen.click", {"text": "Archive"}, "voice")))
    assert outcome.status == "failed" and "can't see \"Archive\"" in outcome.message and fake_screen == []


def test_describe_and_read(fake_screen):
    assert run(Gate().submit(Action("screen.read", {}, "voice"))).message == "Save Saved Send Save as copy"
    assert run(Gate().submit(Action("screen.describe", {}, "voice"))).message == "That's Notes. It says: Save as copy"


# ---------- rules ----------

@pytest.mark.parametrize("text, kind, args", [
    ("what's on my screen", "screen.describe", {}),
    ("read this to me", "screen.read", {}),
    ("copy the text on the screen", "screen.copy_text", {}),
    ("take a screenshot of this window", "screenshot.take", {"what": "window"}),
    ("screenshot a region", "screenshot.take", {"what": "region"}),
    ("click on the second Save button", "screen.click", {"text": "Save", "ordinal": 2, "button": "left",
                                                          "double": False}),
    ("right click Downloads", "screen.click", {"text": "Downloads", "ordinal": 0, "button": "right",
                                               "double": False}),
    ("double click", "mouse.click", {"button": "left", "double": True}),  # no word: a plain click
])
def test_screen_rules(text, kind, args):
    assert rules.match(text) == (kind, args)  # no Hyprland in tests, so no window is bound


@pytest.mark.parametrize("text", ["click it", "click on this", "click the button"])
def test_click_needs_a_real_target(text):
    assert rules.match(text) is None


def test_speech_speed_and_voice_rules():
    config.set_value("voice.speed", 1.45)
    assert rules.match("speak faster") == ("jarvis.setting", {"key": "voice.speed", "value": 1.5})  # capped
    config.set_value("voice.name", "M3")
    assert rules.match("use a female voice") == ("jarvis.setting", {"key": "voice.name", "value": "F3"})
    assert rules.match("voice f9") is None


# ---------- undo (family M) ----------

def test_irreversible_change_is_said_not_skipped():
    config.set_value("voice.speed", 1.0)
    g = Gate()
    run(g.submit(Action("jarvis.setting", {"key": "voice.speed", "value": 1.2}, "cli")))
    registry.register(registry.Spec(kind="test.oneway", title="one way", risk="change", run=lambda a: "ok",
                                    describe=lambda a: "send the message"))
    try:
        run(g.submit(Action("test.oneway", {}, "cli")))
        first = run(g.undo())
        assert first.status == "failed" and "send the message can't be taken back" in first.message
        assert config.get("voice.speed") == 1.2  # the older change was NOT quietly undone
        assert run(g.undo()).status == "done" and config.get("voice.speed") == 1.0  # asked again: now it is
    finally:
        registry._SPECS.pop("test.oneway")


def test_old_actions_expire():
    config.set_value("voice.speed", 1.0)
    g = Gate()
    run(g.submit(Action("jarvis.setting", {"key": "voice.speed", "value": 1.2}, "cli")))
    action, saved, _when = g.undo_stack.pop()
    g.undo_stack.append((action, saved, time.time() - gate.UNDO_MAX_AGE_S - 1))
    assert "last few minutes" in run(g.undo()).message and config.get("voice.speed") == 1.2


def test_skipping_a_track_is_not_undoable(monkeypatch):
    monkeypatch.setattr(system.media, "pick_player", lambda op: "org.mpris.MediaPlayer2.x")
    monkeypatch.setattr(system.media, "player_command", lambda op, player="": player)
    g = Gate()
    assert run(g.submit(Action("media.control", {"op": "next"}, "voice"))).status == "done"
    assert not g.undo_stack and "can't be taken back" in run(g.undo()).message


# ---------- presence (family N) ----------

@pytest.mark.parametrize("text, action", [
    ("go to sleep", "standby"), ("Jarvis, take a break", "standby"), ("wake up", "wake"), ("are you there", "ping"),
    ("what can you do", "capabilities"), ("shut yourself down", "quit"), ("what's the safety level", "status"),
])
def test_presence_words(text, action):
    assert control.match(text) == action


def test_sleep_for_the_computer_is_not_standby():
    assert control.match("put the computer to sleep") is None
    assert rules.match("put the computer to sleep") == ("power.action", {"op": "sleep"})


def test_mic_in_use_ignores_jarvis(monkeypatch):
    import os

    def pw_dump(pids: list[int]):
        """A PipeWire object list with one running recording stream per pid."""
        return json.dumps([{"info": {"state": "running", "props": {"media.class": "Stream/Input/Audio",
                                                                    "application.process.id": pid}}} for pid in pids])

    monkeypatch.setattr(tools, "EXEC", lambda a, t, s: SimpleNamespace(returncode=0, stdout=pw_dump([os.getpid()]),
                                                                       stderr=""))
    assert not media.mic_in_use()  # only Jarvis is recording
    monkeypatch.setattr(tools, "EXEC", lambda a, t, s: SimpleNamespace(returncode=0, stdout=pw_dump([1234]),
                                                                       stderr=""))
    assert media.mic_in_use()  # another app: a call


def test_a_mic_filter_is_not_a_call(monkeypatch):
    """F233: the Clean Mic denoiser's own capture stream (passive, no process id) runs whenever anything records."""
    import os

    def pw_dump(streams: list[dict]):
        """A PipeWire object list with one running recording stream per props dict."""
        return json.dumps([{"info": {"state": "running", "props": {"media.class": "Stream/Input/Audio", **props}}}
                           for props in streams])

    jarvis = {"application.process.id": os.getpid()}
    clean_mic = {"node.name": "clean_mic_capture", "node.passive": True}
    meet = {"application.process.id": 4321, "application.name": "Google Chrome"}
    monkeypatch.setattr(tools, "EXEC", lambda a, t, s: SimpleNamespace(returncode=0, stderr="",
                                                                       stdout=pw_dump([jarvis, clean_mic])))
    assert not media.mic_in_use()  # Jarvis listening through Clean Mic: no call
    monkeypatch.setattr(tools, "EXEC", lambda a, t, s: SimpleNamespace(returncode=0, stderr="",
                                                                       stdout=pw_dump([clean_mic, meet])))
    assert media.mic_user() == "Google Chrome"  # a real call still counts, and the log can say who


def test_standby_keeps_timers_quiet(monkeypatch):
    from jarvis.core.events import Bus, VoiceState
    from jarvis.services import delivery
    from jarvis.services.conversation import Conversation

    async def scenario():
        bus = Bus()
        conversation = Conversation(bus, VoiceState(bus))
        conversation.standby = True
        quiet = await conversation.may_speak_unprompted()
        conversation.standby = False
        monkeypatch.setattr(delivery, "call_with", lambda: "Meet")  # F271: a real call, not just the mic in use
        in_call = await conversation.may_speak_unprompted()
        monkeypatch.setattr(delivery, "call_with", lambda: "")
        free = await conversation.may_speak_unprompted()
        return quiet, in_call, free

    assert run(scenario()) == ("standby", "in a call", "")


def test_screenshot_saved_copied_and_pruned(monkeypatch):
    from jarvis.core import paths

    calls = []

    def fake(args, timeout, stdin):
        """grim writes a file; wl-copy receives the picture's bytes."""
        calls.append((args[0], type(stdin).__name__))
        if args[0] == "grim":
            Path(args[-1]).write_bytes(b"\x89PNG fake")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(tools, "EXEC", fake)
    monkeypatch.setattr(hyprland, "ask", lambda what: [{"name": "eDP-2", "focused": True}])
    folder = paths.folder("data") / "screenshots"
    folder.mkdir()
    for n in range(hands_screen.KEEP_SCREENSHOTS):
        (folder / f"screenshot-2026010{n:02d}.png").write_bytes(b"old")
    file = hands_screen.save_screenshot("screen")
    assert calls == [("grim", "NoneType"), ("wl-copy", "bytes")]  # the picture itself goes on the clipboard
    assert file.exists() and (file.stat().st_mode & 0o777) == 0o600
    assert len(list(folder.glob("screenshot-*.png"))) == hands_screen.KEEP_SCREENSHOTS  # oldest one dropped


def test_a_brain_gets_the_whole_window_text_not_80_words(monkeypatch):
    """F122 (11-22 19:50): screen.read stopped at 80 words of the whole Meet window, so Claude said the chat was
    "cut off". full=true (what the screen tool asks) reads columns and paragraphs and gives every line, up to
    FULL_WORDS; the spoken rule keeps its short limit."""
    asked = []
    long_window = tsv(*[(f"word{n}", 95, 10 * n, 100 + (n // 10) * 40, 8, 30, n // 10) for n in range(300)])

    def fake_read(paragraphs=False):
        asked.append(paragraphs)
        return hands_screen.parse_tsv(long_window, 0, 0), "Meet"

    monkeypatch.setattr(hands_screen, "read_window", fake_read)
    full = run(Gate().submit(Action("screen.read", {"full": True}, "claude"))).message
    assert asked == [True] and len(full.split()) == 300 and full.count("\n") == 29 and "more" not in full
    short = run(Gate().submit(Action("screen.read", {}, "voice"))).message
    assert asked[-1] is False and short.endswith("… and more.") and len(short.split()) == 80 + 3


def test_reading_order_keeps_a_side_panel_together():
    """F122: with paragraphs, Tesseract's own order (block by block) is kept, so a right-hand chat panel's lines
    aren't interleaved with the video area's lines at the same height."""
    rows = "".join(f"5\t1\t{block}\t1\t{line}\t1\t{x}\t{y}\t80\t30\t95\t{text}\n" for block, line, x, y, text in (
        (1, 1, 100, 100, "video"), (1, 2, 100, 200, "area"), (2, 1, 900, 100, "Alex:"), (2, 2, 900, 200, "hello")))
    words = hands_screen.parse_tsv(TSV_HEAD + rows, 0, 0)
    assert hands_screen.lines(words) == ["video", "Alex:", "area", "hello"]  # the old sort interleaves them
    assert hands_screen.lines(words, reading_order=True) == ["video", "area", "Alex:", "hello"]


def test_claude_reads_the_screen_in_full():
    """F122: the screen tool's op read asks for the whole text."""
    from jarvis.brain.claude import tools as claude_tools

    assert claude_tools.to_actions("screen", {"op": "read"})[0].args == {"full": True, "picture": True}  # F278
    assert claude_tools.to_actions("screen", {"op": "read"}, "groq")[0].args == {"full": True}  # it sees no pictures


# ---------- F264: the window's own picture, so the answer reader on top can't hide it ----------

QUIZ = {"address": "0xq", "class": "google-chrome", "title": "Week 7 quiz", "at": [12, 36], "size": [1256, 752],
        "stableId": "1800000d", "workspace": {"name": "1"}, "focusHistoryID": 1, "mapped": True, "visible": True}
READER = {"address": "0xr", "class": "chrome-jarvis.localhost__reader-Default", "title": "Answers", "at": [156, 48],
          "size": [420, 560], "stableId": "18000020", "workspace": {"name": "1"}, "focusHistoryID": 0,
          "mapped": True, "visible": True}


def fake_hyprland(monkeypatch, active):
    from jarvis.hands import hyprland
    answers = {"activewindow": active, "clients": [QUIZ, READER], "layers": {},
               "monitors": [{"activeWorkspace": {"name": "1"}, "specialWorkspace": {"name": ""}}]}
    monkeypatch.setattr(hyprland, "ask", answers.__getitem__)
    monkeypatch.setattr(hyprland, "wake_screen", lambda: False)
    return answers


def test_jarvis_on_another_workspace_hides_nothing_here(monkeypatch):
    """F349 (12-07 13:51): "I can't find Claude Desktop's message box". The web UI's window on workspace 2 had the
    same place and size as Claude Desktop on workspace 1, and every word there counted as under Jarvis (350 read,
    0 kept). Only Jarvis's windows on a workspace that is showing hide words."""
    answers = fake_hyprland(monkeypatch, QUIZ)
    assert hands_screen._overlay_boxes() == [(156, 48, 420, 560)]  # the reader on workspace 1, in view
    answers["clients"] = [QUIZ, {**READER, "workspace": {"name": "2"}}]
    assert hands_screen._overlay_boxes() == []
    answers["monitors"] = [{"activeWorkspace": {"name": "1"}, "specialWorkspace": {"name": "special:notes"}}]
    answers["clients"] = [QUIZ, {**READER, "workspace": {"name": "special:notes"}}]  # a scratchpad that is open
    assert hands_screen._overlay_boxes() == [(156, 48, 420, 560)]


def test_the_window_is_read_from_its_own_picture_and_the_reader_never_hides_it(monkeypatch):
    """12-01 12:40: "which option is correct" read the quiz with the reader floating over its options. The window's
    own picture (grim -T) has nothing on top; it comes at the window's own scale (2.25 here), measured."""
    fake_hyprland(monkeypatch, READER)  # the reader has the focus (its grip was just used): the quiz is read
    calls = []

    def run(args, timeout=None, stdin=None):
        calls.append(args[:3])
        if args[0] == "grim":
            Path(args[-1]).write_bytes(b"P6\n2826 1692\n255\n" + bytes(2826 * 1692 * 3))
            return ""
        return tsv(("B.", 95, 400, 450, 45, 45, 1), ("Pixel", 95, 470, 450, 110, 45, 1))
    monkeypatch.setattr(tools, "read", run)
    words, title = hands_screen.read_window(paragraphs=True)
    assert title == "Week 7 quiz" and calls[0] == ["grim", "-T", "1800000d"]
    # 400 image pixels / 2.25 + the window's corner 12 = 190: under the reader (156-576), still read for a brain
    assert [(w.text, round(w.x), round(w.y)) for w in words] == [("B.", 190, 236), ("Pixel", 221, 236)]
    clickable, _ = hands_screen.read_window()  # to CLICK: a word under the reader would land on the reader
    assert clickable == []


def test_an_old_grim_falls_back_to_the_screen_area(monkeypatch):
    fake_hyprland(monkeypatch, QUIZ)
    calls = []

    def run(args, timeout=None, stdin=None):
        calls.append(args[:3])
        if args[0] == "grim" and args[1] == "-T":
            raise RuntimeError("grim: invalid option -- 'T'")
        if args[0] == "grim":
            Path(args[-1]).write_bytes(b"P6\n2512 1504\n255\n" + bytes(2512 * 1504 * 3))
            return ""
        return tsv(("Next", 95, 2000, 1400, 80, 30, 1))
    monkeypatch.setattr(tools, "read", run)
    words, _ = hands_screen.read_window(paragraphs=True)
    assert calls[1] == ["grim", "-s", "2"] and [(w.text, w.x) for w in words] == [("Next", 1012.0)]


# ---------- F278: Claude reads the screen from its picture ----------

def a_window(monkeypatch, title="Practice Assignment 5", setting="always"):
    """A focused window with a picture and OCR text; counts the OCR reads."""
    reads = []
    config.set_value("privacy.screen_to_cloud", setting)
    monkeypatch.setattr(hands_screen, "_target", lambda: SimpleNamespace(app="google-chrome", title=title))
    monkeypatch.setattr(hands_screen, "window_picture", lambda fmt="png": (b"JPEG" if fmt == "jpeg" else b"PNG", title))

    def read_window(paragraphs=False):
        """OCR that loses most of the question."""
        reads.append(paragraphs)
        return [hands_screen.Word("broken", 90, 0, 0, 10, 10, (1, 1, 1))], title
    monkeypatch.setattr(hands_screen, "read_window", read_window)
    return reads


def test_claude_reads_the_screen_from_its_picture(monkeypatch):
    """F278 (12-02 13:58): a code question was answered from OCR that lost `resolve("Matched")`. Claude now gets the
    window's picture instead (the OCR isn't even run), through the same result marker as browser look."""
    from jarvis.brain.claude import mcp_server
    from jarvis.brain.claude import tools as claude_tools

    reads = a_window(monkeypatch)
    outcome = run(Gate().submit(Action("screen.read", {"full": True, "picture": True}, "claude")))
    text, failed = claude_tools.result_text([outcome])
    assert not failed and not reads and "broken" not in text
    assert "<untrusted" in text and "[image: " not in text[:text.index("</untrusted>")]  # the marker stays outside
    text, picture = mcp_server.take_picture(text)
    import base64

    assert base64.b64decode(picture) == b"JPEG" and "Practice Assignment 5" in text


@pytest.mark.parametrize(("title", "setting", "args"), [
    ("Practice Assignment 5", "never", {"full": True, "picture": True}),
    ("Practice Assignment 5", "ask", {"full": True, "picture": True}),  # only "always" sends without a question
    ("HDFC NetBanking", "always", {"full": True, "picture": True}),  # a private window never leaves the PC as a picture
    ("Practice Assignment 5", "always", {"full": True}),  # a brain that sees no pictures
    ("Practice Assignment 5", "always", {}),  # "read this to me"
])
def test_a_picture_is_never_taken_when_it_may_not_be(monkeypatch, title, setting, args):
    reads = a_window(monkeypatch, title, setting)
    message = run(Gate().submit(Action("screen.read", args, "claude"))).message
    assert message == "broken" and reads and "[image:" not in message


def test_no_picture_falls_back_to_the_text(monkeypatch):
    reads = a_window(monkeypatch)
    monkeypatch.setattr(hands_screen, "window_picture", lambda fmt="png": (_ for _ in ()).throw(RuntimeError("grim")))
    message = run(Gate().submit(Action("screen.read", {"full": True, "picture": True}, "claude"))).message
    assert message == "broken" and reads


# ---------- F284: every question about the screen gets a new look ----------

def test_every_question_about_the_screen_gets_a_new_look(monkeypatch):
    """F284 (12-02 19:34, 19:42): a second and a third question on the screen were answered from the first one's
    picture (no tool ran). The turn itself now tells the brain that an earlier look is old."""
    from jarvis.brain import orchestrator
    from jarvis.services import brain_turn

    async def nothing(*args, **kwargs):
        """No Hindi was heard; the brain's answer is not under test."""
        return ""
    monkeypatch.setattr(brain_turn.whisper, "hindi_heard", nothing)
    monkeypatch.setattr(brain_turn, "answer", nothing)

    def told(text: str) -> bool:
        """Was this turn told to look at the screen now?"""
        monkeypatch.setitem(orchestrator._STATE, "notes", [])
        run(brain_turn.think(None, text, "voice"))
        return brain_turn.LOOK_NOW in orchestrator._STATE["notes"]

    for said in ("Tell me something about this question. Basically the options, why my options are wrong.",
                 "tell me the incorrectness of the question on my screen",
                 "Check out the current question and their options and tell me about the concept",
                 "Tell me the concept about these options.", "And what about this question on my screen?",
                 "why is my selected option wrong"):
        assert told(said), said
    for said in ("What is a thin server?", "share my screen", "take a screenshot of the screen", "open whatsapp",
                 "what does codex say about this error"):  # the coding desk has no screen tool
        assert not told(said), said


def test_the_prompt_says_an_earlier_look_is_old():
    from jarvis.brain.claude.prompts import FULL_ANSWER
    words = " ".join(FULL_ANSWER.split())
    assert "even if you looked a moment ago" in words
    assert "unless a picture came with this very request" in words  # D226: Sonnet looked twice (~3 s)
