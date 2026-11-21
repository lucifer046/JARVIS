"""v1.14: the brain router and failover (Claude -> Groq -> local), Sonnet for hard requests, escalation,
the picture question, and the full answer shown instead of read aloud. No real brain is ever called:
Claude is tests/fake_claude.py, Groq and LM Studio are a small fake chat server started here."""

import asyncio
import contextlib
import json
import sys
from pathlib import Path

import pytest
from aiohttp import web

from jarvis.actions import gate as gate_module
from jarvis.brain import chat_api, orchestrator, router
from jarvis.brain.claude import agent
from jarvis.core import config, paths
from jarvis.hands import screen
from jarvis.services import brain_turn
from tests.test_brain import run_daemon

FAKE = [sys.executable, str(Path(__file__).with_name("fake_claude.py"))]


@pytest.fixture(autouse=True)
def fresh_brains():
    """Every test starts with no brain resting, no brain objects left from another test, no classifier."""
    config.set_value("brain.classifier", False)  # tested on its own in test_classifier.py
    chat_api._LOADED.update(at=0.0)
    router.reset()
    for name in ("claude", "sonnet", "groq", "local"):
        orchestrator._STATE[name] = None
    yield
    router.reset()


@contextlib.asynccontextmanager
async def fake_chat_server(seen: list):
    """An OpenAI-style /chat/completions server. The last user message decides what it does:
    TOOL -> asks for jarvis_voice(speed 1.2) once, then says "Voice changed."; FAIL -> HTTP 500;
    anything else -> "Local here." streamed in two pieces. Each request body is appended to `seen`."""
    async def completions(request: web.Request) -> web.StreamResponse:
        body = await request.json()
        seen.append(body)
        last = next(m["content"] for m in reversed(body["messages"]) if m["role"] == "user")
        if "FAIL" in last:
            return web.Response(status=500, text="boom")
        response = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await response.prepare(request)

        async def send(delta: dict) -> None:
            await response.write(f"data: {json.dumps({'choices': [{'delta': delta}]})}\n\n".encode())

        if "TOOL" in last and body["messages"][-1]["role"] == "user":  # first round: a tool call in pieces
            first = {"index": 0, "id": "c1", "function": {"name": "jarvis_voice", "arguments": ""}}
            await send({"tool_calls": [first]})
            await send({"tool_calls": [{"index": 0, "function": {"arguments": '{"speed": 1.2}'}}]})
        elif "TOOL" in last:  # second round: the tool result is there
            await send({"content": "Voice changed."})
        else:
            await send({"content": "Local "})
            await send({"content": "here."})
        await response.write(b"data: [DONE]\n\n")
        return response

    app = web.Application()
    app.router.add_post("/v1/chat/completions", completions)
    async def models(request: web.Request) -> web.Response:
        return web.json_response({"data": []})

    app.router.add_get("/v1/models", models)

    async def loaded(request: web.Request) -> web.Response:  # LM Studio's own list: gemma is loaded
        return web.json_response({"models": [{"key": "google/gemma-4-e4b", "loaded_instances": [{"id": "g"}]}]})

    app.router.add_get("/api/v1/models", loaded)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    config.set_value("brain.local_url", f"http://127.0.0.1:{port}/v1")
    try:
        yield
    finally:
        await runner.cleanup()


def brains_on(monkeypatch, claude=True):
    """Model brains on: the fake Claude CLI (or a missing one), the fake chat server for local."""
    config.set_value("brain.enabled", True)
    monkeypatch.setattr(agent, "CLAUDE", FAKE if claude else ["claude"])
    if not claude:
        monkeypatch.setattr(router.hand_tools, "have", lambda program: False)


async def events_of(text: str, **options) -> list:
    """Every event of one orchestrator.think() call (tools answered by a stub)."""
    async def run_tool(name, given):
        return f"done: {name}", False
    return [event async for event in orchestrator.think(text, run_tool, **options)]


# ---------- the router ----------

def test_chain_and_who_is_unavailable(monkeypatch):
    brains_on(monkeypatch)
    assert router.chain() == ["claude", "groq", "local"] and router.chain(hard=True)[0] == "sonnet"
    assert router.unavailable("groq") == "there is no Groq key" and router.unavailable("local") == ""
    router.failed("claude", "limited", "usage limit reached")
    assert "resting for 30 minutes" in router.unavailable("claude") and router.unavailable("sonnet")  # same plan
    router.failed("local", "down", "it can't be reached", retry_after=5)
    assert "a minute" in router.unavailable("local")
    router.reset()
    assert not router.unavailable("claude")
    config.set_value("brain.providers", ["local"])
    assert router.chain(hard=True) == ["local"]  # no Claude in the chain: no Sonnet either
    config.set_value("brain.enabled", False)
    assert "switched off" in orchestrator.unavailable()


def test_hard_requests_and_screen_words():
    assert orchestrator.decide("think step by step about recursion").action == "sonnet"
    assert orchestrator.is_hard("solve this") and not orchestrator.is_hard("tell me a joke")
    assert orchestrator.wants_screen("solve the question on my screen")
    assert not orchestrator.wants_screen("what's on my screen")  # not hard: the OCR rule answers that


@pytest.mark.parametrize("status, kind", [(429, "limited"), (401, "auth"), (503, "server"), (400, "bad")])
def test_http_errors_become_kinds(status, kind):
    error = chat_api._http_error(status, "details", "12")
    assert error.kind == kind
    if status in (429, 503):
        assert error.retry_after == 12


# ---------- the backup brains (fake chat server) ----------

def test_local_brain_streams_and_runs_tools(monkeypatch):
    brains_on(monkeypatch)
    seen = []

    async def scenario():
        async with fake_chat_server(seen):
            calls = []

            async def run_tool(name, given):
                calls.append((name, given))
                return "done: Voice speed 1.2.", False
            agent_ = chat_api.ChatAgent("local")
            events = [e async for e in agent_.ask("TOOL please", "<snapshot>t</snapshot>", run_tool)]
            again = [e async for e in agent_.ask("hello", "", run_tool)]
            return calls, events, again

    calls, events, again = asyncio.run(scenario())
    assert calls == [("jarvis_voice", {"speed": 1.2})]
    assert ("text", "Voice changed.") in events and events[-1][0] == "done" and events[-1][1]["rounds"] == 2
    tool_message = seen[1]["messages"][-1]
    assert tool_message == {"role": "tool", "tool_call_id": "c1", "content": "done: Voice speed 1.2."}
    assert "escalate" not in {t["function"]["name"] for t in seen[0]["tools"]}  # Claude-only tool
    assert seen[0]["model"] == "google/gemma-4-e4b" and seen[0]["stream"] is True
    assert {"role": "user", "content": "TOOL please"} in seen[2]["messages"]  # earlier exchange re-sent
    assert "".join(v for k, v in again if k == "text") == "Local here."


def test_groq_needs_a_key(monkeypatch):
    with pytest.raises(chat_api.ProviderError) as error:
        chat_api.ChatAgent("groq").endpoint()
    assert error.value.kind == "auth"
    # with a key in secrets.env, every request carries it
    paths.write_text_atomic(paths.secrets_file(), "GROQ_API_KEY=test-key\n")
    base, headers, extra = chat_api.ChatAgent("groq").endpoint()
    assert base == chat_api.GROQ_URL and headers["Authorization"] == "Bearer test-key"
    assert extra["model"] == "openai/gpt-oss-120b"


# ---------- failover ----------

def test_claude_limited_then_local_answers(monkeypatch):
    brains_on(monkeypatch)

    async def scenario():
        async with fake_chat_server([]):
            first = await events_of("LIMIT tell me")
            second = await events_of("tell me again")
            await orchestrator.close()
            return first, second

    first, second = asyncio.run(scenario())
    kinds = [k for k, _ in first]
    assert kinds[:3] == ["provider", "failover", "provider"]  # claude failed before answering -> local
    assert first[0][1] == "claude" and first[2][1] == "local"  # groq has no key: skipped
    assert "".join(v for k, v in first if k == "text") == "Local here."
    assert second[0] == ("provider", "local")  # Claude is resting: not even tried


def test_no_failover_after_the_answer_started(monkeypatch):
    brains_on(monkeypatch)
    asked = []

    async def half_then_fail(provider, text, run_tool, picture):
        asked.append(provider)
        yield ("text", "The answer is")
        raise agent.BrainError("connection dropped")

    monkeypatch.setattr(orchestrator, "_ask", half_then_fail)
    with pytest.raises(agent.BrainError, match="stopped halfway"):
        asyncio.run(events_of("tell me"))
    assert asked == ["claude"]  # never spliced with another brain's answer


def test_nothing_can_answer_says_why(monkeypatch):
    brains_on(monkeypatch, claude=False)
    with pytest.raises(agent.BrainError) as error:
        asyncio.run(events_of("FAIL"))  # the local server isn't running in this test: port 9
    assert "claude command isn't installed" in str(error.value) and "no Groq key" in str(error.value)
    assert "the local model" in str(error.value)


def test_daemon_turn_fails_over_and_tools_carry_the_brain(monkeypatch):
    brains_on(monkeypatch)

    async def check(daemon):
        async with fake_chat_server([]):
            conv = daemon.conversation
            conv.begin(conv.typed("LIMIT TOOL make the voice quicker", "ui"), "ui", "typed")
            await conv.turn
            await orchestrator.close()
            return conv.history[-1], await daemon.commands["brains"]({}, "ui")

    turn, brains = run_daemon(check)
    assert turn["tier"] == "local" and turn["reply"] == "Voice changed."
    assert turn["actions"][0]["kind"] == "jarvis.setting" and turn["actions"][0]["status"] == "done"
    assert gate_module.audit_tail(1)[0]["origin"] == "local"  # the audit log names the brain that acted
    assert config.get("voice.speed") == 1.2
    assert {b["name"]: b["ok"] for b in brains} == {"sonnet": False, "claude": False, "groq": False, "local": True}


# ---------- Sonnet: escalation, the picture question, the full answer ----------

def fake_think(monkeypatch, said: list):
    """Replace orchestrator.think: Haiku escalates; Sonnet answers with a short part and a full part."""
    async def think(text, run_tool, hard=False, picture=None, only=None):
        said.append({"text": text, "hard": hard, "picture": picture, "only": only})
        if hard or only == "sonnet":
            yield ("provider", "sonnet")
            for piece in ("It is 42. ===FU", "LL===\n## Working\n6 x 7 = 42"):
                yield ("text", piece)
        else:
            yield ("provider", "claude")
            orchestrator._STATE["answering"] = "claude"
            result = await brain_turn.run_tool(daemon_conv[0], "escalate", {"task": "work out 6 x 7"})
            orchestrator._STATE["answering"] = None
            said.append({"escalate_result": result})
        yield ("done", {})

    daemon_conv: list = []
    monkeypatch.setattr(orchestrator, "think", think)
    return daemon_conv


def test_haiku_escalates_to_sonnet_and_the_full_answer_is_shown(monkeypatch):
    brains_on(monkeypatch)
    said = []
    holder = fake_think(monkeypatch, said)

    async def check(daemon):
        conv = daemon.conversation
        holder.append(conv)
        queue = daemon.bus.subscribe()
        conv.begin(conv.typed("what is six times seven", "ui"), "ui", "typed")
        await conv.turn
        return conv.history[-1], [queue.get_nowait() for _ in range(queue.qsize())]

    turn, events = run_daemon(check)
    assert said[1]["escalate_result"][0].startswith("Handed to the stronger model")
    assert said[2] == {"text": "work out 6 x 7", "hard": True, "picture": None, "only": "sonnet"}
    captions = " ".join(e["text"] for e in events if e["event"] == "caption")
    assert "Let me think about that." in captions and "It is 42." in captions
    assert "Working" not in captions  # the full answer is shown, never read aloud
    shown = next(e for e in events if e["event"] == "answer")
    assert shown["text"] == "## Working\n6 x 7 = 42" and Path(shown["file"]).stat().st_mode & 0o777 == 0o600
    assert turn["tier"] == "sonnet"


@pytest.mark.parametrize("setting, answer, picture", [("ask", True, b"PNG"), ("ask", False, None),
                                                       ("never", None, None), ("always", None, b"PNG")])
def test_picture_of_the_window_only_with_permission(monkeypatch, setting, answer, picture):
    brains_on(monkeypatch)
    config.set_value("privacy.screen_to_cloud", setting)
    said = []
    fake_think(monkeypatch, said).append(None)
    monkeypatch.setattr(screen, "window_picture", lambda: (b"PNG", "Assignment 3"))

    async def check(daemon):
        conv = daemon.conversation
        conv.begin(conv.typed("solve the question on my screen", "ui"), "ui", "typed")
        await conv.turn
        question = conv.info()["questions"]
        if answer is not None:
            conv.begin(conv.typed("yes" if answer else "no", "ui"), "ui", "typed")
            await conv.turn
        return question

    question = run_daemon(check)
    if setting == "ask":
        assert question[0]["question"] == "Send a picture of \"Assignment 3\" to Claude?"
    else:
        assert question == []
    sent = [s for s in said if "picture" in s]
    assert (sent[0]["picture"] if sent else None) == picture
    if setting == "ask" and not answer:
        assert sent == []  # your no: nothing was sent at all


# ---------- D148: Sonnet paused, Haiku does everything ----------

def test_a_paused_sonnet_is_never_tried_and_haiku_answers_hard_requests(monkeypatch):
    config.set_value("brain.enabled", True)
    config.set_value("brain.sonnet", False)
    assert router.unavailable("sonnet").startswith("Sonnet is paused")
    assert not orchestrator.sonnet_on() and not orchestrator.can_escalate()
    asked = []

    async def oneshot(system, text, model="haiku", timeout=120):
        asked.append(model)
        return "report"

    monkeypatch.setattr(orchestrator, "oneshot", oneshot)
    monkeypatch.setattr(router, "unavailable", lambda provider: "")
    assert asyncio.run(orchestrator.ask_once("s", "t", model="sonnet")) == "report" and asked == ["haiku"]


def test_a_paused_sonnet_makes_the_screen_agents_hard_look_haikus(monkeypatch):
    config.set_value("brain.sonnet", False)
    models = []

    class Seeing:
        async def ask(self, text, image, media, model="haiku", timeout=40):
            models.append(model)
            return "{}"

    monkeypatch.setattr(router, "unavailable", lambda provider: "")
    asyncio.run(orchestrator.look(Seeing(), "goal", b"png", "image/png", hard=True))
    assert models == ["haiku"]


def test_a_paused_sonnet_asks_for_no_picture_and_doesnt_say_let_me_think(monkeypatch):
    config.set_value("brain.sonnet", False)
    config.set_value("privacy.screen_to_cloud", "ask")
    seen = []

    async def answer(conv, text, hard=False, picture=None, only=None):
        seen.append((hard, picture))

    monkeypatch.setattr(brain_turn, "answer", answer)
    monkeypatch.setattr(screen, "window_picture", lambda: (_ for _ in ()).throw(AssertionError("no picture")))
    asyncio.run(brain_turn.think(None, "think step by step about what is on my screen", "voice", hard=True))
    assert seen == [(False, None)]
