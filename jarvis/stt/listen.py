"""One push-to-talk turn: key down -> listen -> key up -> the text you said (stt.md §3).

Listener.start() at key-down opens the mic AND the cloud session at the same time (D47: the
~1.2 s connect overlaps your speech). Audio that arrives before the connection is ready is kept
and sent the moment it opens, so nothing is lost. Listener.stop() at key-up returns a Heard.

Fallback, in order: cloud -> local Parakeet. The cloud is skipped or abandoned when there is no key,
it refuses or drops the connection, or it doesn't answer in time; the local engine then decodes
the whole recording (kept in memory for exactly this). Then names are repaired (repair.py) and a
low-confidence result is flagged `unsure`, so the turn can ask "Did you say …?" instead of acting.
"""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from jarvis.audio.capture import Mic, health
from jarvis.core import config, log
from jarvis.stt import repair
from jarvis.stt.cloud import CloudSession
from jarvis.stt.local import Parakeet

logger = log.get("stt")
UNSURE_BELOW = 0.55  # average cloud word confidence under this = "did you say …?" (layer L5)
SPEECH_PEAK_DB = -30  # quieter than this all the way through = nobody spoke (room noise only)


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
            self.session = CloudSession(key, repair.keyterms(), on_partial=self.on_partial)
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

    async def _connect(self) -> None:
        """Open the cloud session, then send everything recorded so far (in 100 ms frames: the API takes ≤1 s each)."""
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
        if isinstance(self.source, Mic):  # closing the device blocks ~50-80 ms, like opening: off the loop
            await asyncio.get_running_loop().run_in_executor(None, self.source.stop)
        else:
            self.source.stop()
        heard = Heard(audio_s=round(len(self.audio) / 32000, 2), mic=health(bytes(self.audio)))
        heard.timings["mic_open"] = getattr(self.source, "opened_ms", None)
        self.source = None
        released = time.perf_counter()
        words: list[dict] | None = None

        # 1. the cloud, if it was asked for and is (or becomes) connected in time
        if self.connecting:
            try:
                await asyncio.wait_for(asyncio.shield(self.connecting), timeout=2.0)
                result = await self.session.finish(timeout=float(config.get("stt.final_timeout_s")))
                heard.timings["cloud_connect"] = self.session.connect_ms
                heard.timings["final_after_release"] = round((time.perf_counter() - released) * 1000, 1)
                if result["text"]:
                    heard.text, heard.engine, heard.confidence = result["text"], "cloud", result["confidence"]
                    words = result["words"]
            except Exception as error:  # no network, refused, dropped, too slow: fall back to local
                heard.note = f"cloud failed ({type(error).__name__}: {error}); used local"
                logger.warning("cloud speech failed, using local: %s", error)
                self.connecting.cancel()
                if self.session:
                    await self.session.close()

        # 2. the local engine: when local-only, when the cloud failed, or when the cloud heard nothing
        #    although there was sound (a silent recording isn't worth loading the 1 GB model for)
        cloud_answered = bool(self.connecting) and not heard.note
        loud_enough = (heard.mic.get("peak_db") or -99) > SPEECH_PEAK_DB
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
            unsure_words = None if words is None else {
                w["text"].lower().strip(".,!?") for w in words if w.get("confidence", 1) < 0.6}
            heard.text, heard.repaired = repair.repair(heard.text, repair.vocabulary(), unsure_words)
            heard.unsure = heard.confidence is not None and heard.confidence < UNSURE_BELOW
        # Kayra bug B9: always log what was heard, how, and how fast
        logger.info("heard %r via %s (conf %s, %.1f s audio, %s ms after release)%s%s", heard.text,
                    heard.engine or "nothing", heard.confidence, heard.audio_s,
                    heard.timings.get("final_after_release"),
                    f" repaired {heard.repaired}" if heard.repaired else "", f" — {heard.note}" if heard.note else "")
        return heard

    async def cancel(self) -> None:
        """Abandon the turn without a result (e.g. Jarvis is shutting down)."""
        if self.source:
            self.source.stop()
            self.source = None
        if self.connecting:
            self.connecting.cancel()
        if self.session:
            await self.session.close()
