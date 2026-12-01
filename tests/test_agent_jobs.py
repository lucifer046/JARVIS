"""v1.34 (D182): coding agents, acting. Part 2: starting a job, prompts with the read-back, stop, close, talk mode,
following an agent until it's done, and the bugs found on the way (F188-F193). Part 3: the coding desk (its own
Claude process and context) and "waiting for you" read from Claude Code's status file.

herdr, Hyprland and ~/.claude are fakes (fake_agents.py; the `fake` and `sessions` fixtures in conftest.py):
nothing here touches your sessions or windows.
"""

import asyncio
import json

import pytest

from jarvis.actions import agent_jobs, agents, registry
from jarvis.actions.gate import Outcome
from jarvis.brain.claude import tools as claude_tools
from jarvis.brain.fastpath import rules
from jarvis.hands import claude_sessions, herdr, hyprland
from tests.fake_agents import AGENTS, _says, _session, prompted

# ---------- part 2: the read-back (the owner's rule, D182) ----------

def test_a_prompt_is_shown_at_free_and_read_back_otherwise():
    from jarvis.actions import policy
    from jarvis.actions.registry import Action
    spec = registry.get("agent.prompt")
    decide = {level: policy.classify(Action("agent.prompt", {"text": "x"}, "voice"), spec, level).decision
              for level in policy.LEVELS}
    assert decide == {"ask": "CONFIRM", "task": "CONFIRM", "free": "COUNTDOWN"}
    phone = policy.classify(Action("agent.start", {"project": "x"}, "remote:p1"), registry.get("agent.start"), "free")
    assert phone.decision == "COUNTDOWN"  # D186: from the phone too, 3 s on the screens, no fingerprint
    # any other phone countdown is still the fingerprint (D174): it would be spoken at the PC
    other = policy.classify(Action("power.action", {"action": "shutdown"}, "remote:p1"), registry.get("power.action"),
                            "free")
    assert other.decision == "FINGERPRINT"


def test_the_free_countdown_shows_the_words_and_says_nothing(monkeypatch):
    from jarvis.services import controls
    monkeypatch.setattr(controls, "COUNTDOWN_S", 0.01)
    shown, said = [], []

    class Conv:
        countdown_stop = asyncio.Event()
        bus = type("Bus", (), {"publish": lambda self, event, **data: shown.append(data["text"])})()

        async def speak(self, text):
            said.append(text)

    assert asyncio.run(controls.countdown(Conv(), 'Send "use blue" to Claude Code in site', shown=True)) is True
    assert said == [] and shown == ['Send "use blue" to Claude Code in site — in 0.01 s. Say stop to cancel.']


# ---------- part 2: projects and starting a job ----------

@pytest.fixture
def projects(tmp_path):
    """Two project roots: Documents/Jarvis, Documents/site-old, Projects/portfolio-site."""
    from jarvis.core import config
    for folder in ("Documents/Jarvis", "Documents/site-old", "Projects/portfolio-site"):
        (tmp_path / folder).mkdir(parents=True)
    config.set_value("agents.roots", [str(tmp_path / "Documents"), str(tmp_path / "Projects")])
    return tmp_path


def test_a_project_is_found_by_its_name_never_guessed(projects):
    assert agent_jobs.project("my portfolio site").name == "portfolio-site"
    assert agent_jobs.project("jarvis").name == "Jarvis"
    with pytest.raises(LookupError, match="Which one\\?"):
        agent_jobs.project("site")  # site-old and portfolio-site
    with pytest.raises(LookupError, match="I can't find a project called blog in Documents or Projects"):
        agent_jobs.project("blog")
    assert agent_jobs.project(str(projects / "Documents")) == (projects / "Documents").resolve()


def test_a_prompt_that_stalled_is_sent_again_only_if_it_never_arrived(fake, monkeypatch):
    """Live test 2026-11-26: the first prompt, sent while Claude Code was still drawing, was lost. A stalled prompt
    is sent once more, but not when its words are already on the agent's screen (never twice)."""
    sent = []

    def call(*args, **_):
        if args[:2] == ("agent", "prompt"):
            sent.append(args[3])
            if len(sent) == 1:
                raise herdr.Refused("no activity", "agent_prompt_stalled")
        return {}

    monkeypatch.setattr(herdr, "call", call)
    monkeypatch.setattr(herdr, "screen_of", lambda pane, lines=0: "❯ Try \"fix typecheck errors\"")
    herdr.prompt("w1:p1", "add a readme")
    assert sent == ["add a readme", "add a readme"]
    sent.clear()
    monkeypatch.setattr(herdr, "screen_of", lambda pane, lines=0: "❯ add a readme")  # it did arrive
    with pytest.raises(RuntimeError, match="look at its window before sending it again"):
        herdr.prompt("w1:p1", "add a readme")
    assert sent == ["add a readme"]


def test_claude_codes_own_marks_are_not_part_of_the_answer():
    screen = ("▐▛███▛█   Claude Code v2.1.332\n❯ Reply with just the word ready.\n● ready\n"
              "✻ Brewed for 1s · done 1:37 AM\n────────\n❯ \n────────\n  ⏵⏵ auto mode on (shift+tab to cycle)")
    assert herdr.reply_of(screen) == "● ready"


def test_starting_a_job_makes_a_new_tab_session_and_sends_the_task(fake, projects, monkeypatch):
    monkeypatch.setattr(herdr, "show", lambda agent: f"Showing {agent.spoken}.")
    said = registry.get("agent.start").run({"project": "portfolio site", "task": "add a dark mode toggle"})
    assert said == "Started Claude Code in portfolio-site with your task. I'll tell you when it's done."
    folder = str((projects / "Projects/portfolio-site").resolve())
    assert ["tab", "create", "--workspace", "w1", "--label", "dark-mode", "--cwd", folder, "--no-focus"] in fake.calls
    assert ["agent", "start", "dark-mode", "--kind", "claude", "--pane", "w1:p9", "--timeout", "60000"] in fake.calls
    assert prompted(fake) == [("w1:p9", "add a dark mode toggle")]
    assert not any("--dangerously-skip-permissions" in call for call in fake.calls)  # normal permission mode
    record = json.loads((agent_jobs._store()).read_text())
    assert record["jobs"]["dark-mode"]["pane"] == "w1:p9" and record["prompts"][-1]["text"] == "add a dark mode toggle"
    assert agents.last_key() == "w1:p9"  # "tell it …" now means this job


# ---------- part 2: prompts, stop, close ----------

def test_a_prompt_goes_to_the_agent_and_a_waiting_agent_is_left_to_you(fake):
    assert registry.get("agent.prompt").run({"agent": "claude code", "text": "use blue instead"}) == \
        "Sent to Claude Code in site."
    assert prompted(fake) == [("w1:p1", "use blue instead")]
    assert registry.get("agent.prompt").run({"text": "and the footer too"}) == "Sent to Claude Code in site."  # "it"
    with pytest.raises(LookupError, match="waiting for your answer to its own question"):
        registry.get("agent.prompt").run({"agent": "codex", "text": "yes"})  # never answers the agent's question
    assert registry.get("agent.prompt").describe({"agent": "claude code", "text": "use blue"}) == \
        'send "use blue" to Claude Code in site'  # the read-back names the agent


def test_typing_into_a_terminal_session_only_when_its_window_is_in_front(monkeypatch):
    typed = []
    monkeypatch.setattr(claude_sessions, "FOCUS_S", 0.05)
    agent = herdr.Agent("", "claude", "idle", "", "/home/me/site", "", "", pid=101)
    monkeypatch.setattr(herdr, "window_above", lambda pids: {"address": "0xa", "workspace": {"name": "1"}})
    monkeypatch.setattr(herdr, "bring_up", lambda found: None)
    monkeypatch.setattr(claude_sessions.keymouse, "type_text", lambda text: typed.append(text))
    monkeypatch.setattr(claude_sessions.keymouse, "press_keys", lambda keys: typed.append(keys))
    monkeypatch.setattr(hyprland, "active", lambda: type("W", (), {"address": "0xb"})())  # another window in front
    with pytest.raises(RuntimeError, match="so I typed nothing"):
        claude_sessions.send(agent, "use blue")
    assert typed == []
    monkeypatch.setattr(hyprland, "active", lambda: type("W", (), {"address": "0xa"})())
    claude_sessions.send(agent, "use blue\ninstead")
    assert typed == ["use blue instead", "Return"]  # one line: a newline would send it early


def test_stop_and_close_only_jarvis_own_jobs(fake, projects, monkeypatch):
    assert registry.get("agent.stop").run({"agent": "claude code"}).startswith("Stopped Claude Code in site.")
    assert ["agent", "send-keys", "w1:p1", "Escape"] in fake.calls
    with pytest.raises(LookupError, match="I only close jobs I started"):
        registry.get("agent.close").run({"agent": "claude code"})  # the owner's own session
    monkeypatch.setattr(herdr, "show", lambda agent: "Showing.")
    registry.get("agent.start").run({"project": "portfolio site", "task": "add a dark mode toggle"})
    fake.agents = [*AGENTS, {"name": "dark-mode", "agent": "claude", "agent_status": "idle", "pane_id": "w1:p9",
                             "cwd": "/x/portfolio-site", "workspace_id": "w1", "tab_id": "w1:t9"}]
    assert registry.get("agent.close").run({"hint": "portfolio"}) == "Closed the dark-mode job."
    assert ["tab", "close", "w1:t9"] in fake.calls and registry.get("agent.close").risk == "loss"


# ---------- part 2: talk mode and following ----------

def test_talk_mode_sends_every_sentence_but_keeps_control_words(fake):
    from jarvis.services import coding
    acted = []

    class Conv:
        def mark(self, *args, **facts):
            pass

        async def act(self, action):
            acted.append((action.kind, action.args))

    assert registry.get("agent.talk").run({"agent": "claude code"}).startswith("Connected to Claude Code in site.")
    assert asyncio.run(coding.handle(Conv(), "make the header sticky", "voice", False)) is True
    assert acted == [("agent.prompt", {"key": "w1:p1", "text": "make the header sticky"})]
    assert asyncio.run(coding.handle(Conv(), "stop", "voice", False)) is False  # a control word stays Jarvis's
    assert asyncio.run(coding.handle(Conv(), "make it red", "voice", True)) is False  # unsure words: asked first
    assert asyncio.run(coding.handle(Conv(), "back to Jarvis", "voice", False)) is False
    assert registry.get("agent.talk").run({"off": True}) == "Back to me, sir." and agents.talking() == ""


def test_jarvis_says_when_the_agent_has_finished(monkeypatch):
    from jarvis.actions.registry import Action
    from jarvis.services import coding
    states, reports = iter(["idle", "working", "working", "idle"]), []
    monkeypatch.setattr(coding, "POLL_S", 0.001)
    monkeypatch.setattr(coding, "_state", lambda key: next(states))
    monkeypatch.setattr(agents, "last_key", lambda: "w1:p1")
    monkeypatch.setattr(registry.get("agent.read"), "run",
                        lambda args: f"Claude Code in site {'finished' if args['finished'] else 'said'}: Done.")

    class Conv:
        async def report(self, outcome):
            reports.append(outcome.message)

    async def scenario():
        coding.follow(Conv(), Action("agent.prompt", {"text": "x"}), Outcome("done", "Sent.", kind="agent.prompt"))
        await coding._FOLLOWING["w1:p1"]

    asyncio.run(scenario())
    assert reports == ["Claude Code in site finished: Done."]  # once, after it worked and stopped


@pytest.mark.parametrize("said, expected", [
    ("Tell Claude Code to add a Dark mode", ("agent.prompt", {"agent": "claude code", "text": "add a Dark mode"})),
    ("tell it to use blue instead", ("agent.prompt", {"text": "use blue instead"})),
    ("tell claude code in site to fix the CSS",
     ("agent.prompt", {"agent": "claude code", "hint": "site", "text": "fix the CSS"})),
    ("open claude code in jarvis", ("agent.start", {"agent": "claude code", "project": "jarvis"})),
    ("start a new codex session in my portfolio site project",
     ("agent.start", {"agent": "codex", "project": "portfolio site"})),
    ("stop claude code", ("agent.stop", {"agent": "claude code"})),
    ("close that job", ("agent.close", {})),
    ("connect me to claude code", ("agent.talk", {"agent": "claude code"})),
    ("back to Jarvis", ("agent.talk", {"off": True})),
])
def test_part_2_rules(said, expected):
    assert rules.match(said) == expected


@pytest.mark.parametrize("said", ["tell me a joke", "tell mom I am late", "ask me later", "close chrome"])
def test_part_2_rules_need_an_agent(said):
    found = rules.match(said)
    assert found is None or not found[0].startswith("agent.")


def test_a_trust_question_at_start_is_left_to_you_and_the_task_waits(fake, projects, monkeypatch):
    """Live test 2026-11-26: Claude Code in a new folder first asks "Do you trust this folder?". Jarvis never answers
    it: it says so, shows the window, and sends the task once the agent is ready."""
    from jarvis.services import coding

    def start(kind, name, pane):
        raise LookupError(f"agent {name} is blocked during startup and is not ready for prompts")

    monkeypatch.setattr(herdr, "start", start)
    monkeypatch.setattr(herdr, "show", lambda agent: "Showing.")
    said = registry.get("agent.start").run({"project": "jarvis", "task": "add a readme"})
    assert said == ("Claude Code in Jarvis is asking whether you trust this folder. Answer it in its window; "
                    "I'll send your task right after.")
    assert prompted(fake) == []  # nothing sent, nothing answered
    states, reports = iter(["blocked", "blocked", "idle", "working", "idle"]), []
    monkeypatch.setattr(coding, "POLL_S", 0.001)
    monkeypatch.setattr(coding, "_state", lambda key: next(states))
    fake.agents = [{"name": "readme", "agent": "claude", "agent_status": "idle", "pane_id": "w1:p9",
                    "cwd": "/x/Jarvis", "workspace_id": "w1", "tab_id": "w1:t9"}]
    monkeypatch.setattr(registry.get("agent.read"), "run", lambda args: "Claude Code in Jarvis finished: Added it.")

    class Conv:
        async def report(self, outcome):
            reports.append(outcome.message)

    async def scenario():
        coding.follow(Conv(), registry.Action("agent.start", {}), Outcome("done", said, kind="agent.start"))
        await coding._FOLLOWING["w1:p9"]

    asyncio.run(scenario())
    assert prompted(fake) == [("w1:p9", "add a readme")]  # sent once the owner had answered
    assert reports == ["Claude Code in Jarvis finished: Added it."]


def test_a_spoken_project_name_with_where_it_is_and_a_small_misspelling(projects):
    """F188 (log 01:49): "Open Claude Code in Northwend email folder which is in documents folder"."""
    (projects / "Documents/northwind_email_template").mkdir()
    (projects / "Projects/email-tool").mkdir()
    found = agent_jobs.project("northwend email folder which is in documents folder")
    assert found.name == "northwind_email_template"
    with pytest.raises(LookupError, match="Which one"):
        agent_jobs.project("email")  # in both roots: asked, never guessed
    assert agent_jobs.project("email which is in projects").name == "email-tool"  # "in projects" picks the root
    assert registry.get("agent.start").describe({"project": "northwend email"}).endswith(
        "Documents/northwind_email_template")  # the read-back names the folder it found


def test_two_requests_in_one_sentence_go_to_claude_with_a_workspace(fake, projects, monkeypatch):
    """F189 (log 01:58): "Open Claude code in workspace 4 and in Claude code open my Northwend email template folder
    which is in documents folder" was taken whole as a project name by the rule."""
    said = ("Open Claude code in workspace 4 and in Claude code open my Northwend email template folder which is in "
            "documents folder")
    assert rules.match(said) is None  # Claude splits it: where the window goes, which project
    [action] = claude_tools.to_actions("coding_agent", {"op": "start", "project": "northwend email template",
                                                        "workspace": "4"})
    assert action.args == {"project": "northwend email template", "workspace": "4"}
    (projects / "Documents/northwind_email_template").mkdir()
    moved = []
    monkeypatch.setattr(herdr, "show", lambda agent: "Showing.")
    monkeypatch.setattr(herdr, "move_to", moved.append)
    assert registry.get("agent.start").run(action.args) == "Started Claude Code in northwind_email_template. " \
                                                          "Showing it on workspace 4."
    assert moved == ["4"]


def test_a_start_that_cannot_run_fails_before_the_countdown(projects):
    """F190 (log 01:49, 01:58): the 3 s countdown ran, then "I can't find a project called …"."""
    from jarvis.actions.gate import Gate
    from jarvis.actions.registry import Action
    from jarvis.core import config
    config.set_value("safety.level", "free")
    counted = []

    async def countdown(words, quiet=False, shown=False):
        counted.append(words)
        return True

    gate = Gate()
    gate.countdown = countdown
    outcome = asyncio.run(gate.submit(Action("agent.start", {"project": "workspace 4 and"}, "voice")))
    assert outcome.status == "failed" and "I can't find a project called workspace 4 and" in outcome.message
    assert counted == []  # nobody was shown or asked anything


def test_closing_your_own_session_is_refused_before_any_countdown(fake):
    """F191 (log 02:12): "Close my agents" counted down a close of the owner's own session before refusing it."""
    from jarvis.actions.gate import Gate
    from jarvis.actions.registry import Action
    from jarvis.core import config
    config.set_value("safety.level", "free")
    counted = []

    async def countdown(words, quiet=False, shown=False):
        counted.append(words)
        return True

    gate = Gate()
    gate.countdown = countdown
    outcome = asyncio.run(gate.submit(Action("agent.close", {"agent": "claude code"}, "claude")))
    assert outcome.status == "failed" and "is yours, so I left it open" in outcome.message and counted == []


def test_claude_is_told_not_to_search_for_the_project():
    """F192 (log 02:09): three file searches before a start; Jarvis finds the folder itself."""
    text = next(t for t in claude_tools.TOOLS if t["name"] == "coding_agent")["description"]
    assert "Jarvis finds the folder itself: never search for it first" in text


# ---------- part 3: the coding desk and "waiting for you" ----------

def test_the_coding_desk_is_its_own_process_with_only_its_tool():
    from jarvis.brain.claude import agent, mcp_server
    command = agent.Claude(coding=True).command()
    prompt = command[command.index("--system-prompt") + 1]
    assert "coding desk" in prompt and "WhatsApp" not in prompt  # its own short prompt, not Jarvis's
    assert json.loads(command[command.index("--mcp-config") + 1])["mcpServers"]["jarvis"]["args"][-1] == "coding_agent"
    only = frozenset({"coding_agent"})
    listed = mcp_server.answer({"id": 1, "method": "tools/list"}, only)["result"]["tools"]
    assert [t["name"] for t in listed] == ["coding_agent"]
    refused = mcp_server.answer({"id": 2, "method": "tools/call", "params": {"name": "shell", "arguments": {}}}, only)
    assert refused["result"]["isError"] and "isn't available here" in refused["result"]["content"][0]["text"]


def test_coding_requests_go_to_the_coding_desk_first(monkeypatch):
    from jarvis.brain import orchestrator, router
    from jarvis.core import config
    config.set_value("brain.enabled", True)
    monkeypatch.setattr(router.hand_tools, "have", lambda program: True)
    asked = []

    async def ask(provider, text, run_tool, picture):
        asked.append(provider)
        yield ("text", "Done.")

    monkeypatch.setattr(orchestrator, "_ask", ask)

    async def turn(text):
        return [e async for e in orchestrator.think(text, None)]

    asyncio.run(turn("have claude code add dark mode to my site"))
    asyncio.run(turn("what's the capital of France"))
    assert asked == ["coding", "claude"]  # Jarvis's own context never sees the coding talk
    router.failed("coding", "limited", "usage limit reached")
    assert router.unavailable("claude") and router.unavailable("sonnet")  # one plan: all of it rests
    router.reset()


def test_a_waiting_session_says_what_it_wants_to_run(sessions):
    """Claude Code 2.1 writes status "waiting" and waitingFor while a permission or question dialog is open."""
    rows = [_says("user", "install the deps"),
            _says("assistant", {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "npm install"}})]
    _session(sessions, 101, status="waiting", rows=rows)
    info = json.loads((sessions / "sessions/101.json").read_text())
    (sessions / "sessions/101.json").write_text(json.dumps({**info, "waitingFor": "permission"}))
    assert registry.get("agent.list").run({}) == "Claude Code in site is waiting for you."
    assert registry.get("agent.read").run({}) == ("Claude Code in site is waiting for you (permission). It wants to "
                                                  "run Bash: npm install. Answer it in its window.")


def test_the_coding_desk_sees_input_and_output_only(fake):
    registry.get("agent.prompt").run({"agent": "claude code", "text": "use blue instead"})
    agent_jobs.note_answer("w1:p1", "Claude Code in site finished: Done. The header is blue now. " + "x" * 400)
    context = agent_jobs.context()
    assert "agent: Claude Code in site; is ready for the next task (used last)" in context
    assert "asked Claude Code in site: use blue instead -> Claude Code in site finished: Done." in context
    assert len(context.splitlines()[-1]) < 420  # only the start of an answer is kept


def test_opening_a_project_is_not_a_task():
    """F193 (agents.json 02:09): Claude sent a made-up task when the owner only asked to open Claude Code there."""
    text = next(t for t in claude_tools.TOOLS if t["name"] == "coding_agent")["description"]
    assert "ONLY when they said what the agent should do (opening a project is not a task: leave it out)" in text
