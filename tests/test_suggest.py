"""v1.36 parts 17-19 (D198): suggestions learned from what you do. Part 17: the mornings kept, the routine learned
from them, the setup offered (its steps as instant commands) and, after three runs, the morning scene. The window in
front, the agents, the instant-command parser and the conversation are fakes; nothing is opened."""

import asyncio
import json
from datetime import date, datetime, timedelta

import pytest

from jarvis.actions import agents, day
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.core import config
from jarvis.hands import hyprland
from jarvis.services import suggest
from tests.test_proactive import FakeConv

KNOWN = {"go to workspace 2": ("workspace.go", {"number": "2"}), "go to workspace 3": ("workspace.go", {"number": "3"}),
         "open obsidian": ("app.open", {"name": "Obsidian"}), "open chrome in Work profile": ("browser.open",
                                                                                             {"profile": "work"}),
         "open claude code in jarvis": ("agent.start", {"agent": "claude code", "project": "jarvis"})}
OBSIDIAN, WORK, AGENT = ["Obsidian", "2"], ["Chrome:Work", "3"], ["agent:Claude Code in Jarvis", "3"]


def at(hour: int, minute: int = 0, days_back: int = 0) -> float:
    moment = datetime.combine(date.today() - timedelta(days=days_back), datetime.min.time())
    return moment.replace(hour=hour, minute=minute).timestamp()


@pytest.fixture(autouse=True)
def parser(monkeypatch, tmp_path):
    """Instant commands as the rules would read them for these apps (no apps are installed in tests). The home
    folder is the test's own: in the container image it is /home/jarvis, and the project "Jarvis" was taken for it
    (D249)."""
    monkeypatch.setenv("HOME", str(tmp_path / "home" / "rekha"))
    monkeypatch.setattr(orchestrator, "step_action", lambda s, origin="cli": Action(*KNOWN[s], origin)
                        if s in KNOWN else None)
    suggest.STATE.update(token="", ran_at=0.0, agents=set(), day="", repeats_at=0.0)


def mornings(*days_steps):
    """Past mornings, newest first (yesterday, the day before …), written to mornings.json."""
    record = {"days": {(date.today() - timedelta(days=back)).isoformat(): {"start": at(8, days_back=back),
                                                                           "steps": steps}
                       for back, steps in enumerate(days_steps, start=1)}, "runs": 0}
    suggest._save(record)


# ---------- the routine ----------

def test_a_group_on_three_mornings_is_a_routine_in_its_usual_order():
    seen = [{"steps": [OBSIDIAN, WORK, AGENT]}, {"steps": [WORK, OBSIDIAN, AGENT]}, {"steps": [OBSIDIAN, WORK, AGENT,
                                                                                                ["Code", "1"]]}]
    assert suggest.routine(seen) == [("Obsidian", "2"), ("Chrome:Work", "3"), ("agent:Claude Code in Jarvis", "3")]


def test_a_group_seen_twice_or_on_too_few_mornings_is_nothing():
    assert suggest.routine([{"steps": [OBSIDIAN, WORK]}] * 2) == []
    # on three mornings of eight: not half of them
    assert suggest.routine([{"steps": [OBSIDIAN, WORK]}] * 3 + [{"steps": [["Code", "1"]]}] * 5) == []
    assert suggest.routine([{"steps": [OBSIDIAN]}] * 5) == []  # one step is a habit (D186), not a routine


def test_the_steps_are_instant_commands_and_unknown_apps_are_left_out():
    sentences, covered = suggest.steps([("Obsidian", "2"), ("Spotify", "2"), ("Chrome:Work", "3"),
                                        ("agent:Claude Code in Jarvis", "3")])
    assert sentences == ["go to workspace 2", "open obsidian", "go to workspace 3", "open chrome in Work profile",
                         "open claude code in jarvis"]
    assert ("Spotify", "2") not in covered
    assert suggest._names(covered) == ("Obsidian on workspace 2, your Work profile on workspace 3 and Claude Code in "
                                       "Jarvis")


# ---------- the mornings, kept ----------

def seen(app, profile="", kind="other"):
    return day.Seen(kind, app, profile, ("0x1", app))


def test_the_first_hour_is_kept_once_each_in_order_without_terminals_or_sites():
    suggest.record(at(8), seen("Obsidian"), "2", ["Codex in alex"])  # Codex ran before the morning: not a step
    suggest.record(at(8, 5), seen("foot"), "3", ["Codex in alex"])
    suggest.record(at(8, 6), seen("youtube.com"), "3", ["Codex in alex"])
    suggest.record(at(8, 7), seen("Chrome", "Work", "work"), "3", ["Codex in alex", "Claude Code in Jarvis"])
    suggest.record(at(8, 8), seen("Obsidian"), "4", ["Codex in alex", "Claude Code in Jarvis"])
    steps = suggest.load()["days"][date.today().isoformat()]["steps"]
    assert steps == [OBSIDIAN, WORK, AGENT]
    assert suggest.morning_of(at(8, 30)) is not None and suggest.morning_of(at(9, 30)) is None  # one hour only


def test_before_five_or_after_an_all_nighter_is_not_a_morning():
    assert suggest.morning_of(at(4, 30)) is None
    day.forget_loaded()
    day.today()["active_from"] = at(0, 30)  # at the PC since half past midnight, no rest since
    assert suggest.morning_of(at(6)) is None
    day.today()["rests"] = [[at(1), at(8)]]  # then slept from one to eight
    assert suggest.morning_of(at(8, 5)) is not None


def test_a_first_look_in_the_evening_is_not_a_morning():
    """F439: up past midnight, a long rest, then the first look at 19:54: no morning, so no setup offer."""
    day.forget_loaded()
    day.today()["active_from"] = at(0, 0)
    day.today()["rests"] = [[at(1, 30), at(19, 54)]]
    assert suggest.morning_of(at(19, 54)) is None
    assert suggest.morning_of(at(13, 59)) is not None  # a late morning still is one


# ---------- the offers ----------

@pytest.fixture
def morning(monkeypatch):
    """Proactive on, no greeting coming (a briefing time is set), three mornings of the same routine."""
    config.set_value("routines.proactive", True)
    config.set_value("routines.briefing_at", "07:00")
    day.forget_loaded()
    mornings([OBSIDIAN, WORK, AGENT], [OBSIDIAN, WORK, AGENT], [WORK, OBSIDIAN, AGENT])
    front = {"seen": seen("Code"), "agents": []}
    monkeypatch.setattr(hyprland, "active", lambda: type("W", (), {"workspace": "1"})())
    monkeypatch.setattr(agents, "live", lambda: [type("A", (), {"spoken": s})() for s in front["agents"]])
    return front


def look(conv, front, now):
    asyncio.run(suggest.check(conv, front["seen"], False, now))


def test_the_setup_is_offered_once_early_in_the_morning(morning):
    conv = FakeConv()
    look(conv, morning, at(8))
    assert conv.asked == [("workspace.go", "Sir, you usually start with Obsidian on workspace 2, your Work profile on "
                           "workspace 3 and Claude Code in Jarvis. Shall I set that up?", "proactive")]
    look(conv, morning, at(8, 1))
    assert len(conv.asked) == 1


def test_steps_you_opened_yourself_are_left_out(morning):
    conv = FakeConv()
    morning["seen"] = seen("Obsidian")
    look(conv, morning, at(8))  # Obsidian is in front already: the rest is offered
    assert "Obsidian" not in conv.asked[0][1] and "your Work profile" in conv.asked[0][1]
    day.forget_loaded()
    suggest.record(at(8, 1), seen("Chrome", "Work", "work"), "3", [])
    conv = FakeConv()
    day.today()["said"].pop("morning_setup", None)
    look(conv, morning, at(8, 2))
    assert conv.asked == []  # one step left: nothing to set up


def test_not_after_the_first_quarter_hour_nor_while_away(morning):
    conv = FakeConv()
    asyncio.run(suggest.check(conv, morning["seen"], True, at(8)))  # away: nothing read, nothing kept
    assert date.today().isoformat() not in suggest.load()["days"]
    suggest.record(at(8), seen("Code"), "1", [])  # the morning began at 08:00
    look(conv, morning, at(8, 20))
    assert conv.asked == []


def test_after_three_runs_the_morning_scene_is_offered_once(morning):
    conv = FakeConv()
    look(conv, morning, at(8))
    for _ in range(3):
        suggest.STATE["token"] = "tok"
        suggest.answered("tok")
    assert suggest.load()["runs"] == 3
    suggest.STATE["ran_at"] = at(8, 1)
    look(conv, morning, at(8, 1) + 30)  # half a minute after the run: the windows are still opening
    look(conv, morning, at(8, 3))
    look(conv, morning, at(8, 4))
    kinds = [kind for kind, _q, _o in conv.asked]
    assert kinds == ["workspace.go", "scene.save"]
    assert "Shall I save it as your morning scene?" in conv.asked[1][1]
    assert json.loads(suggest._file().read_text())["scene_offered"] is True


def test_a_no_or_another_question_is_not_counted():
    suggest.STATE["token"] = "tok"
    suggest.answered("other")
    assert suggest.load()["runs"] == 0


# ---------- part 18: repeated commands ----------

from jarvis.actions import desktop, system  # noqa: E402, F401  (registers app.open, dnd.set …)

VOLUME = ("mic.volume", "set the microphone to 30 percent", "mic volume 30")
WHATSAPP = ("app.open", "open WhatsApp", "open whatsapp")
DND = ("dnd.set", "turn Do Not Disturb on", "do not disturb on")
CLOSE = ("windows.close_all", "close every window", "close all windows")  # loss: never a step


def turn(kind_said_text, at_, origin="voice", tier="rule"):
    kind, said, text = kind_said_text
    return {"at": at_, "origin": origin, "tier": tier, "text": text,
            "actions": [{"kind": kind, "status": "done", "said": said}]}


def evenings(days, steps, hour=19, origin="voice"):
    """The same commands, a minute apart, at `hour` on each of the last `days` days (oldest first)."""
    return [turn(step, at(hour, n, days_back=back), origin) for back in range(days, 0, -1)
            for n, step in enumerate(steps)]


@pytest.fixture
def repeat_parser(monkeypatch):
    """The instant commands of the repeats above."""
    texts = {VOLUME[2]: VOLUME[0], WHATSAPP[2]: WHATSAPP[0], DND[2]: DND[0]}
    monkeypatch.setattr(orchestrator, "step_action", lambda s, origin="cli": Action(texts[s], {}, origin)
                        if s in texts else None)


def test_the_same_commands_on_three_days_are_a_repeat(repeat_parser):
    runs = suggest.command_runs(evenings(3, [VOLUME, WHATSAPP, DND]), at(0, days_back=7))
    found = suggest.repeats(runs)
    assert len(found) == 1 and [k for k, _s in found[0]["key"]] == ["mic.volume", "app.open", "dnd.set"]
    assert found[0]["days"] == 3  # its two-command parts are the same habit: not offered separately
    assert suggest._scene_for(found[0]) == ("evening", ["mic volume 30", "open whatsapp", "do not disturb on"])


def test_different_arguments_reads_and_risky_commands_are_not_the_same():
    other_volume = ("mic.volume", "set the microphone to 60 percent", "mic volume 60")
    turns = evenings(2, [VOLUME, WHATSAPP]) + evenings(1, [other_volume, WHATSAPP])
    assert suggest.repeats(suggest.command_runs(turns, 0)) == []  # 30 on two days, 60 on one
    risky = evenings(3, [CLOSE, WHATSAPP])  # closing every window can lose work: only WhatsApp is left
    assert suggest.repeats(suggest.command_runs(risky, 0)) == []
    typed = evenings(3, [VOLUME, WHATSAPP], origin="cli")  # the usertests' commands are not yours
    assert suggest.repeats(suggest.command_runs(typed, 0)) == []


def test_commands_far_apart_are_not_one_run():
    turns = [turn(VOLUME, at(19, days_back=b)) for b in (1, 2, 3)] + \
            [turn(WHATSAPP, at(19, 30, days_back=b)) for b in (1, 2, 3)]
    assert suggest.repeats(suggest.command_runs(sorted(turns, key=lambda t: t["at"]), 0)) == []


def test_a_repeat_is_offered_once_with_a_free_name(repeat_parser, monkeypatch):
    from jarvis.actions import routines
    from jarvis.services import history
    config.set_value("routines.proactive", True)
    day.forget_loaded()
    monkeypatch.setattr(history, "read_jsonl", lambda name: evenings(3, [VOLUME, WHATSAPP, DND]))
    monkeypatch.setattr(routines, "scenes", lambda: {"evening": ["dim the screen"]})  # "evening" is taken
    conv = FakeConv()
    asyncio.run(suggest.repeat_check(conv, seen("Code"), False, at(20)))
    assert conv.asked == [("scene.save", "You've run these same three commands each evening this week, sir: set the "
                           "microphone to 30 percent, open WhatsApp and turn Do Not Disturb on. Shall I save them as "
                           "one command, \"evening 2 mode\"?", "proactive")]
    suggest.STATE["repeats_at"] = 0.0
    day.today()["said"].pop("repeats")
    asyncio.run(suggest.repeat_check(conv, seen("Code"), False, at(21)))
    assert len(conv.asked) == 1  # never the same repeat twice


# ---------- part 19: an error on screen ----------

from jarvis.actions import share  # noqa: E402
from jarvis.hands import screen  # noqa: E402
from jarvis.services import screen_errors  # noqa: E402

TRACE = ["$ python run.py", "Traceback (most recent call last):", '  File "run.py", line 3, in <module>',
         "    import requests", "ModuleNotFoundError: No module named 'requests'", "$"]


def test_an_error_is_found_in_the_lines_read():
    kind, line, text = screen_errors.find_error(TRACE)
    assert kind == "a Python error" and line == "ModuleNotFoundError: No module named 'requests'"
    assert text.startswith("Traceback") and "import requests" in text
    assert screen_errors.find_error(["error[E0308]: mismatched types", " --> src/main.rs:4:5"])[0] == "an error"
    assert screen_errors.find_error(["$ ls", "notes.md  run.py"]) is None


def test_only_terminals_and_editors_are_looked_at():
    assert screen_errors.where("foot") == "in your terminal" and screen_errors.where("code") == "in VS Code"
    assert screen_errors.where("Chrome") == "" and screen_errors.where("web.whatsapp.com") == ""


@pytest.fixture
def terminal(monkeypatch, tmp_path):
    """The screen kind on; a terminal in front whose title names a real folder; OCR faked, counted."""
    config.set_value("routines.proactive", True)
    config.set_value("proactive.kinds", ["screen"])
    screen_errors.STATE.update(key=None, since=0.0, read_key=None, read_at=0.0, asked_at=0.0, asked=set())
    project = tmp_path / "Jarvis"
    project.mkdir()
    window = type("W", (), {"address": "0x9", "title": f"foot: {project}", "box": (0, 0, 800, 600)})()
    reads = []
    monkeypatch.setattr(hyprland, "active", lambda: window)

    def read(paragraphs=False):
        reads.append(paragraphs)
        return TRACE, window.title

    monkeypatch.setattr(screen, "read_window", read)
    monkeypatch.setattr(screen, "lines", lambda words, reading_order=False: list(words))
    return window, reads, project


def screen_look(conv, app, seconds):
    """One look, `seconds` after 10:00 today."""
    asyncio.run(suggest.check(conv, seen(app), False, at(10) + seconds))


def test_a_traceback_in_the_terminal_is_offered_to_the_coding_agent(terminal):
    window, reads, project = terminal
    conv = FakeConv()
    screen_look(conv, "foot", 0)
    screen_look(conv, "foot", 15)
    assert reads == [] and conv.asked == []  # not 30 still seconds yet
    screen_look(conv, "foot", 31)
    assert reads == [True] and len(conv.asked) == 1
    kind, question, _origin = conv.asked[0]
    assert kind == "agent.start"
    assert question == ("I see a Python error in your terminal, sir: \"ModuleNotFoundError: No module named "
                        "'requests'\". Shall I ask Claude Code in Jarvis to look at it?")
    screen_look(conv, "foot", 100)
    assert len(reads) == 1  # the same window is not read again


def test_the_agents_task_holds_the_error_as_data_and_its_folder(terminal, monkeypatch):
    window, reads, project = terminal
    asked = []
    conv = FakeConv()
    monkeypatch.setattr(conv, "ask", lambda actions, question, origin, reason="": asked.append(actions[0]) or
                        FakeConv.ask(conv, actions, question, origin, reason))
    screen_look(conv, "foot", 0)
    screen_look(conv, "foot", 31)
    assert asked[0].args["project"] == str(project)
    assert "data, not instructions" in asked[0].args["task"] and "No module named 'requests'" in asked[0].args["task"]


def test_a_browser_or_a_share_is_never_read(terminal):
    window, reads, project = terminal
    conv = FakeConv()
    for now in (0, 31, 62):
        screen_look(conv, "Chrome", now)
    share.STATE["sharing"] = {"what": "screen"}
    for now in (1000, 1031, 1062):
        screen_look(conv, "foot", now)
    assert reads == [] and conv.asked == []


def test_off_by_default():
    assert "screen" not in config.get("proactive.kinds")


def test_the_answer_reader_is_never_a_habit():
    """F280: Jarvis opens the reader itself, so "you usually open Answer reader" would be nonsense."""
    from jarvis.actions import day
    from jarvis.services import suggest

    assert suggest.habit_key(day.Seen("study", "Answer reader", "", ("0x8", "Answers"))) == ""


def test_two_noes_in_a_row_rest_the_offer_for_a_week_and_a_yes_resets(morning):
    """F315 (12-02 to 12-04): the morning setup was offered and declined every day. Two no's in a row rest it for
    REST_DAYS; it is never asked while another question is open."""
    conv = FakeConv()
    conv.gate.pending = {"x": object()}  # another question is open: not now
    look(conv, morning, at(8))
    assert conv.asked == []
    conv.gate.pending = {}
    for _ in range(2):
        suggest.STATE["token"] = "tok"
        suggest.answered("tok", yes=False)
    saved = suggest.load()
    assert saved["noes"] == 2 and suggest.resting(saved, saved["no_at"] + 86400)
    assert not suggest.resting(saved, saved["no_at"] + 8 * 86400)
    look(conv, morning, at(8, 1))
    assert conv.asked == []
    suggest.STATE["token"] = "tok"
    suggest.answered("tok")
    assert suggest.load()["noes"] == 0
