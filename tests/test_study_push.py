"""The study goal (v1.36, D200; D325): the pace of today's goal (the mind reads it and decides when to push), "no
study today" (F321), and a saved config brought up to date once (the old kinds become the mind's settings). Today's
numbers are fakes; nothing is spoken or started."""

from datetime import datetime

import pytest

from jarvis.actions import day
from jarvis.core import config, paths
from jarvis.services import study_push

H = 3600


def at(hour: int, minute: int = 0) -> float:
    return datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0).timestamp()


def test_the_goal_is_spread_over_the_day():
    day.forget_loaded()
    day.today()["active_from"] = at(8)
    expected, goal, end = study_push.pace(0, at(15, 30))
    assert goal == 2 * H and end == at(22) and expected == pytest.approx(H)  # 9:00-22:00, half way
    day.today()["active_from"] = at(14)  # arrived at two: the day starts then
    assert study_push.pace(0, at(18))[0] == pytest.approx(H)
    config.set_value("worktime.study_goal_minutes", 0)
    assert study_push.pace(0, at(18)) is None  # no goal


def test_no_study_today_is_kept_for_the_day():
    day.forget_loaded()
    reply = day._study_off({})
    assert day.today()["study_off"] is True and "rest of today" in reply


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


def test_old_kinds_become_the_minds_settings_once():
    """D325: the kinds go; what they meant is kept. Presence off = no lock on leaving; screen on = watch_screen; the
    important people become a line of your guide; the old numbers are removed."""
    paths.config_file().write_text('[proactive]\nkinds = ["greeting", "screen"]\nkinds_version = 5\n'
                                   'important_people = ["Rekha Verma", "Rahul"]\nbreak_minutes = 90\n'
                                   '[worktime]\nstudy_push_minutes = 30\n')
    added = config.upgrade()
    assert set(added) == {"proactive.watch_screen", "proactive.lock_on_leave", "proactive.guide"}
    assert config.upgrade() == []  # once
    text = paths.config_file().read_text()
    assert "kinds = " not in text and "break_minutes" not in text and "study_push_minutes" not in text
    assert config.get("proactive.watch_screen") is True and config.get("proactive.lock_on_leave") is False
    assert config.get("proactive.guide") == "Messages from these people matter to me: Rekha Verma, Rahul."


def test_an_old_list_without_presence_still_locks_on_leaving_when_it_predates_it():
    """A config from before v1.36 never had "presence" in its list: it was added on by default, so it stays on."""
    paths.config_file().write_text('[proactive]\nkinds = ["greeting", "welcome"]\nkinds_version = 1\n')
    assert "proactive.lock_on_leave" not in config.upgrade()
    assert config.get("proactive.lock_on_leave") is True


def test_blank_saved_settings_get_the_new_defaults_and_set_ones_stay():
    """D201: a field still blank in a saved config gets its default once; a value you set is never touched."""
    paths.config_file().write_text('[routines]\nbriefing_at = ""\nwrapup_at = "21:00"\n[notes]\nfolder = ""\n'
                                   '[proactive]\nkinds = ["greeting", "presence"]\nkinds_version = 3\n')
    added = config.upgrade()
    assert set(added) == {"routines.briefing_at", "notes.folder"}
    text = paths.config_file().read_text()
    assert 'briefing_at = "09:00"' in text and 'wrapup_at = "21:00"' in text  # 21:00 was yours: kept
    assert 'folder = "Documents"' in text
