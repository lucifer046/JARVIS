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
            Fake.made = self

        async def open(self):
            """Connect, or fail like a bad key."""
            if fail:
                raise ConnectionError("AssemblyAI refused the session: Invalid API key")

        def feed(self, chunk):
            """Accept audio."""

        async def finish(self, timeout=2.0):
            """Return the 'heard' text with a word list."""
            words = [{"text": w, "confidence": confidence} for w in text.split()]
            return {"text": text, "words": words, "final_ms": 150.0, "confidence": confidence if words else None}

        async def close(self):
            """Nothing to close."""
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


def test_stt_settings_have_defaults():
    assert config.get("stt.engine") == "auto" and config.get("stt.final_timeout_s") == 1.2
