"""Claude Desktop (v1.34 part 4, D191): reading its open chat and sending a prompt, with a fake window, fake OCR
words and a recording keyboard and mouse. Nothing here touches your desktop or your Claude account.
"""

import pytest

from jarvis.actions import agents, policy, registry, share  # noqa: F401  (importing registers the kinds)
from jarvis.brain.claude import tools as claude_tools
from jarvis.brain.fastpath import agent_rules
from jarvis.hands import claude_desktop, hyprland, keymouse, screen

CLAUDE = hyprland.Window("0xc", claude_desktop.CLASS, "Claude", "1", False, 0, False, 1, (0, 0, 1000, 800))
EDITOR = hyprland.Window("0xe", "code", "main.py", "2", False, 0, False, 0, (0, 0, 1000, 800))


def word(text: str, x: float, y: float, line: int) -> screen.Word:
    """One OCR word on its own line number (block 1, paragraph 1)."""
    return screen.Word(text, 95, x, y, len(text) * 8, 16, (1, 1, line))


def phrase(text: str, x: float, y: float, line: int) -> list[screen.Word]:
    """Several words side by side on one line."""
    out, left = [], x
    for part in text.split():
        out.append(word(part, left, y, line))
        left += len(part) * 8 + 6
    return out


# the window as Tesseract sees it: the sidebar on the left, the chat, the empty box and the disclaimer below
WINDOW_WORDS = [
    *phrase("New chat", 10, 40, 1), *phrase("Recents", 10, 80, 2), *phrase("Old trip plans", 10, 110, 3),
    *phrase("Explain recursion simply", 300, 100, 4),
    *phrase("Recursion is when a function calls itself.", 300, 160, 5),
    *phrase("Each call works on a smaller piece.", 300, 190, 6),
    *phrase("Reply to Claude...", 320, 700, 7),
    *phrase("Claude can make mistakes.", 400, 770, 8),
]


@pytest.fixture
def desk(monkeypatch):
    """Claude Desktop on workspace 1, the editor in front; records focus changes, clicks, typing and keys."""
    state = {"front": EDITOR, "did": [], "words": list(WINDOW_WORDS), "windows": [CLAUDE, EDITOR]}

    def focus(window):
        state["did"].append(f"focus {window.app}")
        state["front"] = window

    monkeypatch.setattr(hyprland, "windows", lambda hidden=False: state["windows"])
    monkeypatch.setattr(hyprland, "active", lambda: state["front"])
    monkeypatch.setattr(hyprland, "focus", focus)
    monkeypatch.setattr(screen, "read_window", lambda paragraphs=False: (state["words"], state["front"].title))
    monkeypatch.setattr(keymouse, "click", lambda x=None, y=None, **k: state["did"].append(f"click {x},{y}"))
    monkeypatch.setattr(keymouse, "type_text", lambda text: state["did"].append(f"type {text}"))
    monkeypatch.setattr(keymouse, "press_keys", lambda combo: state["did"].append(f"key {combo}"))
    monkeypatch.setattr(claude_desktop, "TYPE_SETTLE_S", 0)
    # no share is running (set through monkeypatch, so the shared state is put back exactly after the test)
    monkeypatch.setitem(share.STATE, "sharing", None)
    monkeypatch.setitem(share.STATE, "starting", False)
    return state


# ---------- hands ----------

def test_reading_gives_the_chat_without_sidebar_box_or_disclaimer_and_gives_your_window_back(desk):
    text = claude_desktop.read()
    assert text.splitlines() == ["Explain recursion simply", "Recursion is when a function calls itself.",
                                 "Each call works on a smaller piece."]
    assert desk["did"] == ["focus " + claude_desktop.CLASS, "focus code"]  # up for the picture, then yours back
    assert desk["front"] is EDITOR


def test_asking_clicks_the_empty_box_pastes_and_sends_and_stays_in_front(desk):
    assert claude_desktop.ask("  Summarise this  ") == "Sent to Claude Desktop."
    click, typed, key = desk["did"][1:]
    x, y = map(int, click.removeprefix("click ").split(","))
    box = [w for w in WINDOW_WORDS if w.line[2] == 7]  # "Reply to Claude...": the click lands on those words
    assert box[0].x <= x <= box[-1].x + box[-1].w and abs(y - box[0].centre[1]) <= 2
    assert (typed, key) == ("type Summarise this", "key enter")
    assert desk["front"] is CLAUDE  # you can watch the answer come


def test_a_draft_in_the_box_is_never_added_to(desk):
    desk["words"] = [w for w in WINDOW_WORDS if w.line[2] != 7] + phrase("my half written draft", 320, 700, 7)
    with pytest.raises(LookupError, match="message box"):
        claude_desktop.ask("hello")
    assert not any(step.startswith(("click", "type", "key")) for step in desk["did"])


def test_nothing_is_typed_when_another_window_takes_the_front(desk, monkeypatch):
    monkeypatch.setattr(keymouse, "click", lambda x=None, y=None, **k: desk.update(front=EDITOR))
    with pytest.raises(RuntimeError, match="left the front"):
        claude_desktop.ask("hello")
    assert not any(step.startswith(("type", "key")) for step in desk["did"])


def test_a_closed_app_says_so(desk):
    desk["windows"] = [EDITOR]
    with pytest.raises(LookupError, match="isn't open"):
        claude_desktop.read()


# ---------- actions and safety ----------

def test_the_actions_check_before_any_read_back_and_never_come_up_during_a_share(desk):
    spec = registry.get("claudedesktop.prompt")
    assert "claudedesktop.prompt" in policy.READ_BACK  # read back at task, shown 3 s at free (D182 rule)
    spec.check({"text": "hi"})  # open, no share: fine
    share.STATE["sharing"] = True
    with pytest.raises(PermissionError, match="sharing your screen"):
        spec.check({"text": "hi"})
    share.STATE["sharing"] = None
    # a share you started yourself in a call counts too (Chrome's "… is sharing your screen." bar)
    bar = hyprland.Window("0xb", "", "meet.google.com is sharing your screen.", "special:special", True, 0, False, 5,
                          (0, 0, 500, 60))
    desk["windows"] = [CLAUDE, EDITOR, bar]
    with pytest.raises(PermissionError, match="sharing your screen"):
        spec.check({"text": "hi"})
    desk["windows"] = [EDITOR]
    with pytest.raises(LookupError, match="isn't open"):
        registry.get("claudedesktop.read").check({})


def test_the_read_action_names_the_app(desk):
    said = registry.get("claudedesktop.read").run({})
    assert said.startswith("Claude Desktop shows: Explain recursion simply")


# ---------- the words that reach it ----------

@pytest.mark.parametrize("text, expected", [
    ("what's in claude desktop", ("claudedesktop.read", {})),
    ("what did the claude app say", ("claudedesktop.read", {})),
    ("read claude desktop", ("claudedesktop.read", {})),
    ("ask claude desktop to explain recursion", ("claudedesktop.prompt", {"text": "explain recursion"})),
    ("type hello world into claude desktop", ("claudedesktop.prompt", {"text": "hello world"})),
    ("tell claude code to use blue", ("agent.prompt", {"agent": "claude code", "text": "use blue"})),  # unchanged
    ("what did claude say", None),  # plain "Claude" is left to the brain: it may mean many things
])
def test_the_instant_rules(text, expected):
    assert agent_rules.match(text, text) == expected


def test_claude_reaches_it_through_the_coding_agent_tool():
    assert claude_tools._coding_agent({"op": "prompt", "agent": "Claude Desktop", "text": "hi"}) == \
        ("claudedesktop.prompt", {"text": "hi"})
    assert claude_tools._coding_agent({"op": "read", "agent": "claude desktop"}) == ("claudedesktop.read", {})
    with pytest.raises(ValueError):
        claude_tools._coding_agent({"op": "start", "agent": "claude desktop"})
    assert claude_tools._coding_agent({"op": "read", "agent": "codex"}) == ("agent.read", {"agent": "codex"})
