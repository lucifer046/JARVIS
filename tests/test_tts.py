"""Voice out: clause splitting, the speaker queue (without a sound card), earcons, silence trim, the voice model."""

import asyncio

import numpy as np
import pytest

from jarvis.audio.output import EARCONS, Speaker, earcon
from jarvis.tts import supertonic
from jarvis.tts.streamer import MAX_WORDS, clauses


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
        assert 0.04 < len(sound) / 44100 < 0.3
        assert abs(sound[0]) < 0.01 and abs(sound[-1]) < 0.01  # faded in and out


def test_trim_removes_padding_but_keeps_an_edge():
    rate = 1000
    speech = np.concatenate([np.zeros(500), np.full(200, 0.5), np.zeros(500)]).astype(np.float32)
    trimmed = supertonic.trim(speech, rate)
    assert len(trimmed) == int(0.03 * rate) + 200 + int(0.12 * rate) - 1
    assert supertonic.trim(np.zeros(10, np.float32), rate).size == 10  # all silence: left alone


@pytest.mark.skipif(not supertonic.model_ready(supertonic.AUREN_COPY), reason="no Supertonic model on this machine")
def test_real_voice_synth_and_cache(temp_jarvis_home):
    voice = supertonic.Voice("M1", steps=2)
    samples = voice.synth("Opening Chrome.")
    assert samples.dtype == np.float32 and 0.3 < len(samples) / voice.rate < 3
    assert np.abs(samples).max() <= supertonic.PEAK + 1e-6  # never louder than full scale
    again = voice.synth("Opening Chrome.")  # from the disk cache now
    assert np.allclose(samples, again, atol=1e-3)
    voice.prewarm()
    assert "Done." in voice.memory
    with pytest.raises(ValueError):
        voice.configure(name="Z9")


def test_each_part_of_a_clause_is_said_by_its_own_language():
    """F120: Devanagari words go to the Hindi voice, English words (app names) to the English one, in order."""
    from jarvis.tts import hindi
    from jarvis.tts.streamer import clauses

    assert hindi.pieces("नमस्ते, कैसे हैं?") == [("नमस्ते, कैसे हैं?", "hi")]
    assert hindi.pieces("ठीक है, WhatsApp खोल दिया") == [("ठीक है,", "hi"), ("WhatsApp", "en"), ("खोल दिया", "hi")]
    assert hindi.pieces("Done.") == [("Done.", "en")]
    assert clauses("मैं आऊंगा। आप कब आएंगे") == ["मैं आऊंगा।", "आप कब आएंगे"]  # the Hindi full stop ends a sentence


def test_hinglish_is_written_in_devanagari_for_the_voice_only_when_it_is_clearly_hindi():
    """F120: Hinglish read by the English voice was garbled. Runs of known Hindi words become Devanagari; words that
    are also English ("to", "the", "main") change only next to clearly Hindi ones; English is never touched."""
    from jarvis.tts import hindi

    assert hindi.for_speech("theek hai, WhatsApp khol diya") == "ठीक है, WhatsApp खोल दिया"
    assert hindi.for_speech("Send it to the group in the main hall.") == "Send it to the group in the main hall."
    assert hindi.for_speech("kya main aa sakta hoon") == "क्या मैं aa सकता हूँ"  # "aa": unknown, stays
    assert hindi.for_speech('Karan says "ye to ekadam khun kharaba vali vibe hai".') == \
        'Karan says "ये तो एकदम ख़ून ख़राब वाली vibe है".'
    assert hindi.for_speech("Done. Hai.") == "Done. Hai."  # a lone word is never changed


def test_a_mixed_clause_is_rendered_in_parts_and_joined(monkeypatch):
    """F120: one Supertonic call per language part, each with its own lang, joined with a short gap."""
    calls = []

    class FakeTTS:
        def synthesize(self, text, lang, **_):
            calls.append((text, lang))
            return np.full(4410, 0.5, np.float32), None

    voice = supertonic.Voice.__new__(supertonic.Voice)
    voice.tts, voice.rate, voice.style, voice.steps, voice.speed = FakeTTS(), 44100, None, 2, 1.0
    samples = voice._render("theek hai, WhatsApp khol diya")
    assert calls == [("ठीक है,", "hi"), ("WhatsApp", "en"), ("खोल दिया", "hi")]
    assert len(samples) > 3 * 4000
    calls.clear()
    voice._render("Opening Chrome.")
    assert calls == [("Opening Chrome.", "en")]  # all English: one call, as before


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
    """F120 (D156): a Hindi reply is spoken in Devanagari but every caption and the saved reply are Hinglish."""
    from jarvis.services import speaking

    assert speaking.shown("ठीक है, WhatsApp खोल दिया") == "thik hai, WhatsApp khol diya"
    assert speaking.shown("Opening Chrome.") == "Opening Chrome."


def test_a_hindi_song_name_in_an_english_reply_is_spoken_in_hindi():
    """F126 (owner, 11-22): "Here is your song Tu Shayar Hai Main Teri Shayari" = English voice, then the name in
    the Hindi voice. One-word titles too; English around them is never touched."""
    from jarvis.tts import hindi

    assert hindi.for_speech("Searched YouTube for tu shayar hai main teri shayri in a new tab.") == \
        "Searched YouTube for तू शायर है मैं तेरी शायरी in a new tab."
    assert hindi.for_speech("Here is your song Saiyaara.") == "Here is your song सैयारा."
    assert hindi.for_speech("Open the bina file") == "Open the बिना file"  # "the" stays English
    assert hindi.for_speech("Send it to the main hall.") == "Send it to the main hall."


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
