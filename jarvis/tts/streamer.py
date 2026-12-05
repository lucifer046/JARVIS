"""Speak text the fast way: clause by clause, synthesising the next clause while the current one plays.

Kayra measured first-word time dropping from 6.9 s to 1.4 s by not waiting for whole sentences
(tts.md §3). Speech.say(text) splits the text into clauses, renders clause 1, starts playing it,
renders clause 2 meanwhile, and so on. Speech.say_stream(chunks) does the same for text that is
still arriving from the cloud brain (D51). Cancelling the task (or stop()) silences it at once.
"""

import asyncio
import re
from collections.abc import AsyncIterator, Callable
from concurrent.futures import ThreadPoolExecutor

from jarvis.audio.output import Speaker, earcon
from jarvis.core import log
from jarvis.tts.supertonic import Voice

logger = log.get("tts")
MAX_WORDS = 14  # a clause longer than this is cut at a word boundary, so first audio never waits long
_WAIT = object()  # say_stream: "the next clause hasn't arrived yet"


def clauses(text: str) -> list[str]:
    """Split text into speakable pieces: sentences, then commas/semicolons, then at most MAX_WORDS words."""
    pieces = []
    for sentence in re.split(r"(?<=[.!?।])\s+", text.strip()):
        # 1. split at , ; : only when both sides are at least 3 words (keeps "Yes, sir." together)
        parts, current = [], ""
        for chunk in re.split(r"(?<=[,;:])\s+", sentence):
            current = f"{current} {chunk}".strip()
            if len(current.split()) >= 3:
                parts.append(current)
                current = ""
        if current:
            if parts and len(current.split()) < 3:
                parts[-1] = f"{parts[-1]} {current}"
            else:
                parts.append(current)
        # 2. cap very long pieces
        for part in parts:
            words = part.split()
            while len(words) > MAX_WORDS:
                pieces.append(" ".join(words[:MAX_WORDS]))
                words = words[MAX_WORDS:]
            if words:
                pieces.append(" ".join(words))
    return [p for p in pieces if p]


def ready_clauses(buffer: str) -> tuple[list[str], str]:
    """For streamed text: (clauses that are complete, the unfinished rest to keep waiting on).

    A clause is complete once a sentence has ended, or a comma/semicolon follows 3+ words, or the
    text has passed MAX_WORDS words. The last piece always waits: more words may still arrive.
    """
    cut = 0
    for found in re.finditer(r"[.!?](?=\s)|[,;:](?=\s)", buffer):
        piece = buffer[cut:found.end()]
        if found.group() in ".!?" or len(piece.split()) >= 3:
            cut = found.end()
    if not cut and len(buffer.split()) > MAX_WORDS:  # a long run with no punctuation yet
        cut = buffer.rstrip().rfind(" ")
    return (clauses(buffer[:cut]) if cut > 0 else []), buffer[cut:].lstrip()


class Speech:
    """Connects a Voice (makes audio) to the Speaker (plays it). One worker thread does all synthesis."""

    def __init__(self, voice: Voice, speaker: Speaker):
        """Keep the voice and speaker; synthesis runs in one background thread, never on the event loop."""
        self.voice, self.speaker = voice, speaker
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tts")

    async def say(self, text: str, on_clause: Callable[[str, int], None] | None = None) -> bool:
        """Speak text. on_clause(clause, index) is called as each clause starts playing (captions, state).

        Returns True if everything was spoken, False if stop() cut it short. Cancelling the task
        that awaits this also stops the audio at once.
        """
        loop = asyncio.get_running_loop()
        parts = clauses(text)
        if not parts:
            return True
        pending = loop.run_in_executor(self.worker, self.voice.synth, parts[0])
        try:
            for index, part in enumerate(parts):
                samples = await pending
                if index + 1 < len(parts):  # render the next clause while this one plays: no gaps
                    pending = loop.run_in_executor(self.worker, self.voice.synth, parts[index + 1])
                if on_clause:
                    on_clause(part, index)
                if not await self.speaker.play(samples):
                    return False  # stopped from outside
            return True
        except asyncio.CancelledError:
            self.speaker.stop()
            raise

    async def say_stream(self, chunks: AsyncIterator[str], on_clause: Callable[[str, int], None] | None = None) -> bool:
        """Speak text that is still arriving (the cloud brain's tokens, D51): each clause is rendered and
        played as soon as it is complete, while later text keeps streaming in. Same return as say(); an error
        raised by chunks is raised here, after the clauses that came before it were spoken."""
        loop = asyncio.get_running_loop()
        ready: asyncio.Queue = asyncio.Queue()  # finished clauses; None = no more text

        async def split() -> None:
            """Turn incoming chunks into finished clauses."""
            buffer = ""
            try:
                async for chunk in chunks:
                    done, buffer = ready_clauses(buffer + chunk)
                    for part in done:
                        ready.put_nowait(part)
                for part in clauses(buffer):  # the stream ended: the rest is complete now
                    ready.put_nowait(part)
            finally:
                ready.put_nowait(None)

        splitter = asyncio.create_task(split())
        try:
            part, index = await ready.get(), 0
            pending = loop.run_in_executor(self.worker, self.voice.synth, part) if part is not None else None
            while part is not None:
                samples = await pending
                # 1. if the next clause is already here, render it while this one plays (no gaps) …
                upcoming = ready.get_nowait() if not ready.empty() else _WAIT
                if upcoming not in (_WAIT, None):
                    pending = loop.run_in_executor(self.worker, self.voice.synth, upcoming)
                if on_clause:
                    on_clause(part, index)
                if not await self.speaker.play(samples):
                    return False  # stopped from outside
                # 2. … otherwise play this one first and only then wait for the brain (never the other way)
                if upcoming is _WAIT:
                    upcoming = await ready.get()
                    if upcoming is not None:
                        pending = loop.run_in_executor(self.worker, self.voice.synth, upcoming)
                part, index = upcoming, index + 1
            await splitter  # F273: an error from the text (the brain failed) reaches the caller, never lost
            return True
        except asyncio.CancelledError:
            self.speaker.stop()
            raise
        finally:
            splitter.cancel()

    async def earcon(self, name: str) -> bool:
        """Play a short non-speech sound (done, fail, question, listen, stop)."""
        return await self.speaker.play(earcon(name, self.speaker.rate))

    def stop(self) -> None:
        """Silence immediately."""
        self.speaker.stop()

    def close(self) -> None:
        """Stop and release the worker thread (daemon shutdown)."""
        self.stop()
        self.worker.shutdown(wait=False, cancel_futures=True)
