"""Microphone input (and a WAV stand-in for tests), plus a quick mic-health verdict.

Mic.start(on_chunk) opens the default input (PipeWire) only when you press talk, never before
(privacy, and Bluetooth headsets drop to call quality while their mic is open, D57). It hands
50 ms chunks of 16 kHz 16-bit mono audio to `on_chunk` on the asyncio loop. Opening takes ~100 ms.
WavSource has the same interface and plays a recording in, for tests and usertests.
"""

import asyncio
import math
import time
import wave
from collections.abc import Callable
from pathlib import Path

import numpy as np

from jarvis.core import log

logger = log.get("audio")
RATE = 16000  # what both speech engines want
CHUNK_MS = 50  # AssemblyAI recommends 50-100 ms frames
CHUNK_SAMPLES = RATE * CHUNK_MS // 1000
OPEN = {"mics": 0}  # Jarvis's own open microphones: on a Mac "the mic is in use" can't name the app (P3), so
# while Jarvis itself records, another app's use can't be told apart from its own


class Mic:
    """The microphone, open only between start() and stop()."""

    def __init__(self) -> None:
        """Nothing is opened here."""
        self.stream = None
        self.opened_ms: float | None = None  # how long start() took until the first audio arrived

    def start(self, on_chunk: Callable[[bytes], None], loop: asyncio.AbstractEventLoop | None = None) -> None:
        """Open the mic; every 50 ms `on_chunk(bytes)` is called on `loop` (default: the running one).

        Opening the device blocks for ~70 ms, so the listener calls this from a worker thread and
        passes the event loop in.
        """
        import sounddevice

        loop = loop or asyncio.get_running_loop()
        began = time.perf_counter()

        def callback(indata, frames, timing, status) -> None:
            """Sound-card thread: pass the chunk to the event loop (never do work here)."""
            if self.opened_ms is None:
                self.opened_ms = round((time.perf_counter() - began) * 1000, 1)
            loop.call_soon_threadsafe(on_chunk, bytes(indata))

        self.opened_ms = None
        self.stream = sounddevice.RawInputStream(samplerate=RATE, channels=1, dtype="int16",
                                                 blocksize=CHUNK_SAMPLES, latency="low", callback=callback)
        self.stream.start()
        OPEN["mics"] += 1

    def stop(self) -> None:
        """Close the mic (safe to call twice)."""
        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None
            OPEN["mics"] = max(0, OPEN["mics"] - 1)


class WavSource:
    """A recording that behaves like the Mic (16 kHz mono 16-bit WAV). speed=1 is real time."""

    def __init__(self, path: str | Path, speed: float = 1.0):
        """Read the whole file now; playback starts at start()."""
        with wave.open(str(path)) as f:
            if f.getframerate() != RATE or f.getnchannels() != 1 or f.getsampwidth() != 2:
                raise ValueError(f"{path} must be a 16 kHz mono 16-bit WAV")
            self.data = f.readframes(f.getnframes())
        self.speed, self.task, self.opened_ms = speed, None, 0.0

    def start(self, on_chunk: Callable[[bytes], None]) -> None:
        """Begin feeding chunks to on_chunk from an asyncio task."""
        async def feed() -> None:
            """Send one 50 ms chunk per 50 ms (divided by speed)."""
            step = CHUNK_SAMPLES * 2
            for i in range(0, len(self.data), step):
                on_chunk(self.data[i:i + step])
                await asyncio.sleep(CHUNK_MS / 1000 / self.speed)

        self.task = asyncio.create_task(feed())

    @property
    def finished(self) -> bool:
        """True when the whole recording has been fed in."""
        return bool(self.task and self.task.done())

    def stop(self) -> None:
        """Stop feeding (like releasing the talk key)."""
        if self.task:
            self.task.cancel()


def health(pcm: bytes) -> dict:
    """A plain verdict on a recording: loudness, clipping, and whether the mic seems too quiet."""
    samples = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
    if not samples.size:
        return {"verdict": "no audio", "peak_db": None, "rms_db": None, "clipping_pct": 0.0}

    def db(value: float) -> float:
        """Level in dB relative to full scale (0 dB = loudest possible)."""
        return round(20 * math.log10(max(value, 1e-9)), 1)

    peak, rms = float(np.abs(samples).max()), float(np.sqrt(np.mean(samples ** 2)))
    clipping = round(float(np.mean(np.abs(samples) > 0.99)) * 100, 2)
    verdict = "ok"
    if clipping > 0.5:
        verdict = "clipping: lower the mic gain"
    elif peak < 0.03:  # speech never got above about -30 dB
        verdict = "very quiet: speak closer or raise the mic gain"
    return {"verdict": verdict, "peak_db": db(peak), "rms_db": db(rms), "clipping_pct": clipping}
