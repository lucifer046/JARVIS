"""v1.14: the brain router and failover (Claude -> Groq), Sonnet for hard requests, escalation,
the picture question, and the full answer shown instead of read aloud; D181: Claude only by default
(Groq paused, no local brain). No real brain is ever called: Claude is tests/fake_claude.py, Groq is
a small fake chat server started here."""

import asyncio
import contextlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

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
    """Every test starts with no brain resting and no brain objects left from another test."""
    router.reset()
    for name in ("claude", "sonnet", "groq"):
        orchestrator._STATE[name] = None
    yield
    router.reset()


@contextlib.asynccontextmanager
async def fake_chat_server(seen: list):
    """An OpenAI-style /chat/completions server. The last user message decides what it does:
    TOOL -> asks for jarvis_voice(speed 1.2) once, then says "Voice changed."; FAIL -> HTTP 500;
    anything else -> "Groq here." streamed in two pieces. Each request body is appended to `seen`."""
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
            await send({"content": "Groq "})
            await send({"content": "here."})
        await response.write(b"data: [DONE]\n\n")
        return response

    app = web.Application()
    app.router.add_post("/v1/chat/completions", completions)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    chat_api.GROQ_URL = f"http://127.0.0.1:{port}/v1"  # conftest's monkeypatch puts it back after the test
    try:
        yield
    finally:
        await runner.cleanup()


def brains_on(monkeypatch, claude=True, groq=True):
    """Model brains on: the fake Claude CLI (or a missing one), and Groq unpaused with a test key
    (it answers from the fake chat server)."""
    config.set_value("brain.enabled", True)
    config.set_value("brain.groq", groq)
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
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
    assert router.chain() == ["claude", "groq"] and router.chain(hard=True)[0] == "sonnet"
    assert router.unavailable("groq") == ""
    monkeypatch.delenv("GROQ_API_KEY")
    assert router.unavailable("groq") == "there is no Groq key"
    router.failed("claude", "limited", "usage limit reached")
    assert "resting for 30 minutes" in router.unavailable("claude") and router.unavailable("sonnet")  # same plan
    router.failed("groq", "down", "it can't be reached", retry_after=5)
    assert "a minute" in router.unavailable("groq")
    router.reset()
    assert not router.unavailable("claude")
    config.set_value("brain.providers", ["groq"])
    assert router.chain(hard=True) == ["groq"]  # no Claude in the chain: no Sonnet either
    config.set_value("brain.enabled", False)
    assert "switched off" in orchestrator.unavailable()


def test_hard_requests_and_screen_words():
    assert orchestrator.decide("think step by step about recursion").action == "sonnet"
    assert orchestrator.about_screen("solve the question on my screen")
    # F312 (12-03 13:34): answered in general without looking; it meant the question on the screen
    assert orchestrator.about_screen("Don't tell me the solution, just tell me how to solve these type of questions")
    assert not orchestrator.about_screen("what types of questions come in the exam")


# ---------- D226: who answers questions (brain.question_model, brain.question_effort) ----------

QUESTIONS = ["Check out the current question and tell me if my answer is correct or not.",
             "Tell me the concept about these options.", "explain the concept of promises",
             "Differences between derived state and stored state", "solve this step by step",
             "how to calculate the discriminator loss"]
NOT_QUESTIONS = ["open my assignment tab", "remind me about the quiz at six", "send a message to Asha about the exam",
                 "please close the question tab", "why is my laptop so slow", "what's the weather", "play some music",
                 "ask codex to explain this question", "is my screen being shared"]


@pytest.mark.parametrize("said", QUESTIONS)
def test_a_question_goes_to_the_model_chosen_for_questions(said):
    """D226 (the owner, 12-02): Sonnet answers questions, or Haiku when that is chosen."""
    config.set_value("brain.enabled", True)
    config.set_value("brain.sonnet", False)  # Sonnet's other work being off doesn't matter
    config.set_value("brain.question_model", "sonnet")
    assert orchestrator.decide(said).action == "sonnet"
    config.set_value("brain.question_model", "haiku")
    assert orchestrator.decide(said).action == ""


@pytest.mark.parametrize("said", NOT_QUESTIONS)
def test_commands_and_other_talk_stay_with_haiku(said):
    """A command that names an assignment, trouble with the computer and the coding agents' work are no questions."""
    config.set_value("brain.enabled", True)
    config.set_value("brain.question_model", "sonnet")
    assert not orchestrator.is_question(said)


def test_the_question_effort_goes_with_questions_only(monkeypatch):
    """The chosen effort for a question, whichever model answers it; D224's medium for other complex requests; ''
    (the process's own effort) for the rest and for the coding desk."""
    config.set_value("brain.question_effort", "high")
    assert orchestrator._effort("sonnet", "work it out") == "high"
    assert orchestrator._effort("claude", "explain the concept of promises") == "high"
    assert orchestrator._effort("claude", "why is my laptop so slow") == "medium"
    assert orchestrator._effort("claude", "open youtube") == ""
    assert orchestrator._effort("coding", "ask codex why this question is wrong") == ""
    config.set_value("brain.question_effort", "low")  # the owner's choice, even under D224's medium
    assert orchestrator._effort("claude", "explain the concept of promises") == "low"
    config.set_value("brain.effort", "high")  # D224: a higher everyday effort is never lowered
    assert orchestrator._effort("claude", "why is my laptop so slow") == ""


def test_each_model_is_told_what_the_other_answered(monkeypatch):
    """Sonnet answers a question; "and why not B?" goes to Haiku, which must know that answer, once."""
    told = []

    class FakeBrain:
        def __init__(self, name):
            self.name, self.recent = name, []

        async def ask(self, text, snapshot="", picture=None, carry="", effort=""):
            """Note what came along; answer with its own name."""
            told.append((self.name, carry))
            self.recent.append((text, f"{self.name} says {text}"))
            yield ("done", {})

    brains = {name: FakeBrain(name) for name in ("claude", "sonnet")}
    monkeypatch.setattr(orchestrator, "_brain", brains.get)
    monkeypatch.setattr(orchestrator, "snapshot", lambda text: "")
    orchestrator.fresh()

    async def scenario():
        for provider, text in (("sonnet", "q1"), ("claude", "why not B"), ("claude", "thanks"), ("sonnet", "q2")):
            async for _ in orchestrator._ask(provider, text, None, None):
                pass
    asyncio.run(scenario())
    assert told[0] == ("sonnet", "") and "sonnet says q1" in told[1][1] and told[2] == ("claude", "")
    assert "claude says why not B" in told[3][1] and "sonnet says q1" not in told[3][1]
    orchestrator.fresh()  # a fresh conversation carries nothing
    assert orchestrator._untold("claude") == ""


def test_the_coding_desk_hears_what_the_other_models_answered_and_tells_them(monkeypatch):
    """F366 (12-09 14:34-14:35): Haiku answered "there is no voice command for the control panel"; "ask Claude Code
    to check that problem" went to the coding desk, which said it didn't have that earlier message. The desk is now
    told the others' answers, once, and they are told its answers."""
    told = []

    class FakeBrain:
        def __init__(self, name):
            self.name, self.recent = name, []

        async def ask(self, text, snapshot="", picture=None, carry="", effort=""):
            """Note what came along; answer with its own name."""
            told.append((self.name, carry))
            self.recent.append((text, f"{self.name} says {text}"))
            yield ("done", {})

    brains = {name: FakeBrain(name) for name in ("claude", "sonnet", "coding")}
    monkeypatch.setattr(orchestrator, "_brain", brains.get)
    monkeypatch.setattr(orchestrator, "snapshot", lambda text: "")
    monkeypatch.setattr(orchestrator, "coding_snapshot", lambda text: "")
    orchestrator.fresh()

    async def scenario():
        for provider, text in (("claude", "open the control panel"), ("coding", "ask Claude Code about it"),
                               ("coding", "close it"), ("claude", "what did it find")):
            async for _ in orchestrator._ask(provider, text, None, None):
                pass
    asyncio.run(scenario())
    assert "claude says open the control panel" in told[1][1] and told[1][0] == "coding"
    assert told[2] == ("coding", "")  # told once
    assert "coding says ask Claude Code about it" in told[3][1] and "coding says close it" in told[3][1]
    orchestrator.fresh()


def test_sonnet_off_for_questions_still_does_its_other_work(monkeypatch):
    """question_model = haiku: no question or escalation goes to Sonnet; brain.sonnet alone decides research and the
    screen agent's second look, and the other way round."""
    brains_on(monkeypatch)
    monkeypatch.setitem(orchestrator._STATE, "answering", "claude")
    config.set_value("brain.question_model", "haiku")
    assert not orchestrator.can_escalate() and not router.unavailable("sonnet")  # research may use it
    config.set_value("brain.question_model", "sonnet")
    config.set_value("brain.sonnet", False)
    assert orchestrator.can_escalate() and not orchestrator.sonnet_on()
    config.set_value("brain.question_model", "haiku")
    assert router.unavailable("sonnet").startswith("Sonnet is off")


def test_a_private_window_is_never_sent_with_a_question(monkeypatch):
    """privacy.screen_to_cloud = always: the picture goes with the question without asking, but never a bank's."""
    config.set_value("privacy.screen_to_cloud", "always")
    config.set_value("brain.question_model", "sonnet")
    seen = []

    async def answer(conv, text, hard=False, picture=None, only=None):
        seen.append((hard, picture, brain_turn.LOOK_NOW in orchestrator._STATE["notes"]))

    monkeypatch.setattr(brain_turn, "answer", answer)
    monkeypatch.setattr(screen, "window_picture", lambda: (b"PNG", "t"))
    for title in ("Practice Assignment 5", "HDFC NetBanking"):
        monkeypatch.setitem(orchestrator._STATE, "notes", [])
        monkeypatch.setattr(screen, "_target", lambda title=title: SimpleNamespace(app="google-chrome", title=title))
        asyncio.run(brain_turn.think(None, "explain this question on my screen", "voice", hard=True))
    # without a picture the brain is told to look for itself (F284)
    assert seen == [(True, b"PNG", False), (True, None, True)]


@pytest.mark.parametrize("status, kind", [(429, "limited"), (401, "auth"), (503, "server"), (400, "bad")])
def test_http_errors_become_kinds(status, kind):
    error = chat_api._http_error(status, "details", "12")
    assert error.kind == kind
    if status in (429, 503):
        assert error.retry_after == 12


# ---------- D181: Claude only by default ----------

def test_groq_is_paused_by_default_and_local_is_no_brain(monkeypatch):
    """D181 (owner, 2026-11-26): v1 answers with Claude only. Groq is built but paused; an old "local" is ignored."""
    config.set_value("brain.enabled", True)
    monkeypatch.setenv("GROQ_API_KEY", "test-key")  # even with a key, a paused Groq is never tried
    assert config.get("brain.groq") is False
    assert router.unavailable("groq") == "Groq is paused (brain.groq)"
    config.set_value("brain.providers", ["claude", "groq", "local"])  # an old config.toml
    assert router.chain() == ["claude", "groq"] and "local" not in router.NAMES


def test_claude_failing_does_not_fall_back_to_anything(monkeypatch):
    """With Groq paused, a Claude failure is said plainly: no other brain answers instead."""
    brains_on(monkeypatch, groq=False)

    async def scenario():
        async with fake_chat_server(seen := []):
            with pytest.raises(agent.BrainError) as error:
                await events_of("LIMIT tell me")
            await orchestrator.close()
            return error.value, seen

    error, seen = asyncio.run(scenario())
    assert "Groq is paused" in str(error) and seen == []  # the fake Groq was never asked


# ---------- the Groq backup brain (fake chat server) ----------

def test_groq_brain_streams_and_runs_tools(monkeypatch):
    brains_on(monkeypatch)
    seen = []

    async def scenario():
        async with fake_chat_server(seen):
            calls = []

            async def run_tool(name, given):
                calls.append((name, given))
                return "done: Voice speed 1.2.", False
            agent_ = chat_api.ChatAgent("groq")
            events = [e async for e in agent_.ask("TOOL please", "<snapshot>t</snapshot>", run_tool)]
            again = [e async for e in agent_.ask("hello", "", run_tool)]
            return calls, events, again

    calls, events, again = asyncio.run(scenario())
    assert calls == [("jarvis_voice", {"speed": 1.2})]
    assert ("text", "Voice changed.") in events and events[-1][0] == "done" and events[-1][1]["rounds"] == 2
    tool_message = seen[1]["messages"][-1]
    assert tool_message == {"role": "tool", "tool_call_id": "c1", "content": "done: Voice speed 1.2."}
    assert "escalate" not in {t["function"]["name"] for t in seen[0]["tools"]}  # Claude-only tool
    assert seen[0]["model"] == "openai/gpt-oss-120b" and seen[0]["stream"] is True
    assert {"role": "user", "content": "TOOL please"} in seen[2]["messages"]  # earlier exchange re-sent
    assert "".join(v for k, v in again if k == "text") == "Groq here."


def test_groq_needs_a_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(chat_api.ProviderError) as error:
        chat_api.ChatAgent("groq").endpoint()
    assert error.value.kind == "auth"
    # with a key in secrets.env, every request carries it
    paths.write_text_atomic(paths.secrets_file(), "GROQ_API_KEY=test-key\n")
    base, headers, extra = chat_api.ChatAgent("groq").endpoint()
    assert base == chat_api.GROQ_URL and headers["Authorization"] == "Bearer test-key"
    assert extra["model"] == "openai/gpt-oss-120b"


# ---------- failover ----------

def test_claude_limited_then_groq_answers(monkeypatch):
    brains_on(monkeypatch)

    async def scenario():
        async with fake_chat_server([]):
            first = await events_of("LIMIT tell me")
            second = await events_of("tell me again")
            await orchestrator.close()
            return first, second

    first, second = asyncio.run(scenario())
    kinds = [k for k, _ in first]
    assert kinds[:3] == ["provider", "failover", "provider"]  # claude failed before answering -> groq
    assert first[0][1] == "claude" and first[2][1] == "groq"
    assert "".join(v for k, v in first if k == "text") == "Groq here."
    assert second[0] == ("provider", "groq")  # Claude is resting: not even tried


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
    monkeypatch.delenv("GROQ_API_KEY")
    with pytest.raises(agent.BrainError) as error:
        asyncio.run(events_of("FAIL"))
    assert "claude command isn't installed" in str(error.value) and "no Groq key" in str(error.value)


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
    assert turn["tier"] == "groq" and turn["reply"] == "Voice changed."
    assert turn["actions"][0]["kind"] == "jarvis.setting" and turn["actions"][0]["status"] == "done"
    assert gate_module.audit_tail(1)[0]["origin"] == "groq"  # the audit log names the brain that acted
    assert config.get("voice.speed") == 1.2
    assert {b["name"]: b["ok"] for b in brains} == {"sonnet": False, "claude": False, "groq": True, "coding": False}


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
    assert shown["reader"] is True and "The full answer is on your screen." in captions  # D214: the reader opens
    assert turn["tier"] == "sonnet"
    # F311: the spoken answer stays the turn's reply ("say that again"), not the "on your screen" line
    assert "It is 42." in turn["reply"] and "on your screen" not in turn["reply"]
    assert "It is 42." in holder[0].last_reply


@pytest.mark.parametrize("setting, answer, picture", [("ask", True, b"PNG"), ("ask", False, None),
                                                       ("never", None, None), ("always", None, b"PNG")])
def test_picture_of_the_window_only_with_permission(monkeypatch, setting, answer, picture):
    brains_on(monkeypatch)
    config.set_value("privacy.screen_to_cloud", setting)
    said = []
    fake_think(monkeypatch, said).append(None)
    monkeypatch.setattr(screen, "window_picture", lambda: (b"PNG", "Assignment 3"))
    monkeypatch.setattr(screen, "_target", lambda: SimpleNamespace(app="google-chrome", title="Assignment 3"))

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
    config.set_value("brain.question_model", "haiku")
    assert router.unavailable("sonnet").startswith("Sonnet is off")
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
    config.set_value("brain.question_model", "haiku")
    config.set_value("privacy.screen_to_cloud", "ask")
    seen = []

    async def answer(conv, text, hard=False, picture=None, only=None):
        seen.append((hard, picture))

    monkeypatch.setattr(brain_turn, "answer", answer)
    monkeypatch.setattr(screen, "window_picture", lambda: (_ for _ in ()).throw(AssertionError("no picture")))
    asyncio.run(brain_turn.think(None, "think step by step about what is on my screen", "voice", hard=True))
    assert seen == [(False, None)]


def test_a_warmed_process_is_not_idle_at_once(monkeypatch):
    """F187 (log 01:48:52 -> 01:49:06): warmed at key-down, stopped as "unused for 10 minutes" 14 s later."""
    brains_on(monkeypatch)

    async def scenario():
        claude = agent.Claude()
        await claude.warm()
        idle_now = claude.idle_too_long()
        claude.last_used -= 11 * 60  # ten minutes really unused
        idle_later = claude.idle_too_long()
        await claude.close()
        return idle_now, idle_later

    assert asyncio.run(scenario()) == (False, True)
