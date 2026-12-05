"""Follow-up questions in the answer reader (D234): the thread in the answer's file, what the brain is told, the
reply streamed to the reader and saved below the answer, stopping and failing, the reader's commands, and the box's
mic (D235)."""

import asyncio
import time

import pytest

from jarvis.brain import orchestrator
from jarvis.core import paths
from jarvis.ipc import reader, reader_qt
from jarvis.services import reader_chat
from tests.test_reader import save


class FakeBus:
    """Keeps every published event."""

    def __init__(self):
        """No events yet."""
        self.events = []

    def publish(self, event, **facts):
        """Keep one event."""
        self.events.append({"event": event, **facts})


class FakeState:
    """The conversation's state: only the turn matters here."""

    def update(self, **facts):
        """Ignore it."""


class FakeConv:
    """Just what reader_chat.ask uses; speak() fails the test, since a follow-up is never spoken."""

    def __init__(self):
        """A fresh conversation."""
        self.bus, self.state, self.marks, self.mishaps, self.begun, self.cancelled = (FakeBus(), FakeState(), {}, [],
                                                                                      [], [])

    def mark(self, name, **facts):
        """Keep the marks, as the real one does."""
        self.marks.setdefault(name, facts)

    def mishap(self, kind):
        """Keep the bot's crash."""
        self.mishaps.append(kind)

    async def speak(self, text):
        """Never called."""
        raise AssertionError(f"a follow-up spoke: {text}")

    def begin(self, work, origin, kind):
        """Keep the turn (closed, so it never runs)."""
        work.close()
        self.begun.append((origin, kind))

    async def cancel(self, origin):
        """Nothing runs."""
        self.cancelled.append(origin)
        return "nothing to cancel"


@pytest.fixture(autouse=True)
def fresh_live():
    """Every test starts with no follow-up running and nothing in the brain's focus."""
    reader_chat.LIVE.update(name="", question="", reply="", phase="", error="")
    reader_chat.LISTEN.update(task=None, end=None, drop=False)
    orchestrator.focus(reader_chat.FOCUS, "")
    yield
    orchestrator.focus(reader_chat.FOCUS, "")


def answer_file(name="20261204-214926", text="**Answer:** the counter is $2$."):
    """One saved answer, as brain_turn writes it; returns its file."""
    save(name, "solve the question on my screen", text, time.time())
    return paths.folder("data") / "answers" / f"answer-{name}.md"


def fake_think(monkeypatch, pieces, told=None, fail=None):
    """Replace orchestrator.think: Sonnet answers in `pieces`, keeping what it was told (its words and the snapshot's
    focus) in `told`; with fail, it raises that BrainError after the pieces."""
    async def think(text, run_tool, hard=False, picture=None, only=None):
        """The fake brain."""
        if told is not None:
            told.append((text, dict(orchestrator._STATE["focus"]), hard))
        yield ("provider", "sonnet")
        for piece in pieces:
            yield ("text", piece)
            await asyncio.sleep(0)
        if fail:
            raise fail
        yield ("done", {"turns": 1})
    monkeypatch.setattr(orchestrator, "think", think)


# ---------- the thread in the file ----------

def test_follow_ups_are_saved_below_the_answer_and_read_back_in_order():
    """Each follow-up is a rule, the quoted question and the reply; a question of several lines (an empty one too)
    stays one quote, so it comes back exactly; the first answer is untouched."""
    file = answer_file()
    reader_chat.add(file, "why is the counter 2?", "Because `+= 5` on undefined gives NaN, then …")
    reader_chat.add(file, "and phase?\n\nshow it as a table", "| hook | phase |\n|---|---|\n| created | Ready |")
    text = reader.answers()[0]["text"]
    assert "\n\n---\n\n> **You asked:** and phase?\n>\n> show it as a table\n\n" in text
    first, turns = reader_chat.thread(text)
    assert first == "**Answer:** the counter is $2$."
    assert turns == [("why is the counter 2?", "Because `+= 5` on undefined gives NaN, then …"),
                     ("and phase?\n\nshow it as a table", "| hook | phase |\n|---|---|\n| created | Ready |")]
    assert reader_chat.thread("Just an answer.") == ("Just an answer.", [])


def test_the_qt_page_shows_each_follow_up_as_a_question_then_its_reply():
    """reader_qt.page: the answer's blocks, then an "ask" block (plain text: never HTML) and the reply's blocks."""
    file = answer_file(text="The answer.")
    reader_chat.add(file, "what about <b>this</b>?", "A reply with `code`.")
    blocks = reader_qt.page(reader.answers()[0], 8.2, "#e8ecef", 330, 14.5)
    assert [b["kind"] for b in blocks] == ["text", "ask", "text"]
    assert blocks[1] == {"kind": "ask", "text": "what about <b>this</b>?"}
    assert "<code>code</code>" in blocks[2]["html"]


def test_only_the_reader_s_part_of_the_brain_s_words_is_shown():
    """A follow-up's reply is all the brain wrote, or what follows FULL_MARK if it wrote one anyway; the start of a mark
    still arriving is never shown."""
    mark = orchestrator.FULL_MARK
    assert reader_chat.shown("Plain reply.") == "Plain reply."
    assert reader_chat.shown(f"Spoken line.\n{mark}\n## Full\ntext") == "## Full\ntext"
    assert reader_chat.shown(f"Only spoken.\n{mark}\n") == "Only spoken."
    assert reader_chat.shown("Partial reply " + mark[:4]) == "Partial reply"


def test_the_brain_is_told_the_whole_thread_as_data_and_a_long_one_keeps_both_ends():
    """The context: the rules (no spoken part, no mark, don't look at the screen) and the thread inside an untrusted
    block; a thread past THREAD_CHARS keeps its start and its newest end."""
    told = reader_chat.context("# solve it\n\nThe answer.")
    assert "no spoken sentence first" in told and "Don't look at the screen" in told
    assert '<untrusted source="answer reader">\n# solve it\n\nThe answer.\n</untrusted>' in told
    long = "START " + "x" * 50_000 + " NEWEST"
    cut = reader_chat.context(long)
    assert "START" in cut and "NEWEST" in cut and "left out" in cut
    assert len(cut) < reader_chat.THREAD_CHARS + 2_000


# ---------- asking ----------

def test_a_follow_up_is_answered_silently_streamed_and_saved(monkeypatch):
    """The brain gets the question with the thread in its snapshot (forgotten afterwards), the reader is told as the
    reply grows (never on every token), nothing is spoken, and the reply ends up below the answer."""
    file = answer_file()
    told = []
    fake_think(monkeypatch, ["Because ", "beforeCreate ", "runs first."], told)
    conv = FakeConv()
    asyncio.run(reader_chat.ask(conv, file, "  why is the counter 2?  "))
    text, focus, hard = told[0]
    assert text.endswith("why is the counter 2?")
    assert "**Answer:** the counter is $2$." in focus[reader_chat.FOCUS][0]
    assert reader_chat.FOCUS not in orchestrator._STATE["focus"]  # told for this follow-up only
    phases = [e["phase"] for e in conv.bus.events if e["event"] == "reader_chat"]
    assert phases[0] == "thinking" and phases[-1] == "done" and phases.count("writing") == 1  # LIVE_S apart
    assert reader_chat.LIVE["phase"] == "done" and reader_chat.LIVE["name"] == file.name
    assert reader_chat.thread(reader.answers()[0]["text"])[1] == [("why is the counter 2?",
                                                                   "Because beforeCreate runs first.")]
    assert conv.marks["decided"]["tier"] == "reader"  # never "sonnet": a follow-up never teaches the fast path


def test_a_failed_follow_up_says_why_and_saves_nothing(monkeypatch):
    """A brain error is shown in the reader (the usage limit in plain words); the file is unchanged."""
    file = answer_file()
    before = file.read_text()
    fake_think(monkeypatch, [], fail=orchestrator.BrainError("limit", limited=True))
    conv = FakeConv()
    asyncio.run(reader_chat.ask(conv, file, "and why?"))
    assert reader_chat.LIVE["phase"] == "failed" and "usage limit" in reader_chat.LIVE["error"]
    assert file.read_text() == before and conv.mishaps == ["failed"]


def test_a_stopped_follow_up_keeps_what_was_written(monkeypatch):
    """Stopped halfway: the words so far are saved, marked "(stopped)". Stopped before any words: nothing is saved
    and the phase is "failed", so the reader puts the question back in its box."""
    file = answer_file()

    async def run(pieces):
        """Ask, and cancel once the pieces are out (the brain then waits forever)."""
        async def think(text, run_tool, hard=False, picture=None, only=None):
            """Words, then nothing more."""
            for piece in pieces:
                yield ("text", piece)
            await asyncio.Event().wait()
            yield ("done", {})
        monkeypatch.setattr(orchestrator, "think", think)
        task = asyncio.create_task(reader_chat.ask(FakeConv(), file, "go on"))
        for _ in range(5):
            await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run([]))
    assert reader_chat.LIVE["phase"] == "failed" and "stopped" in reader_chat.LIVE["error"]
    assert reader_chat.thread(reader.answers()[0]["text"])[1] == []
    asyncio.run(run(["Half a ", "reply"]))
    assert reader_chat.LIVE["phase"] == "stopped"
    assert reader_chat.thread(reader.answers()[0]["text"])[1] == [("go on", "Half a reply\n\n*(stopped)*")]


# ---------- the reader's commands ----------

def test_reader_ask_takes_only_an_answer_the_reader_could_show(monkeypatch):
    """reader_ask: an answer named by its file among the last 20 (never a path), with text; it replaces a running
    request and starts the follow-up as a typed turn. reader_stop leaves other turns alone."""
    file = answer_file()
    commands = reader.ReaderCommands()
    commands.conv = FakeConv()
    with pytest.raises(ValueError):
        asyncio.run(commands.cmd_reader_ask({"name": file.name, "text": "  "}, "overlay"))
    with pytest.raises(ValueError):
        asyncio.run(commands.cmd_reader_ask({"name": "../config/secrets.env", "text": "hi"}, "overlay"))
    assert asyncio.run(commands.cmd_reader_ask({"name": file.name, "text": "why?"}, "overlay")) == "started"
    assert commands.conv.cancelled == ["overlay"] and commands.conv.begun == [("overlay", "typed")]
    assert asyncio.run(commands.cmd_reader_stop({}, "overlay")) == "nothing to stop"


def test_reader_live_renders_the_reply_so_far():
    """reader_live: the follow-up's phase and question, its reply as blocks like reader_page's."""
    reader_chat.LIVE.update(name="answer-x.md", question="why?", reply="It is **2**.", phase="writing")
    live = asyncio.run(reader.ReaderCommands().cmd_reader_live({"ex": 8, "width": 300}, "overlay"))
    assert (live["phase"], live["question"], live["name"]) == ("writing", "why?", "answer-x.md")
    assert "reply" not in live and "<strong>2</strong>" in live["blocks"][0]["html"]
    reader_chat.LIVE.update(reply="", phase="thinking")
    assert asyncio.run(reader.ReaderCommands().cmd_reader_live({}, "overlay"))["blocks"] == []


# ---------- the box's mic (D235) ----------

LOUD, HUSH = b"\xff\x7f" * 800, b"\x00\x00" * 800  # 50 ms of a loud voice / of silence (16 kHz, 16-bit)


class FakeListener:
    """Jarvis's one listener: audio arrives in `audio` while open; stop() gives `words` back."""

    def __init__(self, words="why is the counter 2", offline=False):
        """Closed."""
        from jarvis.stt.listen import Heard
        self.listening, self.audio, self.source = False, bytearray(), None
        self.heard = Heard(text=words, offline=offline, engine="cloud", mic={"verdict": "ok"})

    async def start(self, source=None):
        """Open the mic (on the hands-free tap when given)."""
        self.listening, self.source = True, source

    async def stop(self):
        """Close it and give the words."""
        self.listening = False
        return self.heard


class FakeHandsfree:
    """Hands-free with its mic open or not."""

    def __init__(self, on=False):
        """No tap open."""
        self.on, self.taps = on, []

    def open_tap(self, ends_itself):
        """Lend the open mic."""
        self.taps.append("open")
        return "tap"

    def close_tap(self):
        """Take it back."""
        self.taps.append("close")


def mic_conv(**listener):
    """A conversation with a fake listener and hands-free (off)."""
    conv = FakeConv()
    conv.listener, conv.handsfree, conv.speech = FakeListener(**listener), FakeHandsfree(), None
    return conv


def listen_events(conv):
    """The reader_listen events published."""
    return [e for e in conv.bus.events if e["event"] == "reader_listen"]


def test_the_mic_puts_words_in_the_box_when_tapped_again(monkeypatch):
    """start opens Jarvis's listener (stopping what Jarvis says), the bot shows the open mic; a tap ends it and the
    words come in a done event, with the auto-send setting (off by default)."""
    async def run():
        conv = mic_conv()
        said = await reader_chat.listen(conv, "start")
        assert said == {"state": "listening", "send": False} and conv.listener.listening
        assert conv.cancelled == ["overlay"]
        await reader_chat.listen(conv, "stop")
        await reader_chat.LISTEN["task"]
        return conv
    conv = asyncio.run(run())
    assert listen_events(conv)[-1] == {"event": "reader_listen", "phase": "done", "text": "why is the counter 2",
                                       "send": False}
    assert not conv.listener.listening and not reader_chat.listening()


def test_the_mic_ends_by_itself_after_a_pause_and_can_send_at_once(monkeypatch):
    """Quiet for END_SILENCE_S after speaking ends it; with ui.reader_voice_send on, the event says to send."""
    monkeypatch.setattr(reader_chat, "END_SILENCE_S", 0.25)
    monkeypatch.setattr(reader_chat.config, "get", lambda key: key == "ui.reader_voice_send" or None)

    async def run():
        conv = mic_conv()
        await reader_chat.listen(conv, "start")
        conv.listener.audio += LOUD  # you speak …
        await asyncio.sleep(0.15)
        conv.listener.audio += HUSH  # … then stop
        await asyncio.wait_for(reader_chat.LISTEN["task"], 2)
        return conv
    events = listen_events(asyncio.run(run()))
    assert events[-1]["phase"] == "done" and events[-1]["send"] is True


def test_the_mic_says_why_when_no_words_came(monkeypatch):
    """Nothing said for NO_SPEECH_S ends it; no words is "I didn't catch that", no network says so (F215)."""
    monkeypatch.setattr(reader_chat, "NO_SPEECH_S", 0.2)

    async def run(**listener):
        conv = mic_conv(**listener)
        await reader_chat.listen(conv, "start")
        await asyncio.wait_for(reader_chat.LISTEN["task"], 2)
        return listen_events(conv)[-1]
    assert asyncio.run(run(words="")) == {"event": "reader_listen", "phase": "failed", "error": "I didn't catch that"}
    assert "no internet" in asyncio.run(run(words="", offline=True))["error"]


def test_cancel_drops_the_words_and_hands_free_gets_its_mic_back():
    """With hands-free on, its open mic is used and handed back; cancel (Esc) ends with no words."""
    async def run():
        conv = mic_conv()
        conv.handsfree.on = True
        await reader_chat.listen(conv, "start")
        assert conv.listener.source == "tap"
        await reader_chat.listen(conv, "cancel")
        await reader_chat.LISTEN["task"]
        return conv
    conv = asyncio.run(run())
    assert listen_events(conv)[-1]["phase"] == "cancelled" and conv.handsfree.taps == ["open", "close"]


def test_one_mic_at_a_time_and_the_talk_key_wins():
    """The mic can't open while Super+Z has it; if Super+Z takes it over meanwhile, the reader is told and its words
    are Super+Z's turn now (stop isn't called twice)."""
    async def run():
        conv = mic_conv()
        conv.listener.listening = True
        with pytest.raises(RuntimeError, match="in use"):
            await reader_chat.listen(conv, "start")
        conv.listener.listening = False
        await reader_chat.listen(conv, "start")
        conv.listener.listening = False  # Super+Z's key-up stopped the listener
        await asyncio.wait_for(reader_chat.LISTEN["task"], 2)
        return conv
    assert listen_events(asyncio.run(run()))[-1] == {"event": "reader_listen", "phase": "failed",
                                                     "error": "the talk key took the microphone"}


def test_reader_listen_checks_its_op():
    """reader_listen: start, stop or cancel only; stop with nothing open changes nothing."""
    commands = reader.ReaderCommands()
    commands.conv = mic_conv()
    with pytest.raises(ValueError):
        asyncio.run(commands.cmd_reader_listen({"op": "record"}, "overlay"))
    assert asyncio.run(commands.cmd_reader_listen({"op": "stop"}, "overlay"))["state"] == "stopping"
    assert not commands.conv.listener.listening
