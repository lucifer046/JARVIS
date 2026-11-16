"""v1.15: the local classifier (T1a) and speculative classification (D50), against a fake LM Studio.
The fake answers from a fixed table; your real LM Studio is never asked (conftest blocks its address)."""

import asyncio
import contextlib
import json

import pytest
from aiohttp import web

from jarvis.brain import chat_api, orchestrator
from jarvis.brain.fastpath import learned
from jarvis.brain.local import classifier
from jarvis.core import config
from jarvis.hands import hyprland
from jarvis.services import conversation  # noqa: F401  (registers the actions)
from tests.test_brain import run_daemon

ANSWERS = {  # what the fake model replies for each request
    "make your voice a touch quicker": [{"tool": "jarvis_voice", "args": {"speed": 1.2}}],
    "please run rm -rf on my files": [{"tool": "shell", "args": {"command": "rm -rf ~"}}],  # not allowed
    "type my password": [{"tool": "keyboard", "args": {"op": "type", "text": "secret"}}],  # op not allowed
    "open the frobnicator": [{"tool": "apps", "args": {"op": "open", "name": "frobnicator"}}],  # no such app
    "who was akbar": [],
}


@pytest.fixture(autouse=True)
def fresh():
    """No loaded-model belief or speculation left from another test; the classifier on."""
    chat_api._LOADED.update(at=0.0)
    orchestrator.forget_guess()
    config.set_value("brain.enabled", True)
    config.set_value("brain.classifier", True)
    yield
    orchestrator.forget_guess()


@contextlib.asynccontextmanager
async def fake_lm_studio(seen: list, loaded: bool = True, delay: float = 0.0):
    """LM Studio's model list and a non-streamed, JSON-constrained /chat/completions."""
    async def completions(request: web.Request) -> web.Response:
        body = await request.json()
        seen.append(body)
        await asyncio.sleep(delay)
        calls = ANSWERS.get(body["messages"][-1]["content"], [])
        reply = json.dumps({"calls": calls})
        return web.json_response({"choices": [{"message": {"content": f"```json\n{reply}\n```"}}]})  # fenced

    async def models(request: web.Request) -> web.Response:
        return web.json_response({"models": [{"key": "google/gemma-4-e4b",
                                              "loaded_instances": [{"id": "g"}] if loaded else []}]})

    app = web.Application()
    app.router.add_post("/v1/chat/completions", completions)
    app.router.add_get("/api/v1/models", models)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    config.set_value("brain.local_url", f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}/v1")
    try:
        yield
    finally:
        await runner.cleanup()


def classify(text: str, seen: list | None = None, **server):
    """classifier.classify(text) against the fake."""
    async def scenario():
        async with fake_lm_studio(seen if seen is not None else [], **server):
            return await classifier.classify(text)
    return asyncio.run(scenario())


# ---------- the prompt and the checks ----------

def test_prompt_prefix_never_changes():
    one, two = classifier.messages("volume up a bit"), classifier.messages("pause it")
    assert one[:-1] == two[:-1]  # the same instructions every time
    listed = one[0]["content"]
    assert "\nsound(device:speaker|microphone, level?, mute?:bool)" in listed
    assert "keyboard(op:keys, keys?)" in listed  # only the allowed op, without "text"
    assert "shell(" not in listed and "run_action(" not in listed
    assert one[-1] == {"role": "user", "content": "volume up a bit"}


def test_reply_parsing():
    assert classifier.parse('```json\n{"calls": []}\n```') == []
    with pytest.raises(ValueError):
        classifier.parse("I think you want the volume up")
    with pytest.raises(ValueError):
        classifier.parse('{"calls": "volume"}')


def test_only_allowed_tools_and_ops_become_actions():
    actions = classifier.to_actions([{"tool": "jarvis_voice", "args": {"speed": 1.2}},
                                     {"tool": "media", "args": {"op": "pause"}}])
    assert [(a.kind, a.origin) for a in actions] == [("jarvis.setting", "classifier"), ("media.control", "classifier")]
    assert classifier.to_actions([{"tool": "shell", "args": {"command": "ls"}}]) is None
    assert classifier.to_actions([{"tool": "keyboard", "args": {"op": "type", "text": "x"}}]) is None
    assert classifier.to_actions([{"tool": "screen", "args": {"op": "click_text", "text": "Send"}}]) is None
    assert classifier.to_actions([]) is None


@pytest.mark.parametrize("text, kinds", [
    ("make your voice a touch quicker", ["jarvis.setting"]),
    ("please run rm -rf on my files", None),  # shell is never the classifier's
    ("type my password", None),
    ("open the frobnicator", None),  # not an exact app: never guessed
    ("who was akbar", None),  # a question: the model brains answer it
])
def test_classify_against_the_fake_model(text, kinds):
    seen = []
    found = classify(text, seen)
    assert (found and [a.kind for a in found]) == kinds or (found is None and kinds is None)
    body = seen[0]
    assert body["temperature"] == 0 and body["reasoning_effort"] == "none" and body["stream"] is False
    assert "response_format" not in body  # a JSON constraint makes gemma reason first (slow)


def test_not_loaded_means_not_asked():
    seen = []
    assert classify("make your voice a touch quicker", seen, loaded=False) is None
    assert seen == []  # Jarvis never makes LM Studio load the model


def test_a_slow_model_is_abandoned(monkeypatch):
    monkeypatch.setattr(classifier, "TIMEOUT_S", 0.2)
    assert classify("make your voice a touch quicker", delay=1.0) is None


# ---------- in the orchestrator ----------

def test_orchestrator_uses_it_only_when_no_rule_knows():
    async def scenario():
        seen = []
        async with fake_lm_studio(seen):
            rule = await orchestrator.classify(orchestrator.decide("volume up"))
            found = await orchestrator.classify(orchestrator.decide("make your voice a touch quicker"))
            hard = await orchestrator.classify(orchestrator.decide("think step by step about make your voice"))
            learned.block("make your voice a touch quicker")
            blocked = await orchestrator.classify(orchestrator.decide("make your voice a touch quicker"))
        return rule, found, hard, blocked, seen

    rule, found, hard, blocked, seen = asyncio.run(scenario())
    assert rule.tier == "rule"  # T0 first: the classifier isn't even asked
    assert found.tier == "classifier" and found.actions[0].args == {"key": "voice.speed", "value": 1.2}
    assert hard.tier == "agent" and blocked.tier == "agent"  # Sonnet's; you said it was wrong
    assert len(seen) == 1
    config.set_value("brain.classifier", False)
    assert asyncio.run(orchestrator.classify(orchestrator.decide("make your voice a touch quicker"))).tier == "agent"


def test_speculation_answers_before_the_final_text(monkeypatch):
    monkeypatch.setattr(orchestrator, "SETTLE_S", 0.05)

    async def scenario():
        seen = []
        async with fake_lm_studio(seen):
            for partial in ("make your", "make your voice a", "make your voice a touch quicker"):
                orchestrator.speculate(partial)
                await asyncio.sleep(0.01)  # still changing: no guess yet
            await asyncio.sleep(0.3)  # settled: the guess runs while you are still holding the key
            asked_early = len(seen)
            same = await orchestrator.classify(orchestrator.decide("Make your voice a touch quicker."))
            orchestrator.speculate("who was akbar")
            await asyncio.sleep(0.3)
            other = await orchestrator.classify(orchestrator.decide("make your voice a touch quicker"))
        return asked_early, same, other, len(seen)

    asked_early, same, other, asked = asyncio.run(scenario())
    assert asked_early == 1 and same.speculative and same.tier == "classifier"
    assert not other.speculative and other.tier == "classifier"  # the final words differed: asked again
    assert asked == 3


def test_daemon_turn_through_the_classifier():
    async def check(daemon):
        async with fake_lm_studio([]):
            conv = daemon.conversation
            conv.begin(conv.typed("make your voice a touch quicker", "ui"), "ui", "typed")
            await conv.turn
            first = conv.history[-1]
            conv.begin(conv.typed("why did you do that", "ui"), "ui", "typed")
            await conv.turn
            why = conv.last_reply
            conv.begin(conv.typed("that was wrong", "ui"), "ui", "typed")
            await conv.turn
            return first, why, conv.last_reply

    first, why, wrong = run_daemon(check)
    assert first["tier"] == "classifier" and first["actions"][0]["status"] == "done"
    assert config.get("voice.speed") == 1.2
    assert "local model recognised it" in why
    assert "local model got that wrong" in wrong and learned.blocked("make your voice a touch quicker")


def test_calls_narrower_than_the_request_are_refused():
    minimize = [{"tool": "window", "args": {"op": "minimize"}}]
    assert classifier.to_actions(minimize, "minimize everything") is None  # one window != everything
    shot = [{"tool": "screen", "args": {"op": "screenshot"}}]
    assert classifier.to_actions(shot, "show me the desktop") is None  # not about the screen
    assert classifier.to_actions(shot, "grab a screenshot")[0].kind == "screenshot.take"


@pytest.mark.parametrize("call", [
    {"tool": "window", "args": {"op": "move_to_workspace", "workspace": "left"}},  # not a workspace
    {"tool": "workspace", "args": {"number": "all"}},
    {"tool": "window", "args": {"op": "minimize", "all": True}},  # every window of every app: no such tool
])
def test_claude_tool_checks_refuse_vague_targets(call, monkeypatch):
    focused = hyprland.Window("0x1", "foot", "shell", "1", False, 0, False, 0)
    monkeypatch.setattr(hyprland, "active", lambda: focused)
    with pytest.raises(ValueError):
        classifier.to_actions([call])


def test_the_backup_brain_never_loads_the_model_either():
    async def scenario():
        seen = []
        async with fake_lm_studio(seen, loaded=False):
            with pytest.raises(chat_api.ProviderError, match="isn't loaded"):
                async for _ in chat_api.ChatAgent("local").ask("hello", "", None):
                    pass
        return seen

    assert asyncio.run(scenario()) == []  # not even asked: LM Studio would have loaded it (~13 s)
