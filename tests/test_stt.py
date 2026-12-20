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


def run_turn(monkeypatch, cloud):
    """One push-to-talk turn with the given fake cloud (and no Groq key); returns the Heard."""
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "test-key")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(listen, "CloudSession", cloud)
    repair.vocab_file().write_text("Rekha Verma\nIIKT\n")

    async def scenario():
        listener = listen.Listener(source_factory=FakeSource)
        await listener.start()
        await asyncio.sleep(0.05)  # let the (fake) connection finish
        return await listener.stop()

    return asyncio.run(scenario())


def test_listener_cloud_path_repairs_unsure_names(monkeypatch):
    heard = run_turn(monkeypatch, fake_cloud("open Reka Verma chat", confidence=0.5))
    assert heard.engine == "cloud"
    assert heard.text == "open Rekha Verma chat" and heard.raw == "open Reka Verma chat"
    assert heard.unsure  # 0.5 < 0.55: Jarvis would ask "Did you say …?"
    assert listen.CloudSession.made.keyterms[:2] == ["Rekha Verma", "IIKT"]  # vocab sent first (study words after)


def test_a_fairly_sure_cloud_turn_is_not_read_back(monkeypatch):
    """F268 (12-01 16:05): "just go ahead" at 0.74 got "Did you say: just go ahead?". A second UNSURE_BELOW (0.8, for
    waiting on Groq) had overwritten the 0.55 one; the wait has its own name now."""
    heard = run_turn(monkeypatch, fake_cloud("just go ahead", confidence=0.74))
    assert heard.engine == "cloud" and not heard.unsure
    assert listen.UNSURE_BELOW == 0.55 and listen.WAIT_LONGER_BELOW == 0.8
    from jarvis.brain.fastpath import control
    assert control.match("Just go ahead.") == "yes"  # and the words themselves are a yes


def test_known_group_names_are_added_to_the_keyterms(monkeypatch):
    """F1: "All Zonal Coordinators" was heard as "personal coordinators": the group names go to the cloud too,
    after your own vocabulary, and a failing name source never stops listening."""
    terms = repair.keyterms(extra=["IIKT", "All Zonal Coordinators"])  # after your names, before study words
    assert terms.index("All Zonal Coordinators") == terms.index("lecture") - 1
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "test-key")
    monkeypatch.setattr(listen, "CloudSession", fake_cloud("hi"))
    repair.vocab_file().write_text("Rekha Verma\nIIKT\n")

    async def scenario(extra):
        listener = listen.Listener(source_factory=FakeSource)
        listener.extra_terms = extra
        await listener.start()
        await asyncio.sleep(0.05)
        await listener.stop()
        await listener.cancel()

    asyncio.run(scenario(lambda: ["All Zonal Coordinators", "IIKT"]))
    assert listen.CloudSession.made.keyterms[:3] == ["Rekha Verma", "IIKT", "All Zonal Coordinators"]
    asyncio.run(scenario(lambda: 1 / 0))
    assert listen.CloudSession.made.keyterms[:3] == ["Rekha Verma", "IIKT", "lecture"]  # no extra names


def test_only_one_cloud_session_is_open_and_a_busy_refusal_is_tried_again(monkeypatch):
    """F5 (11-17 02:07): "Too many concurrent sessions": the old session was still closing while a new one opened.
    The new one now waits for the old one to close, and that refusal is tried once more."""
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


def test_no_local_engine_runs_when_the_cloud_fails(monkeypatch):
    """D176: the local Parakeet fallback is gone. A failed cloud with no Groq answer is a turn that heard nothing,
    said plainly in the note, and no local model exists to load."""
    heard = run_turn(monkeypatch, fake_cloud("", fail=True))
    assert heard.text == "" and heard.engine == "" and "cloud failed" in heard.note
    assert not hasattr(listen.Listener(), "local")
    with pytest.raises(ImportError):
        __import__("jarvis.stt.local")


def test_no_internet_is_said_as_unavailable_not_unheard(monkeypatch):
    """F215 (11-28 03:45): with DNS down both engines failed and seven turns got "Sorry, I didn't catch that".
    A network failure marks the turn offline; a service's refusal (a bad key) does not."""
    import socket

    class NoNetwork(fake_cloud("")):
        async def open(self):
            """Fail like a lookup with no internet."""
            raise socket.gaierror(-3, "Temporary failure in name resolution")

    heard = run_turn(monkeypatch, NoNetwork)
    assert heard.text == "" and heard.offline
    assert not run_turn(monkeypatch, fake_cloud("", fail=True)).offline  # refused: not offline
    assert not listen.no_network(TimeoutError()) and listen.no_network(OSError(101, "Network is unreachable"))


def test_listener_reports_a_broken_mic(monkeypatch):
    monkeypatch.setattr(listen, "CloudSession", fake_cloud("x"))

    async def scenario():
        listener = listen.Listener(source_factory=BrokenSource)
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
    # nothing ever comes: the time limit ends the wait (then Groq's text, if any, is used)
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
        listener = listen.Listener(source_factory=FakeSource)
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
    assert config.get("stt.final_timeout_s") == 1.2 and "engine" not in config.DEFAULTS["stt"]  # D176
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


def test_the_tail_ends_at_once_when_you_had_finished_and_waits_while_you_speak(monkeypatch):
    """F48: the fixed 0.3 s tail after the key came up cost every turn ~0.3 s. A recording that already ends in
    quiet has no tail; one that ends mid-word listens on until the first quiet moment (at most stt.tail_s)."""
    import numpy as np

    loud = (np.ones(8000, np.int16) * 20000).tobytes()  # 0.25 s at -4 dB
    quiet = bytes(16000)

    async def tail(recorded: bytes, then: bytes | None):
        listener = listen.Listener(source_factory=FakeSource)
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
        listener = listen.Listener(source_factory=FakeSource)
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
        listener = listen.Listener(source_factory=FakeSource)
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


def test_study_words_reach_both_engines_after_your_names():
    """F305 (12-03): "REST API" was heard as "Parashat API". The study words go to the cloud's keyterms and
    Whisper's prompt, after your own names, so they are the first cut when the list is full."""
    from jarvis.stt import repair, whisper
    terms = repair.keyterms(extra=["Tech Wing"])
    assert terms.index("Jarvis") < terms.index("Tech Wing") < terms.index("REST API") and "lecture" in terms
    assert len(repair.keyterms(limit=5)) == 5 and "REST API" not in repair.keyterms(limit=5)
    assert "REST API" in whisper.prompt(repair.vocabulary() + repair.study_terms())


def test_an_empty_turn_says_why_nothing_was_heard(monkeypatch):
    """F330 (seen on another computer): every turn was logged "heard '' via nothing" with no reason. The first true
    cause is named: no internet, no key at all, a silent mic, a clipping mic, a failed service; else none."""
    from jarvis.core import config

    keys = {"GROQ_API_KEY": "k"}
    monkeypatch.setattr(config, "secret", lambda name: keys.get(name))
    loud = {"peak_db": -6.0, "clipping_pct": 0.0}
    assert listen.why_unheard(listen.Heard(offline=True)) == "no internet"
    assert listen.why_unheard(listen.Heard(mic={"peak_db": -50.0})) == "too quiet"
    assert listen.why_unheard(listen.Heard(mic={"peak_db": 0.0, "clipping_pct": 3.0})) == "clipping"
    assert listen.why_unheard(listen.Heard(mic=loud, note="cloud failed (TimeoutError: )")) == "speech service failed"
    assert listen.why_unheard(listen.Heard(mic=loud)) == ""  # sound, answers, just no words
    keys.clear()
    assert listen.why_unheard(listen.Heard(mic=loud)) == "no speech key"
    assert set(listen.UNHEARD_SAY) == set(listen.UNHEARD_REASONS)


def test_a_full_scale_peak_counts_as_sound_not_silence():
    """F330: a peak of exactly 0.0 dB (a hot mic) was read as -99 dB (0.0 is falsy), so Groq was never asked."""
    assert listen.loud_enough(listen.Heard(mic={"peak_db": 0.0}))
    assert not listen.loud_enough(listen.Heard(mic={"peak_db": None})) and not listen.loud_enough(listen.Heard())
    assert not listen.loud_enough(listen.Heard(mic={"peak_db": -45.0}))


# ---------- key health (F493) ----------

def test_a_refused_key_shows_as_not_working_rests_and_a_new_key_clears_it(monkeypatch):
    """F493 (12-19 to 12-21): Groq refused the key (401) on every voice turn while Settings said "set"."""
    from jarvis.ipc import commands

    config.key_refused("GROQ_API_KEY", "Groq refused the key (401)")
    assert config.key_health()["GROQ_API_KEY"]["ok"] is False and config.key_resting("GROQ_API_KEY")
    seen = asyncio.run(commands.Commands.cmd_settings(None, {}, "test"))
    assert seen["key_health"]["GROQ_API_KEY"] == {"ok": False, "reason": "Groq refused the key (401)"}
    monkeypatch.setattr(config, "time", type("T", (), {"time": staticmethod(lambda: 9e12)}))
    assert not config.key_resting("GROQ_API_KEY")  # half an hour on: tried again, in case it was fixed
    config.key_forget("GROQ_API_KEY")
    assert "GROQ_API_KEY" not in config.key_health()
    config.key_worked("ASSEMBLYAI_API_KEY")
    assert config.key_health()["ASSEMBLYAI_API_KEY"]["ok"] is True


def test_a_key_check_says_not_set_and_refuses_keys_it_cant_check():
    assert asyncio.run(listen.check_key("GROQ_API_KEY")) == "not set"
    with pytest.raises(ValueError):
        asyncio.run(listen.check_key("NTFY_TOPIC"))
