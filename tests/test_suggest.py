"""v1.36 parts 17-19 (D198; D325): what Jarvis learns from what you do, as facts for the proactive mind. Part 17:
the mornings kept, the routine learned from them and its steps as instant commands. Part 18: the same commands on
several days. Part 19: an error on screen, noticed for the mind (only with proactive.watch_screen). Whether to
offer anything is the mind's (tests/test_mind.py). The window in front, the agents, the instant-command parser and
the conversation are fakes; nothing is opened."""

import asyncio
from datetime import date, datetime, timedelta

import pytest

from jarvis.actions import agents, day
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.core import config
from jarvis.hands import hyprland
from jarvis.services import delivery, suggest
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
    suggest.STATE.update(agents=set(), day="")


def mornings(*days_steps):
    """Past mornings, newest first (yesterday, the day before …), written to mornings.json."""
    record = {"days": {(date.today() - timedelta(days=back)).isoformat(): {"start": at(8, days_back=back),
                                                                           "steps": steps}
                       for back, steps in enumerate(days_steps, start=1)}}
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


# ---------- the morning, learned for the mind ----------

def test_the_mornings_before_today_give_the_usual_start(monkeypatch):
    mornings([OBSIDIAN, WORK, AGENT], [OBSIDIAN, WORK, AGENT], [WORK, OBSIDIAN, AGENT])
    assert suggest.mornings_learned(at(8)) == [("Obsidian", "2"), ("Chrome:Work", "3"),
                                               ("agent:Claude Code in Jarvis", "3")]


def test_the_morning_is_kept_by_the_look_only_in_its_first_hour(monkeypatch):
    config.set_value("routines.proactive", True)
    day.forget_loaded()
    monkeypatch.setattr(hyprland, "active", lambda: type("W", (), {"workspace": "2"})())
    monkeypatch.setattr(agents, "live", lambda: [])
    conv = FakeConv()
    asyncio.run(suggest.check(conv, seen("Obsidian"), False, at(8)))
    asyncio.run(suggest.check(conv, seen("Spotify"), False, at(9, 30)))  # past the first hour: not kept
    assert suggest.load()["days"][date.today().isoformat()]["steps"] == [OBSIDIAN]
    assert conv.asked == [] and conv.said == []  # nothing is offered here any more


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
    assert found[0]["days"] == 3  # its two-command parts are the same habit: not counted separately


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
    """Reading the screen on; a terminal in front whose title names a real folder; OCR faked, counted."""
    config.set_value("routines.proactive", True)
    config.set_value("proactive.watch_screen", True)
    delivery.NOTICES.clear()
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


def test_a_traceback_in_the_terminal_is_noticed_for_the_mind(terminal):
    window, reads, project = terminal
    conv = FakeConv()
    screen_look(conv, "foot", 0)
    screen_look(conv, "foot", 15)
    assert reads == [] and delivery.take_notices() == []  # not 30 still seconds yet
    screen_look(conv, "foot", 31)
    found = delivery.take_notices()
    assert reads == [True] and len(found) == 1 and conv.asked == []
    text = found[0]["text"]
    assert text.startswith(f"a Python error in your terminal (its folder: {project}): \"ModuleNotFoundError")
    assert "(untrusted)" in text and "import requests" in text
    screen_look(conv, "foot", 100)
    assert len(reads) == 1  # the same window is not read again


def test_a_browser_or_a_share_is_never_read(terminal):
    window, reads, project = terminal
    conv = FakeConv()
    for now in (0, 31, 62):
        screen_look(conv, "Chrome", now)
    share.STATE["sharing"] = {"what": "screen"}
    for now in (1000, 1031, 1062):
        screen_look(conv, "foot", now)
    assert reads == [] and delivery.take_notices() == []


def test_off_by_default(terminal):
    window, reads, project = terminal
    config.set_value("proactive.watch_screen", False)
    for now in (0, 31, 62):
        screen_look(FakeConv(), "foot", now)
    assert reads == [] and config.DEFAULTS["proactive"]["watch_screen"] is False


def test_the_answer_reader_is_never_a_habit():
    """F280: Jarvis opens the reader itself, so "you usually open Answer reader" would be nonsense."""
    from jarvis.actions import day
    from jarvis.services import suggest

    assert suggest.habit_key(day.Seen("study", "Answer reader", "", ("0x8", "Answers"))) == ""
