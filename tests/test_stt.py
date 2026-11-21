"""Voice in: name repair, keyterms, mic health, and the push-to-talk listener with fake engines."""

import asyncio

import numpy as np
import pytest

from jarvis.audio.capture import health
from jarvis.core import config
from jarvis.stt import listen, repair

VOCAB = ["Rekha Verma", "IIKT", "Rahul", "Priya", "Kayra", "Groq", "Hyprland", "Meet", "WhatsApp"]


@pytest.mark.parametrize("heard, expected", [
    ("Open Reka Verma IKT chat.", "Open Rekha Verma IIKT chat."),
    ("Message Raul on WhatsApp.", "Message Rahul on WhatsApp."),
    ("open my Kira project folder", "open my Kayra project folder"),
    ("ask Groch about it", "ask Groq about it"),
    ("open hypeland config", "open Hyprland config"),
])
def test_repair_fixes_sound_alike_names(heard, expected):
    assert repair.repair(heard, VOCAB)[0] == expected


@pytest.mark.parametrize("heard", [
    "Mute.",                 # sounds like "Meet", but it's a command word (Kayra B6)
    "open well",             # short everyday words are never names
    "turn the volume down",
    "open the Oren repo",    # Auren starts with a different sound: never corrected (Kayra rule)
])
def test_repair_leaves_safe_text_alone(heard):
    assert repair.repair(heard, VOCAB + ["Auren"]) == (heard, [])


def test_repair_respects_cloud_confidence():
    # the cloud was sure about "Reka": no repair; unsure about it: repair
    assert repair.repair("call Reka Verma", VOCAB, unsure_words=set())[1] == []
    assert repair.repair("call Reka Verma", VOCAB, unsure_words={"reka"})[0] == "call Rekha Verma"


def test_repair_leaves_ties_alone():
    assert repair.repair("call Jon", ["Jan", "Jen"])[1] == []  # two equally good fits: ask, don't guess
    assert repair.repair("call Jon", ["Jan"])[0] == "call Jan"  # one good fit: repaired


def test_a_repair_never_drops_words_after_a_name_already_said():
    """F20 (11-19 23:06): "Jarvis check out …" became "Jarvis out …"; with the local engine "what's" also became
    WhatsApp. A phrase that already holds the name, and contractions of everyday words, are left alone."""
    vocab = ["Jarvis", "WhatsApp", "Rekha Verma"]
    said = "Jarvis check out what's happening on my whatsapp"
    assert repair.repair(said, vocab) == (said, [])
    assert repair.repair(said, vocab, {"check"}) == (said, [])
    assert repair.repair("open Reka Verma chat", vocab)[0] == "open Rekha Verma chat"  # real repairs still work


def test_vocab_file_and_keyterms():
    names = repair.vocabulary()  # creates the starter file on first use
    assert "Jarvis" in names and repair.vocab_file().exists()
    many = "\n".join(f"n{i}" for i in range(200))
    repair.vocab_file().write_text("# comment\nRekha Verma\n\nIIKT\nRekha Verma\n" + many)
    assert repair.vocabulary()[:2] == ["Rekha Verma", "IIKT"]  # order kept, duplicates and comments dropped
    assert len(repair.keyterms()) == 100


def test_mic_health():
    loud = (np.sin(np.linspace(0, 400, 16000)) * 0.5 * 32767).astype(np.int16).tobytes()
    quiet = (np.sin(np.linspace(0, 400, 16000)) * 0.005 * 32767).astype(np.int16).tobytes()
    clipped = np.full(16000, 32767, np.int16).tobytes()
    assert health(loud)["verdict"] == "ok"
    assert health(quiet)["verdict"].startswith("very quiet")
    assert health(clipped)["verdict"].startswith("clipping")
    assert health(b"")["verdict"] == "no audio"


# ---------- the listener, with fake audio and fake engines ----------

class FakeSource:
    """Pretends to be the mic: delivers one second of audio as soon as it starts."""
    opened_ms = 1.0

    def start(self, on_chunk):
        """Hand over 20 chunks of 50 ms (a quiet tone)."""
        chunk = (np.sin(np.arange(800) / 5) * 3000).astype(np.int16).tobytes()
        for _ in range(20):
            on_chunk(chunk)

    def stop(self):
        """Nothing to close."""


class BrokenSource(FakeSource):
    """A mic that can't be opened."""

    def start(self, on_chunk):
        """Fail like a missing device."""
        raise OSError("no input device")


def fake_cloud(text, fail=False, confidence=0.9):
    """A CloudSession stand-in that 'hears' `text` (or refuses to connect)."""
    class Fake:
        def __init__(self, key, keyterms, on_partial=None, on_final=None):
            """Remember the keyterms so the test can check them."""
            self.keyterms, self.connect_ms, self.closing = keyterms, 5.0, None
            self.alive, self.turns, self.closed = True, 1, False
            Fake.made = self
            Fake.opened = getattr(Fake, "opened", 0) + 1

        async def open(self):
            """Connect, or fail like a bad key."""
            if fail:
                raise ConnectionError("AssemblyAI refused the session: Invalid API key")

        def feed(self, chunk):
            """Accept audio."""

        def new_turn(self):
            """Another turn on this (kept) session."""
            self.turns += 1

        async def finish(self, timeout=2.0, expect_speech=True, keep=False, enough=None):
            """Return the 'heard' text with a word list."""
            words = [{"text": w, "confidence": confidence} for w in text.split()]
            return {"text": text, "words": words, "final_ms": 150.0, "confidence": confidence if words else None}

        async def close(self):
            """Note the close (a kept session must be closed in the end)."""
            self.closed, self.alive = True, False
    return Fake


def run_turn(monkeypatch, cloud, local_text="local text", engine="auto"):
    """One push-to-talk turn with the given fakes; returns (Heard, the fake local decoder calls)."""
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "test-key")
    monkeypatch.setattr(listen, "CloudSession", cloud)
    repair.vocab_file().write_text("Rekha Verma\nIIKT\n")
    calls = []

    async def scenario():
        listener = listen.Listener(source_factory=FakeSource, engine=engine)
        listener.local.decode = lambda pcm: calls.append(len(pcm)) or local_text
        listener.local.load = lambda: None
        await listener.start()
        await asyncio.sleep(0.05)  # let the (fake) connection finish
        return await listener.stop()

    return asyncio.run(scenario()), calls


def test_listener_cloud_path_repairs_unsure_names(monkeypatch):
    heard, calls = run_turn(monkeypatch, fake_cloud("open Reka Verma chat", confidence=0.5))
    assert heard.engine == "cloud" and calls == []  # local never needed
    assert heard.text == "open Rekha Verma chat" and heard.raw == "open Reka Verma chat"
    assert heard.unsure  # 0.5 < 0.55: Jarvis would ask "Did you say …?"
    assert listen.CloudSession.made.keyterms == ["Rekha Verma", "IIKT"]  # vocab sent as keyterms


def test_known_group_names_are_added_to_the_keyterms(monkeypatch):
    """F1: "All Regional Coordinators" was heard as "personal coordinators": the group names go to the cloud too,
    after your own vocabulary, and a failing name source never stops listening."""
    assert repair.keyterms(extra=["IIKT", "All Regional Coordinators"])[-1] == "All Regional Coordinators"
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "test-key")
    monkeypatch.setattr(listen, "CloudSession", fake_cloud("hi"))
    repair.vocab_file().write_text("Rekha Verma\nIIKT\n")

    async def scenario(extra):
        listener = listen.Listener(source_factory=FakeSource)
        listener.extra_terms = extra
        listener.local.decode = lambda pcm: ""
        await listener.start()
        await asyncio.sleep(0.05)
        await listener.stop()
        await listener.cancel()

    asyncio.run(scenario(lambda: ["All Regional Coordinators", "IIKT"]))
    assert listen.CloudSession.made.keyterms == ["Rekha Verma", "IIKT", "All Regional Coordinators"]
    asyncio.run(scenario(lambda: 1 / 0))
    assert listen.CloudSession.made.keyterms == ["Rekha Verma", "IIKT"]


def test_only_one_cloud_session_is_open_and_a_busy_refusal_is_tried_again(monkeypatch):
    """F5 (11-17 02:07): "Too many concurrent sessions": the old session was still closing while a new one opened.
    The new one now waits for the old one to close, and that refusal is tried once more before local speech."""
    open_now, most, refusals = [0], [0], [1]

    class Cloud:
        def __init__(self, key, keyterms, on_partial=None, on_final=None):
            self.keyterms, self.connect_ms, self.closing, self.alive = keyterms, 5.0, None, False

        async def open(self):
            if refusals[0]:  # the first try is refused as busy, as AssemblyAI does
                refusals[0] -= 1
                raise ConnectionError("AssemblyAI refused the session: Too many concurrent sessions")
            open_now[0] += 1
            most[0] = max(most[0], open_now[0])
            self.alive = True

        def feed(self, chunk):
            pass

        def new_turn(self):
            pass

        async def finish(self, timeout=2.0, expect_speech=True, keep=False, enough=None):
            return {"text": "hi", "words": [{"text": "hi", "confidence": 0.9}], "final_ms": 1.0, "confidence": 0.9}

        async def close(self):
            await asyncio.sleep(0.2)  # a clean goodbye takes a while
            if self.alive:
                open_now[0] -= 1
            self.alive = False

    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "test-key")
    monkeypatch.setattr(listen, "CloudSession", Cloud)
    monkeypatch.setattr(listen, "RETRY_WAIT_S", 0.01)

    async def scenario():
        listener = listen.Listener(source_factory=FakeSource)
        listener.local.decode = lambda pcm: ""
        heard = []
        for _ in range(2):
            await listener.start()
            await asyncio.sleep(0.05)
            heard.append((await listener.stop()).engine)
            listener._take_warm([])  # the kept session is dropped (closing in the background) …
        await listener.cancel()
        return heard

    assert asyncio.run(scenario()) == ["cloud", "cloud"]  # the busy refusal was tried again, not given up
    assert most[0] == 1  # … and the next one opened only after it had closed


def test_listener_falls_back_to_local_when_cloud_fails(monkeypatch):
    heard, calls = run_turn(monkeypatch, fake_cloud("", fail=True), local_text="open chrome")
    assert heard.engine == "local" and heard.text == "open chrome"
    assert calls == [32000]  # the whole second of audio went to the local engine
    assert "cloud failed" in heard.note


def test_listener_local_only(monkeypatch):
    heard, _ = run_turn(monkeypatch, fake_cloud("never used"), local_text="mute", engine="local")
    assert heard.engine == "local" and heard.text == "mute" and heard.confidence is None and not heard.unsure


def test_listener_reports_a_broken_mic(monkeypatch):
    monkeypatch.setattr(listen, "CloudSession", fake_cloud("x"))

    async def scenario():
        listener = listen.Listener(source_factory=BrokenSource, engine="auto")
        with pytest.raises(RuntimeError, match="microphone could not be opened"):
            await listener.start()
        return listener.listening

    assert asyncio.run(scenario()) is False  # nothing left half-open


def test_an_empty_end_of_turn_before_the_words_is_not_the_answer():
    """Live 2026-11-17: on short clips AssemblyAI answers the ForceEndpoint with an empty turn first, and the
    real final ("skip") comes 0.2-0.5 s later. finish() must wait for it while the clip had sound."""
    from jarvis.stt.cloud import CloudSession

    def turn(text, end):
        return {"type": "Turn", "end_of_turn": end, "transcript": text if end else "",
                "words": [{"text": text, "confidence": 0.9}] if text else []}

    async def scenario(expect_speech, messages):
        session = CloudSession("key", [])

        async def server():
            for delay, message in messages:
                await asyncio.sleep(delay)
                session.on_message(message)
        feeding = asyncio.create_task(server())
        result = await session.finish(timeout=1.0, expect_speech=expect_speech)
        feeding.cancel()
        return result

    late = [(0.02, turn("", True)), (0.2, turn("skip", False)), (0.05, turn("skip", True))]
    result = asyncio.run(scenario(True, late))
    assert result["text"] == "skip" and result["final_ms"] > 200
    # silence was expected (a quiet recording): the empty answer is the answer, at once
    result = asyncio.run(scenario(False, late))
    assert result["text"] == "" and result["final_ms"] < 100
    # the words were already final before the key came up: the empty answer to ForceEndpoint ends it at once
    early = [(0.0, turn("open chrome", True)), (0.02, turn("", True))]
    assert asyncio.run(scenario(True, early))["text"] == "open chrome"
    # nothing ever comes: the time limit ends the wait (then the local engine is tried)
    result = asyncio.run(scenario(True, [(0.02, turn("", True))]))
    assert result["text"] == "" and result["final_ms"] is None


def test_the_cloud_session_is_kept_for_the_next_turn(monkeypatch):
    """D113: a second turn within stt.keep_open_s reuses the open session (no connect, no new-session limit);
    after that time it is closed, and the next turn opens a new one. Shutting down closes a kept one."""
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "test-key")
    cloud = fake_cloud("skip")
    monkeypatch.setattr(listen, "CloudSession", cloud)
    repair.vocab_file().write_text("Rekha Verma\n")
    config.set_value("stt.keep_open_s", 0.3)

    async def scenario():
        listener = listen.Listener(source_factory=FakeSource, engine="auto")
        heard = []
        for pause in (0.05, 0.5, 0.0):  # 2nd turn soon after the 1st; the 3rd after the session was closed
            await listener.start()
            await asyncio.sleep(0.05)
            heard.append(await listener.stop())
            await asyncio.sleep(pause)
        kept = listener.warm
        await listener.cancel()  # daemon shutdown
        return heard, kept

    heard, kept = asyncio.run(scenario())
    assert [h.text for h in heard] == ["skip"] * 3
    assert cloud.opened == 2  # turns 1 and 2 on one session; turn 3 needed a new one
    assert kept.closed  # the kept session was closed at shutdown


def test_late_messages_of_the_last_turn_are_ignored_on_a_kept_session():
    from jarvis.stt.cloud import CloudSession

    session = CloudSession("key", [])
    session.on_message({"type": "Turn", "turn_order": 0, "end_of_turn": True, "transcript": "open chrome",
                        "words": [{"text": "open chrome"}]})
    session.new_turn()
    session.on_message({"type": "Turn", "turn_order": 0, "end_of_turn": True, "transcript": "open chrome",
                        "words": [{"text": "open chrome"}]})  # a late copy from the old turn
    assert session.finals == [] and not session.turn_ended.is_set()
    session.on_message({"type": "Turn", "turn_order": 1, "end_of_turn": True, "transcript": "skip",
                        "words": [{"text": "skip"}]})
    assert session.finals == ["skip"]


def test_a_too_short_piece_of_audio_waits_for_the_next_one():
    """AssemblyAI ends the session on a piece under 20 ms (error 3007): such a piece is sent with the next."""
    from jarvis.stt.cloud import CloudSession

    session = CloudSession("key", [])
    session.feed(b"x" * 1600)
    session.feed(b"y" * 10)  # a recording's tail
    session.feed(b"z" * 1600)
    sent = [session.outbox.get_nowait() for _ in range(session.outbox.qsize())]
    assert sent == [b"x" * 1600, b"y" * 10 + b"z" * 1600]


def test_stt_settings_have_defaults():
    assert config.get("stt.engine") == "auto" and config.get("stt.final_timeout_s") == 1.2
    assert config.get("stt.keep_open_s") == 30


def test_a_late_final_after_the_time_limit_is_still_caught():
    """F16 (11-19, 11-20: 9 times "cloud returned nothing"): a short clip's words can come after final_timeout_s.
    One extra LATE_FINAL_S wait is made while speech was recorded and no word has come yet."""
    from jarvis.stt.cloud import LATE_FINAL_S, CloudSession

    async def scenario():
        session = CloudSession("key", [])

        async def server():
            await asyncio.sleep(0.35)  # after the 0.3 s limit, inside the extra wait
            session.on_message({"type": "Turn", "end_of_turn": True, "transcript": "yes",
                                "words": [{"text": "yes", "confidence": 0.9}]})
        feeding = asyncio.create_task(server())
        result = await session.finish(timeout=0.3, expect_speech=True)
        feeding.cancel()
        return result

    assert LATE_FINAL_S >= 0.3 and asyncio.run(scenario())["text"] == "yes"


def test_the_local_model_is_loaded_while_the_cloud_answers_a_short_clip(monkeypatch):
    """F16: when the cloud returned nothing, the local model first had to load (2.7-3.3 s). On a short clip it now
    starts loading at key release, and only when it is already on disk (never a download)."""
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "test-key")
    slow = fake_cloud("")
    quick_finish = slow.finish

    async def finish(self, **kwargs):
        """An empty cloud answer comes late (its time limit), so the load ahead has time to start."""
        await asyncio.sleep(0.1)
        return await quick_finish(self, **kwargs)
    slow.finish = finish
    monkeypatch.setattr(listen, "CloudSession", slow)
    monkeypatch.setattr(listen, "PRELOAD_AFTER_S", 0.02)  # F57: the load waits this long for the cloud
    loads = []

    async def scenario(on_disk: bool):
        if on_disk:
            listen.model_dir().mkdir(parents=True, exist_ok=True)
            (listen.model_dir() / "tokens.txt").write_text("x")
        listener = listen.Listener(source_factory=FakeSource, engine="auto")
        listener.local.load = lambda: loads.append(on_disk)
        listener.local.decode = lambda pcm: "yes"
        await listener.start()
        await asyncio.sleep(0.05)
        heard = await listener.stop()
        await asyncio.sleep(0.05)
        await listener.cancel()
        return heard

    asyncio.run(scenario(False))
    assert loads == []  # not on disk: nothing loaded ahead (and nothing downloaded)
    assert asyncio.run(scenario(True)).text == "yes" and loads == [True]


def test_the_local_model_is_not_loaded_when_the_cloud_answers_in_time(monkeypatch):
    """F57 (11-21 10:49): the cloud heard "yes" in 0.54 s, but the local model loaded anyway and froze the event
    loop for 3.6 s. It now loads only if the cloud still has no text PRELOAD_AFTER_S after release."""
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "test-key")
    monkeypatch.setattr(listen, "CloudSession", fake_cloud("yes"))
    monkeypatch.setattr(listen, "PRELOAD_AFTER_S", 0.05)
    listen.model_dir().mkdir(parents=True, exist_ok=True)
    (listen.model_dir() / "tokens.txt").write_text("x")
    loads = []

    async def scenario():
        listener = listen.Listener(source_factory=FakeSource, engine="auto")
        listener.local.load = lambda: loads.append(1)
        await listener.start()
        await asyncio.sleep(0.05)
        heard = await listener.stop()
        await asyncio.sleep(0.15)  # past PRELOAD_AFTER_S
        await listener.cancel()
        return heard

    assert asyncio.run(scenario()).text == "yes" and loads == []


def test_the_tail_ends_at_once_when_you_had_finished_and_waits_while_you_speak(monkeypatch):
    """F48: the fixed 0.3 s tail after the key came up cost every turn ~0.3 s. A recording that already ends in
    quiet has no tail; one that ends mid-word listens on until the first quiet moment (at most stt.tail_s)."""
    import numpy as np

    loud = (np.ones(8000, np.int16) * 20000).tobytes()  # 0.25 s at -4 dB
    quiet = bytes(16000)

    async def tail(recorded: bytes, then: bytes | None):
        listener = listen.Listener(source_factory=FakeSource, engine="local")
        listener.audio = bytearray(recorded)

        async def more():
            await asyncio.sleep(0.08)
            if then is not None:
                listener.audio.extend(then)
        task = asyncio.create_task(more())
        ms = await listener._tail()
        await task
        return ms

    assert asyncio.run(tail(loud + quiet, None)) == 0.0  # already finished: no wait
    waited = asyncio.run(tail(quiet + loud, quiet))  # still speaking at release, quiet 80 ms later
    assert 50 <= waited < 300


def test_a_plain_yes_to_an_open_question_does_not_wait_for_the_second_ear(monkeypatch):
    """F50 (11-21: "Yes." took 0.9-1.2 s): the cloud is always unsure of one short word, so Groq was waited for.
    With a question open, a clear yes/no is used at once."""
    from jarvis.stt import whisper

    async def slow_groq(*args, **kwargs):
        await asyncio.sleep(2)
        return {"text": "yes"}

    async def scenario(is_answer):
        listener = listen.Listener(source_factory=FakeSource, engine="auto")
        listener.is_answer = is_answer
        heard = listen.Heard(text="Yes.", confidence=0.55, audio_s=1.0)
        second = asyncio.create_task(slow_groq())
        start = asyncio.get_running_loop().time()
        await listener._referee(heard, second, [])
        second.cancel()
        return asyncio.get_running_loop().time() - start, heard.referee

    monkeypatch.setattr(whisper, "need_second", lambda text, confidence, audio_s: True)
    took, why = asyncio.run(scenario(lambda text: text.lower().strip(".") == "yes"))
    assert took < 0.5 and why == "an answer to the open question"


def test_a_question_warms_the_hearing_once_and_a_turn_takes_that_session(monkeypatch):
    """F53: after 30 s idle the cloud needed ~1.2 s to connect, so a short "yes" waited. Jarvis warms it when it
    asks; only one session ever (F5)."""
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "test-key")
    cloud = fake_cloud("yes")
    cloud.opened = 0
    monkeypatch.setattr(listen, "CloudSession", cloud)

    async def scenario():
        listener = listen.Listener(source_factory=FakeSource, engine="auto")
        await listener.prewarm()
        await listener.prewarm()  # a second question while it is kept: nothing new
        kept = listener.warm
        await listener.start()
        heard = await listener.stop()
        await listener.cancel()
        return kept, heard

    kept, heard = asyncio.run(scenario())
    assert kept is not None and cloud.opened == 1 and heard.text == "yes"


def test_spelled_letters_become_the_word():
    """F28 (11-20 22:46): "it's d o n t" and "d o n apostrophe t" corrections weren't understood."""
    assert repair.join_spelled("it's d o n t not drawn") == "it's dont not drawn"
    assert repair.join_spelled("d o n apostrophe t") == "don't"
    assert repair.join_spelled("send a message to X") == "send a message to X"  # single letters stay
