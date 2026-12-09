"""Voice out: clause splitting, the speaker queue (without a sound card), earcons, silence trim, the voice model
(Supertonic 3, D227): one call per clause, Hindi words for it, and a real synthesis when the model is installed."""

import asyncio
from pathlib import Path

import numpy as np
import pytest

from jarvis.audio.output import EARCONS, RATE, Speaker, earcon
from jarvis.tts import engine, supertonic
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


def test_a_sound_server_that_hangs_cannot_hold_up_the_stop(monkeypatch):
    """F365 (12-09 14:38): at a shutdown PipeWire stops with Jarvis; a stream close that hangs on it held the
    whole stop until systemd killed Jarvis. The close is given CLOSE_WAIT_S in its own thread."""
    import threading
    import time

    from jarvis.audio import output

    release = threading.Event()

    class StuckStream:
        def close(self):
            release.wait(5)  # a sound server that never answers

    monkeypatch.setattr(output, "CLOSE_WAIT_S", 0.2)
    speaker = Speaker(rate=1000)
    speaker.stream = StuckStream()
    started = time.monotonic()
    speaker.close()
    assert time.monotonic() - started < 1 and speaker.stream is None
    release.set()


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
    assert voice._key("Done.") in voice.memory
    with pytest.raises(ValueError):
        voice.configure(name="Z9")


def test_the_ten_voice_slots_are_kept():
    """The same F1-F5 / M1-M5 names as ever: saved settings, the characters' voices and every picker use them."""
    assert supertonic.VOICES == [f"{g}{n}" for g in "FM" for n in range(1, 6)]


def fake_voice(calls: list):
    """A Voice whose model only notes how it was called (and the random state it would start from)."""
    class FakeTTS:
        model = type("Model", (), {"text_processor": type("Check", (), {  # F322's letter check: all letters fine
            "validate_text": staticmethod(lambda text: (True, []))})})

        def synthesize(self, text, **given):
            """Note the call."""
            calls.append((text, given["lang"], given["total_steps"], float(np.random.random())))
            return np.full(4410, 0.5, np.float32), None

    voice = supertonic.Voice.__new__(supertonic.Voice)
    voice.tts, voice.rate, voice.style, voice.name, voice.steps, voice.speed = FakeTTS(), 44100, None, "M1", 8, 1.0
    voice.memory, voice.styles = {}, {name: None for name in supertonic.VOICES}  # styles: no real voice files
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


def test_the_quality_is_kept_in_its_range_and_each_setting_has_its_own_clips():
    voice = fake_voice([])
    voice.configure(steps=40)
    assert voice.steps == supertonic.STEPS_MAX
    assert voice._key("Done.") != (voice.configure(steps=4) or voice._key("Done."))  # a clip per quality


def test_switching_back_to_a_voice_renders_nothing_again(temp_jarvis_home):
    """F341: a voice change dropped the fixed phrases and rendered all 8 again before the character's hello. They
    are kept by voice now, and a voice used once warms from the disk cache: nothing is rendered twice."""
    calls = []
    voice = fake_voice(calls)
    voice.prewarm()
    assert len(calls) == len(supertonic.FIXED_PHRASES)
    voice.configure(name="F1")
    voice.prewarm()
    voice.configure(name="M1")
    voice.prewarm()
    assert len(calls) == 2 * len(supertonic.FIXED_PHRASES)  # M1 again: from memory
    voice.memory = {}  # Jarvis restarted: the disk cache still has them
    voice.prewarm()
    assert len(calls) == 2 * len(supertonic.FIXED_PHRASES) and voice._key("Done.") in voice.memory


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
        voice = type("SupertonicLike", (), {"hindi": True})  # D237: Supertonic speaks Hindi, so no English letters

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


# ---------- which voice model a computer gets (D237): Supertonic 3 on strong CPUs, Phonon 31M on weak ones ----------

STRONG = {"threads": 16, "ram_gb": 14.9, "avx2": True, "loop_ms": 13.0}  # the owner's Ryzen 9 8945HS


@pytest.mark.parametrize(("change", "reason"), [({"threads": 4}, "4 CPU threads"), ({"ram_gb": 3.7}, "3.7 GB"),
                                                ({"avx2": False}, "no AVX2"), ({"loop_ms": 55.0}, "slow CPU core")])
def test_any_weak_sign_picks_phonon_and_says_why(change, reason):
    name, why = engine.pick({**STRONG, **change})
    assert name == "phonon" and reason in why


def test_a_strong_computer_keeps_supertonic_and_unknown_ram_is_no_reason():
    assert engine.pick(STRONG)[0] == "supertonic"
    assert engine.pick({**STRONG, "ram_gb": 0})[0] == "supertonic"  # /proc/meminfo unreadable: not a weak sign


def test_the_saved_choice_is_read_without_tomlkit():
    """setup.py reads voice.engine before any library is installed (tomllib); anything odd counts as not decided."""
    from jarvis.core import config

    assert engine.saved() == "auto"  # no config.toml yet
    config.set_value("voice.engine", "phonon")
    assert engine.saved() == "phonon"
    config.set_value("voice.engine", "kokoro")
    assert engine.saved() == "auto"


def test_the_daemon_loads_the_installed_voice(monkeypatch):
    """The saved engine if its library is there; else whichever is installed (Supertonic first); else none."""
    from jarvis.core import config

    have = {"supertonic"}
    monkeypatch.setattr(engine, "installed", lambda name: name in have)
    config.set_value("voice.engine", "phonon")
    assert engine.current() == "supertonic" and engine.rate() == 44100  # phonon chosen but not installed
    have.add("phonon")
    assert engine.current() == "phonon" and engine.rate() == 24000  # the speaker opens at Phonon's own rate
    have.clear()
    assert engine.current() is None


def test_both_voices_have_the_same_ten_slots_and_the_same_interface():
    from jarvis.tts import phonon

    assert supertonic.VOICES == phonon.VOICES == engine.VOICES
    for module in (supertonic, phonon):
        assert engine.module(module.ENGINE) is module
        assert all(hasattr(module, name) for name in ("Voice", "ensure_model", "model_ready", "model_dir", "trim"))
    assert supertonic.Voice.hindi and not phonon.Voice.hindi
    with pytest.raises(ValueError):
        engine.module("kokoro")


def fake_phonon(calls: list):
    """A Phonon Voice whose model only notes what it was asked to say and its speed condition."""
    from jarvis.tts import phonon

    class FakeTTS:
        def synth(self, text, voice):
            """Note the call."""
            calls.append((text, voice))
            return np.full(2400, 0.5, np.float32)

        def set_conditions(self, conditions):
            """Note the speed condition."""
            calls.append(("conditions", conditions["duration_delta"]))

    voice = phonon.Voice.__new__(phonon.Voice)
    voice.tts, voice.rate, voice.name, voice.speed, voice.memory = FakeTTS(), 24000, "M1", -1.0, {}
    return voice


def test_phonon_takes_supertonics_quality_but_ignores_it(temp_jarvis_home):
    """Callers give both voices the same arguments (name, steps, speed); steps changes nothing for Phonon."""
    calls = []
    voice = fake_phonon(calls)
    voice.configure("F2", 4, 2.0)  # speed beyond Phonon's range is held at 1.25x
    assert (voice.name, voice.steps, voice.speed) == ("F2", 4, 1.25) and calls == [("conditions", -0.45)]
    voice.synth("Volume 40%.")
    assert calls[-1] == ("Volume 40 percent.", "F2")  # F282: said the way a person would
    assert voice.synth("...").size and calls[-1] == ("Volume 40 percent.", "F2")  # only marks: never sent


def test_phonon_gets_english_letters_and_supertonic_gets_devanagari():
    """Phonon is English only: Devanagari would be read as nonsense (D178), so it gets the words in English
    letters; Supertonic says Hindi from the Devanagari (D227)."""
    from types import SimpleNamespace

    from jarvis.services import speaking

    conv = SimpleNamespace(speech=SimpleNamespace(voice=SimpleNamespace(hindi=False)))
    assert speaking.for_voice(conv, "ठीक है, done.") == speaking.shown("ठीक है, done.") == "thik hai, done."
    conv.speech.voice.hindi = True
    assert speaking.for_voice(conv, "ठीक है, done.") == "ठीक है, done."
    assert speaking.for_voice(SimpleNamespace(speech=None), "ठीक है") == "ठीक है"  # text only: nothing loaded


def phonon_ready() -> bool:
    """True when ptts and the real Phonon model are on this machine (read only, never written)."""
    from jarvis.tts import phonon

    return engine.installed("phonon") and phonon.model_ready(REAL_MODEL.parent / phonon.MODEL)


@pytest.mark.skipif(not phonon_ready(), reason="no Phonon library or model on this machine")
def test_real_phonon_synth(temp_jarvis_home, monkeypatch):
    """The real Phonon model (read from ~/.jarvis/models; the disk cache goes to the test's own home)."""
    from jarvis.tts import phonon

    monkeypatch.setattr(phonon, "model_dir", lambda: REAL_MODEL.parent / phonon.MODEL)
    voice = phonon.Voice("M1", 8, 1.0)
    assert voice.rate == engine.RATES["phonon"] == 24000
    samples = voice.synth("Opening Chrome.")
    assert samples.dtype == np.float32 and 0.3 < len(samples) / voice.rate < 3
    assert np.abs(samples).max() <= phonon.PEAK + 1e-6
    assert np.allclose(voice.synth("Opening Chrome."), samples, atol=1e-3)  # from the disk cache now
