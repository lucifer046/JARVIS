"""The backup brains: Groq and the local model (LM Studio), both through the same OpenAI-style chat API.

    agent = ChatAgent("groq")                      # or ChatAgent("local")
    async for kind, value in agent.ask("turn on night light", snapshot, run_tool):
        kind: "text" (a piece of the reply) | "tool" ((name, input)) | "done" ({rounds, seconds})

Both speak the OpenAI chat-completions API with streaming and tool calls, so one small client
serves both (written on aiohttp, which Jarvis already uses: no extra library, D96). The agent sees
the SAME grouped tools as Claude (brain/claude/tools.py, minus `escalate`); each call is run by
`run_tool`, which goes through the safety gate exactly like Claude's calls, with origin "groq" or
"local" in the audit log. Unlike `claude -p`, nothing is remembered on the server, so the last few
exchanges are re-sent with each request.

Failures raise ProviderError with a kind the router understands (router.py): limited, auth, down,
timeout, server, bad. Tests point these at a fake server; they never reach Groq or LM Studio.

Jarvis never loads a model into LM Studio itself (your choice, v1.15): the local brain and the
classifier are used only while you have the model loaded (`local_loaded()`, checked at most every
10 s). `complete()` is the one-shot JSON request the classifier (local/classifier.py) uses.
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
# seconds to wait for the first streamed byte: the local model may need to load into the GPU first
FIRST_BYTE_S = {"groq": 15, "local": 30}
LOADED_CHECK_S = 10  # how long "is the local model loaded?" is believed before asking LM Studio again
_LOADED: dict = {"at": 0.0, "model": "", "ok": False}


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
    """One backup brain: its address, model and a short memory of recent exchanges."""

    def __init__(self, name: str):
        """name: "groq" or "local". Settings are read on every request, so changes apply at once."""
        self.name = name
        self.recent: deque[tuple[str, str]] = deque(maxlen=CARRY_EXCHANGES)  # (you said, it said)

    def endpoint(self) -> tuple[str, dict, dict]:
        """(base URL, headers, extra request fields) for this brain, from the settings and keys."""
        if self.name == "groq":
            key = config.secret("GROQ_API_KEY")
            if not key:
                raise ProviderError("auth", "there is no Groq key (add one in Settings)")
            return (GROQ_URL, {"Authorization": f"Bearer {key}"},
                    {"model": str(config.get("brain.groq_model")), "reasoning_effort": "low"})
        # thinking off: on a voice turn the reasoning pass is the wait (Kayra: gemma 7.8 s -> 1.8 s)
        return (str(config.get("brain.local_url")).rstrip("/"), {},
                {"model": str(config.get("brain.local_model")), "reasoning_effort": "none"})

    async def ask(self, text: str, snapshot: str, run_tool):
        """One request: yield ("text", piece) as the reply streams, ("tool", (name, input)) per tool
        call (run through `run_tool(name, input)` -> (text, is_error)), then ("done", info)."""
        base, headers, extra = self.endpoint()
        if self.name == "local" and not await local_loaded():
            raise ProviderError("down", "the model isn't loaded in LM Studio")  # never loaded by Jarvis
        messages = [{"role": "system", "content": claude_agent.system_prompt()}]
        for you, it in self.recent:
            messages += [{"role": "user", "content": you}, {"role": "assistant", "content": it}]
        messages.append({"role": "user", "content": f"{snapshot}\n{text}".strip()})
        started, said = time.perf_counter(), []
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, connect=3,
                                                                       sock_read=FIRST_BYTE_S[self.name])) as http:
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


async def reachable(url: str, timeout: float = 1.0) -> bool:
    """Is an OpenAI-style server answering at url (GET /models)? Used by the status list and usertest."""
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as http, \
                http.get(f"{url.rstrip('/')}/models") as response:
            return response.status == 200
    except (TimeoutError, aiohttp.ClientError, OSError):
        return False


# ---------- the local model: loaded or not, one-shot JSON requests ----------

async def local_loaded(force: bool = False) -> bool:
    """Is brain.local_model loaded in LM Studio right now? (cached LOADED_CHECK_S; False if unreachable)

    Asks LM Studio's own /api/v1/models (its `loaded_instances`); the older /api/v0 list can say
    "not-loaded" for a model that is loaded but idle, so it is only the fallback.
    """
    model = str(config.get("brain.local_model"))
    if not force and _LOADED["model"] == model and time.monotonic() - _LOADED["at"] < LOADED_CHECK_S:
        return _LOADED["ok"]
    root = str(config.get("brain.local_url")).rstrip("/").removesuffix("/v1")
    ok = False
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=1.0)) as http:
            async with http.get(f"{root}/api/v1/models") as response:
                if response.status == 200:
                    found = [m for m in (await response.json()).get("models", []) if m.get("key") == model]
                    ok = bool(found and found[0].get("loaded_instances"))
                else:  # an older LM Studio: the v0 list
                    async with http.get(f"{root}/api/v0/models") as old:
                        ok = any(m.get("id") == model and m.get("state") == "loaded"
                                 for m in (await old.json()).get("data", []))
    except (TimeoutError, aiohttp.ClientError, OSError, ValueError):
        ok = False
    _LOADED.update(at=time.monotonic(), model=model, ok=ok)
    return ok


async def complete(messages: list[dict], timeout: float, max_tokens: int = 120) -> str:
    """One non-streamed request to the local model; returns its reply text.

    Thinking off, temperature 0. No JSON-schema constraint: with one, gemma-4 reasons first despite
    reasoning_effort "none" (measured 2.6-5 s instead of under 1 s); the caller checks the reply.
    Raises ProviderError (kind as above) or ValueError (an unexpected answer).
    """
    body = {"model": str(config.get("brain.local_model")), "messages": messages, "temperature": 0,
            "max_tokens": max_tokens, "reasoning_effort": "none", "stream": False}
    base = str(config.get("brain.local_url")).rstrip("/")
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as http, \
                http.post(f"{base}/chat/completions", json=body) as response:
            if response.status != 200:
                raise _http_error(response.status, await response.text(), response.headers.get("Retry-After"))
            reply = await response.json()
    except aiohttp.ContentTypeError as error:
        raise ValueError("the reply was not JSON") from error
    except (aiohttp.ClientConnectionError, OSError) as error:
        raise ProviderError("down", "it can't be reached") from error
    except TimeoutError as error:
        raise ProviderError("timeout", "it took too long to answer") from error
    try:
        return str(reply["choices"][0]["message"].get("content") or "")
    except (KeyError, IndexError, TypeError, AttributeError) as error:
        raise ValueError("an unexpected reply") from error
