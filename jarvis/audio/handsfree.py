"""Hands-free listening parts: the wake word, voice activity, the end of a command, and the audio tap.

    ears = Ears();  ears.feed(pcm)          -> (speaking: bool, heard: ["jarvis"] / ["stop"] / [])
                                            (Ears = Vad + Wake, with the spotter restarted at each onset)
    end = Endpointer(); end.update(speech, now) -> None | "end" | "no_speech" | "too_long"
    tap = Tap(preroll); tap.start(on_chunk) # a source the Listener reads, fed by the always-open mic

All of it runs on the CPU, locally, through sherpa-onnx (D43): nothing leaves the laptop until the
wake word is heard. Both models were chosen in the v1.2 bake-off (on synthetic clips: Silero VAD
found speech in 109/110, TEN in 104/110; the keyword spotter caught 11/11 "jarvis" with 0 false
accepts). The keyword spotter needs no training: the phrases are given as text.

Samples are float32 at 16 kHz mono (audio/capture.py's RATE); chunks arrive every 50 ms.

Measured (v1.16, Jarvis's 10 TTS voices, 40 wake clips + 60 look-alike sentences such as "Travis went
to the harvest festival", fed back to back like a live mic): one endless spotter stream caught only
22/40 — it carries context from earlier words — so the spotter is RESTARTED whenever speech begins
after a pause, primed with the 0.4 s before it: 38/40 caught, 0/60 false wakes, ~1-1.7 ms of CPU per
50 ms chunk. (The 2 misses were one voice, M4. Your own recordings will tell the real numbers.)
"""

import collections
import time
from collections.abc import Callable

import numpy as np

from jarvis.audio.capture import CHUNK_MS, RATE
from jarvis.core import config, paths

KWS_NAME = "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01"
KWS_FILES = "epoch-12-avg-2-chunk-16-left-64"
WAKE_PHRASES = ("JARVIS", "HEY JARVIS")  # your choice (v1.16): both
# Other ways the owner says the wake word, reported as "jarvis" (owner's recording 2026-11-17: a soft or silent
# "r", heard by the speech engine as "Javis"). "CHARLIE"-like words are NOT added: they are real words.
WAKE_VARIANTS = ("JAVIS",)
STOP_PHRASES = ("STOP", "JARVIS STOP")  # barge-in while Jarvis is talking (ignored otherwise)
# Measured on the owner's recording (about 16 wake words) + 56 look-alike TTS sentences (D115): threshold 0.25 and
# no boost caught 6; 0.15 with a 1.5 boost and "Javis" caught 11, the only extra false wake being "Java is …".
WAKE_THRESHOLD = 0.15
WAKE_BOOST = 1.5


def models_missing() -> str:
    """'' if the wake-word and VAD models are on disk, else which one is missing (python setup.py fetches them)."""
    folder = paths.folder("models")
    for needed in (folder / "silero_vad.onnx", folder / KWS_NAME / "tokens.txt"):
        if not needed.exists():
            return f"{needed.name} is missing from ~/.jarvis/models (run python setup.py)"
    return ""


def to_float(pcm: bytes) -> np.ndarray:
    """16-bit PCM bytes -> float32 samples in -1..1 (what the models take)."""
    return np.frombuffer(pcm, np.int16).astype(np.float32) / 32768


class Wake:
    """The keyword spotter, listening continuously for the wake phrases (and "stop" for barge-in)."""

    def __init__(self, threshold: float = WAKE_THRESHOLD):
        """Load the spotter (~0.2 s) and turn the phrases into its tokens (written to the cache folder). The
        assistant's own name (assistant.name) is added as it is when hands-free starts."""
        import sentencepiece
        import sherpa_onnx

        folder = paths.folder("models") / KWS_NAME
        bpe = sentencepiece.SentencePieceProcessor(model_file=str(folder / "bpe.model"))
        def line(phrase: str, name: str, boost: str = "") -> str:
            """One keyword line: its tokens, an optional boost (":1.5": easier to trigger), the name it reports."""
            return f"{' '.join(bpe.encode(phrase, out_type=str))}{boost} @{name}\n"

        boost = f" :{WAKE_BOOST}"
        lines = [line(p, p.lower().replace(" ", "_"), boost) for p in WAKE_PHRASES]
        lines += [line(p, "jarvis", boost) for p in WAKE_VARIANTS]
        lines += [line(p, p.lower().replace(" ", "_")) for p in STOP_PHRASES]  # stop: no boost (only cancels speech)
        own = config.assistant_name().upper()  # v1.42 (D274): its own name wakes it too, reported as "jarvis"
        if own != "JARVIS" and own.replace(" ", "").isalpha():
            lines += [line(own, "jarvis", boost), line(f"HEY {own}", "hey_jarvis", boost),
                      line(f"{own} STOP", "jarvis_stop")]
        keywords = paths.folder("cache") / "wake-keywords.txt"
        keywords.write_text("".join(lines))
        self.spotter = sherpa_onnx.KeywordSpotter(
            tokens=str(folder / "tokens.txt"), encoder=str(folder / f"encoder-{KWS_FILES}.int8.onnx"),
            decoder=str(folder / f"decoder-{KWS_FILES}.int8.onnx"),
            joiner=str(folder / f"joiner-{KWS_FILES}.int8.onnx"),
            keywords_file=str(keywords), keywords_threshold=threshold, num_threads=1)
        self.stream = self.spotter.create_stream()

    def restart(self, preroll: list[np.ndarray]) -> None:
        """A fresh stream (no context from earlier words), fed the audio just before speech began."""
        self.stream = self.spotter.create_stream()
        for samples in preroll:
            self.feed(samples)

    def feed(self, samples: np.ndarray) -> list[str]:
        """Add 50 ms of audio; returns the phrases heard just now ("jarvis", "hey_jarvis", "stop", "jarvis_stop")."""
        self.stream.accept_waveform(RATE, samples)
        hits = []
        while self.spotter.is_ready(self.stream):
            self.spotter.decode_stream(self.stream)
            if found := self.spotter.get_result(self.stream):
                hits.append(found)
                self.spotter.reset_stream(self.stream)  # so the same word isn't reported twice
        return hits


class Vad:
    """Silero voice-activity detection: is someone speaking right now?"""

    def __init__(self):
        """Load Silero (~0.05 s)."""
        import sherpa_onnx

        config = sherpa_onnx.VadModelConfig()
        config.silero_vad.model = str(paths.folder("models") / "silero_vad.onnx")
        config.silero_vad.min_silence_duration = 0.25
        config.sample_rate = RATE
        self.window = config.silero_vad.window_size
        self.detector = sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=30)
        self.pending = np.zeros(0, np.float32)

    def feed(self, samples: np.ndarray) -> bool:
        """Add audio (any length); True while speech is going on."""
        self.pending = np.concatenate([self.pending, samples])
        while len(self.pending) >= self.window:
            self.detector.accept_waveform(self.pending[:self.window])
            self.pending = self.pending[self.window:]
        while not self.detector.empty():  # finished segments aren't needed: only "is it speech now"
            self.detector.pop()
        return self.detector.is_speech_detected()

    def reset(self) -> None:
        """Forget everything (a new command starts)."""
        self.detector.reset()
        self.pending = np.zeros(0, np.float32)


class Ears:
    """VAD + wake word together: what the always-open mic feeds every chunk."""

    def __init__(self, threshold: float = WAKE_THRESHOLD):
        """Load both models (~1.3 s: call from a worker thread)."""
        self.wake, self.vad, self.recent = Wake(threshold), Vad(), Recent(0.4)
        self.speaking = False

    def feed(self, pcm: bytes) -> tuple[bool, list[str]]:
        """One 50 ms chunk -> (is someone speaking, phrases heard just now)."""
        samples = to_float(pcm)
        speaking = self.vad.feed(samples)
        if speaking and not self.speaking:  # speech begins: a fresh spotter, primed with the moment before
            self.wake.restart(self.recent.take())
        self.speaking = speaking
        self.recent.add(samples)
        return speaking, self.wake.feed(samples)


class Endpointer:
    """When has the command ended? Silence after speech, nobody speaking at all, or far too long.

    Kayra measured ~420 ms as the fastest safe end for short commands; 0.7 s leaves room for a short
    pause in the middle of a sentence ("open … Chrome"). A wake word with nothing after it ends quietly.
    """

    END_SILENCE_S = 0.7  # this much silence after speech = the command is over
    NO_SPEECH_S = 4.0  # nothing said this long after the wake word = never mind
    MAX_S = 10.0  # a command longer than this is cut (F15: noise kept one capture open 11.3 s; the key still
    #               allows long dictation)

    def __init__(self):
        """Not started."""
        self.started = self.last_speech = 0.0
        self.heard = False

    def start(self, now: float | None = None) -> None:
        """The wake word was just heard."""
        self.started = now if now is not None else time.monotonic()
        self.last_speech, self.heard = self.started, False

    def update(self, speech: bool, now: float | None = None) -> str | None:
        """Called every chunk with the VAD's verdict. None = keep listening."""
        now = now if now is not None else time.monotonic()
        if speech:
            self.heard, self.last_speech = True, now
        if now - self.started > self.MAX_S:
            return "too_long"
        if self.heard and now - self.last_speech >= self.END_SILENCE_S:
            return "end"
        if not self.heard and now - self.started >= self.NO_SPEECH_S:
            return "no_speech"
        return None


class Tap:
    """An audio source for the Listener (like capture.Mic), fed by the always-open mic.

    It starts with `preroll`: the audio just before it was opened, so a command said in the same
    breath as the wake word ("Jarvis open Chrome") isn't clipped at its first word.
    """

    def __init__(self, preroll: list[bytes] | None = None):
        """Nothing flows until start()."""
        self.preroll = list(preroll or [])
        self.on_chunk: Callable[[bytes], None] | None = None
        self.stopped = False
        self.opened_ms = 0.0  # the mic is already open: no opening time

    def start(self, on_chunk: Callable[[bytes], None]) -> None:
        """The Listener begins reading: the pre-roll first, then each new chunk."""
        self.on_chunk = on_chunk
        for chunk in self.preroll:
            on_chunk(chunk)
        self.preroll = []

    def push(self, chunk: bytes) -> None:
        """A new 50 ms chunk from the mic. Before start() it is kept (the Listener may take a moment)."""
        if self.on_chunk:
            self.on_chunk(chunk)
        elif not self.stopped:
            self.preroll.append(chunk)

    def stop(self) -> None:
        """The Listener is done reading."""
        self.on_chunk, self.stopped = None, True


class Recent:
    """The last few hundred milliseconds of mic audio (a pre-roll): PCM bytes or float samples, per chunk."""

    def __init__(self, seconds: float = 0.4):
        """Keep about `seconds` of 50 ms chunks."""
        self.chunks: collections.deque = collections.deque(maxlen=max(1, int(seconds * 1000 / CHUNK_MS)))

    def add(self, chunk) -> None:
        """Remember one chunk (the oldest falls out)."""
        self.chunks.append(chunk)

    def take(self) -> list:
        """Everything kept, oldest first, and forget it."""
        chunks = list(self.chunks)
        self.chunks.clear()
        return chunks
