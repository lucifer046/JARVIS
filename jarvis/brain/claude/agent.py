"""The cloud brain (T2): one warm `claude -p` process on your Claude plan, Haiku 5.5 by default.

    claude = Claude()
    await claude.warm()                       # at key-down: start the process while you are still talking
    async for kind, value in claude.ask("move my browser windows to workspace 3", snapshot):
        kind: "text" (a piece of the reply, as it streams) | "tool" ((name, input)) | "done" ({timings})

How it runs (brain.md §2, D47, D51, D79): `claude -p` with stream-json in and out, partial messages on
(so the reply can be spoken while it is still being written), its own short system prompt instead of
Claude Code's, NO built-in tools, and exactly one MCP server: Jarvis's grouped tools (mcp_server.py),
which go through the daemon's safety gate. It runs in a folder outside your home with only "local"
settings, so your personal CLAUDE.md files never reach it. Personal use of `claude -p` with your
own login draws from your plan's limits (D79).

Sonnet (T3, v1.14): a second, separate process (`Claude(hard=True)`, model sonnet) for questions (D226).
It gets a different ending to the prompt: a short spoken answer, then the full worked answer after a
FULL_MARK line, which Jarvis shows on screen instead of reading aloud. A request may carry one
picture (the focused window, only after you said yes to sending it).

The proactive mind (D325): a fourth process (`Claude(mind=True)`, model proactive.model) that gets a report of the
situation every few minutes and decides what to say, offer or do; its tool calls reach the daemon with the origin
"proactive" (the MCP server's --origin), so the gate and services/mind.py treat them as Jarvis's own idea.

The coding desk (v1.34, D182): a third, separate process (`Claude(coding=True)`) for coding-agent requests that
need thinking. Its own short prompt (prompts.coding_prompt), ONLY the coding_agent tool, and a larger context
(CODING_ROLLOVER_TOKENS): it holds only what was asked of the agents and what they answered, so Jarvis's everyday
context never fills with code talk.

Context (D53): after ~25 k tokens the process is restarted with the last few exchanges carried over,
and after idle_minutes without use it exits; the next request starts a fresh process (the prompt cache
would have expired anyway), led by the last few exchanges when it comes within an hour (F310). Tests
never start the real CLI (they swap CLAUDE for a fake script).
"""

import asyncio
import base64
import contextlib
import json
import os
import re
import sys
import time
from collections import deque

from jarvis.brain.claude.prompts import coding_prompt, mind_prompt, system_prompt
from jarvis.core import config, log, paths
from jarvis.hands import tools as hand_tools

logger = log.get("brain")
CLAUDE = ["claude"]  # the CLI command (tests swap in a fake that speaks the same stream-json)
ROLLOVER_TOKENS = 25_000  # D53: a small context keeps turns fast and light on your plan's limits
# D182, the owner (2026-11-26): the coding context may be large; it holds only prompts and answers (~200 tokens an
# exchange), so this lasts weeks. Kept well under Haiku's window so a turn never fails for size
CODING_ROLLOVER_TOKENS = 100_000
CODING_TOOLS = ("coding_agent",)  # the only tool the coding process gets (mcp_server allow-list)
# D325: the proactive mind's tools: the voice brain's, without typing, clicking, screen sharing, its own voice and the
# hand-over to Sonnet. services/mind.py checks each call again (what it may do without asking, what it never does)
# D334: never the terminal (shell): it is only for the owner's own requests (actions/policy.py refuses it too)
MIND_TOOLS = ("apps", "window", "workspace", "screen", "media", "sound", "display", "connectivity", "power", "timer",
              "computer_info", "notify", "find_action", "run_action", "whatsapp", "browser", "routine",
              "memory", "web", "coding_agent")
# the mind's conversation holds its reports and decisions (~2 k tokens a look): a fresh start after about 25 looks
MIND_ROLLOVER_TOKENS = 60_000
CARRY_EXCHANGES = 3  # exchanges carried into a fresh process after a rollover or an idle close (F310)
CARRY_WITHIN_S = 3600  # F310: after an idle close, the last exchanges still lead a question asked within an hour
INTERRUPT_GRACE_S = 2.0  # after asking Claude to stop, kill the process if it hasn't within this
LIMIT_WORDS = ("usage limit", "rate limit", "limit reached", "quota", "too many requests")
# F491 (12-19): the CLI now says "You've hit your 5-hour limit · resets 11:30pm (Asia/Kolkata)", none of the words above
LIMIT_SAID = re.compile(r"\bhit your\b.*\blimit\b|\blimit\b.*\bresets?\b", re.IGNORECASE)


def is_limit(message: str) -> bool:
    """Does the CLI's error say your plan's usage limit was reached (in its old or its new wording)?"""
    return any(word in message.lower() for word in LIMIT_WORDS) or bool(LIMIT_SAID.search(message))


class BrainError(RuntimeError):
    """The cloud brain couldn't answer. `limited` = your plan's usage limit was reached."""

    def __init__(self, message: str, limited: bool = False):
        """Keep a short, speakable message."""
        super().__init__(message)
        self.limited = limited


# ---------- the process ----------

class Claude:
    """One warm claude process and its conversation. One request at a time."""

    def __init__(self, hard: bool = False, coding: bool = False, mind: bool = False):
        """hard=True: the Sonnet process (T3); coding=True: the coding desk (D182); mind=True: the proactive mind
        (D325). Nothing starts until warm() or ask()."""
        self.hard, self.coding, self.mind = hard, coding, mind
        self.proc: asyncio.subprocess.Process | None = None
        self.lock = asyncio.Lock()
        self.last_used = 0.0
        self.context_tokens = 0  # size of the conversation as of the latest model call
        self.stderr: deque[str] = deque(maxlen=30)
        self.recent: deque[tuple[str, str]] = deque(maxlen=CARRY_EXCHANGES)  # (you said, Jarvis said)
        self.carry = ""  # earlier exchanges to prepend to the first message after a rollover or an idle close
        self.interrupted = False
        self.unfinished = False  # a request was abandoned (barge-in) before its "result" line was read
        self.effort = ""  # the effort the running process has now (D224)
        self.stale = False  # a brain setting changed: restart before the next request
        self.readers: list[asyncio.Task] = []

    def command(self) -> list[str]:
        """The claude command line (brain.md §2 flags; D51)."""
        # the coding desk sees only its own tool, the mind its own set (D325)
        only = list(CODING_TOOLS) if self.coding else list(MIND_TOOLS) if self.mind else []
        origin = ["--origin=proactive"] if self.mind else []  # its calls reach the daemon as "proactive" (mcp_server)
        server = {"command": sys.executable, "args": ["-m", "jarvis.brain.claude.mcp_server", *origin, *only]}
        prompt = mind_prompt() if self.mind else coding_prompt() if self.coding else system_prompt(self.hard)
        return [*CLAUDE, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                "--include-partial-messages", "--model", self.model(),
                "--effort", self.base_effort(),
                "--system-prompt", prompt,
                "--tools", "", "--mcp-config", json.dumps({"mcpServers": {"jarvis": server}}), "--strict-mcp-config",
                "--allowedTools", "mcp__jarvis", "--setting-sources", "local", "--no-session-persistence"]

    def base_effort(self) -> str:
        """The effort the process starts with: the owner's setting (Sonnet's is the one for questions, D226). The mind
        thinks a moment longer than a quick answer (D325: it decides what is worth your attention)."""
        if self.mind:
            return "medium"
        return str(config.get("brain.question_effort" if self.hard else "brain.effort"))

    def _set_effort(self, wanted: str) -> None:
        """D224: switch the running process to this effort before the next message, only when it differs. A control
        request (~9 ms, measured 12-02): the process, its conversation and its prompt cache all stay. Its reply is
        skipped by _events like any other line."""
        if wanted == self.effort:
            return
        request = {"type": "control_request", "request_id": f"effort-{time.time_ns()}",
                   "request": {"subtype": "apply_flag_settings", "settings": {"effortLevel": wanted}}}
        self.proc.stdin.write((json.dumps(request) + "\n").encode())
        logger.info("claude effort %s -> %s", self.effort, wanted)
        self.effort = wanted

    def model(self) -> str:
        """The model name for the command line: sonnet for the T3 process, proactive.model for the mind, else the
        brain.model setting."""
        if self.mind:
            return "haiku" if config.get("proactive.model") == "haiku" else "sonnet"
        return "sonnet" if self.hard else str(config.get("brain.model"))

    @property
    def alive(self) -> bool:
        """Is a process running?"""
        return self.proc is not None and self.proc.returncode is None

    async def warm(self) -> None:
        """Start the process now (key-down, D47) so the first answer doesn't wait for it."""
        if not self.alive:
            self._note_exit()
            await self._start()

    def _note_exit(self) -> None:
        """F30 (11-20 21:12): a process started at 21:12:01 was gone by 21:12:07 with no idle timeout and no kill,
        and nothing said why. A process that ended by itself is now logged with its exit code and stderr."""
        if self.proc is not None and self.proc.returncode is not None:
            logger.warning("claude (pid %d) had exited by itself (code %s): %s", self.proc.pid, self.proc.returncode,
                           self._why())

    async def _start(self) -> None:
        """Spawn claude in its own folder outside $HOME (no personal CLAUDE.md is loaded from parents)."""
        await self.close()
        if CLAUDE == ["claude"] and not hand_tools.have("claude"):
            raise hand_tools.Unavailable("the claude command isn't installed")
        folder = paths.runtime_dir() / "brain"
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        env = {**os.environ, "MCP_TOOL_TIMEOUT": "70000", "MCP_TIMEOUT": "20000"}
        self.proc = await asyncio.create_subprocess_exec(
            *self.command(), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, cwd=folder, env=env, limit=8 * 2**20)  # one stream line can be big
        self.context_tokens, self.effort = 0, self.base_effort()
        # F187: a process warmed at key-down counts as used now; with last_used still 0 the next idle check
        # stopped it as "unused for 10 minutes" while the owner was still talking (log 2026-11-26 01:49)
        self.last_used = time.monotonic()
        self.readers = [asyncio.create_task(self._drain_stderr(self.proc))]
        logger.info("claude started (pid %d, %s)", self.proc.pid, self.model())

    async def _drain_stderr(self, proc: asyncio.subprocess.Process) -> None:
        """Keep the last lines of stderr for error messages (and so the pipe never fills up)."""
        while line := await proc.stderr.readline():
            self.stderr.append(line.decode(errors="replace").rstrip())

    # ---------- asking ----------

    async def ask(self, text: str, snapshot: str = "", picture: bytes | None = None, carry: str = "",
                  effort: str = ""):
        """Send one request; yield ("text", piece) as the reply streams, ("tool", (name, input)) per tool
        call, and finally ("done", info). Raises BrainError if Claude can't answer.

        picture: a PNG sent with the request (Sonnet, after your yes). carry: earlier conversation
        handed over from another process (what the other model answered, D226). effort: for this request only
        (D224, D226); '' = base_effort().
        """
        async with self.lock:
            if self.carry and time.monotonic() - self.last_used > CARRY_WITHIN_S:
                self.carry = ""  # F310: an hour after an idle close it's a new conversation (checked before a start)
            limit = CODING_ROLLOVER_TOKENS if self.coding else MIND_ROLLOVER_TOKENS if self.mind else ROLLOVER_TOKENS
            if self.context_tokens > limit:
                # D53: fresh process, last exchanges carried over (the coding desk also has agents.json)
                self.keep_recent()
                await self.close("rollover (long conversation)")
            if self.stale:  # new model / effort / manner: a fresh process (the conversation restarts)
                self.stale = False
                await self.close("a brain setting changed (or a fresh start)")
            if self.unfinished and self.alive:
                await self._finish_previous()
            if not self.alive:
                self._note_exit()
                await self._start()
            self.interrupted, self.last_used = False, time.monotonic()
            message = f"{self.carry}{carry}{snapshot}\n{text}".strip()
            self.carry = ""
            content = message if picture is None else [  # stream-json takes content blocks, like the API
                {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                             "data": base64.b64encode(picture).decode()}},
                {"type": "text", "text": message}]
            line = {"type": "user", "message": {"role": "user", "content": content}}
            started, said = time.perf_counter(), []
            try:
                self._set_effort(effort or self.base_effort())
                self.proc.stdin.write((json.dumps(line) + "\n").encode())
                await self.proc.stdin.drain()
                self.unfinished = True
            except (ConnectionError, OSError) as error:
                self.proc = None
                raise BrainError(f"the brain process stopped: {self._why()}") from error
            async for event in self._events():
                if event[0] == "text":
                    said.append(event[1])
                elif event[0] == "done":
                    self.recent.append((text, "".join(said).strip()))
                    event[1].update(seconds=round(time.perf_counter() - started, 2), tokens=self.context_tokens)
                yield event
            self.last_used = time.monotonic()

    async def _events(self):
        """Read the stream-json lines of one request (ends at its "result" line)."""
        while True:
            raw = await self.proc.stdout.readline()
            if not raw:  # the process ended mid-request
                self.proc = None
                if self.interrupted:
                    yield ("done", {"interrupted": True})
                    return
                raise BrainError(f"the brain process stopped: {self._why()}")
            try:
                event = json.loads(raw)
            except ValueError:
                continue
            kind = event.get("type")
            if kind == "stream_event":  # D51: pieces of text as they are written
                delta = (event.get("event") or {}).get("delta") or {}
                if delta.get("type") == "text_delta" and delta.get("text"):
                    yield ("text", delta["text"])
            elif kind == "assistant":
                message = event.get("message") or {}
                usage = message.get("usage") or {}
                if usage:  # the latest call's input = the conversation's real size
                    self.context_tokens = sum(usage.get(k, 0) for k in (
                        "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
                for block in message.get("content") or []:
                    if block.get("type") == "tool_use":
                        yield ("tool", (str(block.get("name", "")).removeprefix("mcp__jarvis__"), block.get("input")))
            elif kind == "result":
                self.unfinished = False
                if self.interrupted:
                    yield ("done", {"interrupted": True})
                    return
                if event.get("is_error"):
                    message = str(event.get("result") or event.get("errors") or "unknown error")
                    raise BrainError(message[:300], limited=is_limit(message))
                yield ("done", {"turns": event.get("num_turns"), "api_ms": event.get("duration_api_ms")})
                return

    async def _finish_previous(self) -> None:
        """Read away the rest of an abandoned answer, so it is never taken for the next one's.

        A turn cancelled by barge-in stops reading, but claude may still be writing (its interrupt
        takes a moment). Without this, the next request would read the old reply as its own.
        """
        try:
            async with asyncio.timeout(INTERRUPT_GRACE_S * 2):
                while self.unfinished:
                    raw = await self.proc.stdout.readline()
                    if not raw:
                        break
                    with contextlib.suppress(ValueError):
                        if json.loads(raw).get("type") == "result":
                            self.unfinished = False
        except TimeoutError:
            pass
        if self.unfinished:  # it never finished: start a fresh process instead
            self.unfinished = False
            await self.close("an interrupted answer never finished")

    def _why(self) -> str:
        """The end of claude's stderr, for an error message."""
        return " ".join(self.stderr)[-300:] or "no details"

    # ---------- stopping ----------

    async def interrupt(self) -> None:
        """Stop the answer in progress (barge-in, "stop"). Claude is asked first; killed if it doesn't."""
        if not self.alive or not self.lock.locked():
            return
        self.interrupted = True
        proc = self.proc
        with contextlib.suppress(ConnectionError, OSError):
            proc.stdin.write((json.dumps({"type": "control_request", "request_id": f"stop-{time.time_ns()}",
                                          "request": {"subtype": "interrupt"}}) + "\n").encode())
            await proc.stdin.drain()
        asyncio.get_running_loop().call_later(INTERRUPT_GRACE_S, self._kill_if_still, proc)

    def _kill_if_still(self, proc: asyncio.subprocess.Process) -> None:
        """Interrupt fallback: the same request is still running after the grace time."""
        if self.interrupted and self.lock.locked() and proc.returncode is None:
            logger.warning("claude didn't stop in %.0f s: killing it", INTERRUPT_GRACE_S)
            proc.kill()

    def keep_recent(self) -> None:
        """Put the last exchanges in front of the next message, for a fresh process to read (D53 rollover; F310: an
        idle close, so "and what about this one?" after ten quiet minutes still has the talk before it)."""
        if self.recent:
            self.carry = "Earlier in this conversation:\n" + "\n".join(
                f"User: {you}\nYou: {me}" for you, me in self.recent) + "\n\n"

    def idle_too_long(self) -> bool:
        """True when the process has been unused for brain.idle_minutes (D47: it should exit)."""
        limit = float(config.get("brain.idle_minutes")) * 60
        return self.alive and not self.lock.locked() and time.monotonic() - self.last_used > limit

    async def close(self, why: str = "") -> None:
        """End the process (idle, rollover, daemon shutdown): close its input, then kill if it lingers.
        why: logged with the pid (F30: which closes start the next "claude started")."""
        proc, self.proc = self.proc, None
        if proc is not None and proc.returncode is None:
            if why:
                logger.info("claude stopped (pid %d): %s", proc.pid, why)
            with contextlib.suppress(ConnectionError, OSError):
                proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), 3)
            except TimeoutError:
                proc.kill()
                await proc.wait()
        for task in self.readers:
            task.cancel()
        self.readers = []


# ---------- one-shot requests (no tools, no conversation) ----------

async def oneshot(system: str, text: str, model: str = "haiku", timeout: float = 120) -> str:
    """One separate `claude -p` request with NO tools and no MCP server: text in, text out, then the process
    ends. For jobs where Claude may only propose, never act (the WhatsApp sorting, whatsapp.md §3).
    Raises BrainError (limited=True at a usage limit) or hand_tools.Unavailable without the CLI."""
    if CLAUDE == ["claude"] and not hand_tools.have("claude"):
        raise hand_tools.Unavailable("the claude command isn't installed")
    folder = paths.runtime_dir() / "brain"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    command = [*CLAUDE, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
               "--include-partial-messages", "--model", model, "--effort", "low", "--system-prompt", system,
               "--tools", "", "--mcp-config", json.dumps({"mcpServers": {}}), "--strict-mcp-config",
               "--setting-sources", "local", "--no-session-persistence"]
    proc = await asyncio.create_subprocess_exec(*command, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.DEVNULL, cwd=folder, limit=8 * 2**20)
    line = {"type": "user", "message": {"role": "user", "content": text}}
    pieces, result = [], ""
    try:
        proc.stdin.write((json.dumps(line) + "\n").encode())
        await proc.stdin.drain()
        proc.stdin.close()  # one request: the process ends after answering it
        async with asyncio.timeout(timeout):
            while raw := await proc.stdout.readline():
                try:
                    event = json.loads(raw)
                except ValueError:
                    continue
                if event.get("type") == "stream_event":
                    delta = (event.get("event") or {}).get("delta") or {}
                    if delta.get("type") == "text_delta":
                        pieces.append(delta.get("text", ""))
                elif event.get("type") == "result":
                    if event.get("is_error"):
                        message = str(event.get("result") or event.get("errors") or "unknown error")
                        raise BrainError(message[:300], limited=is_limit(message))
                    result = str(event.get("result") or "")
                    break
    except TimeoutError as error:
        raise BrainError(f"no answer within {timeout:.0f} s") from error
    finally:
        if proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()
    return result or "".join(pieces)  # the final text, or the streamed pieces if the result line was empty


# ---------- the screen agent's eyes (F51) ----------

class Vision:
    """Warm look-only `claude -p` processes (no tools, no MCP server) for ONE screen-agent task: one per model,
    kept while the task runs, closed at its end. F51 (11-21): a fresh process per look cost ~6.7 s a look; a warm
    one answers without the CLI's start. It can only answer, never act (the steps go through the gate)."""

    def __init__(self, system: str):
        """Nothing starts until the first look."""
        self.system = system
        self.procs: dict[str, asyncio.subprocess.Process] = {}

    async def _start(self, model: str) -> asyncio.subprocess.Process:
        """Spawn the process for this model in Jarvis's own folder (no personal CLAUDE.md is read)."""
        if CLAUDE == ["claude"] and not hand_tools.have("claude"):
            raise hand_tools.Unavailable("the claude command isn't installed")
        folder = paths.runtime_dir() / "brain"
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        command = [*CLAUDE, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                   "--model", model, "--effort", "low", "--system-prompt", self.system, "--tools", "",
                   "--mcp-config", json.dumps({"mcpServers": {}}), "--strict-mcp-config",
                   "--setting-sources", "local", "--no-session-persistence"]
        proc = await asyncio.create_subprocess_exec(*command, stdin=asyncio.subprocess.PIPE,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                                                    cwd=folder, limit=8 * 2**20)
        self.procs[model] = proc
        return proc

    async def warm(self, model: str = "haiku") -> None:
        """Start the process now, so the first look doesn't wait for the CLI to start (~3.5 s, measured 11-21)."""
        if model not in self.procs:
            with contextlib.suppress(hand_tools.Unavailable, OSError):
                await self._start(model)

    async def ask(self, text: str, image: bytes, media: str, model: str = "haiku", timeout: float = 40) -> str:
        """One look: the picture and the text in, the model's answer out. Raises BrainError."""
        proc = self.procs.get(model)
        if proc is None or proc.returncode is not None:
            proc = await self._start(model)
        # a PDF goes in as a document block (v1.46 part 11: a WhatsApp document), anything else as a picture
        content = [{"type": "document" if media == "application/pdf" else "image",
                    "source": {"type": "base64", "media_type": media, "data": base64.b64encode(image).decode()}},
                   {"type": "text", "text": text}]
        try:
            proc.stdin.write((json.dumps({"type": "user", "message": {"role": "user", "content": content}})
                              + "\n").encode())
            await proc.stdin.drain()
            async with asyncio.timeout(timeout):
                while raw := await proc.stdout.readline():
                    try:
                        event = json.loads(raw)
                    except ValueError:
                        continue
                    if event.get("type") == "result":
                        if event.get("is_error"):
                            message = str(event.get("result") or event.get("errors") or "unknown error")
                            raise BrainError(message[:300], limited=is_limit(message))
                        return str(event.get("result") or "")
        except TimeoutError as error:
            await self.close()  # a stuck process is not reused
            raise BrainError(f"no answer within {timeout:.0f} s") from error
        except (ConnectionError, OSError) as error:
            self.procs.pop(model, None)
            raise BrainError(f"the look process stopped: {error}") from error
        self.procs.pop(model, None)
        raise BrainError("the look process ended without an answer")

    async def close(self) -> None:
        """End every process of this task."""
        for proc in self.procs.values():
            if proc.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    proc.kill()
                await proc.wait()
        self.procs.clear()
