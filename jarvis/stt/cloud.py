"""Cloud speech-to-text: one AssemblyAI streaming session (Universal Streaming, API v3).

Use:  session = CloudSession(key, keyterms, on_partial=…)
      await session.open()           # ~1.2 s; started at key-down so it overlaps your speech (D47)
      session.feed(chunk) …          # 16 kHz 16-bit mono audio
      result = await session.finish()  # at key release: forces the end of the turn, returns the text
`keyterms` (≤100 names) make the engine expect your contacts/apps: in the v1.2 bake-off they raised
"names heard right" from 69% to 88%.
"""

import asyncio
import json
import time
from collections.abc import Callable
from urllib.parse import quote

from jarvis.core import log

logger = log.get("stt")
MODEL = "universal-streaming-english"
URL = "wss://streaming.assemblyai.com/v3/ws"


def session_url(keyterms: list[str], model: str = MODEL, rate: int = 16000) -> str:
    """The streaming address, with up to 100 keyterms."""
    params = f"sample_rate={rate}&encoding=pcm_s16le&speech_model={model}"
    if keyterms:
        params += "&keyterms_prompt=" + quote(json.dumps(keyterms[:100]))
    return f"{URL}?{params}"


class CloudSession:
    """One talk turn's connection to AssemblyAI. Raises on any network or refusal problem (caller falls back)."""

    def __init__(self, key: str, keyterms: list[str], on_partial: Callable[[str], None] | None = None,
                 on_final: Callable[[str], None] | None = None):
        """Keep the settings; nothing connects until open()."""
        self.key, self.keyterms = key, keyterms
        self.on_partial, self.on_final = on_partial, on_final
        self.ws = None
        self.outbox: asyncio.Queue = asyncio.Queue()
        self.finals: list[str] = []
        self.words: list[dict] = []
        self.turn_ended = asyncio.Event()  # set by each end_of_turn message
        self.tasks: list[asyncio.Task] = []
        self.connect_ms: float | None = None
        self.closing: asyncio.Task | None = None  # background close after finish()

    async def open(self, timeout: float = 4.0) -> None:
        """Connect and wait for AssemblyAI's 'Begin'. Then start the send and receive loops."""
        import websockets

        start = time.perf_counter()
        self.ws = await asyncio.wait_for(
            websockets.connect(session_url(self.keyterms), additional_headers={"Authorization": self.key}), timeout)
        begin = json.loads(await asyncio.wait_for(self.ws.recv(), timeout))
        if begin.get("type") != "Begin":  # bad key, no balance, too many sessions …
            await self.ws.close()
            raise ConnectionError(f"AssemblyAI refused the session: {begin.get('error') or begin}")
        self.connect_ms = round((time.perf_counter() - start) * 1000, 1)
        self.tasks = [asyncio.create_task(self._send()), asyncio.create_task(self._receive())]

    def feed(self, chunk: bytes) -> None:
        """Queue audio for sending (never blocks)."""
        self.outbox.put_nowait(chunk)

    async def _send(self) -> None:
        """Send queued audio and control messages in order."""
        while (item := await self.outbox.get()) is not None:
            await self.ws.send(item)

    async def _receive(self) -> None:
        """Read partial and final transcripts as they arrive."""
        async for raw in self.ws:
            message = json.loads(raw)
            if message.get("type") != "Turn":
                continue
            words = message.get("words", [])
            text = " ".join(w["text"] for w in words)
            if message.get("end_of_turn"):
                final = (message.get("transcript") or text).strip()
                if final:
                    self.finals.append(final)
                    self.words += words
                    if self.on_final:
                        self.on_final(final)
                self.turn_ended.set()
            elif text and self.on_partial:
                self.on_partial(" ".join(self.finals + [text]))

    async def finish(self, timeout: float = 2.0) -> dict:
        """Key released: end the turn now (ForceEndpoint), wait for the final text, close the session.

        Returns {text, words, confidence, final_ms}. final_ms = time from this call to the final text.
        """
        released = time.perf_counter()
        self.turn_ended.clear()
        self.outbox.put_nowait(json.dumps({"type": "ForceEndpoint"}))
        try:
            await asyncio.wait_for(self.turn_ended.wait(), timeout)
            final_ms = round((time.perf_counter() - released) * 1000, 1)
        except TimeoutError:
            final_ms = None  # nothing came back in time; whatever finals we have are the answer
        # close in the background: the clean goodbye takes ~1 s and must not delay the answer
        self.closing = asyncio.create_task(self.close())
        confidences = [w["confidence"] for w in self.words if "confidence" in w]
        return {"text": " ".join(self.finals).strip(), "words": self.words, "final_ms": final_ms,
                "confidence": round(sum(confidences) / len(confidences), 3) if confidences else None}

    async def close(self) -> None:
        """Ask AssemblyAI to end the session and close the connection (safe to call twice)."""
        if not self.ws:
            return
        self.outbox.put_nowait(json.dumps({"type": "Terminate"}))
        self.outbox.put_nowait(None)  # stops the send loop after Terminate
        try:  # waiting briefly lets the server close the session cleanly (avoids "too many sessions")
            await asyncio.wait_for(asyncio.gather(*self.tasks, return_exceptions=True), 1.5)
        except TimeoutError:
            pass
        for task in self.tasks:
            task.cancel()
        await self.ws.close()
        self.ws = None
