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


def test_language_follows_the_script():
    """Devanagari is spoken with Hindi rules; English and Hinglish (English letters) stay English."""
    assert supertonic.language_of("नमस्ते, कैसे हैं?") == "hi"
    assert supertonic.language_of("Send it to रोहन today") == "hi"
    assert supertonic.language_of("main kal aaunga") == "en"
    assert supertonic.language_of("Done.") == "en"
    from jarvis.tts.streamer import clauses
    assert clauses("मैं आऊंगा। आप कब आएंगे") == ["मैं आऊंगा।", "आप कब आएंगे"]  # the Hindi full stop ends a sentence
