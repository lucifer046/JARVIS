"""The study push (v1.36, D200): the pace of today's study goal, when a push is due, the focus offer, the end of
day line, "not now" only waiting, "no study today" (F321), and the study kind added to a saved config once. Today's
numbers and the window in front are fakes; nothing is spoken or started."""

import asyncio
import time
from datetime import datetime

import pytest

from jarvis.actions import day, focus
from jarvis.core import config, paths
from jarvis.services import proactive, study_push
from tests.test_proactive import FakeConv

H = 3600
OTHER = day.Seen("other", "Code", "", ("0x2", "Code"))
STUDY = day.Seen("study", "Chrome", "Study", ("0x3", "DBMS lecture"))


def at(hour: int, minute: int = 0) -> float:
    return datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0).timestamp()


@pytest.fixture
def today(monkeypatch):
    """A goal of two hours by 22:00; at the PC since 08:00; 20 minutes studied; no focus session."""
    config.set_value("routines.proactive", True)
    day.forget_loaded()
    day.today().update(active_from=at(8), study=20 * 60)
    monkeypatch.setattr(focus, "active", lambda: False)
    study_push.STATE.update(pushes=0, day="")
    return day.today()


def test_the_goal_is_spread_over_the_day():
    day.forget_loaded()
    day.today()["active_from"] = at(8)
    expected, goal, end = study_push.pace(0, at(15, 30))
    assert goal == 2 * H and end == at(22) and expected == pytest.approx(H)  # 9:00-22:00, half way
    day.today()["active_from"] = at(14)  # arrived at two: the day starts then
    assert study_push.pace(0, at(18))[0] == pytest.approx(H)
    config.set_value("worktime.study_goal_minutes", 0)
    assert study_push.pace(0, at(18)) is None  # no goal


def test_a_push_when_behind_and_not_studying(today):
    assert study_push.due(OTHER, {}, at(10)) is None  # 10:00: only about 9 minutes should be done
    name, text = study_push.due(OTHER, {}, at(15, 30))
    assert name == "first"
    assert "20 minutes" in text and "2 hours" in text and text.endswith("Shall I start a focus session?")
    assert study_push.due(STUDY, {}, at(15, 30)) is None  # studying now: no push


def test_not_in_focus_nor_once_the_goal_is_met_nor_too_often(today, monkeypatch):
    assert study_push.due(OTHER, {"study": at(15)}, at(15, 20)) is None  # pushed twenty minutes ago
    monkeypatch.setattr(focus, "active", lambda: True)
    assert study_push.due(OTHER, {}, at(15, 30)) is None
    monkeypatch.setattr(focus, "active", lambda: False)
    today["study"] = 2 * H
    assert study_push.due(OTHER, {}, at(15, 30)) is None


def test_firmer_near_the_end_and_one_line_at_the_goals_time(today):
    study_push.STATE.update(pushes=1, day=today["date"])  # pushed once already today
    name, text = study_push.due(OTHER, {}, at(20, 30))
    assert name == "firm"
    name, text = study_push.due(OTHER, {}, at(22, 5))
    assert name == "end" and "20 minutes" in text and "2 hours" in text
    assert study_push.due(OTHER, {}, at(22, 30)) is None  # said once


def test_the_push_offers_a_focus_session_for_the_rest_of_the_goal(today, monkeypatch):
    conv, watch = FakeConv(), proactive.Watch()
    offered = []
    monkeypatch.setattr(conv, "ask", lambda actions, q, origin, reason="": offered.append(actions[0]) or
                        FakeConv.ask(conv, actions, q, origin, reason))
    assert asyncio.run(study_push.nudge(conv, watch, OTHER, at(15, 30)))
    assert offered[0].kind == "focus.start" and offered[0].args == {"minutes": 45}  # 100 left: one usual session
    assert watch.said_at["study"] == at(15, 30) and day.LAST_SAID["kind"] == "study"


def test_held_as_a_plain_line_when_you_cant_answer(today):
    class Busy(FakeConv):
        async def may_speak_unprompted(self):
            return "in a call"

    conv = Busy()
    assert asyncio.run(study_push.nudge(conv, proactive.Watch(), OTHER, at(15, 30)))
    assert conv.asked == [] and conv.said == []  # held for after the call, without the question


def test_not_now_only_waits(today):
    day.LAST_SAID.update(kind="study", at=time.time())
    reply = day._quiet({})
    assert reply.startswith("Very well, sir. I'll ask again in a while.") and "no study today" in reply  # F321
    assert not day.quiet_today("study")


def test_no_study_today_stops_every_push_until_midnight(today):
    """F321 (12-05, an exam day): "I'm not studying today" was agreed to, and the push came back at 21:52. Now it is
    an action that keeps the push, and the end-of-day line, quiet for the rest of the day; undo brings them back."""
    from jarvis.actions import registry
    from jarvis.actions.registry import Action

    spec = registry.get("study.today_off")
    saved = spec.snapshot({})
    assert "rest of today" in spec.run({})
    assert study_push.due(OTHER, {}, at(15, 30)) is None
    assert study_push.due(OTHER, {}, at(22, 5)) is None  # not even "It's ten, sir …"
    day.forget_loaded()
    assert day.today().get("study_off")  # saved in today's file: a restart keeps it
    spec.undo({}, saved)
    assert study_push.due(OTHER, {}, at(15, 30))[0] == "first"
    assert Action("study.today_off", {}, "voice").kind == "study.today_off"


@pytest.mark.parametrize("words", ["no study today", "i'm not studying today", "don't remind me about study today",
                                   "don't remind me today again for study", "no study reminders today",
                                   "i am not going to study anything today", "turn off the study reminders for today"])
def test_the_ways_of_saying_no_study_today(words):
    from jarvis.brain.fastpath import control, day_rules

    assert day_rules.match(control.normalise(words)) == ("study.today_off", {})


@pytest.mark.parametrize("words", ["not now", "don't remind me", "today is my day off", "how much did i study today"])
def test_other_words_are_not_no_study_today(words):
    from jarvis.brain.fastpath import control, day_rules

    assert day_rules.match(control.normalise(words)) != ("study.today_off", {})


def test_the_watcher_pushes_through_the_usual_nudge(today, monkeypatch):
    from tests.test_proactive import look
    w = proactive.Watch()
    w.present_since, w.last_nudge = float("inf"), 0.0
    day.mark("greeting")
    monkeypatch.setattr(day, "look", lambda: OTHER)
    from jarvis.hands import hyprland
    moved = {"x": 0}

    def pointer():
        moved["x"] += 1
        return (moved["x"], 0)

    monkeypatch.setattr(hyprland, "cursor_pos", pointer)
    monkeypatch.setattr(hyprland, "locked", lambda: False)
    conv = FakeConv()
    look(conv, w, at(15, 30))
    assert [kind for kind, _q, _o in conv.asked] == ["focus.start"]


def test_a_saved_config_gets_the_study_kind_once():
    paths.config_file().write_text('[proactive]\nkinds = ["greeting", "messages"]\nkinds_version = 2\n')
    assert config.upgrade() == ["study"]
    assert config.upgrade() == []  # once
    assert "kinds_version = 4" in paths.config_file().read_text()


def test_blank_saved_settings_get_the_new_defaults_and_set_ones_stay():
    """D201: a field still blank in a saved config gets its default once; a value you set is never touched."""
    paths.config_file().write_text('[routines]\nbriefing_at = ""\nwrapup_at = "21:00"\n[notes]\nfolder = ""\n'
                                   '[proactive]\nkinds = ["greeting"]\nkinds_version = 3\nimportant_people = []\n')
    added = config.upgrade()
    assert set(added) == {"routines.briefing_at", "notes.folder"}  # study came at 3; D243: no people by default
    text = paths.config_file().read_text()
    assert 'briefing_at = "09:00"' in text and 'wrapup_at = "21:00"' in text  # 21:00 was yours: kept
    assert 'important_people = []' in text and 'folder = "Documents"' in text  # D243: yours to fill
