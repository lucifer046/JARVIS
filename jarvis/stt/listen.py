"""One push-to-talk turn: key down -> listen -> key up -> the text you said (stt.md §3).

Listener.start() at key-down opens the mic AND the cloud session at the same time (D47: the
~1.2 s connect overlaps your speech). Audio that arrives before the connection is ready is kept
and sent the moment it opens, so nothing is lost. Listener.stop() at key-up returns a Heard.

After a turn the cloud session is kept open for `stt.keep_open_s` (default 30 s, no audio sent meanwhile) and
the next turn reuses it (D113): the next answer has no ~1.2 s connect, and quick back-and-forth (the WhatsApp
reply loop) no longer hits AssemblyAI's limit on starting new sessions (~5 in a short time, then refused).

Groq first (stt.primary = groq, owner's choice 2026-11-21, D146): Groq Whisper's text is acted on (it hears
Hindi and Hinglish); AssemblyAI still streams the live transcript and is used when Groq hears nothing, fails or
plainly guesses a wrong language; a yes/no to an open question still goes on AssemblyAI's text at once.
Two ears (D132): at key release the whole recording also goes to Groq Whisper (whisper.py). A confident
AssemblyAI result on a clip that isn't tiny is acted on at once (Groq's text is only logged, to measure); an
empty, unsure or tiny one waits for Groq and the referee picks or merges. Hindi and Hinglish come from Groq.
The mic stays open after the key comes up only while you are still speaking (F48: at most `stt.tail_s`, 0.3 s), so
the last word isn't cut and a finished sentence isn't kept waiting.

Fallback, in order: cloud (+ Groq) -> local Parakeet. The cloud is skipped or abandoned when there is no key,
it refuses or drops the connection, or it doesn't answer in time; the local engine then decodes
the whole recording (kept in memory for exactly this). Then names are repaired (repair.py) and a
low-confidence result is flagged `unsure`, so the turn can ask "Did you say …?" instead of acting.
"""

import asyncio
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from jarvis.audio.capture import Mic, health
from jarvis.core import config, log, paths
from jarvis.stt import repair, whisper
from jarvis.stt.cloud import CloudSession
from jarvis.stt.local import Parakeet, model_dir

logger = log.get("stt")
UNSURE_BELOW = 0.55  # average cloud word confidence under this = "did you say …?" (layer L5)
CLOSE_WAIT_S = 1.5  # F5: wait at most this long for old sessions to close before opening a new one
RETRY_WAIT_S = 0.6  # F5: after "Too many concurrent sessions", wait this long and try once more
SPEECH_PEAK_DB = -30  # quieter than this all the way through = nobody spoke (room noise only)
GRACE_S = 0.25  # D132: after Groq answers, the cloud gets this much longer to show a word before it is skipped
SECOND_WAIT_S = 1.5  # F85: with the cloud's text in hand, Groq is waited for at most this long after release
# F124 (11-21 20:39): "Maths ka to khun se rishta rahata hi hai" (9.8 s, cloud 0.72) came from Groq at 1.6 s and was
# dropped for the cloud's "send a maths". When the cloud is unsure (Hindi it can't hear scores low), wait longer
UNSURE_WAIT_S, UNSURE_BELOW = 3.0, 0.8
#   (131 turns on 11-21: median 0.46 s, 99 % within 0.87 s, one over 1.5 s; a hang used to cost the full 3 s)
SHORT_CLIP_S = 3.0  # F16: up to this long, the local model is loaded while the cloud answers (just in case)
PRELOAD_AFTER_S = 0.7  # F57: … but only when the cloud still has no text this long after release (a load holds the
#   CPU and blocked the event loop 3.6 s on 11-21 10:49, while the cloud had answered "yes" in 0.54 s)
QUIET_TAIL_S = 0.25  # F48: the last 0.25 s before the key came up already quiet = you had finished: no tail
QUIET_GAP_S = 0.15  # F48: otherwise the tail ends at the first 0.15 s of quiet (at most stt.tail_s)


@dataclass
class Heard:
    """What one turn heard, and how: everything the log, the UI and the turn logic need."""
    text: str = ""
    engine: str = ""  # "cloud", "local", or "" if nothing was heard
    confidence: float | None = None  # cloud only; Parakeet gives none
    unsure: bool = False
    repaired: list = field(default_factory=list)  # [(heard, name), …]
    raw: str = ""  # the text before repair
    audio_s: float = 0.0
    timings: dict = field(default_factory=dict)  # ms: mic_open, cloud_connect, final_after_release, local_decode
    mic: dict = field(default_factory=dict)  # mic health verdict
    note: str = ""  # why a fallback happened, if it did
    cloud: str = ""  # what AssemblyAI alone heard (before the referee), for the measurement
    second: dict = field(default_factory=dict)  # Groq Whisper's answer: text, language, ms, junk (D132)
    referee: str = ""  # why this text was chosen ("both agree", "the cloud heard nothing" …)


def _quiet(pcm: bytes | bytearray) -> bool:
    """Is this stretch of audio quiet (its peak under SPEECH_PEAK_DB)? Empty audio counts as quiet."""
    if len(pcm) < 2:
        return True
    peak = int(np.abs(np.frombuffer(bytes(pcm[:len(pcm) // 2 * 2]), np.int16).astype(np.int32)).max())
    return peak < 32768 * 10 ** (SPEECH_PEAK_DB / 20)


class Listener:
    """Runs push-to-talk turns. One at a time; a new start() while listening is ignored."""

    def __init__(self, on_partial: Callable[[str], None] | None = None, source_factory: Callable = Mic,
                 engine: str | None = None):
        """on_partial(text) gets the live transcript; source_factory makes the audio source;
        engine (auto | cloud | local) overrides the stt.engine setting (usertests use this)."""
        self.on_partial, self.engine = on_partial, engine
        self.source_factory = source_factory
        self.local = Parakeet()
        self.source = None
        self.session: CloudSession | None = None
        self.connecting: asyncio.Task | None = None
        self.audio = bytearray()
        self.started = 0.0
        self.released = 0.0  # when the key came up (timings are measured from here)
        self.warm: CloudSession | None = None  # the last turn's session, kept open for the next turn
        self.warm_closer: asyncio.Task | None = None  # closes it after stt.keep_open_s
        self.closing: set[asyncio.Task] = set()  # F5: sessions still saying goodbye; a new one waits for them
        # names known elsewhere (the WhatsApp groups), added to the cloud keyterms (F1). Set by the conversation:
        # stt may not import the WhatsApp code (layering), so it is handed a function instead.
        self.extra_terms: Callable[[], list[str]] | None = None
        # F50: is this text a plain answer to an open yes/no question? (set by the conversation; then the second
        # ear isn't waited for: "yes" cost 0.9-1.2 s on 11-21)
        self.is_answer: Callable[[str], bool] | None = None
        self.is_command: Callable[[str], bool] | None = None  # F102: is this a command Jarvis knows (a rule)?
        self.prewarm_session: CloudSession | None = None  # F53: a session opening ahead of an expected answer

    @property
    def listening(self) -> bool:
        """True between start() and stop()."""
        return self.source is not None

    async def start(self, source=None) -> None:
        """Key down: open the mic now, and (unless local-only) connect to the cloud in parallel.

        source: an already-open audio source to read instead of opening the mic (hands-free's Tap).
        """
        if self.listening:
            return
        self.audio = bytearray()
        self.started = time.perf_counter()
        self.session, self.connecting = None, None
        engine, key = self.engine or str(config.get("stt.engine")), config.secret("ASSEMBLYAI_API_KEY")
        if engine != "local" and key:
            keyterms = repair.keyterms(extra=self._extra())
            self.session = self._take_warm(keyterms)
            if self.session is None and self.prewarm_session is not None:  # F53: still opening: this turn takes it
                self.session, self.prewarm_session = self.prewarm_session, None
                self.connecting = asyncio.create_task(self._after_prewarm(self.session))
            elif self.session:  # already connected: "connecting" is done at once and audio streams straight away
                self.connecting = asyncio.get_running_loop().create_future()
                self.connecting.set_result(None)
            else:
                self.session = CloudSession(key, keyterms, on_partial=self.on_partial)
                self.connecting = asyncio.create_task(self._connect())
        elif engine == "local":  # local-only: load the model now so key release decodes at once
            asyncio.get_running_loop().run_in_executor(None, self.local.load)
        source = source or self.source_factory()
        try:
            if isinstance(source, Mic):  # opening the device blocks ~70 ms: do it off the event loop (D59)
                loop = asyncio.get_running_loop()
                await loop.run_in_executor(None, source.start, self._on_chunk, loop)
            else:
                source.start(self._on_chunk)
        except Exception as error:  # no mic, device busy …: undo everything, say so plainly
            await self.cancel()
            raise RuntimeError(f"the microphone could not be opened: {error}") from error
        self.source = source

    def _extra(self) -> list[str]:
        """The extra keyterms (F1); a failure there never stops listening."""
        try:
            return list(self.extra_terms()) if self.extra_terms else []
        except Exception as error:
            logger.warning("extra keyterms unavailable: %s", error)
            return []

    def _take_warm(self, keyterms: list[str]) -> CloudSession | None:
        """The kept session, ready for a new turn, if it is still connected and has the same names (vocab.txt
        unchanged); otherwise it is closed and None is returned (a new session is opened)."""
        session, self.warm = self.warm, None
        if self.warm_closer:
            self.warm_closer.cancel()
            self.warm_closer = None
        if session and session.alive and session.keyterms == keyterms:
            session.new_turn()
            return session
        if session:
            self._close_later(session)
        return None

    async def prewarm(self) -> None:
        """F53: open the cloud session now because an answer is expected (Jarvis just asked a question), so a short
        "yes" doesn't wait ~1.2 s for the connection. Never a second session (F5): nothing happens while listening,
        while a session is kept or opening, or for local-only / keyless hearing."""
        engine, key = self.engine or str(config.get("stt.engine")), config.secret("ASSEMBLYAI_API_KEY")
        if self.listening or (self.warm and self.warm.alive) or self.prewarm_session or engine == "local" or not key:
            return
        session = self.prewarm_session = CloudSession(key, repair.keyterms(extra=self._extra()),
                                                      on_partial=self.on_partial)
        try:
            if self.closing:
                await asyncio.wait(list(self.closing), timeout=CLOSE_WAIT_S)
            await session.open()
        except Exception as error:  # a failed warm-up costs nothing: the turn connects as before
            logger.info("cloud speech warm-up failed: %s: %s", type(error).__name__, error)
            if self.prewarm_session is session:
                self.prewarm_session = None
            return
        if self.prewarm_session is session:  # no turn took it while it opened: keep it for the next one
            self.prewarm_session = None
            session.new_turn()
            self._keep(session)

    async def _after_prewarm(self, session: CloudSession) -> None:
        """A turn took a warm-up session that was still opening: wait for it, then send what was recorded."""
        for _ in range(80):  # the warm-up's own open() is running; at most ~4 s (its timeout)
            if session.alive:
                break
            await asyncio.sleep(0.05)
        else:
            raise ConnectionError("the warm-up session didn't open")
        session.new_turn()
        backlog = bytes(self.audio)
        for i in range(0, len(backlog), 3200):
            session.feed(backlog[i:i + 3200])

    def _close_later(self, session: CloudSession) -> None:
        """Close a session in the background, remembered so the next connect waits for it (F5)."""
        task = asyncio.create_task(session.close())
        self.closing.add(task)
        task.add_done_callback(self.closing.discard)

    def _keep(self, session: CloudSession) -> None:
        """Keep this session open for the next turn; close it after stt.keep_open_s without one."""
        async def close_later() -> None:
            """Close the kept session once its time is up (unless a new turn took it)."""
            await asyncio.sleep(float(config.get("stt.keep_open_s")))
            if self.warm is session:
                self.warm = None
                await session.close()
        self.warm = session
        self.warm_closer = asyncio.create_task(close_later())

    async def _connect(self) -> None:
        """Open the cloud session, then send everything recorded so far (in 100 ms frames: the API takes ≤1 s each).

        F5 (11-17 02:07): AssemblyAI refused with "Too many concurrent sessions" because the old session was still
        closing in the background. So: wait (briefly) for every closing session first, and on that refusal wait a
        moment and try once more before the caller falls back to the local engine."""
        if self.closing:
            await asyncio.wait(list(self.closing), timeout=CLOSE_WAIT_S)
        try:
            await self.session.open()
        except ConnectionError as error:
            if "concurrent" not in str(error).lower() and "too many" not in str(error).lower():
                raise
            logger.warning("cloud speech: %s; trying once more", error)
            await asyncio.sleep(RETRY_WAIT_S)
            await self.session.open()
        backlog = bytes(self.audio)
        for i in range(0, len(backlog), 3200):
            self.session.feed(backlog[i:i + 3200])

    def _on_chunk(self, chunk: bytes) -> None:
        """Every 50 ms of audio: keep it, and stream it if the cloud is connected."""
        self.audio += chunk
        task = self.connecting
        if task and task.done() and not task.cancelled() and task.exception() is None:
            self.session.feed(chunk)

    async def stop(self) -> Heard:
        """Key up: close the mic, get the final text (cloud, else local), repair names, log what was heard."""
        if not self.listening:
            return Heard(note="was not listening")
        self.released = released = time.perf_counter()
        tail_ms = await self._tail() if isinstance(self.source, Mic) else 0.0
        if isinstance(self.source, Mic):  # closing the device blocks ~50-80 ms, like opening: off the loop
            await asyncio.get_running_loop().run_in_executor(None, self.source.stop)
        else:
            self.source.stop()
        heard = Heard(audio_s=round(len(self.audio) / 32000, 2), mic=health(bytes(self.audio)))
        heard.timings["tail"] = tail_ms
        second = self._ask_second(heard)  # Groq starts now, while AssemblyAI finishes (D132)
        heard.timings["mic_open"] = getattr(self.source, "opened_ms", None)
        self.source = None
        words: list[dict] | None = None
        loud_enough = (heard.mic.get("peak_db") or -99) > SPEECH_PEAK_DB  # quieter all through = nobody spoke

        # F16 (11-19, 11-20: 9 times): on short clips the cloud often returns nothing and the local model then had
        # to load first (2.7-3.3 s). Loading starts now, while the cloud is still answering
        # (only when the model is on disk: a load ahead of need must never start a 487 MB download)
        if self.connecting and loud_enough and heard.audio_s <= SHORT_CLIP_S and not self.local.loaded \
                and (model_dir() / "tokens.txt").exists():
            asyncio.create_task(self._preload_if_late(heard))  # F57: only if the cloud is late

        # 1. the cloud, if it was asked for and is (or becomes) connected in time
        if self.connecting:
            try:
                await asyncio.wait_for(asyncio.shield(self.connecting), timeout=2.0)
                keep = float(config.get("stt.keep_open_s")) > 0
                result = await self.session.finish(timeout=float(config.get("stt.final_timeout_s")),
                                                   expect_speech=loud_enough, keep=keep, enough=self._enough(second))
                if keep:
                    self._keep(self.session)
                elif self.session.closing:  # closing in the background: the next connect waits for it (F5)
                    self.closing.add(self.session.closing)
                    self.session.closing.add_done_callback(self.closing.discard)
                heard.timings["cloud_connect"] = self.session.connect_ms
                heard.timings["final_after_release"] = round((time.perf_counter() - released) * 1000, 1)
                heard.timings["cloud_final"] = heard.timings["final_after_release"]
                if result["text"]:
                    heard.text, heard.engine, heard.confidence = result["text"], "cloud", result["confidence"]
                    words = result["words"]
            except Exception as error:  # no network, refused, dropped, too slow: fall back to local
                heard.note = f"cloud failed ({type(error).__name__}: {error}); used local"
                # F16: the type too (a TimeoutError has no text, and the log line was blank, 11-19 17:06)
                logger.warning("cloud speech failed, using local: %s: %s", type(error).__name__, error)
                self.connecting.cancel()
                if self.session:
                    await self.session.close()

        # 1b. the second ear and the referee (D132)
        if second:
            words = await self._referee(heard, second, words)

        # 2. the local engine: when local-only, when the cloud failed, or when the cloud heard nothing
        #    although there was sound (a silent recording isn't worth loading the 1 GB model for)
        cloud_answered = bool(self.connecting or second) and not heard.note
        if not heard.text and len(self.audio) > 3200 and (not cloud_answered or loud_enough):
            if cloud_answered:
                heard.note = "cloud returned nothing; tried local"
            start = time.perf_counter()
            text = await asyncio.get_running_loop().run_in_executor(None, self.local.decode, bytes(self.audio))
            heard.timings["local_decode"] = round((time.perf_counter() - start) * 1000, 1)
            heard.timings.setdefault("final_after_release", round((time.perf_counter() - released) * 1000, 1))
            if text:
                heard.text, heard.engine = text, "local"

        # 3. names and confidence (layers L4 + L5)
        heard.raw = heard.text
        if heard.text:
            unsure_words = None if words is None or heard.engine != "cloud" else {
                w["text"].lower().strip(".,!?") for w in words if w.get("confidence", 1) < 0.6}
            heard.text, heard.repaired = repair.repair(heard.text, repair.vocabulary(), unsure_words)
            # only a cloud-only answer can be "unsure": a Groq or agreed answer has no word confidence to doubt
            heard.unsure = heard.engine == "cloud" and heard.confidence is not None \
                and heard.confidence < UNSURE_BELOW
        # Kayra bug B9: always log what was heard, how, and how fast
        logger.info("heard %r via %s (conf %s, %.1f s audio, %s ms after release)%s%s%s", heard.text,
                    heard.engine or "nothing", heard.confidence, heard.audio_s,
                    heard.timings.get("final_after_release"),
                    f" repaired {heard.repaired}" if heard.repaired else "", f" — {heard.note}" if heard.note else "",
                    f" [referee: {heard.referee}]" if heard.referee else "")
        return heard

    # ---------- the second ear (D132) ----------

    async def _tail(self) -> float:
        """F48: after the key comes up, listen on only while you are still speaking. The fixed 0.3 s tail (D132)
        cost every turn ~0.3 s (text came 514-570 ms after release on 11-21, against 56-185 ms before). Returns the
        tail in ms."""
        tail = float(config.get("stt.tail_s"))
        if tail <= 0 or _quiet(self.audio[-int(QUIET_TAIL_S * 32000):]):
            return 0.0
        start = time.perf_counter()
        while time.perf_counter() - start < tail:
            await asyncio.sleep(0.05)
            if _quiet(self.audio[-int(QUIET_GAP_S * 32000):]):
                break
        return round((time.perf_counter() - start) * 1000, 1)

    async def _preload_if_late(self, heard: Heard) -> None:
        """F57: load the local model only when the cloud still has no text PRELOAD_AFTER_S after release."""
        await asyncio.sleep(PRELOAD_AFTER_S)
        if not heard.text and not self.local.loaded:
            await asyncio.get_running_loop().run_in_executor(None, self.local.load)

    def _ask_second(self, heard: Heard) -> asyncio.Task | None:
        """Start Groq Whisper on the whole recording, unless local-only, switched off, keyless or silent."""
        engine = self.engine or str(config.get("stt.engine"))
        key = config.secret("GROQ_API_KEY")
        loud = (heard.mic.get("peak_db") or -99) > SPEECH_PEAK_DB
        if engine == "local" or not config.get("stt.second_engine") or not key or not loud \
                or len(self.audio) < 9600:  # under 0.3 s: too short for Whisper to say anything useful
            return None
        hints = self._extra() + repair.vocabulary()  # the open question and window names first, then vocab.txt
        return asyncio.create_task(whisper.transcribe(bytes(self.audio), key, hints,
                                                      timeout=float(config.get("stt.second_timeout_s"))))

    @staticmethod
    def _enough(second: asyncio.Task | None) -> asyncio.Event | None:
        """An event set GRACE_S after Groq answers with words: the cloud then stops waiting if it has none yet
        (an empty AssemblyAI turn used to cost 1.8 s before anything else was tried)."""
        if second is None:
            return None
        enough = asyncio.Event()

        def answered(task: asyncio.Task) -> None:
            """Groq is done: if it heard words, give the cloud a last moment, then stop waiting for it."""
            if not task.cancelled() and task.exception() is None and (task.result() or {}).get("text"):
                asyncio.get_running_loop().call_later(GRACE_S, enough.set)
        second.add_done_callback(answered)
        return enough

    async def _referee(self, heard: Heard, second: asyncio.Task, words: list | None) -> list | None:
        """Wait for Groq only when the cloud's answer needs it, then let the referee pick (or merge).
        Returns the cloud's word list when the cloud's text is kept, else None (Groq gives no word confidences)."""
        cloud_text, confidence = heard.text, heard.confidence
        heard.cloud = cloud_text
        answer = bool(cloud_text) and self.is_answer is not None and self.is_answer(cloud_text)
        groq_first = str(config.get("stt.primary")) == "groq"  # owner's choice 2026-11-21: Groq is the main ear
        if answer or (not groq_first and not whisper.need_second(cloud_text, confidence, heard.audio_s)):
            # the fast path: act on the cloud now; Groq's answer is only written to the measurement log.
            # F50: a plain yes/no to an open question too (short words always score low with the cloud)
            heard.referee = "an answer to the open question" if answer else "the cloud was confident"
            asyncio.create_task(self._log_later(heard, second))
            return words
        start = time.perf_counter()
        slow = False
        try:
            if cloud_text:  # F85: the cloud has words, so a slow Groq is not waited for past SECOND_WAIT_S
                budget = UNSURE_WAIT_S if confidence is None or confidence < UNSURE_BELOW else SECOND_WAIT_S
                left = max(0.2, budget - (start - self.released))
                answer = await asyncio.wait_for(asyncio.shield(second), left)
            else:  # nothing else heard words: Groq gets its full stt.second_timeout_s
                answer = await second
        except Exception as error:  # no network, refused, too slow: the cloud's answer (or the local engine) stays
            slow = not second.done()  # our own wait ran out; Groq is still working (its answer is logged later)
            if slow:
                logger.warning("Groq Whisper slow: no answer %.1f s after release; the cloud's text is used",
                               time.perf_counter() - self.released)
            else:
                logger.warning("Groq Whisper failed: %s: %s", type(error).__name__, error)
            answer = None
        heard.timings["second_wait"] = round((time.perf_counter() - start) * 1000, 1)
        heard.second = answer or {}
        pick = whisper.choose_groq_first(cloud_text, confidence, answer, self.is_command) if groq_first \
            else whisper.choose(cloud_text, confidence, answer)
        if pick.merge:
            merged = await whisper.merge(cloud_text, pick.text, config.secret("GROQ_API_KEY") or "")
            pick.engine, pick.reason = ("merged", "merged both") if merged else ("groq", "they disagree; Groq kept")
            pick.text = merged or pick.text
        heard.referee = pick.reason
        if pick.engine and pick.engine != "cloud" and pick.text != cloud_text:
            heard.text, heard.engine, heard.note = pick.text, pick.engine, heard.note.replace("; used local", "")
        elif pick.engine == "both":
            heard.engine = "both"
        heard.timings["final_after_release"] = round((time.perf_counter() - self.released) * 1000, 1)
        if slow:  # one log row per turn: written when Groq's late answer (or failure) arrives
            asyncio.create_task(self._log_later(heard, second))
        else:
            self._measure(cloud_text, confidence, heard)
        return words if heard.engine in ("cloud", "both") and heard.text == cloud_text else None

    async def _log_later(self, heard: Heard, second: asyncio.Task) -> None:
        """Fast path: once Groq answers, write both engines' text to the measurement log (nothing else changes)."""
        heard.second = await whisper.finish_later(second) or {}
        self._measure(heard.raw or heard.text, heard.confidence, heard)

    def _measure(self, cloud_text: str, confidence: float | None, heard: Heard) -> None:
        """One line per turn in ~/.jarvis/data/hearing.jsonl: both engines' text, confidence, timing and the
        referee's choice, so "is two ears better?" is answered with numbers (no audio is kept)."""
        second = heard.second or {}
        row = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "audio_s": heard.audio_s,
               "cloud": cloud_text, "cloud_conf": confidence, "cloud_ms": heard.timings.get("cloud_final"),
               "groq": second.get("text", ""), "groq_raw": second.get("raw", ""), "language": second.get("language"),
               "groq_ms": second.get("ms"), "junk": second.get("junk", ""), "chosen": heard.text,
               "engine": heard.engine, "referee": heard.referee}
        try:
            with open(paths.folder("data") / "hearing.jsonl", "a", encoding="utf-8") as file:
                file.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError as error:  # the measurement log must never break a turn
            logger.warning("hearing log unavailable: %s", error)

    async def cancel(self) -> None:
        """Abandon the turn without a result (e.g. Jarvis is shutting down); a kept session is closed too."""
        if self.warm_closer:
            self.warm_closer.cancel()
            self.warm_closer = None
        if self.warm:
            warm, self.warm = self.warm, None
            await warm.close()
        if self.source:
            self.source.stop()
            self.source = None
        if self.connecting:
            self.connecting.cancel()
        if self.session:
            await self.session.close()
