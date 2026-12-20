"""Cloud speech-to-text: one AssemblyAI streaming session (Universal Streaming, API v3).

Use:  session = CloudSession(key, keyterms, on_partial=…)
      await session.open()           # ~1.2 s; started at key-down so it overlaps your speech (D47)
      session.feed(chunk) …          # 16 kHz 16-bit mono audio
      result = await session.finish()  # at key release: forces the end of the turn, returns the text
      session.new_turn()               # (kept open with finish(keep=True)) the next turn on the same connection
`keyterms` (≤100 names) make the engine expect your contacts/apps: in the v1.2 bake-off they raised
"names heard right" from 69% to 88%.
One session can carry many turns: each Turn message has a `turn_order`, and an open session with no audio
stays up between turns (measured 2026-11-17), so listen.py keeps it for the next turn (D113).
"""

import asyncio
import json
import re
import time
from collections.abc import Callable
from urllib.parse import quote

from jarvis.core import config, log

logger = log.get("stt")
MODEL = "universal-streaming-english"
URL = "wss://streaming.assemblyai.com/v3/ws"
CHECK_URL = "https://api.assemblyai.com/v2/transcript?limit=1"  # free to ask: the key check (F493)
KEY_NAME = "ASSEMBLYAI_API_KEY"
MIN_CHUNK = 640  # bytes = 20 ms of 16 kHz 16-bit audio, the smallest piece AssemblyAI accepts
SETTLE_S = 0.3  # after release with every word already final: wait this long for more, then answer
LATE_FINAL_S = 0.6  # F16: a short clip's words can come later than final_timeout_s; wait this much more once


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
        self.pending = False  # the server has shown words (a partial) that no final has covered yet
        self.carry = b""  # a too-short piece of audio waiting for the next one (feed)
        self.last_order = -1  # the newest turn_order seen
        self.old_turns = -1  # messages with a turn_order up to this belong to earlier turns: ignored
        self.tasks: list[asyncio.Task] = []
        self.connect_ms: float | None = None
        self.closing: asyncio.Task | None = None  # background close after finish()

    async def open(self, timeout: float = 4.0) -> None:
        """Connect and wait for AssemblyAI's 'Begin'. Then start the send and receive loops."""
        import websockets

        start = time.perf_counter()
        try:
            self.ws = await asyncio.wait_for(
                websockets.connect(session_url(self.keyterms), additional_headers={"Authorization": self.key}),
                timeout)
        except websockets.InvalidStatus as error:  # F493: the handshake refused (401 = a bad key)
            status = error.response.status_code
            if status in (401, 403):
                config.key_refused(KEY_NAME, f"AssemblyAI refused the key ({status})")
            raise ConnectionError(f"AssemblyAI refused the session ({status})") from None
        begin = json.loads(await asyncio.wait_for(self.ws.recv(), timeout))
        if begin.get("type") != "Begin":  # bad key, no balance, too many sessions …
            await self.ws.close()
            why = str(begin.get("error") or begin)
            if re.search(r"auth|api key|invalid key|401|403", why, re.IGNORECASE):  # only a key problem marks the key
                config.key_refused(KEY_NAME, f"AssemblyAI refused the key: {why[:80]}")
            raise ConnectionError(f"AssemblyAI refused the session: {why}")
        config.key_worked(KEY_NAME)
        self.connect_ms = round((time.perf_counter() - start) * 1000, 1)
        self.tasks = [asyncio.create_task(self._send()), asyncio.create_task(self._receive())]

    @property
    def alive(self) -> bool:
        """Still connected (both loops running): it can take another turn."""
        return self.ws is not None and bool(self.tasks) and not any(task.done() for task in self.tasks)

    def new_turn(self) -> None:
        """Start a fresh turn on this open session: forget the last turn's text, and ignore any of its late
        messages (the empty answer to its ForceEndpoint can arrive ~0.2 s after the key came up)."""
        self.finals, self.words, self.pending, self.carry = [], [], False, b""
        self.turn_ended.clear()
        self.old_turns = self.last_order
        self.connect_ms = 0.0  # no connect this time (the log shows the reuse)

    def feed(self, chunk: bytes) -> None:
        """Queue audio for sending (never blocks). A piece under 20 ms is held and sent with the next one:
        AssemblyAI closes the whole session on it (error 3007 "Input Duration Violation", seen 2026-11-17 with a
        recording's 10-byte tail), which would also end a kept session."""
        chunk, self.carry = self.carry + chunk, b""
        if len(chunk) < MIN_CHUNK:
            self.carry = chunk
            return
        self.outbox.put_nowait(chunk)

    async def _send(self) -> None:
        """Send queued audio and control messages in order."""
        while (item := await self.outbox.get()) is not None:
            await self.ws.send(item)

    async def _receive(self) -> None:
        """Read partial and final transcripts as they arrive."""
        async for raw in self.ws:
            self.on_message(json.loads(raw))

    def on_message(self, message: dict) -> None:
        """One message from AssemblyAI: a partial goes to on_partial, a final is kept; every end of turn is noted."""
        if message.get("type") == "Error":  # e.g. 3007: the server ends the session after this; say why in the log
            logger.warning("AssemblyAI error %s: %s", message.get("error_code"), message.get("error"))
        if message.get("type") != "Turn":
            return
        order = message.get("turn_order")  # AssemblyAI numbers every turn; without a number, never filtered
        if order is not None:
            if order <= self.old_turns:  # from an earlier turn on this session
                return
            self.last_order = max(self.last_order, order)
        words = message.get("words", [])
        text = " ".join(w["text"] for w in words)
        if message.get("end_of_turn"):
            final = (message.get("transcript") or text).strip()
            if final:
                self.finals.append(final)
                self.words += words
                self.pending = False
                if self.on_final:
                    self.on_final(final)
            self.turn_ended.set()
        elif text:
            self.pending = True
            if self.on_partial:
                self.on_partial(" ".join(self.finals + [text]))

    async def finish(self, timeout: float = 2.0, expect_speech: bool = True, keep: bool = False,
                     enough: asyncio.Event | None = None) -> dict:
        """Key released: end the turn now (ForceEndpoint), wait for the final text, close the session
        (keep=True leaves it open for the next turn; the caller closes it later).

        expect_speech: the recording was loud enough to hold words. Then an EMPTY end of turn is not the answer
        while nothing has been heard yet (or words are still pending): on a short clip the audio recorded during
        the ~1.2 s connect is sent in one burst, the ForceEndpoint right behind it, and AssemblyAI answers it with
        an empty turn before it has decoded that audio; the real "skip" follows 0.2-0.5 s later (measured
        2026-11-17: 24 of 117 live turns were lost this way and went to the weaker local engine).
        enough: set by the listener when the second ear (Groq, D132) already has the text: if no word has come from
        AssemblyAI by then, stop waiting for it (it used to take 1.8 s to give up on a short clip).
        Returns {text, words, confidence, final_ms}. final_ms = time from this call to the final text.
        """
        released = time.perf_counter()
        deadline = released + timeout
        self.turn_ended.clear()
        self.outbox.put_nowait(json.dumps({"type": "ForceEndpoint"}))
        final_ms = None  # stays None when nothing came back in time; whatever finals we have are the answer
        extended = False
        while (left := deadline - time.perf_counter()) > 0 or (expect_speech and not self.finals and not extended):
            if left <= 0:  # F16: speech was recorded but no word came yet: one short extra wait before local
                deadline, extended = deadline + LATE_FINAL_S, True
                continue
            done = bool(self.finals) and not self.pending  # every word shown so far is in a final
            if enough is not None and enough.is_set() and not self.finals and not self.pending:
                break  # the other ear has the words and this one has none: don't keep the owner waiting
            try:
                # all words already final: only a short wait for more (on a kept session the server sometimes
                # sends no answer at all to a ForceEndpoint that comes after the turn's own end, 2026-11-17)
                await self._wait_turn(min(left, SETTLE_S) if done else left, enough)
            except TimeoutError:
                if done and not self.pending:  # nothing new came: what we have is the answer
                    final_ms = round((time.perf_counter() - released) * 1000, 1)
                    break
                continue  # new words started meanwhile: wait for their final (up to the deadline)
            if not self.turn_ended.is_set():
                continue  # woken by `enough`, not by a turn: the check at the top of the loop decides
            self.turn_ended.clear()
            if not expect_speech or (self.finals and not self.pending):  # a real answer (or silence was expected)
                final_ms = round((time.perf_counter() - released) * 1000, 1)
                break
        if not keep:  # close in the background: the clean goodbye takes ~1 s and must not delay the answer
            self.closing = asyncio.create_task(self.close())
        confidences = [w["confidence"] for w in self.words if "confidence" in w]
        return {"text": " ".join(self.finals).strip(), "words": self.words, "final_ms": final_ms,
                "confidence": round(sum(confidences) / len(confidences), 3) if confidences else None}

    async def _wait_turn(self, timeout: float, enough: asyncio.Event | None) -> None:
        """Wait for the next end of turn, or for `enough`; TimeoutError when neither comes in time."""
        waits = [asyncio.ensure_future(self.turn_ended.wait())]
        if enough is not None:
            waits.append(asyncio.ensure_future(enough.wait()))
        try:
            done, _ = await asyncio.wait(waits, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for wait in waits:
                wait.cancel()
        if not done:
            raise TimeoutError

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


async def check_key(key: str, timeout: float = 8.0) -> str:
    """F493: Settings → API keys' Test button (and every save): one free request (the newest transcript, none
    needed) answers whether AssemblyAI takes this key. "ok", "refused" or why it couldn't be checked; remembered."""
    import aiohttp

    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as http, \
                http.get(CHECK_URL, headers={"Authorization": key}) as response:
            status = response.status
    except (TimeoutError, aiohttp.ClientError, OSError) as error:
        return f"couldn't reach AssemblyAI ({type(error).__name__})"
    if status in (401, 403):
        config.key_refused(KEY_NAME, f"AssemblyAI refused the key ({status})")
        return "refused"
    if status != 200:
        return f"AssemblyAI answered {status}"
    config.key_worked(KEY_NAME)
    return "ok"
