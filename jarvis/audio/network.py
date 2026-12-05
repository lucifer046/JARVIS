"""Where Jarvis's voice plays: the PC speaker, a paired phone, or both (v1.28, D163).

    outputs = Outputs(speaker)           # the conversation's one router; Speech plays through it
    outputs.phone = PhoneSink(send)      # while a phone turn runs (ipc/phone.py sets and clears it)
    outputs.target = "both"              # pc | phone | both
    await outputs.play(samples)          # True when every destination finished, False if stop() cut it

Outputs looks like the Speaker to Speech (play / stop / rate / busy), so the voice pipeline doesn't change.
"Text only" (muted) silences only the PC: a phone that asked to hear the reply still hears it.

Audio to the phone is 24 kHz mono 16-bit PCM in 40 ms binary WebSocket frames, each starting with the tag
byte b"A". b"S" alone tells the phone to drop what it still has queued (stop / barge-in). The phone's own mic
frames come the other way with the tag b"M" (16 kHz, read by ipc/phone.py).
Imports only numpy and the standard library (audio is a low layer).
"""

import asyncio
import time
from collections.abc import Callable

import numpy as np

PHONE_RATE = 24000  # what the phone plays: half the bytes of 48 kHz, still clear speech
FRAME_MS = 40  # one WebSocket message per 40 ms of audio (1,920 bytes)
PC_RATE = 44100  # Supertonic's rate, used when there is no Speaker (rendered audio carries its own rate anyway)


def to_phone_pcm(samples: np.ndarray, rate: int = PC_RATE) -> bytes:
    """Float samples (-1..1) at `rate` -> 24 kHz int16 little-endian bytes (linear resampling is enough for
    speech, and needs no extra library)."""
    samples = np.asarray(samples, np.float32).reshape(-1)
    if len(samples) == 0:
        return b""
    count = int(round(len(samples) * PHONE_RATE / rate))
    resampled = np.interp(np.arange(count) * rate / PHONE_RATE, np.arange(len(samples)), samples)
    return (np.clip(resampled, -1.0, 1.0) * 32767).astype("<i2").tobytes()


class PhoneSink:
    """Sends reply audio to one phone. send(bytes) queues one binary WebSocket message (never blocks)."""

    def __init__(self, send: Callable[[bytes], None], rate: int = PC_RATE):
        """Nothing is sent until play()."""
        self.send, self.rate = send, rate
        self.ends_at = 0.0  # when (monotonic) the phone will have played everything sent so far
        self.waiting: list[tuple[asyncio.Future, asyncio.TimerHandle]] = []

    @property
    def busy(self) -> bool:
        """True while the phone is still playing what was sent."""
        return time.monotonic() < self.ends_at

    def play(self, samples: np.ndarray) -> asyncio.Future:
        """Send the audio now; the future becomes True once the phone has had time to play it (False if stopped)."""
        loop = asyncio.get_running_loop()
        future = loop.create_future()
        pcm = to_phone_pcm(samples, self.rate)
        step = PHONE_RATE * 2 * FRAME_MS // 1000  # bytes per frame (2 bytes a sample)
        for start in range(0, len(pcm), step):
            self.send(b"A" + pcm[start:start + step])
        # the phone plays pieces one after another: this one ends after everything already queued
        self.ends_at = max(self.ends_at, time.monotonic()) + len(pcm) / (PHONE_RATE * 2)
        timer = loop.call_later(max(0.0, self.ends_at - time.monotonic()),
                                lambda: future.done() or future.set_result(True))
        self.waiting = [w for w in self.waiting if not w[0].done()] + [(future, timer)]
        return future

    def stop(self) -> None:
        """Silence the phone now: it drops its queue, and whatever waits on play() gets False."""
        waiting, self.waiting = self.waiting, []
        for future, timer in waiting:
            timer.cancel()
            if not future.done():
                future.set_result(False)
        if self.ends_at > time.monotonic():
            self.send(b"S")
        self.ends_at = 0.0


class Outputs:
    """The router in front of the PC speaker and a phone. Speech plays through it as if it were the Speaker."""

    def __init__(self, pc=None):
        """pc: the Speaker (None: no sound card, or the voice is off)."""
        self.pc = pc
        self.phone: PhoneSink | None = None
        self.target = "pc"  # pc | phone | both
        self.pc_muted = False  # "text only": the PC stays silent, the phone may still hear

    @property
    def rate(self) -> int:
        """The sample rate Speech renders at (the Speaker's)."""
        return self.pc.rate if self.pc else PC_RATE

    @property
    def busy(self) -> bool:
        """True while any destination is still playing."""
        return bool((self.pc and self.pc.busy) or (self.phone and self.phone.busy))

    def destinations(self) -> list:
        """Where audio would play right now."""
        found = []
        if self.pc and not self.pc_muted and self.target in ("pc", "both"):
            found.append(self.pc)
        if self.phone and self.target in ("phone", "both"):
            found.append(self.phone)
        return found

    def silent(self) -> bool:
        """True when no destination would play (text only on the PC, no phone listening)."""
        return not self.destinations()

    def play(self, samples: np.ndarray) -> asyncio.Future:
        """Play on every destination; True once all finished, False if any was stopped."""
        loop = asyncio.get_running_loop()
        result = loop.create_future()
        futures = [where.play(samples) for where in self.destinations()]
        if not futures:
            result.set_result(True)
            return result

        def done(_) -> None:
            """Every destination finished (or was stopped)."""
            if not result.done():
                result.set_result(all(f.result() for f in futures))

        asyncio.gather(*futures).add_done_callback(done)
        return result

    def stop(self) -> None:
        """Silence everywhere now (the barge-in rule: only the sound stops)."""
        if self.pc:
            self.pc.stop()
        if self.phone:
            self.phone.stop()
