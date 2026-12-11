"""Hands-free mode (v1.16): "Jarvis, …" instead of Super+Z, plus device changes and sleep/wake for everyone.

    await conv.handsfree.start("voice")   -> "Hands-free on. Say Jarvis when you need me."
    await conv.handsfree.stop("voice")    -> "Back to push to talk."

How it works (stt.md "Hands-free mode", D57, D58):
1. The mic stays open (only while hands-free is on). Every 50 ms chunk goes to the local ears
   (audio/handsfree.py: Silero VAD + the keyword spotter). Nothing leaves the laptop.
2. "Jarvis" / "Hey Jarvis" opens a command: a Tap gives the Listener the audio from just before the
   wake word on, so the usual cloud speech-to-text hears the command. The Endpointer ends it after
   0.7 s of silence (or quietly, if nothing is said within 4 s).
3. While Jarvis is talking, "stop" silences it (barge-in). Barge-in only ever stops speech and the
   running turn: it never runs an action (Kayra rule). "Jarvis" is ignored while it talks and 1 s after
   (F15: it heard its own "Say Jarvis when you need me" as the wake word).
4. Echo: on speakers, PipeWire's echo canceller removes what is playing from the mic (D58, your
   choice); with headphones none is needed. Second guard, the echo ledger: a command whose words
   are mostly what Jarvis itself said in the last 15 s is dropped.
5. The Bluetooth headset's mic is never opened (it would drop the headset to call quality, D57).

v1.17 (hands-free safety and comfort, D99):
6. Speaker check: each wake-word command is compared with your enrolled voiceprint
   (audio/voiceprint.py). Another voice — or one too short or unclear to judge — becomes origin
   "guest": answered, but anything that changes the computer becomes a question only a key or a
   button can answer (Super Y, Yes on the overlay; F4, D127), and a guest can't answer yes/no questions
   or use control words beyond stop / repeat / status / why.
7. Follow-up window: after Jarvis answers a hands-free command, it keeps listening for
   handsfree.follow_up_s (6 s) without the wake word; speech starts a new command, silence closes it.
8. While another app plays sound, a spoken "yes" can't approve a risky question (send, delete,
   power, system …, D63): press Super+Y or click Yes instead. The question stays open.

Also here, because it is the same plumbing: following default-device changes, and closing the mic and
speaker before the laptop sleeps and reopening them after it wakes (D57), in either mode.

PAUSED (D176, owner's choice 2026-11-25): hands-free can't be turned on for now; the owner is choosing a better
way to listen. All the code stays; start() only says it is paused. Set PAUSED = False to bring it back.
"""

import asyncio
import contextlib
import difflib
import re
import time

from jarvis.actions import registry
from jarvis.audio import devices, voiceprint
from jarvis.audio.capture import Mic
from jarvis.audio.handsfree import Ears, Endpointer, Recent, Tap, models_missing
from jarvis.brain import orchestrator
from jarvis.core import config, log, platform

logger = log.get("handsfree")
ECHO_WINDOW_S = 15  # a command matching what Jarvis said this recently may be its own voice
ECHO_OVERLAP = 0.6  # this share of the command's words in a recent reply = an echo
PAUSED = True  # D176: hands-free is paused; start() refuses, nothing local listens
WAKE_QUIET_S = 1.0  # F15: the wake word is ignored while Jarvis speaks and this long after
ECHO_MIN_WORDS = 4  # push-to-talk (F23): shorter texts are never taken as an echo
ECHO_PTT_SHARE = 0.8  # push-to-talk: this share of the words, in Jarvis's order, = its own voice


class HandsFree:
    """The always-open mic, the wake word, endpointing, barge-in, and audio-device events."""

    def __init__(self, conv):
        """Nothing opens until start()."""
        self.conv = conv
        self.on = False
        self.output = ""  # "headphones" | "speakers" while on
        self.source = ""  # the mic in use while on
        self.mic: Mic | None = None
        self.ears: Ears | None = None
        self.echo = devices.EchoCancel()
        self.tap: Tap | None = None
        self.tap_ends_itself = False  # a wake-word command ends on silence; a Super+Z one on the key
        self.endpointer = Endpointer()
        self.ending = False
        self.recent = Recent(0.4)  # the pre-roll for the next command
        self.lock = asyncio.Lock()  # start / stop / device changes one at a time
        self.was_on = False  # remembered across a sleep
        self.from_wake = False  # the open command came from the wake word / follow-up (speaker check applies)
        self.follow_until = 0.0  # the follow-up window is open until this time (monotonic), 0 = closed
        self.follow_task: asyncio.Task | None = None
        self.talked_at = 0.0  # when Jarvis was last heard speaking (monotonic): its own "Jarvis" isn't a wake word

    # ---------- on / off ----------

    async def start(self, origin: str) -> str:
        """Turn hands-free on. Returns what to say (why not, if it can't)."""
        async with self.lock:
            return await self._start(origin)

    async def _start(self, origin: str) -> str:
        """start() without the lock (device changes restart while holding it)."""
        if self.on:
            return "Hands-free is already on."
        if PAUSED:  # D176: nothing opens the mic or loads the wake-word models while paused
            return "Hands-free is paused for now. Use Super Z to talk."
        if why := models_missing():
            return f"I can't go hands-free: {why}."
        run = asyncio.get_running_loop().run_in_executor
        try:
            sink, source = await run(None, devices.defaults)
            if devices.is_bluetooth(source):
                return ("I can't go hands-free: your microphone is the Bluetooth headset's, and keeping it open "
                        "drops the headset to call quality. Choose the laptop microphone first.")
            output = await run(None, devices.output_kind, sink)
            if output == "speakers" and platform.system() == "macos":  # P3: no echo canceller Jarvis can load
                return "I can't go hands-free on a Mac's speakers yet: plug in headphones, then try again."
            if output == "speakers":
                await run(None, self.echo.start)  # D58: music and Jarvis's voice are cancelled from the mic
        except RuntimeError as error:
            return f"I can't go hands-free: the sound system didn't answer ({error})."
        if self.ears is None:
            self.ears = await run(None, Ears)  # ~1.3 s, once
        self.mic = Mic()
        try:
            await run(None, self.mic.start, self._chunk, asyncio.get_running_loop())
        except Exception as error:  # no mic, device busy …: put everything back
            self.mic = None
            await run(None, self.echo.stop)
            return f"I can't go hands-free: the microphone could not be opened ({error})."
        self.on, self.output, self.source = True, output, source
        self.conv.bus.publish("setting", key="hands_free", value=True, output=output, origin=origin)
        logger.info("hands-free on (%s, mic %s) by %s", output, source, origin)
        extra = " I'm cancelling echo from the speakers while it's on." if output == "speakers" else ""
        return f"Hands-free on. Say Jarvis when you need me.{extra}"

    async def stop(self, origin: str) -> str:
        """Turn hands-free off: close the mic, put your audio devices back. Returns what to say."""
        async with self.lock:
            return await self._stop(origin)

    async def _stop(self, origin: str) -> str:
        """stop() without the lock."""
        if not self.on:
            return "Hands-free is already off."
        self.on = False
        if self.tap is not None:  # a command was being heard: drop it
            self.tap = None
            await self.conv.listener.cancel()
            self.conv.state.update(mic_open=False)
        run = asyncio.get_running_loop().run_in_executor
        if self.mic:
            await run(None, self.mic.stop)
            self.mic = None
        await run(None, self.echo.stop)
        self.conv.bus.publish("setting", key="hands_free", value=False, origin=origin)
        logger.info("hands-free off by %s", origin)
        return "Back to push to talk."

    # ---------- the mic, every 50 ms ----------

    def _chunk(self, pcm: bytes) -> None:
        """Event loop: one chunk from the always-open mic."""
        if not self.on or self.ears is None:
            return
        speaking, heard = self.ears.feed(pcm)
        self.recent.add(pcm)
        if self.tap is not None:  # a command is being heard: the Listener gets the audio
            self.tap.push(pcm)
            if self.tap_ends_itself and not self.ending and (verdict := self.endpointer.update(speaking)):
                self.ending = True
                asyncio.ensure_future(self._end_command(verdict))
            return
        if self.follow_until:  # the follow-up window: speech starts a command without the wake word
            if speaking:
                self._close_follow_up()
                asyncio.ensure_future(self._wake(False, follow_up=True))
                return
            if time.monotonic() > self.follow_until:
                self._close_follow_up()
        talking = bool(self.conv.speaker and self.conv.speaker.busy)
        if talking:
            self.talked_at = time.monotonic()
        if talking and any(h in ("stop", "jarvis_stop") for h in heard):
            logger.info("barge-in: stop")
            asyncio.ensure_future(self.conv.cancel("barge-in"))  # only silences: never an action
        elif any(h in ("jarvis", "hey_jarvis") for h in heard):
            # F15 (11-19 17:15, 11-20 21:12): "wake word (barge-in)" 2.2 s after "Hands-free on. Say Jarvis when you
            # need me." was spoken: Jarvis heard its own "Jarvis". While it speaks, and WAKE_QUIET_S after, only
            # "stop" interrupts it; say "stop", then "Jarvis"
            if time.monotonic() - self.talked_at < WAKE_QUIET_S:
                logger.info("wake word ignored while Jarvis speaks (its own voice?)")
                return
            asyncio.ensure_future(self._wake(False))

    async def _wake(self, talking: bool, follow_up: bool = False) -> None:
        """The wake word (or speech in the follow-up window): open a command, cancelling Jarvis's speech."""
        if self.tap is not None or self.conv.listener.listening:
            return
        logger.info("%s%s", "follow-up" if follow_up else "wake word", " (barge-in)" if talking else "")
        tap = self.open_tap(ends_itself=True)
        result = await self.conv.talk("start", "voice", source=tap)
        if result != "listening":  # the mic couldn't be read (shouldn't happen: it is already open)
            self.close_tap()

    async def _end_command(self, verdict: str) -> None:
        """The endpointer decided: run the command, or close quietly if nothing was said."""
        if verdict == "no_speech":
            self.close_tap()
            await self.conv.listener.cancel()
            self.conv.state.update(mic_open=False)
            if self.conv.speech:
                await self.conv.speech.earcon("stop")
            return
        await self.conv.talk("stop", "voice")  # closes the tap through close_tap()

    def open_tap(self, ends_itself: bool) -> Tap:
        """A source for the Listener fed from this mic (a wake-word command, or Super+Z while hands-free)."""
        self.tap = Tap(self.recent.take())
        self.tap_ends_itself, self.ending, self.from_wake = ends_itself, False, ends_itself
        self._close_follow_up()
        self.endpointer = Endpointer()
        self.endpointer.start()
        if self.ears:
            self.ears.vad.reset()
        return self.tap

    def command_open(self) -> bool:
        """Is the command now ending one from the wake word or the follow-up window (not Super+Z)?"""
        return self.tap is not None and self.from_wake

    def close_tap(self) -> None:
        """The command's audio is complete; the mic goes back to listening for the wake word."""
        if self.tap is not None:
            self.tap.stop()
        self.tap = None

    # ---------- v1.17: whose voice, "yes" while media plays, the follow-up window ----------

    async def check_speaker(self, pcm: bytes) -> str:
        """The current voice turn: "voice" if it is your voice (or no check), "guest" otherwise."""
        who, value = await asyncio.get_running_loop().run_in_executor(None, voiceprint.verdict, pcm)
        self.conv.mark("speaker", speaker=who, speaker_score=value, handsfree=True)
        if who in ("you", "off"):
            return "voice"
        self.conv.mark("guest", guest=True)
        self.conv.bus.publish("speaker", verdict=who, score=value)  # the overlay's "voice not recognised"
        orchestrator.note("The next request is from a voice that isn't the owner's: answer it, but nothing on "
                          "the computer will be changed for them.")
        logger.info("voice check: %s (score %s): answered as a guest", who, value)
        return "guest"

    def spoken_yes_refused(self, asked) -> str:
        """D63: '' if a spoken yes may answer `asked`, else why not (another app is playing sound)."""
        if asked is None or not (self.conv.current or {}).get("handsfree"):
            return ""  # Super+Z, typed, buttons and keys are always fine
        risky = asked.on_yes is not None or any(
            (spec.risk_of(a.args) if spec.risk_of else spec.risk) in ("floor", "loss", "always")  # D128
            for a in asked.actions if (spec := _spec(a.kind)) is not None)
        if not risky:
            return ""
        try:
            playing = devices.media_playing()
        except RuntimeError:
            playing = True  # can't tell: the safe answer
        return "Something is playing, so for this one press Super Y or click Yes." if playing else ""

    def turn_finished(self, record: dict, status: str) -> None:
        """A turn ended: after a hands-free answer, open the follow-up window once Jarvis is quiet."""
        seconds = float(config.get("handsfree.follow_up_s") or 0)
        if self.on and status == "done" and record.get("handsfree") and seconds > 0:
            if self.follow_task is not None:
                self.follow_task.cancel()
            self.follow_task = asyncio.ensure_future(self._open_follow_up(seconds))

    async def _open_follow_up(self, seconds: float) -> None:
        """Wait until Jarvis has finished speaking (its voice must not open a command), then listen."""
        for _ in range(1200):  # at most a minute of speech
            if not (self.conv.speaker and self.conv.speaker.busy):
                break
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.25)  # the room's echo of the last word dies away
        if self.on and self.tap is None and not self.conv.listener.listening:
            self.follow_until = time.monotonic() + seconds
            self.conv.bus.publish("follow_up", seconds=seconds)  # the overlay's countdown

    def _close_follow_up(self) -> None:
        """Close the follow-up window (it timed out, or a command started)."""
        if self.follow_until:
            self.follow_until = 0.0
            self.conv.bus.publish("follow_up", seconds=0)

    # ---------- the echo ledger ----------

    def is_echo(self, heard: str) -> bool:
        """Is this 'command' really Jarvis's own recent words, picked up by the mic?"""
        words = _words(heard)
        if len(words) < 3:  # "yes", "stop": too short to judge, and answered safely anyway
            return False
        for when, said in self.conv.said:
            if time.monotonic() - when <= ECHO_WINDOW_S:
                own = set(_words(said))
                if sum(w in own for w in words) / len(words) >= ECHO_OVERLAP:
                    return True
        return False

    def without_echo(self, heard: str) -> str:
        """F23 (11-20 20:37, push-to-talk): what is left of `heard` once Jarvis's own recent words are taken out.

        "" when the whole text is Jarvis's voice (the key was pressed while it spoke on the speakers); the
        owner's part when the text starts with Jarvis's words; else `heard` unchanged. Stricter than is_echo
        (at least ECHO_MIN_WORDS, words in the same order, ECHO_PTT_SHARE of them), because with push-to-talk
        the owner often repeats Jarvis's words ("yes remind me" after "Shall I remind you?")."""
        words = _words(heard)
        if len(words) < ECHO_MIN_WORDS:
            return heard
        for when, said in self.conv.said:
            if time.monotonic() - when > ECHO_WINDOW_S:
                continue
            blocks = difflib.SequenceMatcher(None, words, _words(said), autojunk=False).get_matching_blocks()
            if sum(b.size for b in blocks) / len(words) >= ECHO_PTT_SHARE:
                return ""
            first = blocks[0]
            if first.a == 0 and first.size >= ECHO_MIN_WORDS:  # it starts with Jarvis's words: keep the rest
                return " ".join(heard.split()[first.size:]) if len(heard.split()) == len(words) else heard
        return heard

    # ---------- device changes and sleep (both modes) ----------

    async def device_changed(self) -> None:
        """PipeWire's defaults may have changed: re-check the mic and the output while hands-free is on."""
        if not self.on:
            return
        async with self.lock:
            try:
                sink, source = await asyncio.get_running_loop().run_in_executor(None, devices.defaults)
                if self.echo.running:
                    if sink == devices.ECHO_SINK and source == devices.ECHO_SOURCE:
                        return  # still ours (our own switch also arrives here)
                elif source == self.source and await asyncio.get_running_loop().run_in_executor(
                        None, devices.output_kind, sink) == self.output:
                    return
            except RuntimeError:
                return
            logger.info("sound devices changed: restarting hands-free")
            await self._stop("devices")
            said = await self._start("devices")
        if not self.on:  # e.g. the new mic is a Bluetooth headset's
            await self.conv.speak(said)

    async def sleeping(self) -> None:
        """Before the laptop sleeps: stop the turn, close the mic and the speaker (they break otherwise)."""
        logger.info("system going to sleep")
        self.was_on = self.on
        await self.conv.cancel("sleep")
        if self.on:
            await self.stop("sleep")
        if self.conv.speaker:
            await asyncio.get_running_loop().run_in_executor(None, self.conv.speaker.close)

    async def woke(self) -> None:
        """After the laptop wakes: reopen the speaker, start fresh brains, and hands-free again if it was on."""
        logger.info("system woke up")
        await asyncio.sleep(2)  # the sound devices come back a moment after the system does
        if self.conv.speaker:
            with contextlib.suppress(Exception):
                await asyncio.get_running_loop().run_in_executor(None, self.conv.speaker.start)
        orchestrator.settings_changed()  # Claude processes and rested brains: a fresh start (D57)
        if self.was_on:
            said = await self.start("wake")
            if not self.on:
                await self.conv.speak(said)


def _words(text: str) -> list[str]:
    """Lowercase words without punctuation, for comparing what was heard with what was said."""
    return re.findall(r"[a-z0-9']+", text.lower())


def _spec(kind: str):
    """The registered Spec for an action kind, or None."""
    try:
        return registry.get(kind)
    except KeyError:
        return None
