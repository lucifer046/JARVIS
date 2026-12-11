"""F210-F214 (owner and log, 2026-11-28): a coding agent's question said with its choices and answered through
Jarvis, a new job's window on its workspace, "an empty workspace", and prompts that point back at something said
before. D195: the question and its choices come from Claude Code's own files (its transcript's waiting tool call, or
its fixed trust prompt), never from a screen, and the answer is pressed in the agent's own terminal window.

The agents, their windows and the keyboard are fakes (fake_agents.py; the `fake` and `projects` fixtures): nothing
here touches your sessions or windows.
"""

import pytest

from jarvis.actions import agent_jobs, agents, registry
from jarvis.brain.fastpath import rules
from jarvis.hands import claude_sessions, coding_agents, hyprland
from tests.fake_agents import _says, _session

COLOURS = {"questions": [{"question": "Which colour do you like?", "header": "Colour", "multiSelect": False,
                          "options": [{"label": "Red", "description": "A warm, bold colour"},
                                      {"label": "Green", "description": "A calm colour"},
                                      {"label": "Blue", "description": "A cool colour"}]}]}


def _waiting(fake, tool="AskUserQuestion", given=None, pid=103):
    """A Claude Code session in ~/blog waiting for you on this tool call (its status file says "waiting")."""
    rows = [_says("user", "pick a colour"),
            _says("assistant", {"type": "tool_use", "id": "t1", "name": tool, "input": given or COLOURS})]
    _session(fake.home, pid, status="waiting", folder="/home/me/blog", session=f"s{pid}", rows=rows)
    fake.alive.add(pid)


@pytest.fixture
def projects(tmp_path):
    """A project root with Documents/Jarvis (as in test_agent_jobs.py)."""
    from jarvis.core import config
    (tmp_path / "Documents/Jarvis").mkdir(parents=True)
    config.set_value("agents.roots", [str(tmp_path / "Documents")])
    return tmp_path


@pytest.fixture(autouse=True)
def _nothing_asked():
    """No agent question is pending at the start or end of a test."""
    agents.STATE["asked"] = ("", 0.0)
    yield
    agents.STATE["asked"] = ("", 0.0)


# ---------- F212: reading the question and its choices ----------

def test_the_question_and_choices_come_from_claude_codes_own_files(fake):
    """The trust prompt is fixed and has no numbers; a question's options and a permission's choices are numbered."""
    trust = coding_agents.Agent("", "claude", "blocked", "/x", pid=300, waiting_for="trust")
    assert claude_sessions.question(trust) == ("Is this a project you created or one you trust?",
                                               ["No, exit", "Yes, I trust this folder"], False)
    _waiting(fake)
    agent = next(a for a in agents.live() if a.pid == 103)
    assert claude_sessions.question(agent) == ("Which colour do you like?", ["Red", "Green", "Blue"], True)
    _waiting(fake, "Bash", {"command": "rm -rf build"}, pid=104)
    asked, choices, numbered = claude_sessions.question(next(a for a in agents.live() if a.pid == 104))
    assert asked == "Do you want to proceed?" and choices[0] == "Yes" and len(choices) == 3 and numbered
    _waiting(fake, "ExitPlanMode", {"plan": "…"}, pid=105)
    assert claude_sessions.question(next(a for a in agents.live() if a.pid == 105)) == ("", [], False)  # its window
    assert claude_sessions.question(next(a for a in agents.live() if a.pid == 101)) == ("", [], False)  # not waiting


def test_a_waiting_agent_is_reported_with_its_choices(fake):
    """F212 (owner, 2026-11-28): "it can ask me the options directly". Jarvis says the question and numbers the
    choices, and remembers it asked, so the next words answer it."""
    _waiting(fake)
    said = registry.get("agent.read").run({"hint": "blog"})
    assert said == ("Claude Code in blog is waiting for you. Which colour do you like? 1: Red. 2: Green. 3: Blue. "
                    "Which one?")
    assert agents.asked() == "pid:103"


# ---------- F212: answering it ----------

@pytest.mark.parametrize("said, picked", [("3", 2), ("option three", 2), ("the third one", 2), ("blue", 2),
                                          ("pick the last one", 4), ("Green", 1)])
def test_the_owners_words_pick_one_choice(said, picked):
    choices = ["Red", "Green", "Blue", "Type something.", "Chat about this"]
    assert agents.choice_of(said, choices) == picked


def test_a_choice_that_fits_several_or_none_is_asked_about_never_guessed():
    choices = ["Yes", "Yes, and don't ask again", "No, and tell Claude what to do differently (esc)"]
    assert agents.choice_of("yes", choices) == 0  # the exact one
    with pytest.raises(LookupError, match="Which one"):
        agents.choice_of("purple", choices)
    with pytest.raises(LookupError, match="only 3 choices"):
        agents.choice_of("option 7", choices)


def test_an_answer_is_pressed_in_the_agents_own_window(fake, projects):
    """F212, D195: numbered choices by their number key; the trust prompt has no numbers, so its cursor goes down
    from "No" with the arrow key and Enter confirms, as a person does it."""
    _waiting(fake)
    registry.get("agent.read").run({"hint": "blog"})
    registry.get("agent.answer").check({"choice": "blue"})
    assert registry.get("agent.answer").describe({"choice": "blue"}) == 'pick "Blue" for Claude Code in blog'
    assert registry.get("agent.answer").run({"choice": "blue"}) == "Picked Blue for Claude Code in blog."
    assert fake.typed == [(103, "3")]
    assert agents.asked() == ""  # answered: the next words are not for it
    fake.trusted, fake.trust_on_enter = False, False  # D196's own yes didn't take: you answer
    registry.get("agent.start").run({"project": "jarvis"})
    fake.typed = []
    assert registry.get("agent.answer").run({"choice": "yes"}) == \
        "Picked Yes, I trust this folder for Claude Code in Jarvis."
    assert fake.typed == [(300, "Down"), (300, "Return")]


def test_an_agent_that_isnt_waiting_is_never_sent_keys(fake):
    with pytest.raises(LookupError, match="isn't waiting"):
        registry.get("agent.answer").check({"agent": "claude code", "choice": "1"})
    assert fake.typed == []


def test_an_answer_is_shown_first_like_a_prompt():
    """F212: the choice may be "Yes, I trust this folder": shown for 3 s at "free" (Stop cancels), asked otherwise."""
    from jarvis.actions import policy
    from jarvis.actions.registry import Action
    spec = registry.get("agent.answer")
    decide = {level: policy.classify(Action("agent.answer", {"choice": "1"}, "remote:p1"), spec, level).decision
              for level in policy.LEVELS}
    assert decide == {"ask": "CONFIRM", "task": "CONFIRM", "free": "COUNTDOWN"}


def test_option_two_is_an_instant_answer_only_after_a_question_was_said(fake):
    assert rules.match("option 2") is None or rules.match("option 2")[0] != "agent.answer"
    _waiting(fake)
    registry.get("agent.read").run({"hint": "blog"})
    assert rules.match("option 2") == ("agent.answer", {"choice": "2"})
    assert rules.match("pick the second one") == ("agent.answer", {"choice": "second"})


def test_other_words_answering_the_question_go_to_the_coding_desk(fake, projects):
    """F212: "yes, trust it" has no agent word; it goes to the coding desk while an agent's question is pending."""
    from jarvis.brain import orchestrator
    assert orchestrator._to_desk("yes trust it") is False
    fake.trusted, fake.trust_on_enter = False, False
    registry.get("agent.start").run({"project": "jarvis"})
    assert orchestrator._to_desk("yes trust it") is True


# ---------- F211 / F210: where a new job's window goes ----------

def test_a_new_jobs_window_goes_to_its_workspace_with_its_trust_question(fake, projects):
    """F211 (log 2026-11-28 10:09): "switch to workspace 2 and open agent …" left the agent on the current workspace
    when it asked "trust this folder?" first. D195: the question is inside the agent's own window, which moves."""
    fake.trusted, fake.trust_on_enter = False, False
    said = registry.get("agent.start").run({"project": "jarvis", "task": "check the logs", "workspace": "2"})
    assert fake.moved == ["2"]
    assert said == ("Claude Code in Jarvis on workspace 2 is asking you: Is this a project you created or one you "
                    "trust? 1: No, exit. 2: Yes, I trust this folder. Which one? Your task goes in right after you "
                    "answer.")
    assert agents.asked() == "pid:300"


def test_an_empty_workspace_is_the_lowest_one_with_no_windows(projects, monkeypatch):
    """F210 (log 2026-11-28 02:14): "open any agent in any of the empty workspace" had no number, so the start had
    no workspace at all."""
    monkeypatch.setattr(hyprland, "empty_workspace", lambda: "3")
    for said in ("in any of the empty workspace", "on an empty workspace", "in a free workspace"):
        assert agent_jobs.placed({"project": said}) == {"project": "", "workspace": "empty"}
    assert agent_jobs._workspace({"workspace": "empty"}) == "3"
    assert "on workspace 3" in registry.get("agent.start").describe({"workspace": "empty"})
    assert rules.match("open claude code in an empty workspace") == (
        "agent.start", {"agent": "claude code", "workspace": "empty"})


# ---------- F213: a prompt that points back ----------

@pytest.mark.parametrize("said", ["ask the agent to check this issue", "tell claude code to look into these problems",
                                  "ask the agent to check this one too"])
def test_a_prompt_that_only_points_back_goes_to_the_coding_desk(said):
    """F213 (log 2026-11-28 10:14): "ask the agent to check this issue" sent just "check this issue"; the agent
    never saw the issue the owner had described just before."""
    assert rules.match(said) is None


def test_a_prompt_with_its_own_words_is_still_instant():
    assert rules.match("tell claude code to fix this issue in the header") == (
        "agent.prompt", {"agent": "claude code", "text": "fix this issue in the header"})


# ---------- F377-F380 (log 2026-12-11 17:08-17:10: "install the Ubuntu ISO into the VM") ----------

@pytest.mark.parametrize("said", [
    "open Claude code and ask Claude code to do this what I asked you basically setting up the debian vm",
    "ask Claude code to do this and open Claude code in some empty window",
    "tell claude code to do what I told you",
    "ask codex to finish my last request"])
def test_a_prompt_that_points_back_or_holds_a_second_request_goes_to_the_coding_desk(said):
    """F377: "do this, what I asked you" was sent as those words alone, and Claude Code said it didn't have the
    earlier conversation. F378: "… and open Claude Code in some empty window" was typed in as part of the prompt
    (and failed: none was running). Both go to the coding desk, which knows Jarvis's last answers (F366)."""
    from jarvis.brain import orchestrator

    assert rules.match(said) is None
    decision = orchestrator.decide(said)
    assert decision.tier != "rule" and orchestrator._to_desk(said)  # a brain answers: the coding desk


def test_open_and_ask_the_agent_by_name_is_one_start_and_an_empty_window_is_an_empty_workspace():
    """F379: "open Claude Code and ask Claude Code to Y" (the name again, not "it") became a start and a typed
    prompt; it is ONE start with Y as its task (D196). F380: "in some empty window" is an empty workspace."""
    assert rules.match("open claude code and ask claude code to check the system logs") == (
        "agent.start", {"agent": "claude code", "task": "check the system logs"})
    assert rules.match("open claude code in some empty window") == (
        "agent.start", {"agent": "claude code", "workspace": "empty"})
    assert rules.match("tell claude code to add a dark mode") == (
        "agent.prompt", {"agent": "claude code", "text": "add a dark mode"})  # its own words: still instant


def test_jarvis_hands_work_no_tool_covers_to_claude_code():
    """F377: Jarvis tried to read the ISO as a document and gave up; it now says Claude Code can do such work and
    names what it found, so "ask Claude Code to do that" carries everything."""
    from jarvis.brain.claude import prompts, schemas

    assert "set up a virtual machine" in prompts.system_prompt(False) and "Claude Code can do it" in \
        prompts.system_prompt(False)
    tool = next(t for t in schemas.TOOLS if t["name"] == "coding_agent")
    assert "workspace or window" in tool["description"]


def test_the_coding_desk_knows_how_to_answer_and_what_pointing_back_means():
    """F212-F214: the desk tells the question's choices and answers with the owner's pick, sends the words "this
    issue" points at, and offers to pass a reported problem on instead of saying it can't help."""
    from jarvis.brain.claude import prompts, schemas
    from jarvis.brain.claude import tools as claude_tools
    desk = prompts.coding_prompt()
    assert "op answer" in desk and "point back" in desk and "Never say you can't help" in desk
    tool = next(t for t in schemas.TOOLS if t["name"] == "coding_agent")
    assert "answer" in tool["inputSchema"]["properties"]["op"]["enum"]
    assert claude_tools._coding_agent({"op": "answer", "choice": "2"}) == ("agent.answer", {"choice": "2"})
