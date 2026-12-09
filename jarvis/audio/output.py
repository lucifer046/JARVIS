"""Jarvis's one audio output: a stream that stays open, so speech starts and stops instantly.

Everything Jarvis plays (speech, earcons) goes through one Speaker. Audio is queued as numpy
arrays; the sound card pulls 20 ms blocks from that queue in its own thread (`_fill`). stop()
empties the queue, so the next block is already silence: no killing processes, no leftovers.
Also here: earcons, the short non-speech sounds for done / failed / question (tts.md §8b).
"""

import asyncio
import threading
import time
from collections import deque

import numpy as np

from jarvis.core import log

logger = log.get("audio")
RATE = 44100  # Supertonic's rate (D227), the default; with Phonon the Speaker opens at 24 kHz (tts/engine.py, D237)
BLOCK_MS = 20  # how often the sound card asks for audio; also the worst-case extra delay of stop()
CLOSE_WAIT_S = 1.0  # F365: the longest the shutdown waits for the sound server to let the stream go


class Speaker:
    """The output stream. Call start() once; play() from the asyncio loop; stop() from anywhere."""

    def __init__(self, rate: int = RATE):
        """Prepare the queue; nothing touches the sound card until start()."""
        self.rate = rate
        self.queue: deque = deque()  # items: [samples, position, future, loop]
        self.lock = threading.Lock()  # shared with the sound-card thread; held only for a few microseconds
        self.stream = None
        self.level = 0.0  # loudness of the last block (0..1), for the orb animation
        self.stopped_at: float | None = None  # when stop() was called (to measure stop -> silence)
        self.silent_after_stop_ms: float | None = None

    def start(self) -> None:
        """Open the default output (PipeWire) and keep it open for the life of the daemon."""
        import sounddevice

        self.stream = sounddevice.OutputStream(
            samplerate=self.rate, channels=1, dtype="float32", latency="low",
            blocksize=self.rate * BLOCK_MS // 1000, callback=self._fill)
        self.stream.start()
        logger.info("audio output open (%d Hz, %.0f ms device latency)", self.rate, self.stream.latency * 1000)

    def close(self) -> None:
        """Stop everything and close the stream (daemon shutdown).

        F365 (12-09 14:38): when the PC shuts down, PipeWire stops at the same moment as Jarvis, and a close that
        hangs on it held the whole stop (it runs on the event loop, so no time limit could fire) until systemd
        killed Jarvis. The close runs in its own thread and is given CLOSE_WAIT_S; a stuck one is left behind,
        and the process exits without it."""
        self.stop()
        if self.stream:
            stream, self.stream = self.stream, None
            closer = threading.Thread(target=stream.close, daemon=True, name="audio-close")
            closer.start()
            closer.join(CLOSE_WAIT_S)
            if closer.is_alive():
                logger.warning("audio output did not close within %g s (the sound server is stopping?)",
                               CLOSE_WAIT_S)

    @property
    def busy(self) -> bool:
        """True while something is queued or playing."""
        return bool(self.queue)

    def play(self, samples: np.ndarray) -> asyncio.Future:
        """Queue audio. Returns a future: True when it finished playing, False if stop() cut it off."""
        loop = asyncio.get_running_loop()
        future = loop.create_future()
        with self.lock:
            self.queue.append([np.asarray(samples, np.float32).reshape(-1), 0, future, loop])
        return future

    def stop(self) -> None:
        """Silence now: drop everything queued. Whatever was waiting on play() gets False."""
        with self.lock:
            dropped, self.queue = list(self.queue), deque()
            self.stopped_at = time.perf_counter() if dropped else self.stopped_at
        for _, _, future, loop in dropped:
            _resolve(loop, future, False)

    def _fill(self, outdata, frames, timing, status) -> None:
        """Sound-card thread: copy the next `frames` samples into outdata (silence if nothing is queued)."""
        out = outdata[:, 0]
        written = 0
        with self.lock:
            while written < frames and self.queue:
                item = self.queue[0]
                samples, position = item[0], item[1]
                count = min(frames - written, len(samples) - position)
                out[written:written + count] = samples[position:position + count]
                written += count
                item[1] += count
                if item[1] >= len(samples):  # this piece finished playing
                    self.queue.popleft()
                    _resolve(item[3], item[2], True)
            if written == 0 and self.stopped_at is not None:  # first silent block after stop()
                self.silent_after_stop_ms = (time.perf_counter() - self.stopped_at) * 1000
                self.stopped_at = None
        out[written:] = 0.0
        self.level = float(np.sqrt(np.mean(out ** 2))) * 4 if written else 0.0  # x4: speech RMS is ~0.05-0.2


def _resolve(loop: asyncio.AbstractEventLoop, future: asyncio.Future, value: bool) -> None:
    """Finish a play() future from any thread (the loop may already be closed at shutdown)."""
    try:
        loop.call_soon_threadsafe(lambda: future.done() or future.set_result(value))
    except RuntimeError:
        pass


# ---------- earcons ----------

EARCONS = {  # name -> list of (frequency Hz, milliseconds); short, quiet, recognisable
    "done": [(660, 60), (880, 90)],      # rising two-note: it worked
    "fail": [(440, 90), (330, 140)],     # falling: it didn't
    "question": [(520, 70), (780, 110)],  # rising wider: Jarvis needs an answer
    "listen": [(880, 50)],               # one high blip: microphone open
    "stop": [(440, 50)],                 # one low blip: microphone closed / cancelled
}


def earcon(name: str, rate: int = RATE, volume: float = 0.2) -> np.ndarray:
    """Make an earcon as samples: sine notes with 5 ms fades so there are no clicks."""
    notes = []
    for frequency, ms in EARCONS[name]:
        t = np.arange(int(rate * ms / 1000)) / rate
        note = np.sin(2 * np.pi * frequency * t) * volume
        fade = min(len(note) // 2, int(rate * 0.005))
        note[:fade] *= np.linspace(0, 1, fade)
        note[-fade:] *= np.linspace(1, 0, fade)
        notes.append(note)
    return np.concatenate(notes).astype(np.float32)
