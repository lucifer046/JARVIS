"""Voice out: clause splitting, the speaker queue (without a sound card), earcons, silence trim, the voice model
(Supertonic 3, D227): one call per clause, Hindi words for it, and a real synthesis when the model is installed."""

import asyncio
from pathlib import Path

import numpy as np
import pytest

from jarvis.audio.output import EARCONS, RATE, Speaker, earcon
from jarvis.tts import supertonic
from jarvis.tts.streamer import MAX_WORDS, clauses

# read before any test swaps JARVIS_HOME: the real model, only read (never written) by test_real_voice_synth_and_cache
REAL_MODEL = Path.home() / ".jarvis" / "models" / supertonic.MODEL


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
    trimmed = supertonic.trim(speech, rate)
    assert len(trimmed) == int(0.03 * rate) + 200 + int(0.12 * rate) - 1
    assert supertonic.trim(np.zeros(10, np.float32), rate).size == 10  # all silence: left alone


@pytest.mark.skipif(not supertonic.model_ready(REAL_MODEL), reason="no Supertonic model on this machine")
def test_real_voice_synth_and_cache(temp_jarvis_home, monkeypatch):
    """The real model (read from ~/.jarvis/models; the disk cache goes to the test's own home)."""
    monkeypatch.setattr(supertonic, "model_dir", lambda: REAL_MODEL)
    voice = supertonic.Voice("M1", steps=2)
    assert voice.rate == RATE == 44100  # the speaker opens at the voice's own rate: nothing is resampled
    samples = voice.synth("Opening Chrome.")
    assert samples.dtype == np.float32 and 0.3 < len(samples) / voice.rate < 3
    assert np.abs(samples).max() <= supertonic.PEAK + 1e-6  # never louder than full scale
    assert np.allclose(voice._render("Opening Chrome."), samples, atol=1e-3)  # the fixed seed: the same sound again
    again = voice.synth("Opening Chrome.")  # from the disk cache now
    assert np.allclose(samples, again, atol=1e-3)
    voice.configure(speed=1.4)  # faster = shorter
    assert len(voice._render("Opening Chrome.")) < len(samples)
    voice.prewarm()
    assert "Done." in voice.memory
    with pytest.raises(ValueError):
        voice.configure(name="Z9")


def test_the_ten_voice_slots_are_kept():
    """The same F1-F5 / M1-M5 names as ever: saved settings, the characters' voices and every picker use them."""
    assert supertonic.VOICES == [f"{g}{n}" for g in "FM" for n in range(1, 6)]


def fake_voice(calls: list):
    """A Voice whose model only notes how it was called (and the random state it would start from)."""
    class FakeTTS:
        def synthesize(self, text, **given):
            """Note the call."""
            calls.append((text, given["lang"], given["total_steps"], float(np.random.random())))
            return np.full(4410, 0.5, np.float32), None

    voice = supertonic.Voice.__new__(supertonic.Voice)
    voice.tts, voice.rate, voice.style, voice.name, voice.steps, voice.speed = FakeTTS(), 44100, None, "M1", 8, 1.0
    voice.memory = {}
    return voice


def test_a_mixed_clause_is_one_call_with_no_language():
    """D227 (the owner's choice C): the voice changed between words when each language was its own call (F120). One
    call per clause, no language label, 8 steps, and every call from the same random state."""
    calls = []
    voice = fake_voice(calls)
    voice._render("theek hai, WhatsApp khol diya")
    voice._render("Opening Chrome.")
    assert [c[:3] for c in calls] == [("ठीक है, WhatsApp खोल दिया", "na", 8), ("Opening Chrome.", "na", 8)]
    assert calls[0][3] == calls[1][3]


def test_the_quality_is_kept_in_its_range_and_drops_old_phrases():
    voice = fake_voice([])
    voice.memory = {"Done.": np.zeros(1)}
    voice.configure(steps=40)
    assert voice.steps == supertonic.STEPS_MAX and voice.memory == {}
    assert voice._key("Done.") != (voice.configure(steps=4) or voice._key("Done."))  # a clip per quality


def test_hinglish_is_written_in_devanagari_for_the_voice_only_when_it_is_clearly_hindi():
    """F120: Hinglish read as English was garbled. Runs of known Hindi words become Devanagari; words that are also
    English ("to", "the", "main") change only next to clearly Hindi ones; English is never touched."""
    from jarvis.tts import hindi

    assert hindi.for_speech("theek hai, WhatsApp khol diya") == "ठीक है, WhatsApp खोल दिया"
    assert hindi.for_speech("Send it to the group in the main hall.") == "Send it to the group in the main hall."
    assert hindi.for_speech("kya main aa sakta hoon") == "क्या मैं aa सकता हूँ"  # "aa": unknown, stays
    assert hindi.for_speech("Done. Hai.") == "Done. Hai."  # a lone word is never changed


def test_a_hindi_song_name_in_an_english_reply_is_spoken_in_hindi():
    """F126: "Here is your song Tu Shayar Hai …": the name in Hindi, the English around it never touched."""
    from jarvis.tts import hindi

    assert hindi.for_speech("Searched YouTube for tu shayar hai main teri shayri in a new tab.") == \
        "Searched YouTube for तू शायर है मैं तेरी शायरी in a new tab."
    assert hindi.for_speech("Here is your song Saiyaara.") == "Here is your song सैयारा."
    assert hindi.for_speech("Open the bina file") == "Open the बिना file"  # "the" stays English


def test_hindi_words_the_user_just_said_are_spoken_in_hindi(monkeypatch):
    """F126: Groq's Devanagari words are remembered with their English-letter spelling; a reply quoting them is
    spoken in Hindi. A remembered word that is also English never makes English Hindi."""
    from jarvis.services import speaking
    from jarvis.stt import whisper
    from jarvis.tts import hindi

    monkeypatch.setattr(whisper, "HEARD", {})
    whisper.remember_hindi("चन्ना मेरेया गाना चलाओ")
    assert whisper.HEARD["channa"] == "चन्ना" and whisper.HEARD["mereya"] == "मेरेया"
    speaking._learn_hindi()
    assert hindi.for_speech("Playing Channa Mereya on YouTube.") == "Playing चन्ना मेरेया on YouTube."
    monkeypatch.setattr(hindi, "LEARNED", {"main": "मैं"})
    assert hindi.for_speech("the main hall") == "the main hall"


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
    """F120 (D156): every caption and the saved reply are in English letters (the voice keeps the Devanagari, D227)."""
    from jarvis.services import speaking

    assert speaking.shown("ठीक है, WhatsApp खोल दिया") == "thik hai, WhatsApp khol diya"
    assert speaking.shown("Opening Chrome.") == "Opening Chrome."


def test_the_voice_gets_devanagari_and_the_captions_english_letters(monkeypatch):
    """D227: Supertonic speaks Hindi from Devanagari, so the voice gets the words as written, for a whole reply and for
    one streamed as it is written; every caption stays in English letters (F120)."""
    from jarvis.core.events import Bus, VoiceState
    from jarvis.services import speaking
    from jarvis.services.conversation import Conversation

    spoken, captions = [], []

    class FakeSpeech:
        async def say(self, text, on_clause=None):
            spoken.append(text)
            on_clause(text, 0)

        async def say_stream(self, chunks, on_clause=None):
            spoken.append("".join([chunk async for chunk in chunks]))
            on_clause(spoken[-1], 0)

    async def scenario():
        conv = Conversation(Bus(), VoiceState(Bus()))
        monkeypatch.setattr(conv.bus, "publish", lambda event, **given: captions.append(given["text"])
                            if event == "caption" else None)
        conv.current = {"marks": {}, "start": 0.0}
        conv.speech = FakeSpeech()
        monkeypatch.setattr(speaking, "quiet", lambda conv: False)
        await speaking.say(conv, "ठीक है, WhatsApp खोल दिया")

        async def answer():
            yield "Asha wrote: "
            yield "ठीक है"
        await speaking.say_stream(conv, answer())

    asyncio.run(scenario())
    assert spoken == ["ठीक है, WhatsApp खोल दिया", "Asha wrote: ठीक है"]
    assert captions == ["thik hai, WhatsApp khol diya", "Asha wrote: thik hai"]
