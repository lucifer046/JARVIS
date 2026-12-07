"""How Jarvis's words become sound: captions, the 'speaking' state, streamed speech and the voice model.

    await speaking.say(conv, "Volume 40.")              # one reply (Conversation.speak() wraps this)
    text = await speaking.say_stream(conv, chunks)       # a reply spoken clause by clause as it arrives (D51)
    conv.voice_loading = asyncio.create_task(speaking.load_voice(conv))

Plain functions on the Conversation (services/conversation.py), split out in v1.14 to keep that file
under the size limit. When the voice is muted ("text only") or there is no sound card, the words are
still shown as captions and the states still change, so the UIs behave the same. The audio goes through
conv.outputs (audio/network.py), which sends it to the PC speaker, a paired phone, or both (v1.28).
"""

import asyncio
import time

from jarvis.actions import agents
from jarvis.brain import orchestrator
from jarvis.core import config
from jarvis.stt import whisper
from jarvis.stt.whisper import roman


def shown(text: str) -> str:
    """Jarvis's words in English letters ("ठीक है" -> "theek hai"; other text unchanged). For the screen, and for
    the voice when it is Phonon (English only, D237); Supertonic says Hindi from the Devanagari (D227)."""
    return roman(text) if any("\u0900" <= ch <= "\u097f" for ch in text) else text


def for_voice(conv, text: str) -> str:
    """The words as the loaded voice should get them: as they are for Supertonic (it speaks Hindi), in English
    letters for Phonon (Devanagari would be read as nonsense; D237). No voice loaded (text only): unchanged."""
    return text if not conv.speech or conv.speech.voice.hindi else shown(text)


def _learn_hindi() -> None:
    """F126: give the voice the Hindi words the user said lately (whisper.HEARD), so a reply quoting a Hindi song
    name in English letters is still spoken in Hindi. A dict copy: nothing slow on the voice path."""
    from jarvis.tts import hindi  # the voice's own module (loaded with the voice)

    hindi.LEARNED.clear()
    hindi.LEARNED.update(whisper.HEARD)


def quiet(conv) -> bool:
    """True when nothing would hear the words: no voice yet, or text only on the PC with no phone listening
    (v1.28: "text only" mutes the PC, but a phone that asked for the reply still hears it)."""
    conv.outputs.pc_muted = conv.muted
    return not conv.speech or conv.outputs.silent()


async def say(conv, text: str, progress: bool = False) -> None:
    """Speak one reply (or only show it when muted). Captions and 'speaking' follow each clause.

    progress: a progress line ("Working on it.", "Pressing share…"): it is never kept as the turn's reply or as the
    words "say that again" repeats (F108: a cut-off answer left "Working on it." as the saved reply).
    """
    text = config.addressed(text)  # v1.39: "sir" said as "ma'am" when you are a woman (spoken and shown alike)
    conv.said.append((time.monotonic(), text))  # the echo ledger (hands-free): progress lines are heard too
    if not progress:
        conv.last_reply = text
        conv.mark("replied", reply=shown(text))
    if conv.voice_loading and not conv.voice_loading.done():
        await conv.voice_loading  # the first sentence after start-up waits for the model
    if quiet(conv):  # no sound / text only: still show it and walk the states
        conv.state.update(turn="speaking")
        conv.mark("first_words")
        conv.bus.publish("caption", who="jarvis", text=shown(text))
        await asyncio.sleep(0.5)
        return

    _learn_hindi()

    def on_clause(clause: str, index: int) -> None:
        """As each clause starts playing: 'speaking' (only now, when you can hear it) + its caption."""
        conv.state.update(turn="speaking")
        conv.mark("first_words")  # only the first clause counts (setdefault)
        conv.bus.publish("caption", who="jarvis", text=shown(clause), part=index)

    await conv.speech.say(for_voice(conv, text), on_clause)


async def say_stream(conv, chunks) -> str:
    """Speak text as it arrives; captions and the 'speaking' state follow each clause. Returns the text."""
    said: list[str] = []

    async def keep():
        """Pass the chunks through, keeping a copy of everything said. The turn's reply is updated as the words
        arrive, so an answer cut off by your next words is still saved (F108)."""
        async for chunk in chunks:
            said.append(chunk)
            conv.mark("replied", reply=shown("".join(said).strip()))
            yield for_voice(conv, chunk)

    if conv.voice_loading and not conv.voice_loading.done():
        await conv.voice_loading  # the first answer after start-up waits for the voice model
    if quiet(conv):  # text only: show the whole reply once it is complete
        async for _ in keep():
            pass
        text = "".join(said).strip()
        if text:
            await conv.speak(text)
        return text

    _learn_hindi()

    def on_clause(clause: str, index: int) -> None:
        """As each clause starts playing: 'speaking' (only now, when you can hear it) + its caption."""
        conv.state.update(turn="speaking")
        conv.mark("first_words")
        conv.bus.publish("caption", who="jarvis", text=shown(clause), part=index)

    await conv.speech.say_stream(keep(), on_clause)
    text = "".join(said).strip()
    conv.last_reply = text
    conv.said.append((time.monotonic(), text))  # the echo ledger (hands-free)
    conv.mark("replied", reply=shown(text))
    return text


async def audition(conv, name: str) -> None:
    """Speak a short sample in another voice without changing your setting."""
    if not conv.speech:
        await conv.speak("My voice isn't ready yet.")
        return
    voice = conv.speech.voice
    previous = voice.name
    voice.configure(name=name)
    try:
        await conv.speak(f"Hi, I'm voice {name[0]} {name[1]}. This is how I would sound.")
    finally:
        voice.configure(name=previous)  # its phrases are still in memory (F341): nothing to warm again


async def prewarm(conv) -> None:
    """Have the voice's fixed phrases ready after a voice change, one at a time on the voice's thread. F341: all 8
    in one go held a character's hello behind them; now a sentence waits for one phrase at most."""
    if not conv.speech:
        return
    voice, loop = conv.speech.voice, asyncio.get_running_loop()
    for phrase in voice.phrases:
        await loop.run_in_executor(conv.speech.worker, voice.warm, phrase)


def voice_rate() -> int:
    """The sample rate the PC speaker opens at: the voice that will load (Supertonic 44.1 kHz, Phonon 24 kHz; D237)."""
    from jarvis.tts import engine

    return engine.rate()


async def load_voice(conv) -> None:
    """Load this computer's voice in a worker thread (Supertonic or Phonon, whichever setup.py installed: D237),
    render the fixed phrases, announce it. No voice library at all: said once in the log, Jarvis stays text only."""
    from jarvis.tts import engine
    from jarvis.tts.streamer import Speech  # here: the voice model's libraries load only when needed

    name = engine.current()
    if name is None:
        conv.bus.publish("log", level="error", text="voice unavailable: no voice model is installed "
                         "(run python setup.py)")
        return
    if name != engine.saved() and engine.saved() != "auto":  # the chosen one isn't installed: say why it differs
        conv.bus.publish("log", level="warning", text=f"voice.engine is {engine.saved()} but only {name} is "
                         f"installed: using {name} (python setup.py --voice {engine.saved()} installs it)")
    if engine.saved() == "auto":  # set up before D237: note what is installed (the UIs hide Supertonic's Quality)
        config.set_value("voice.engine", name)
    voice_class = engine.module(name).Voice
    loop = asyncio.get_running_loop()
    voice = await loop.run_in_executor(None, lambda: voice_class(
        str(config.get("voice.name")), int(config.get("voice.steps")), float(config.get("voice.speed"))))
    conv.outputs.pc = conv.speaker  # v1.28: Speech plays through the router (PC, phone or both)
    conv.speech = Speech(voice, conv.outputs)
    await loop.run_in_executor(conv.speech.worker, voice.prewarm)  # same thread as all synthesis
    conv.bus.publish("log", level="info",
                     text=f"voice ready ({voice.engine} {voice.name}, loaded in {voice.load_ms:.0f} ms)")


async def publish_levels(conv) -> None:
    """While audio plays, send its loudness 20 times a second (the orb animates with it)."""
    was_busy = False
    while True:
        await asyncio.sleep(0.05)
        busy = bool(conv.speaker and conv.speaker.busy)
        if busy or was_busy:
            conv.bus.publish("level", value=round(conv.speaker.level if busy else 0.0, 3))
        was_busy = busy


# ---------- how an action ended (split out of services/conversation.py, size limit) ----------

async def report(conv, outcome) -> None:
    """Say how an action ended (conversation.report): a question, done, or failed/refused (with an earcon)."""
    if not outcome.message:  # nothing to say (e.g. a yes whose answer was already spoken)
        return
    if outcome.status == "asked":
        if conv.speech:
            await conv.speech.earcon("question")
        if outcome.key_only:  # F4: hands-free didn't recognise the voice; a key or a button must answer
            await conv.speak(f"I didn't recognise your voice. {outcome.message} Press Super Y or click Yes.")
        elif outcome.fingerprint:  # D174: a phone at "free": no question, the phone's fingerprint prompt is open
            await conv.speak("Touch the fingerprint sensor.")
        else:
            await conv.speak(f"{outcome.message} Say yes or no.")
    elif outcome.status == "done":
        if outcome.message == "Done." and conv.speech and not conv.muted:
            await conv.speech.earcon("done")  # tts.md §8b: a sound instead of a spoken "Done."
        elif outcome.kind == "shell.run" and (len(outcome.message) > 160 or "\n" in outcome.message):
            # F13 (11-19 17:13): 50 log lines were read out for 31 s. Long output is shown, not spoken, and
            # Claude gets it, so "what does it say?" can be answered in a sentence or two
            conv.bus.publish("answer", text=outcome.message)
            orchestrator.note("The command's output (the user saw it on screen; summarise it only if asked):\n"
                              + orchestrator.untrusted(outcome.message))
            await conv.speak("Done. The output is on the Chat page; ask me if you want a summary.")
        elif outcome.kind in ("agent.read", "claudedesktop.read") and (short := agents.brief(outcome.message))[1]:
            # v1.34: a coding agent's long answer is shown in full; only its first sentences are spoken
            conv.bus.publish("answer", text=outcome.message)
            await conv.speak(short[0] + " The rest is on the Chat page.")
        else:
            await conv.speak(outcome.message)
    else:
        # your own "no" to a question (and a yes with nothing waiting) is not a mishap; the rest is
        # D269: a dangerous request the gate blocked already made the character angry; no head-crash on top
        if outcome.message not in ("Okay, I won't.", "There's nothing waiting for an answer.") and not outcome.blocked:
            conv.mishap("refused" if outcome.status == "denied" else "failed")
        if conv.speech:
            await conv.speech.earcon("fail")
        await conv.speak(outcome.message)
