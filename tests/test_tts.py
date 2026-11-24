"""Voice out: clause splitting, the speaker queue (without a sound card), earcons, silence trim, the voice model
(Phonon, D178): its speed mapping, its 10 slots, and a real synthesis when the model is installed on this machine."""

import asyncio
from pathlib import Path

import numpy as np
import pytest

from jarvis.audio.output import EARCONS, RATE, Speaker, earcon
from jarvis.tts import phonon
from jarvis.tts.streamer import MAX_WORDS, clauses

# read before any test swaps JARVIS_HOME: the real model, only read (never written) by test_real_voice_synth_and_cache
REAL_MODEL = Path.home() / ".jarvis" / "models" / phonon.MODEL


def test_clauses_split_for_fast_first_audio():
    assert clauses("Yes, sir.") == ["Yes, sir."]  # too short to split
    assert clauses("Opening Chrome on workspace two, and moving the terminal. Done!") == [
        "Opening Chrome on workspace two,", "and moving the terminal.", "Done!"]
    long = " ".join(["word"] * 40) + "."
    assert all(len(c.split()) <= MAX_WORDS for c in clauses(long))
    assert clauses("   ") == []


def test_speaker_plays_in_order_and_stop_is_instant():
    """Drive the sound-card callback by hand: no real device needed."""
    async def scenario():
        speaker = Speaker(rate=1000)
        first = speaker.play(np.ones(30, np.float32))
        second = speaker.play(np.full(30, 0.5, np.float32))
        out = np.zeros((20, 1), np.float32)
        speaker._fill(out, 20, None, None)  # 20 of the first 30 samples
        assert out[:, 0].tolist() == [1.0] * 20
        speaker._fill(out, 20, None, None)  # last 10 of first, 10 of second
        assert out[:10, 0].tolist() == [1.0] * 10 and out[10:, 0].tolist() == [0.5] * 10
        await asyncio.sleep(0)  # let the "finished" callback run
        assert first.done() and first.result() is True
        speaker.stop()  # the rest of the second clip is dropped
        await asyncio.sleep(0)
        assert second.result() is False
        speaker._fill(out, 20, None, None)
        assert not out.any() and speaker.silent_after_stop_ms is not None and not speaker.busy

    asyncio.run(scenario())


def test_earcons_are_short_and_click_free():
    for name in EARCONS:
        sound = earcon(name)
        assert 0.04 < len(sound) / RATE < 0.3
        assert abs(sound[0]) < 0.01 and abs(sound[-1]) < 0.01  # faded in and out


def test_trim_removes_padding_but_keeps_an_edge():
    rate = 1000
    speech = np.concatenate([np.zeros(500), np.full(200, 0.5), np.zeros(500)]).astype(np.float32)
    trimmed = phonon.trim(speech, rate)
    assert len(trimmed) == int(0.03 * rate) + 200 + int(0.12 * rate) - 1
    assert phonon.trim(np.zeros(10, np.float32), rate).size == 10  # all silence: left alone


@pytest.mark.skipif(not phonon.model_ready(REAL_MODEL), reason="no Phonon model on this machine")
def test_real_voice_synth_and_cache(temp_jarvis_home, monkeypatch):
    """The real model (read from ~/.jarvis/models; the disk cache goes to the test's own home)."""
    monkeypatch.setattr(phonon, "model_dir", lambda: REAL_MODEL)
    voice = phonon.Voice("M1")
    assert voice.rate == RATE == 24000  # the speaker opens at the voice's own rate: nothing is resampled
    samples = voice.synth("Opening Chrome.")
    assert samples.dtype == np.float32 and 0.3 < len(samples) / voice.rate < 3
    assert np.abs(samples).max() <= phonon.PEAK + 1e-6  # never louder than full scale
    again = voice.synth("Opening Chrome.")  # from the disk cache now
    assert np.allclose(samples, again, atol=1e-3)
    voice.configure(speed=1.25)  # faster = shorter
    assert len(voice._render("Opening Chrome on workspace two.")) < len(phonon.Voice("M1")._render(
        "Opening Chrome on workspace two."))
    voice.prewarm()
    assert "Done." in voice.memory
    with pytest.raises(ValueError):
        voice.configure(name="Z9")


def test_the_ten_voice_slots_are_kept():
    """D178: the same F1-F5 / M1-M5 names as before (saved settings, the characters' voices and every picker use
    them), each one Phonon voice, all different."""
    assert phonon.VOICES == [f"{g}{n}" for g in "FM" for n in range(1, 6)]
    assert len({name for name, _ in phonon.VOICE_NAMES.values()}) == 10


def test_speed_maps_to_phonon_duration_and_is_kept_in_its_range():
    """Phonon has no speed knob: duration_delta, from the table measured on this PC. Normal speed changes nothing,
    faster is a smaller delta, and an asked speed outside 0.8-1.25 is held at the edge."""
    assert phonon.speed_delta(1.0) == 0.0
    deltas = [phonon.speed_delta(s) for s in (0.8, 0.9, 1.0, 1.1, 1.2, 1.25)]
    assert deltas == sorted(deltas, reverse=True)

    class FakeTTS:
        conditions: list = []

        def set_conditions(self, conditions):
            self.conditions.append(conditions)

    voice = phonon.Voice.__new__(phonon.Voice)
    voice.tts, voice.speed, voice.name = FakeTTS(), -1.0, "M1"
    voice.configure(speed=1.5)
    assert voice.speed == phonon.SPEED_MAX and voice.tts.conditions[-1] == {"duration_delta": -0.45}
    voice.configure(speed=1.25)  # the same speed again: the model isn't touched
    assert len(voice.tts.conditions) == 1


def test_the_hindi_full_stop_still_ends_a_sentence():
    assert clauses("मैं आऊंगा। आप कब आएंगे") == ["मैं आऊंगा।", "आप कब आएंगे"]


# ---------- what is kept as the turn's reply (services/speaking.py, F108) ----------

def test_the_saved_reply_is_the_brains_words_never_a_progress_line():
    """F108 (11-21 20:58: turns.jsonl kept "Working on it." as the inbox check's reply): a progress line is never
    the turn's reply, and an answer cut off by the owner's next words is still saved."""
    from jarvis.core.events import Bus, VoiceState
    from jarvis.services import speaking
    from jarvis.services.conversation import Conversation

    async def scenario():
        conv = Conversation(Bus(), VoiceState(Bus()))
        conv.current = {"marks": {}, "start": 0.0}
        conv.speech = None  # text only: no sound card needed
        await speaking.say(conv, "Working on it.", progress=True)
        assert conv.current.get("reply") is None and conv.last_reply == ""

        async def answer():
            yield "You have two mails that matter. "
            raise asyncio.CancelledError  # the owner spoke: the answer is cut off here

        with pytest.raises(asyncio.CancelledError):
            await speaking.say_stream(conv, answer())
        return conv.current["reply"]

    assert asyncio.run(scenario()) == "You have two mails that matter."


def test_the_screen_shows_a_hindi_reply_in_english_letters():
    """F120 (D156): every caption and the saved reply are in English letters (and, since D178, the voice too)."""
    from jarvis.services import speaking

    assert speaking.shown("ठीक है, WhatsApp खोल दिया") == "thik hai, WhatsApp khol diya"
    assert speaking.shown("Opening Chrome.") == "Opening Chrome."


def test_the_voice_is_given_english_letters(monkeypatch):
    """D178: Phonon speaks English only, so a reply in Devanagari reaches the voice in English letters (it would be
    nonsense otherwise), both for a whole reply and for one streamed as it is written."""
    from jarvis.core.events import Bus, VoiceState
    from jarvis.services import speaking
    from jarvis.services.conversation import Conversation

    spoken = []

    class FakeSpeech:
        async def say(self, text, on_clause=None):
            spoken.append(text)

        async def say_stream(self, chunks, on_clause=None):
            spoken.append("".join([chunk async for chunk in chunks]))

    async def scenario():
        conv = Conversation(Bus(), VoiceState(Bus()))
        conv.current = {"marks": {}, "start": 0.0}
        conv.speech = FakeSpeech()
        monkeypatch.setattr(speaking, "quiet", lambda conv: False)
        await speaking.say(conv, "ठीक है, WhatsApp खोल दिया")

        async def answer():
            yield "Asha wrote: "
            yield "ठीक है"
        await speaking.say_stream(conv, answer())

    asyncio.run(scenario())
    assert spoken == ["thik hai, WhatsApp khol diya", "Asha wrote: thik hai"]
