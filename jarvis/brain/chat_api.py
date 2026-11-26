"""The Groq backup brain, through the OpenAI-style chat API.

    agent = ChatAgent("groq")
    async for kind, value in agent.ask("turn on night light", snapshot, run_tool):
        kind: "text" (a piece of the reply) | "tool" ((name, input)) | "done" ({rounds, seconds})

Groq speaks the OpenAI chat-completions API with streaming and tool calls; this small client is
written on aiohttp, which Jarvis already uses (no extra library, D96). The agent sees the SAME
grouped tools as Claude (brain/claude/tools.py, minus `escalate`); each call is run by `run_tool`,
which goes through the safety gate exactly like Claude's calls, with origin "groq" in the audit log.
Unlike `claude -p`, nothing is remembered on the server, so the last few exchanges are re-sent.

Failures raise ProviderError with a kind the router understands (router.py): limited, auth, down,
timeout, server, bad. Tests point this at a fake server; they never reach Groq.

In v1 Groq is paused (brain.groq = false, D181): the router skips it until the owner turns it on.
The local model (LM Studio) was a second backup brain here until D181 removed it.
"""

import json
import time
from collections import deque

import aiohttp

from jarvis.brain.claude import agent as claude_agent
from jarvis.brain.claude import tools as claude_tools
from jarvis.core import config, log

logger = log.get("brain")
GROQ_URL = "https://api.groq.com/openai/v1"
MAX_ROUNDS = 6  # model -> tools -> model … at most this many times per request (a loop guard)
CARRY_EXCHANGES = 3  # earlier exchanges re-sent with each request
FIRST_BYTE_S = 15  # seconds to wait for the first streamed byte before calling it a timeout


class ProviderError(RuntimeError):
    """A brain couldn't answer. kind: limited | auth | down | timeout | server | bad. retry_after in seconds."""

    def __init__(self, kind: str, message: str, retry_after: float | None = None):
        """Keep a short, speakable message."""
        super().__init__(message)
        self.kind, self.retry_after = kind, retry_after


def tool_schemas() -> list[dict]:
    """Claude's grouped tools in the OpenAI format (escalate is Claude-only: there is no one to escalate to)."""
    return [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                              "parameters": t["inputSchema"]}}
            for t in claude_tools.TOOLS if t["name"] != claude_tools.ESCALATE]


class ChatAgent:
    """The backup brain: its address, model and a short memory of recent exchanges."""

    def __init__(self, name: str):
        """name: "groq" (the audit log's origin). Settings are read on every request, so changes apply at once."""
        self.name = name
        self.recent: deque[tuple[str, str]] = deque(maxlen=CARRY_EXCHANGES)  # (you said, it said)

    def endpoint(self) -> tuple[str, dict, dict]:
        """(base URL, headers, extra request fields) for Groq, from the settings and the key."""
        key = config.secret("GROQ_API_KEY")
        if not key:
            raise ProviderError("auth", "there is no Groq key (add one in Settings)")
        return (GROQ_URL, {"Authorization": f"Bearer {key}"},
                {"model": str(config.get("brain.groq_model")), "reasoning_effort": "low"})

    async def ask(self, text: str, snapshot: str, run_tool):
        """One request: yield ("text", piece) as the reply streams, ("tool", (name, input)) per tool
        call (run through `run_tool(name, input)` -> (text, is_error)), then ("done", info)."""
        base, headers, extra = self.endpoint()
        messages = [{"role": "system", "content": claude_agent.system_prompt()}]
        for you, it in self.recent:
            messages += [{"role": "user", "content": you}, {"role": "assistant", "content": it}]
        messages.append({"role": "user", "content": f"{snapshot}\n{text}".strip()})
        started, said = time.perf_counter(), []
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, connect=3,
                                                                       sock_read=FIRST_BYTE_S)) as http:
            rounds = 0
            while rounds < MAX_ROUNDS:
                rounds += 1
                calls: dict[int, dict] = {}  # tool calls arrive in pieces, keyed by their index
                round_text: list[str] = []
                body = {**extra, "messages": messages, "tools": tool_schemas(), "stream": True,
                        "temperature": 0.3, "max_tokens": 700}
                async for delta in self._stream(http, base, headers, body):
                    if delta.get("content"):
                        said.append(delta["content"])
                        round_text.append(delta["content"])
                        yield ("text", delta["content"])
                    for piece in delta.get("tool_calls") or []:
                        call = calls.setdefault(piece.get("index", 0), {"id": "", "name": "", "arguments": ""})
                        call["id"] = piece.get("id") or call["id"]
                        function = piece.get("function") or {}
                        call["name"] += function.get("name") or ""
                        call["arguments"] += function.get("arguments") or ""
                if not calls:  # a plain answer: finished
                    break
                # the model asked for tools: run each through the gate, give it the results, ask again
                messages.append({"role": "assistant", "content": "".join(round_text) or None, "tool_calls": [
                    {"id": c["id"] or f"call{i}", "type": "function",
                     "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}}
                    for i, c in sorted(calls.items())]})
                for i, call in sorted(calls.items()):
                    try:
                        given = json.loads(call["arguments"] or "{}")
                    except ValueError:
                        given = None
                    yield ("tool", (call["name"], given))
                    result, _failed = (("error: the arguments were not valid JSON", True) if given is None
                                       else await run_tool(call["name"], given))
                    messages.append({"role": "tool", "tool_call_id": call["id"] or f"call{i}", "content": result})
            else:  # still asking for tools after MAX_ROUNDS: stop here (a loop guard)
                logger.warning("%s used all %d rounds", self.name, MAX_ROUNDS)
        self.recent.append((text, "".join(said).strip()))
        yield ("done", {"rounds": rounds, "seconds": round(time.perf_counter() - started, 2)})

    async def _stream(self, http: aiohttp.ClientSession, base: str, headers: dict, body: dict):
        """POST /chat/completions and yield each streamed `delta`. Errors become ProviderError."""
        try:
            async with http.post(f"{base}/chat/completions", json=body, headers=headers) as response:
                if response.status != 200:
                    raise _http_error(response.status, await response.text(), response.headers.get("Retry-After"))
                async for raw in response.content:
                    line = raw.decode(errors="replace").strip()
                    if not line.startswith("data:"):
                        continue  # blank lines and ": keep-alive" comments
                    data = line.removeprefix("data:").strip()
                    if data == "[DONE]":
                        return
                    try:
                        event = json.loads(data)
                    except ValueError:
                        continue
                    if event.get("error"):  # some servers report errors inside the stream
                        raise ProviderError("server", str(event["error"])[:200])
                    for choice in event.get("choices") or []:
                        yield choice.get("delta") or {}
        except (aiohttp.ClientConnectionError, OSError) as error:
            raise ProviderError("down", f"{self.name} can't be reached ({type(error).__name__})") from error
        except TimeoutError as error:
            raise ProviderError("timeout", f"{self.name} took too long to answer") from error


def _http_error(status: int, text: str, retry_after: str | None) -> ProviderError:
    """An HTTP error status -> the router's failure kind (HTTP status first, then the words; Kayra)."""
    wait = float(retry_after) if retry_after and retry_after.replace(".", "", 1).isdigit() else None
    detail = text[:200].replace("\n", " ")
    if status == 429:
        return ProviderError("limited", f"rate limit reached ({detail})", wait)
    if status in (401, 403):
        return ProviderError("auth", f"the key was refused ({status})")
    if status >= 500:
        return ProviderError("server", f"server error {status}", wait)
    return ProviderError("bad", f"request refused ({status}: {detail})")

