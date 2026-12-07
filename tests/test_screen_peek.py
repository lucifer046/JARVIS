"""Screen peek (v1.32, D177): "what's happening on workspace 2" in words, "send me a screenshot of it" to the phone.

The switch-and-back in hands/screen.peek with a fake Hyprland and a fake grim; the rules (English and Hinglish) and
their order against the workspace rules; the service's two answers (words / picture) with a fake look and a fake
phone; the phone listener sending a picture to one phone only. No real screen, model or phone.
"""

import asyncio
from types import SimpleNamespace

import pytest

from jarvis.actions import share
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.brain.fastpath import rules
from jarvis.core import config
from jarvis.hands import hyprland, screen, tools
from jarvis.hands.hyprland import Window
from jarvis.services import screen_agent, screen_peek
from tests.test_conversation import quiet_conversation

MONITOR = {"name": "eDP-2", "x": 0, "y": 0, "width": 2560, "height": 1600, "scale": 2.0, "focused": True}


@pytest.fixture
def desk(monkeypatch):
    """A fake desktop: workspace 1 on screen (VS Code), workspace 2 hidden (Chrome), Spotify minimized. Records
    every switch, focus, slide change and grim call in desk["did"]."""
    state = {"here": "1", "locked": False, "fail_grim": False, "did": []}
    wins = [Window("0x1", "code", "listen.py - Jarvis", "1", False, 0, False, 0, (0, 0, 1280, 800)),
            Window("0x2", "google-chrome", "YouTube - Google Chrome", "2", False, 0, False, 1, (0, 0, 1280, 800)),
            Window("0x3", "spotify", "Spotify", "special:minimized", False, 0, False, 2, (0, 0, 800, 600))]

    def ask(what):
        if what == "monitors":
            return [{**MONITOR, "activeWorkspace": {"name": state["here"]}}]
        if what == "clients":  # D188: the screensaver check before a picture; no screensaver is up
            return []
        raise AssertionError(what)

    def go(name):
        state["did"].append(f"go {name}")
        state["here"] = name

    def grim(args, timeout):
        state["did"].append(f"grim on {state['here']}")
        if state["fail_grim"]:
            raise RuntimeError("grim broke")
        with open(args[-1], "wb") as out:
            out.write(b"\xff\xd8 fake jpeg")
        return ""

    monkeypatch.setattr(hyprland, "ask", ask)
    monkeypatch.setattr(hyprland, "locked", lambda: state["locked"])
    monkeypatch.setattr(hyprland, "windows", lambda hidden=False: [w for w in wins if hidden or
                                                                  not w.workspace.startswith("special:")])
    monkeypatch.setattr(hyprland, "active", lambda: wins[0] if state["here"] == "1" else wins[1])
    monkeypatch.setattr(hyprland, "go_to_workspace", go)
    monkeypatch.setattr(hyprland, "focus", lambda w: state["did"].append(f"focus {w.address}"))
    monkeypatch.setattr(hyprland, "workspace_slide", lambda: {"enabled": True, "speed": 5.0})
    monkeypatch.setattr(hyprland, "set_workspace_slide",
                        lambda saved, on: state["did"].append("slide on" if on else "slide off"))
    monkeypatch.setattr(tools, "read", grim)
    monkeypatch.setattr(screen, "FRAME_WAIT_S", 0)
    share.STATE.update(sharing=None, starting=False)
    state["windows"] = wins
    return state


# ---------- hands: the switch and back ----------

def test_a_hidden_workspace_is_switched_to_and_straight_back(desk):
    found = screen.peek(workspace="2")
    assert found.image.startswith(b"\xff\xd8") and found.caption == "workspace 2" and found.switched
    assert desk["did"] == ["slide off", "go 2", "grim on 2", "go 1", "focus 0x1", "slide on"]
    assert found.titles == ["google-chrome: YouTube - Google Chrome"]


def test_a_failure_in_between_still_switches_back_and_restores_the_slide(desk):
    desk["fail_grim"] = True
    with pytest.raises(RuntimeError):
        screen.peek(workspace="2")
    assert desk["did"][-3:] == ["go 1", "focus 0x1", "slide on"] and desk["here"] == "1"


def test_the_workspace_on_screen_is_taken_without_switching(desk):
    found = screen.peek(workspace="1")
    assert desk["did"] == ["grim on 1"] and not found.switched
    assert screen.peek().caption == "your screen"


def test_a_locked_pc_a_minimized_window_and_a_share_are_refused(desk):
    desk["locked"] = True
    with pytest.raises(PermissionError, match="locked"):
        screen.peek(workspace="2")
    desk["locked"] = False
    with pytest.raises(PermissionError, match="minimized"):
        screen.peek(app="spotify")
    with pytest.raises(PermissionError, match="sharing"):
        screen.peek(workspace="2", sharing=True)
    assert screen.peek(workspace="1", sharing=True).image  # the shown workspace needs no switch: allowed
    assert "go 2" not in desk["did"]


def test_one_window_is_cropped_and_an_empty_workspace_is_said(desk):
    found = screen.peek(app="chrome")
    assert found.caption == "Chrome" and found.switched and "grim on 2" in desk["did"]
    empty = screen.peek(workspace="7")
    assert empty.image == b"" and empty.caption == "workspace 7"


def test_the_same_app_on_two_workspaces_asks_which(desk):
    desk["windows"].append(Window("0x4", "google-chrome", "Docs", "3", False, 0, False, 3, (0, 0, 10, 10)))
    with pytest.raises(LookupError, match="workspaces 2 and 3"):
        screen.peek(app="chrome")


# ---------- rules ----------

@pytest.mark.parametrize("text, args", [
    ("what's happening on workspace 2", {"workspace": "2"}),
    ("what is going on on my second workspace", {"workspace": "2"}),
    ("what's happening on my screen", {}),
    ("can you tell me what's happening on my screen", {}),  # F345: a polite start is the same question
    ("send me a screenshot of workspace 2", {"workspace": "2", "send": True}),
    ("screenshot of the first workspace", {"workspace": "1", "send": True}),
    ("show me workspace two", {"workspace": "2", "send": True}),
    ("send me a screenshot", {"send": True}),
    ("send me my screen", {"send": True}),
    ("screenshot of the chrome window", {"app": "chrome", "send": True}),
    ("workspace 2 ka screenshot bhejo", {"workspace": "2", "send": True}),
    ("dusre workspace pe kya chal raha hai", {"workspace": "2"}),
    # F169 (11-25 17:10): a screenshot inside a longer sentence; "what's happening" / "tell me" also describes it
    ("give me the screenshot of my screen what's happening there i want to see", {"send": True, "tell": True}),
    ("what is on my screen or what i am doing on my screen just give me the screenshot and tell me",
     {"send": True, "tell": True}),
    ("can you show me a screenshot of workspace 3 please", {"workspace": "3", "send": True}),
])
def test_peek_rules_in_english_and_hinglish(text, args):
    decision = orchestrator.decide(text)
    assert (decision.action, decision.args) == ("screen.peek", args)


def test_the_workspace_and_screenshot_rules_are_unchanged():
    assert rules.match("go to workspace 2") == ("workspace.go", {"number": "2"})
    assert rules.match("show workspace 2") == ("workspace.go", {"number": "2"})
    assert rules.match("take a screenshot") == ("screenshot.take", {"what": "screen"})
    assert rules.match("take a screenshot of the window") == ("screenshot.take", {"what": "window"})
    assert rules.match("what's on my screen") == ("screen.describe", {})
    assert rules.match("what's happening in the news") is None  # not a window: the brain answers
    assert rules.match("give me a screenshot and paste it in slack") is None  # more than a peek: Claude does it
    assert rules.match("show me a picture of a cat") is None


# ---------- the service: send ----------

def phone(monkeypatch, connected=("abc",), online=True):
    """A fake phone listener; returns the pictures it was given."""
    sent = []

    def send(device, caption, jpeg):
        sent.append((device, caption, jpeg))
        return online

    monkeypatch.setitem(screen_peek.PHONE, "send", send)
    monkeypatch.setitem(screen_peek.PHONE, "connected", lambda: set(connected))
    return sent


def test_a_screenshot_goes_to_the_phone_that_asked_and_is_never_saved(desk, monkeypatch):
    sent = phone(monkeypatch, connected=("abc", "xyz"))
    outcome = asyncio.run(screen_peek.run(quiet_conversation(), {"workspace": "2", "send": True}, "remote:xyz"))
    assert outcome.status == "done" and outcome.message == "Here's workspace 2."
    assert [(d, c) for d, c, _ in sent] == [("xyz", "Workspace 2")] and not screen_peek.screen_actions.PEEKS


def test_asked_at_the_pc_it_goes_to_the_only_phone_connected(desk, monkeypatch):
    sent = phone(monkeypatch, connected=("abc",))
    asyncio.run(screen_peek.run(quiet_conversation(), {"send": True}, "voice"))
    assert sent[0][0] == "abc" and sent[0][1] == "Your screen"
    sent = phone(monkeypatch, connected=("abc", "xyz"))
    outcome = asyncio.run(screen_peek.run(quiet_conversation(), {"send": True}, "voice"))
    assert outcome.status == "failed" and "phone" in outcome.message and sent == []


def test_a_phone_that_went_offline_is_told(desk, monkeypatch):
    phone(monkeypatch, online=False)
    outcome = asyncio.run(screen_peek.run(quiet_conversation(), {"send": True}, "remote:abc"))
    assert outcome.status == "failed" and "offline" in outcome.message


def test_a_private_window_is_still_sent_to_the_phone(desk, monkeypatch):
    """The owner's answer §11.2: only the owner's phone gets it."""
    desk["windows"][1].title = "Bitwarden - Google Chrome"
    sent = phone(monkeypatch)
    outcome = asyncio.run(screen_peek.run(quiet_conversation(), {"workspace": "2", "send": True}, "remote:abc"))
    assert outcome.status == "done" and len(sent) == 1


def test_a_screenshot_never_asks_at_any_level(desk, monkeypatch):
    phone(monkeypatch)
    for level in ("ask", "task", "free"):
        config.set_value("safety.level", level)
        outcome = asyncio.run(screen_peek.run(quiet_conversation(), {"workspace": "2", "send": True}, "remote:abc"))
        assert outcome.status == "done", level


def test_take_a_screenshot_said_on_the_phone_is_sent_not_saved(monkeypatch):
    got = []

    async def run(conv, given, origin, asker=""):
        got.append((given, origin))
        return screen_peek.Outcome("done", "Here's your screen.")

    monkeypatch.setattr(screen_peek, "run", run)
    conv = quiet_conversation()
    asyncio.run(conv._act_rule(orchestrator.decide("take a screenshot"), "remote:abc"))
    assert got == [({"send": True}, "remote:abc")] and conv.said_text == ["Here's your screen."]


# ---------- the service: look ----------

def looks(monkeypatch, answer="VS Code shows listen.py.", error=None):
    """A fake look; returns the texts it was asked."""
    asked = []

    class Seeing:
        async def close(self):
            pass

    async def look(seeing, text, image, media, hard=False, timeout=40):
        asked.append((text, media))
        if error:
            raise error
        return answer

    monkeypatch.setattr(screen_peek.orchestrator, "vision", lambda system: Seeing())
    monkeypatch.setattr(screen_peek.orchestrator, "look", look)
    config.set_value("privacy.screen_to_cloud", "always")
    return asked


def test_whats_happening_at_the_pc_is_answered_in_words_and_nothing_is_sent(desk, monkeypatch):
    sent, asked = phone(monkeypatch), looks(monkeypatch)
    outcome = asyncio.run(screen_peek.run(quiet_conversation(), {"workspace": "2"}, "voice"))
    assert outcome.message == "VS Code shows listen.py." and outcome.kind == "screen.describe"
    assert sent == [] and asked[0][1] == "image/png" and "workspace 2" in asked[0][0]


def test_whats_happening_asked_on_the_phone_sends_the_picture_and_tells(desk, monkeypatch):
    """F345: the phone got the words but not the screen it asked about. Asked there, the picture goes to that phone
    and the same picture is described."""
    sent, asked = phone(monkeypatch), looks(monkeypatch)
    outcome = asyncio.run(screen_peek.run(quiet_conversation(), {"workspace": "2"}, "remote:abc"))
    assert outcome.message == "Here's workspace 2. VS Code shows listen.py."
    assert len(sent) == 1 and sent[0][0] == "abc" and asked[0][1] == "image/jpeg"


def test_claude_reading_the_screen_for_a_phone_sends_it_the_picture_once(desk, monkeypatch):
    """F345: "can you tell me what's happening on my screen" went to Claude, which read the screen's text; the phone
    now gets the picture too, once a turn, and a turn at the PC sends nothing."""
    from jarvis.services import brain_turn

    sent = phone(monkeypatch, connected=("abc", "xyz"))
    conv = quiet_conversation()
    conv.current = {"origin": "remote:xyz"}
    asyncio.run(brain_turn._picture_to_phone(conv))
    asyncio.run(brain_turn._picture_to_phone(conv))  # a second read in the same turn
    conv.current = {"origin": "voice"}
    asyncio.run(brain_turn._picture_to_phone(conv))
    assert [d for d, _c, _j in sent] == ["xyz"]


def test_a_private_window_or_never_is_answered_from_the_titles_only(desk, monkeypatch):
    asked = looks(monkeypatch)
    desk["windows"][1].title = "Bitwarden"
    outcome = asyncio.run(screen_peek.run(quiet_conversation(), {"workspace": "2"}, "voice"))
    assert "Bitwarden" in outcome.message and "private" in outcome.message and asked == []
    desk["windows"][1].title = "YouTube"
    config.set_value("privacy.screen_to_cloud", "never")
    outcome = asyncio.run(screen_peek.run(quiet_conversation(), {"workspace": "2"}, "voice"))
    assert "YouTube" in outcome.message and asked == []


def test_no_brain_answers_from_the_titles(desk, monkeypatch):
    looks(monkeypatch, error=orchestrator.BrainError("Claude is down"))
    outcome = asyncio.run(screen_peek.run(quiet_conversation(), {"workspace": "2"}, "voice"))
    assert "YouTube" in outcome.message and "couldn't look" in outcome.message


def test_at_ask_the_first_look_after_a_start_asks_once(desk, monkeypatch):
    looks(monkeypatch)
    config.set_value("privacy.screen_to_cloud", "ask")
    screen_agent.ALLOWED["yes"] = False

    async def scenario():
        conv = quiet_conversation()
        first = await screen_peek.run(conv, {"workspace": "2"}, "voice")
        await conv.gate.answer(first.token, True, "voice")
        return first, conv.said_text

    try:
        first, said = asyncio.run(scenario())
    finally:
        screen_agent.ALLOWED["yes"] = False
    assert first.status == "asked" and said == ["VS Code shows listen.py."]


def test_claudes_peek_from_a_phone_turn_goes_back_to_that_phone(desk, monkeypatch):
    sent = phone(monkeypatch, connected=("abc", "xyz"))
    conv = quiet_conversation()
    conv.current = {"origin": "remote:xyz"}
    text, failed = asyncio.run(screen_peek.tool(conv, {"op": "peek", "workspace": "2", "send": True}))
    assert not failed and sent[0][0] == "xyz"


# ---------- the phone listener ----------

def test_a_picture_goes_only_to_that_phones_link():
    from jarvis.ipc.phone import Link, PhoneServer

    server = PhoneServer({}, None, lambda: {}, None)
    mine, other = (Link(SimpleNamespace(id=name), SimpleNamespace(closed=False)) for name in ("abc", "xyz"))
    server.links = {mine, other}
    assert server.send_picture("abc", "Workspace 2", b"jpeg") is True
    assert mine.out.qsize() == 1 and other.out.qsize() == 0 and '"event": "picture"' in mine.out.get_nowait()
    assert server.send_picture("gone", "x", b"jpeg") is False


def test_the_action_is_a_read_and_keeps_the_picture_out_of_the_audit(desk):
    from jarvis.actions import registry

    assert registry.get("screen.peek").risk == "read"

    async def scenario():
        conv = quiet_conversation()
        return await conv.gate.submit(Action("screen.peek", {"workspace": "2", "ticket": "t1"}, "voice"))

    outcome = asyncio.run(scenario())
    found = screen_peek.screen_actions.PEEKS.pop("t1")
    assert outcome.status == "done" and "KB" in outcome.message and found.image


# ---------- F169: send and tell, one picture ----------

def test_send_and_tell_sends_one_picture_and_describes_it(desk, monkeypatch):
    """"Give me the screenshot and tell me what's happening": the picture goes to the phone, and the same picture
    (one switch, one grab) is described in words."""
    sent, asked = phone(monkeypatch), looks(monkeypatch)
    outcome = asyncio.run(screen_peek.run(quiet_conversation(), {"workspace": "2", "send": True, "tell": True},
                                          "remote:abc"))
    assert outcome.status == "done" and outcome.message == "Here's workspace 2. VS Code shows listen.py."
    assert outcome.kind == "screen.describe" and len(sent) == 1 and asked[0][1] == "image/jpeg"
    assert [d for d in desk["did"] if d.startswith("grim")] == ["grim on 2"]


def test_send_and_tell_at_ask_sends_first_then_asks(desk, monkeypatch):
    sent, _ = phone(monkeypatch), looks(monkeypatch)
    config.set_value("privacy.screen_to_cloud", "ask")
    screen_agent.ALLOWED["yes"] = False

    async def scenario():
        conv = quiet_conversation()
        first = await screen_peek.run(conv, {"send": True, "tell": True}, "remote:abc")
        await conv.gate.answer(first.token, True, "voice")  # a phone's yes needs its fingerprint; the PC's does not
        return first, conv.said_text

    try:
        first, said = asyncio.run(scenario())
    finally:
        screen_agent.ALLOWED["yes"] = False
    assert len(sent) == 1 and first.status == "asked" and first.message.startswith("Here's your screen.")
    assert said == ["VS Code shows listen.py."]


def test_a_private_window_is_sent_but_described_from_the_titles(desk, monkeypatch):
    desk["windows"][1].title = "Bitwarden"
    sent, asked = phone(monkeypatch), looks(monkeypatch)
    outcome = asyncio.run(screen_peek.run(quiet_conversation(), {"workspace": "2", "send": True, "tell": True},
                                          "remote:abc"))
    assert len(sent) == 1 and asked == [] and "private" in outcome.message


# ---------- F170: a phone's words are never taken as Jarvis's echo ----------

def test_a_phone_answer_is_not_dropped_as_echo(monkeypatch):
    """11-25 17:11: "Yes, and with a screenshot." from the phone was dropped as Jarvis's own voice, because the
    PC's hands-free echo check (its own mic) also judged the phone's words."""
    import time as clock

    from jarvis.stt.listen import Heard

    async def scenario(origin):
        conv = quiet_conversation()
        conv.handsfree.on = True
        conv.said.append((clock.monotonic(), "Do you want a screenshot with it, and what is on the screen? Yes"))
        got = []

        async def respond(text, origin, **kwargs):
            got.append(text)

        async def stop():
            return Heard(text="Yes, and with a screenshot.", engine="cloud", confidence=0.9)

        monkeypatch.setattr(conv, "respond", respond)
        monkeypatch.setattr(conv.listener, "stop", stop)
        await conv._voice_turn(origin)
        return got

    assert asyncio.run(scenario("remote:abc")) == ["Yes, and with a screenshot."]
    assert asyncio.run(scenario("voice")) == []  # the PC's own mic still drops its echo
