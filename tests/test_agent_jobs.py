"""v1.34 (D182): coding agents, acting. Part 2: starting a job, prompts with the read-back, stop, close, talk mode,
following an agent until it's done, and the bugs found on the way (F188-F193). Part 3: the coding desk (its own
Claude process and context) and "waiting for you" read from Claude Code's status file.

D195: a job is a new terminal window running the agent, with the task as its first argument (no herdr). The agents,
their windows, the keyboard and ~/.claude are fakes (fake_agents.py; the `fake` and `sessions` fixtures in
conftest.py): nothing here touches your sessions, processes or windows.
"""

import asyncio
import json

import pytest

from jarvis.actions import agent_jobs, agents, registry
from jarvis.actions.gate import Outcome
from jarvis.brain.claude import tools as claude_tools
from jarvis.brain.fastpath import rules
from jarvis.hands import coding_agents
from tests.fake_agents import _says, _session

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


def test_starting_a_job_opens_a_terminal_with_the_task_on_its_command_line(fake, projects):
    """D195: the task is the agent's own first argument, so nothing is typed and nothing waits for it to be ready."""
    said = registry.get("agent.start").run({"project": "portfolio site", "task": "add a dark mode toggle"})
    assert said == "Started Claude Code in portfolio-site with your task. I'll tell you when it's done."
    folder = str((projects / "Projects/portfolio-site").resolve())
    [launched] = fake.launched
    assert launched[:5] == ["uwsm-app", "--", "xdg-terminal-exec", f"--dir={folder}", "claude"]
    assert launched[5] == "--session-id" and launched[7:] == ["--name", "dark-mode", "add a dark mode toggle"]
    assert not any("dangerously" in word for word in launched)  # normal permission mode
    assert fake.typed == []  # nothing typed: the task went in with the command
    record = json.loads((agent_jobs._store()).read_text())
    assert record["jobs"]["dark-mode"]["pid"] == 300 and record["prompts"][-1]["text"] == "add a dark mode toggle"
    assert agents.last_key() == "pid:300"  # "tell it …" now means this job
    assert coding_agents.command("codex", "-rf fix it", "x", "u") == ["codex", "rf fix it"]  # never read as an option


def test_an_agent_jarvis_cannot_start_is_refused_not_swapped(projects):
    with pytest.raises(ValueError, match="I can only start Claude Code, Codex or Antigravity, not gemini"):
        registry.get("agent.start").check({"agent": "gemini", "project": "jarvis"})


# ---------- part 2: prompts, stop, close ----------

def test_a_prompt_goes_to_the_agent_and_a_waiting_agent_is_left_to_you(fake):
    assert registry.get("agent.prompt").run({"agent": "claude code", "text": "use blue instead"}) == \
        "Sent to Claude Code in site."
    assert fake.sent() == [(101, "use blue instead")]  # typed into its own window, then Enter
    assert registry.get("agent.prompt").run({"text": "and the footer too"}) == "Sent to Claude Code in site."  # "it"
    assert registry.get("agent.prompt").describe({"agent": "claude code", "text": "use blue"}) == \
        'send "use blue" to Claude Code in site'  # the read-back names the agent
    _session(fake.home, 103, status="waiting", folder="/home/me/blog", session="s3")
    fake.alive.add(103)
    with pytest.raises(LookupError, match="waiting for your answer to its own question"):
        registry.get("agent.prompt").run({"hint": "blog", "text": "yes"})  # never answers the agent's question


def test_typing_only_when_its_window_is_in_front(fake, monkeypatch):
    monkeypatch.setattr(coding_agents, "bring_up", lambda found: None)  # the window never comes to the front
    agent = coding_agents.Agent("", "claude", "idle", "/home/me/site", pid=101)
    with pytest.raises(RuntimeError, match="so I typed nothing"):
        coding_agents.send(agent, "use blue")
    assert fake.typed == []
    fake.front = 101
    coding_agents.send(agent, "use blue\ninstead")
    assert fake.typed == [(101, "use blue instead"), (101, "Return")]  # one line: a newline would send it early


def test_stop_and_close_only_jarvis_own_jobs(fake, projects):
    assert registry.get("agent.stop").run({"agent": "claude code"}).startswith("Stopped Claude Code in site.")
    assert fake.typed == [(101, "Escape")]
    with pytest.raises(LookupError, match="I only close jobs I started"):
        registry.get("agent.close").run({"agent": "claude code"})  # the owner's own session
    registry.get("agent.start").run({"project": "portfolio site", "task": "add a dark mode toggle"})
    assert registry.get("agent.close").run({"hint": "portfolio"}) == "Closed the dark-mode job."
    assert fake.closed == ["0x300"] and registry.get("agent.close").risk == "loss"  # its window, nothing else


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
    assert acted == [("agent.prompt", {"key": "pid:101", "text": "make the header sticky"})]
    assert asyncio.run(coding.handle(Conv(), "stop", "voice", False)) is False  # a control word stays Jarvis's
    assert asyncio.run(coding.handle(Conv(), "make it red", "voice", True)) is False  # unsure words: asked first
    assert asyncio.run(coding.handle(Conv(), "back to Jarvis", "voice", False)) is False
    assert registry.get("agent.talk").run({"off": True}) == "Back to me, sir." and agents.talking() == ""


def test_jarvis_says_when_the_agent_has_finished(monkeypatch):
    from jarvis.actions.registry import Action
    from jarvis.services import coding
    states, reports = iter(["idle", "working", "working", "idle"]), []
    monkeypatch.setattr(coding, "POLL_S", 0.001)
    monkeypatch.setattr(coding, "_state", lambda key, since=0.0: next(states))
    monkeypatch.setattr(agents, "last_key", lambda: "pid:101")
    monkeypatch.setattr(registry.get("agent.read"), "run",
                        lambda args: f"Claude Code in site {'finished' if args['finished'] else 'said'}: Done.")

    class Conv:
        async def report(self, outcome):
            reports.append(outcome.message)

    async def scenario():
        coding.follow(Conv(), Action("agent.prompt", {"text": "x"}), Outcome("done", "Sent.", kind="agent.prompt"))
        await coding._FOLLOWING["pid:101"]

    asyncio.run(scenario())
    assert reports == ["Claude Code in site finished: Done."]  # once, after it worked and stopped


def test_an_answer_waits_until_jarvis_has_finished_speaking(monkeypatch):
    """Live test 2026-11-28: "finished: ready" came 4 s after a start and was spoken in the middle of the start's own
    sentence. It now waits for Jarvis's turn to end."""
    from jarvis.services import coding
    order = []

    class Conv:
        turn = None

    async def scenario():
        async def speaking():
            await asyncio.sleep(0.3)
            order.append("start said")

        conv = Conv()
        conv.turn = asyncio.create_task(speaking())
        await coding._quiet(conv)
        order.append("answer said")

    asyncio.run(scenario())
    assert order == ["start said", "answer said"]


def test_a_quick_answer_is_said_at_once(fake, monkeypatch):
    """Live test 2026-11-26: "ready" took 1 s, so "working" was never seen; an idle session whose transcript was
    written after the prompt went out is done."""
    import os
    import time

    from jarvis.services import coding
    path = next(a.session for a in agents.live() if a.pid == 101)
    since = time.time()
    assert coding._state("pid:101", since) == "idle"  # nothing written since: not its answer yet
    os.utime(path, (since + 1, since + 1))
    assert coding._state("pid:101", since) == "done"


@pytest.mark.parametrize("said, expected", [
    ("Tell Claude Code to add a Dark mode", ("agent.prompt", {"agent": "claude code", "text": "add a Dark mode"})),
    ("tell it to use blue instead", ("agent.prompt", {"text": "use blue instead"})),
    ("tell claude code in site to fix the CSS",
     ("agent.prompt", {"agent": "claude code", "hint": "site", "text": "fix the CSS"})),
    ("open claude code in jarvis", ("agent.start", {"agent": "claude code", "project": "jarvis"})),
    ("open claude code in jarvis and tell it to add a readme",
     ("agent.start", {"agent": "claude code", "project": "jarvis", "task": "add a readme"})),  # D196: one start
    ("open claude code and ask it to check the system logs",
     ("agent.start", {"agent": "claude code", "task": "check the system logs"})),
    ("start a new codex session in my portfolio site project",
     ("agent.start", {"agent": "codex", "project": "portfolio site"})),
    ("stop claude code", ("agent.stop", {"agent": "claude code"})),
    ("close that job", ("agent.close", {})),
    ("close claude code", ("agent.close", {"agent": "claude code"})),  # F371: the name alone is the job
    ("close the codex window", ("agent.close", {"agent": "codex"})),
    ("connect me to claude code", ("agent.talk", {"agent": "claude code"})),
    ("back to Jarvis", ("agent.talk", {"off": True})),
])
def test_part_2_rules(said, expected):
    assert rules.match(said) == expected


def test_switch_and_close_claude_code_closes_the_job_not_an_app():
    """F371 (12-09 20:05): "switch to workspace 2 and close claude code" asked app.close for Omarchy's own Claude
    Code launcher ("isn't open") and the job Jarvis had started there kept running."""
    from jarvis.brain import orchestrator
    decision = orchestrator.decide("jarvis switch to workspace 2 and close claude code")
    assert [(a.kind, a.args) for a in decision.actions] == [("workspace.go", {"number": "2"}),
                                                           ("agent.close", {"agent": "claude code"})]


@pytest.mark.parametrize("said", ["tell me a joke", "tell mom I am late", "ask me later", "close chrome",
                                  "close claude"])
def test_part_2_rules_need_an_agent(said):
    found = rules.match(said)
    assert found is None or not found[0].startswith("agent.")


def test_a_new_job_says_yes_to_the_trust_question_and_starts_working(fake, projects):
    """D196 (owner, 2026-11-28): "if it is opening Claude Code, it should directly start working". Claude Code in a
    folder it doesn't trust first asks "do you trust this folder?"; for a job Jarvis started in the folder you named,
    Jarvis answers yes itself (the read-back says so first)."""
    fake.trusted = False
    assert registry.get("agent.start").describe({"project": "jarvis"}).endswith(
        'Documents/Jarvis, saying yes to its "trust this folder?"')
    said = registry.get("agent.start").run({"project": "jarvis", "task": "add a readme"})
    assert said == ('Started Claude Code in Jarvis (I said yes to its "trust this folder?") with your task. '
                    "I'll tell you when it's done.")
    assert fake.typed == [(300, "Down"), (300, "Return")]  # "No, exit" -> "Yes, I trust this folder", Enter
    assert agents.asked() == ""  # nothing left for you to answer


def test_an_antigravity_job_opens_agy_and_says_yes_to_its_trust_question(fake, projects):
    """D197: `agy -i "<task>"` in a new terminal; its trust question's cursor starts on "Yes", so Enter alone."""
    fake.agy_trusted = False
    assert registry.get("agent.start").describe({"agent": "antigravity", "project": "jarvis"}).endswith(
        'saying yes to its "trust this folder?"')
    said = registry.get("agent.start").run({"agent": "antigravity", "project": "jarvis", "task": "add a readme"})
    assert said == ('Started Antigravity in Jarvis (I said yes to its "trust this folder?") with your task. '
                    "I'll tell you when it's done.")
    assert fake.launched[0][4:] == ["agy", "-i", "add a readme"] and fake.typed == [(300, "Return")]
    assert agents.last_key() == "pid:300"


def test_an_antigravity_trust_question_left_to_you(fake, projects):
    fake.agy_trusted, fake.trust_on_enter = False, False
    said = registry.get("agent.start").run({"agent": "antigravity", "project": "jarvis"})
    assert said == ("Antigravity in Jarvis is asking you: Do you trust the contents of this project? 1: Yes, I trust "
                    "this folder. 2: No, exit. Which one?")
    fake.typed = []
    assert registry.get("agent.answer").run({"choice": "1"}) == "Picked Yes, I trust this folder for Antigravity in " \
                                                                "Jarvis."
    assert fake.typed == [(300, "Return")]  # already on "Yes": Enter only


def test_a_trust_answer_that_didnt_take_is_left_to_you_and_the_task_waits(fake, projects, monkeypatch):
    """F212, D196: if Claude Code didn't take Jarvis's yes (say its question wasn't drawn yet), the question and its
    choices are said; the task, on the command line, goes in after you answer."""
    from jarvis.services import coding
    fake.trusted, fake.trust_on_enter = False, False
    said = registry.get("agent.start").run({"project": "jarvis", "task": "add a readme"})
    assert said == ("Claude Code in Jarvis is asking you: Is this a project you created or one you trust? 1: No, "
                    "exit. 2: Yes, I trust this folder. Which one? Your task goes in right after you answer.")
    assert fake.launched[0][-1] == "add a readme"  # the task waits on the command line
    assert agents.asked() == "pid:300"
    [waiting] = [a for a in agents.live() if a.pid == 300]
    assert waiting.waiting_for == "trust"  # no status file yet: listed from its process (D195)
    states, reports = iter(["trust", "trust", "working", "idle"]), []
    monkeypatch.setattr(coding, "POLL_S", 0.001)
    monkeypatch.setattr(coding, "_state", lambda key, since=0.0: next(states))
    monkeypatch.setattr(registry.get("agent.read"), "run", lambda args: "Claude Code in Jarvis finished: Added it.")

    class Conv:
        async def report(self, outcome):
            reports.append(outcome.message)

    async def scenario():
        coding.follow(Conv(), registry.Action("agent.start", {}), Outcome("done", said, kind="agent.start"))
        await coding._FOLLOWING["pid:300"]

    asyncio.run(scenario())
    assert reports == ["Claude Code in Jarvis finished: Added it."]  # only once the owner had answered


def test_a_spoken_project_name_with_where_it_is_and_a_small_misspelling(projects):
    """F188 (log 01:49): "Open Claude Code in Northwend email folder which is in documents folder"."""
    (projects / "Documents/northwind_email_template").mkdir()
    (projects / "Projects/email-tool").mkdir()
    found = agent_jobs.project("northwend email folder which is in documents folder")
    assert found.name == "northwind_email_template"
    with pytest.raises(LookupError, match="Which one"):
        agent_jobs.project("email")  # in both roots: asked, never guessed
    assert agent_jobs.project("email which is in projects").name == "email-tool"  # "in projects" picks the root
    assert "Documents/northwind_email_template" in registry.get("agent.start").describe(
        {"project": "northwend email"})  # the read-back names the folder it found


def test_two_requests_in_one_sentence_go_to_claude_with_a_workspace(fake, projects):
    """F189 (log 01:58): "Open Claude code in workspace 4 and in Claude code open my Northwend email template folder
    which is in documents folder" was taken whole as a project name by the rule."""
    said = ("Open Claude code in workspace 4 and in Claude code open my Northwend email template folder which is in "
            "documents folder")
    assert rules.match(said) is None  # Claude splits it: where the window goes, which project
    [action] = claude_tools.to_actions("coding_agent", {"op": "start", "project": "northwend email template",
                                                        "workspace": "4"})
    assert action.args == {"project": "northwend email template", "workspace": "4"}
    (projects / "Documents/northwind_email_template").mkdir()
    assert registry.get("agent.start").run(action.args) == \
        "Started Claude Code in northwind_email_template on workspace 4."
    assert fake.moved == ["4"]  # its own window went there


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
    outcome = asyncio.run(gate.submit(Action("agent.start", {"project": "blog and site"}, "voice")))
    assert outcome.status == "failed" and "I can't find a project called blog and site" in outcome.message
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
    assert registry.get("agent.list").run({}) == "Claude Code in site (on site-1) is waiting for you."
    assert registry.get("agent.read").run({}) == (
        "Claude Code in site is waiting for you (permission). It wants to run Bash: npm install. Do you want to "
        "proceed? 1: Yes. 2: Yes, and don't ask again. 3: No, and tell Claude what to do differently. Which one?")


def test_the_coding_desk_sees_input_and_output_only(fake):
    registry.get("agent.prompt").run({"agent": "claude code", "text": "use blue instead"})
    agent_jobs.note_answer("pid:101", "Claude Code in site finished: Done. The header is blue now. " + "x" * 400)
    context = agent_jobs.context()
    assert "agent: Claude Code in site, on Dark mode for the site; is ready for the next task (used last)" in context
    assert "asked Claude Code in site: use blue instead -> Claude Code in site finished: Done." in context
    assert len(context.splitlines()[-1]) < 420  # only the start of an answer is kept


def test_the_agents_page_gets_every_kind_and_the_whole_answer(fake):
    """D294: the Agents page shows a tile for every agent Jarvis knows (none running too) and the chosen prompt's
    whole answer with its lines (the crash check's answer was cut mid-word at 300 characters, on one line)."""
    registry.get("agent.prompt").run({"agent": "claude code", "text": "check what crashed"})
    long = "Claude Code in site finished: I found three crashes.\n## What crashed\n- Chrome\n- a player\n" + "y" * 600
    agent_jobs.note_answer("pid:101", long)
    page = agent_jobs.overview()
    assert page["kinds"] == ["Claude Code", "Codex", "Antigravity"]
    newest = page["prompts"][0]
    assert newest["text"] == "check what crashed" and newest["folder"].endswith("site")
    assert newest["answer_full"] == long.strip()  # lines kept, nothing cut under FULL_CHARS
    assert "\n" not in newest["answer"] and len(newest["answer"]) <= agent_jobs.ANSWER_CHARS  # the desk's short one


def test_opening_a_project_is_not_a_task():
    """F193 (agents.json 02:09): Claude sent a made-up task when the owner only asked to open Claude Code there."""
    text = next(t for t in claude_tools.TOOLS if t["name"] == "coding_agent")["description"]
    assert "ONLY when they said what the agent should do (opening a project is not a task: leave it out)" in text


# ---------- found in the log 2026-11-27 (F203-F205, F207) ----------

def test_a_job_with_no_project_works_in_the_home_folder(fake, projects):
    """F203 (log 2026-11-27 01:23): a job that has no project ("check my system's logs") could not start."""
    from jarvis.core import config
    config.set_value("agents.home", str(projects))
    assert agent_jobs.project("") == projects.resolve()
    assert agent_jobs.project("my home folder") == projects.resolve()
    assert rules.match("open claude code") == ("agent.start", {"agent": "claude code"})
    assert rules.match("open claude code in my home folder") == ("agent.start", {"agent": "claude code",
                                                                                 "project": "home"})
    assert rules.match("open my agent") is None  # may mean one that runs: left to Claude
    said = registry.get("agent.start").run({"task": "check the system logs for crashes"})
    assert said.startswith("Started Claude Code") and fake.launched[0][-1] == "check the system logs for crashes"
    assert fake.launched[0][3] == f"--dir={projects.resolve()}" and fake.launched[0][-2] == "check-system"


@pytest.mark.parametrize("said, workspace", [("WP2", "2"), ("in WS 2", "2"), ("on workspace two", "2"),
                                             ("jarvis on workspace 4", "4")])
def test_a_workspace_said_with_the_project_is_never_its_name(projects, said, workspace):
    """F204 (log 2026-11-27 01:23): speech gave "WP2" for "workspace 2", and it was taken as the project's name."""
    args = agent_jobs.placed({"project": said})
    assert args["workspace"] == workspace and "w" not in args["project"].replace("jarvis", "")
    registry.get("agent.start").check(args)  # the project (home, or Jarvis) and the workspace are both fine
    assert f"on workspace {workspace}" in registry.get("agent.start").describe({"project": said})
    assert rules.match("open claude code in wp2") == ("agent.start", {"agent": "claude code", "workspace": "2"})
    assert rules.match("open claude code in jarvis on workspace two") == (
        "agent.start", {"agent": "claude code", "project": "jarvis", "workspace": "2"})


def test_the_answer_to_the_coding_desks_question_goes_back_to_it(monkeypatch):
    """F205 (log 2026-11-27 01:23:53): "It's workspace 2" answered the coding desk's question but went to Jarvis's
    everyday brain, which knew nothing of the start."""
    from jarvis.brain import orchestrator, router
    from jarvis.core import config
    config.set_value("brain.enabled", True)
    monkeypatch.setattr(router.hand_tools, "have", lambda program: True)
    asked = []

    async def ask(provider, text, run_tool, picture):
        asked.append(provider)
        yield ("text", "Which folder should it work in?" if "WP2" in text else "Started." if provider == "coding"
               else "Paris.")

    monkeypatch.setattr(orchestrator, "_ask", ask)

    async def turn(text):
        return [e async for e in orchestrator.think(text, None)]

    asyncio.run(turn("in WP2 open claude code and ask it to check the logs"))
    asyncio.run(turn("it's workspace 2"))  # no agent word, but the answer to its question
    asyncio.run(turn("what's the capital of France"))  # the question was answered: back to Jarvis
    assert asked == ["coding", "coding", "claude"]
    monkeypatch.setitem(orchestrator._STATE, "desk_asked", 0.0)
    router.reset()
