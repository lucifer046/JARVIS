"""The day at the PC (v1.35, D183): which Chrome profile a window is, work / study / other (WhatsApp never work),
today's totals and the midnight restart, the work limit's actions, the no-cheat rule, "not now", and the rules.
Chrome, Open Browser Use and Hyprland are faked; nothing touches the desktop."""

import asyncio
import json
import time
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from jarvis.actions import builtin, day, policy, registry
from jarvis.actions.registry import Action
from jarvis.brain.fastpath import day_rules, rules
from jarvis.browser import obu, profiles
from jarvis.core import config, paths
from jarvis.hands import hyprland
from jarvis.ipc.commands import Commands

PROFILES = {"Default": "Personal", "Profile 1": "Work", "Profile 2": "Study"}
TABS = {"Default": [{"id": 1, "title": "YouTube", "url": "https://www.youtube.com/"}],
        "Profile 1": [{"id": 2, "title": "Council agenda - Google Docs", "url": "https://docs.google.com/d/1"},
                      {"id": 3, "title": "WhatsApp", "url": "https://web.whatsapp.com/"},
                      {"id": 4, "title": "YouTube", "url": "https://www.youtube.com/"}],
        "Profile 2": [{"id": 5, "title": "DBMS notes", "url": "https://notes.example.com/dbms"}]}


def window(title: str, app: str = "google-chrome", address: str = "0x1") -> hyprland.Window:
    """A fake window as Hyprland reports it."""
    return hyprland.Window(address, app, title, "1", False, 0, False, 0)


@pytest.fixture
def chrome(monkeypatch):
    """Three Chrome profiles in a fake Local State, all connected, with the tabs above; counts each tab lookup."""
    root = profiles.config_home() / "google-chrome"
    root.mkdir(parents=True)
    root.joinpath("Local State").write_text(json.dumps(
        {"profile": {"info_cache": {d: {"name": n} for d, n in PROFILES.items()}}}))
    lookups = []
    monkeypatch.setattr(obu, "connected", lambda: [{"directory": d, "displayName": n, "socketPath": "/x"}
                                                   for d, n in PROFILES.items()])

    def user_tabs(directory):
        lookups.append(directory)
        return TABS[directory]
    monkeypatch.setattr(obu, "user_tabs", user_tabs)
    day.forget_loaded()
    yield lookups
    day.forget_loaded()


# ---------- which profile, which kind ----------

def test_a_chrome_window_is_matched_to_its_profile_by_the_tab_title(chrome):
    assert day.chrome_profile(window("Council agenda - Google Docs - Google Chrome")) == ("Work", "docs.google.com")
    assert day.chrome_profile(window("DBMS notes - Google Chrome")) == ("Study", "notes.example.com")
    # open in two profiles: the profile that used it most recently (Personal: its first tab) is the one in front
    assert day.chrome_profile(window("YouTube - Google Chrome"))[0] == "Personal"
    assert day.chrome_profile(window("Something else - Google Chrome")) == ("", "")


def test_work_study_and_other_whatsapp_is_never_work(chrome):
    assert day.kind_of("Work", "docs.google.com") == "work"
    assert day.kind_of("work", "web.whatsapp.com") == "other"  # WhatsApp runs in the Work profile, but isn't work
    assert day.kind_of("Study", "notes.example.com") == "study"
    assert day.kind_of("Personal", "www.youtube.com") == "other"
    # the WhatsApp web app says its profile in its window class
    app = window("WhatsApp", app="chrome-web.whatsapp.com__-Profile_1")
    assert day.chrome_profile(app) == ("Work", "web.whatsapp.com")


def test_a_lecture_counts_as_study_by_its_title_but_never_in_work():
    lecture = "(803) OS Concepts - Live Session Week 5 - YouTube - Google Chrome"
    assert day.kind_of("Personal", "www.youtube.com", lecture) == "study"  # the owner's lectures are in Personal
    assert day.kind_of("Personal", "www.youtube.com", "Linear Algebra Lectures - YouTube") == "study"  # a plural
    assert day.kind_of("Personal", "www.youtube.com", "Lofi beats - YouTube") == "other"
    assert day.kind_of("Personal", "www.coursera.org", "Coursera | Home") == "other"  # a whole word only
    assert day.kind_of("Work", "docs.google.com", "Course fees - Council") == "work"  # no dodging by a title
    config.set_value("worktime.study_words", [])
    assert day.kind_of("Personal", "www.youtube.com", lecture) == "other"


def test_look_asks_chrome_again_only_when_the_window_changes(chrome, monkeypatch):
    front = {"w": window("Council agenda - Google Docs - Google Chrome")}
    monkeypatch.setattr(hyprland, "active", lambda: front["w"])
    assert day.look().kind == "work" and day.look().profile == "Work"
    asked = len(chrome)
    assert day.look().kind == "work" and len(chrome) == asked  # the same window and title: no new lookup
    front["w"] = window("Visual Studio Code", app="Code", address="0x2")
    assert day.look() == day.Seen("other", "Code", "", ("0x2", "Visual Studio Code"))
    monkeypatch.setattr(hyprland, "active", lambda: None)
    assert day.look().kind == "none"


# ---------- today's totals ----------

def test_totals_are_saved_kept_after_a_restart_and_start_again_at_midnight(monkeypatch):
    day.forget_loaded()
    day.add("work", 30, "Chrome")
    day.add("work", 30, "Chrome")
    day.add("study", 30, "Chrome")
    day.add("none", 30)  # no window in front: not counted
    day.save()
    day.forget_loaded()  # a restart
    found = day.today()
    assert (found["work"], found["study"], found["apps"]["Chrome"]) == (60, 30, 90)
    first = found["date"]

    class Tomorrow(date):
        """The clock after midnight."""
        @classmethod
        def today(cls):
            return date.fromisoformat(first) + timedelta(days=1)
    monkeypatch.setattr(day, "date", Tomorrow)
    assert day.today()["work"] == 0 and day.today()["date"] != first  # the limit starts again at midnight
    old = paths.folder("data") / "day" / "2000-01-01.json"
    old.write_text("{}")
    day.save()
    assert not old.exists()  # older than 60 days: dropped


def test_status_limit_and_spoken_times():
    day.forget_loaded()
    config.set_value("worktime.enabled", True)
    config.set_value("worktime.limit_minutes", 60)
    day.add("work", 3000)
    found = day.status()
    assert found["on"] and not found["reached"] and found["limit_s"] == 3600
    assert registry.get("day.status").run({}) == \
        "Today: 50 minutes of work (10 minutes left of your 1 hour), and under a minute of study."
    day.add("work", 900)
    assert day.status()["reached"]
    assert "your work time is up" in registry.get("day.status").run({})
    assert day.spoken(3900) == "1 hour 5 minutes" and day.spoken(7200) == "2 hours"


# ---------- the work limit's actions ----------

def test_a_snooze_is_twenty_minutes_twice_a_day_and_can_be_undone():
    day.forget_loaded()
    config.set_value("worktime.limit_minutes", 60)
    snooze = registry.get("worktime.snooze")
    assert snooze.run({}).startswith("Twenty more minutes") and day.limit_s() == 80 * 60
    snooze.run({})
    assert snooze.run({}).startswith("No more extensions today") and day.limit_s() == 100 * 60
    snooze.undo({}, 1)
    assert day.limit_s() == 80 * 60


def test_the_no_cheat_rule_once_the_limit_is_used_up():
    day.forget_loaded()
    config.set_value("worktime.enabled", True)
    config.set_value("worktime.limit_minutes", 30)
    assert not day.loosens("worktime.enabled", False)  # not used up yet: switch it off freely
    day.add("work", 1900)
    assert day.loosens("worktime.enabled", False) and day.loosens("worktime.limit_minutes", 45)
    assert not day.loosens("worktime.limit_minutes", 20) and not day.loosens("worktime.repeat_minutes", 30)
    # F194: shrinking what counts as work loosens it too; widening it doesn't
    assert day.loosens("worktime.profiles", [])
    assert day.loosens("worktime.exclude", ["web.whatsapp.com", "docs.google.com"])
    assert not day.loosens("worktime.profiles", ["Work", "Council"]) and not day.loosens("worktime.exclude", [])
    assert not day.loosens("worktime.study_words", ["council"])  # study words never touch the Work profile
    # by voice or Claude: asks at every level, free too
    setting = registry.get("jarvis.setting")
    verdict = policy.classify(Action("jarvis.setting", {"key": "worktime.enabled", "value": False}, "voice"),
                              setting, "free")
    assert verdict.decision == "CONFIRM"
    tighter = Action("jarvis.setting", {"key": "worktime.limit_minutes", "value": 20}, "voice")
    assert policy.classify(tighter, setting, "free").decision == "ALLOW"
    off = registry.get("worktime.today_off")
    assert policy.classify(Action("worktime.today_off", {}, "voice"), off, "free").decision == "CONFIRM"
    # from a phone: refused unless signed with the fingerprint
    commands = SimpleNamespace(conv=SimpleNamespace(apply_setting=lambda k, v: None))
    with pytest.raises(PermissionError, match="fingerprint"):
        asyncio.run(Commands.cmd_set(commands, {"key": "worktime.enabled", "value": False}, "remote:phone1"))
    assert asyncio.run(Commands.cmd_set(commands, {"key": "worktime.enabled", "value": False}, "signed:phone1")) \
        == {"worktime.enabled": False}
    assert builtin.SETTING_HOOKS == []  # (nothing left behind for the next test)


def test_put_away_closes_only_the_work_windows_and_reopen_brings_the_tabs_back(chrome, monkeypatch):
    shown = [window("Council agenda - Google Docs - Google Chrome", address="0x1"),
             window("WhatsApp", app="chrome-web.whatsapp.com__-Profile_1", address="0x2"),
             window("DBMS notes - Google Chrome", address="0x3"), window("Code", app="Code", address="0x4")]
    closed, launched = [], []
    monkeypatch.setattr(hyprland, "windows", lambda hidden=False: shown)
    monkeypatch.setattr(hyprland, "close", lambda w: closed.append(w.address))
    monkeypatch.setattr(obu, "launch", lambda directory, browser="chrome", urls=(): launched.append((directory, urls)))
    spec = registry.get("worktime.put_away")
    saved = spec.snapshot({})
    assert saved == {"Profile 1": [{"title": "Council agenda - Google Docs", "url": "https://docs.google.com/d/1"},
                                   {"title": "YouTube", "url": "https://www.youtube.com/"}]}  # no WhatsApp tab
    assert spec.run({}).startswith("Put away: 1 work window with 2 tabs")
    assert closed == ["0x1"]  # never WhatsApp, the Study window or another app
    assert registry.get("worktime.reopen").run({}) == "Opened 2 work tabs again."
    assert launched == [("Profile 1", ["https://docs.google.com/d/1", "https://www.youtube.com/"])]
    with pytest.raises(ValueError, match="no work windows"):
        spec.check({"profile": "no-such-profile"})  # the registry's example closes nothing


# ---------- "not now" ----------

def test_not_now_quiets_a_kind_for_the_day_and_the_third_time_turns_it_off(monkeypatch):
    quiet = registry.get("proactive.quiet")
    assert quiet.run({}) == "There's nothing to quiet right now."
    day.LAST_SAID.update(kind="worklimit", at=time.time())
    assert "can't be hushed" in quiet.run({})  # the no-cheat rule: snooze or switch off, never hush
    for answer in ("No more breaks today", "No more breaks today"):
        day.LAST_SAID.update(kind="break", at=time.time())
        assert answer in quiet.run({})
    assert day.quiet_today("break") and not day.quiet_today("late")
    day.LAST_SAID.update(kind="break", at=time.time())
    assert "I'll stop mentioning breaks" in quiet.run({})
    assert "break" not in config.get("proactive.kinds")
    day.LAST_SAID.update(kind="late", at=time.time() - 600)  # said ten minutes ago: too long ago for "not now"
    assert quiet.run({}) == "There's nothing to quiet right now."


# ---------- the rules ----------

@pytest.mark.parametrize("words, expected", [
    ("How long have I worked today?", ("day.status", {})),
    ("how much time did I spend on council work today", ("day.status", {})),
    ("how much did I study today", ("day.status", {"what": "study"})),
    # F196: the owner's own words on the first live day, wrapped in "tell me" / "i need to know"
    ("Tell me what's my current work time?", ("day.status", {})),
    ("I need to know how long I was working today.", ("day.status", {})),
    ("how many hours have I worked today", ("day.status", {})),
    ("How much work time is left?", ("day.status", {})),
    ("tell me how long I have been studying", ("day.status", {"what": "study"})),
    ("Give me twenty more minutes", ("worktime.snooze", {})),
    ("snooze the work limit", ("worktime.snooze", {})),
    ("set my work limit to 4 hours", ("jarvis.setting", {"key": "worktime.limit_minutes", "value": 240})),
    ("change my work limit to two and a half hours",
     ("jarvis.setting", {"key": "worktime.limit_minutes", "value": 150})),
    ("set the work limit to 90 minutes", ("jarvis.setting", {"key": "worktime.limit_minutes", "value": 90})),
    ("turn off the work limit for today", ("worktime.today_off", {})),
    ("turn on the work limit", ("jarvis.setting", {"key": "worktime.enabled", "value": True})),
    ("work limit off", ("jarvis.setting", {"key": "worktime.enabled", "value": False})),
    ("put my work away", ("worktime.put_away", {})),
    ("reopen my work tabs", ("worktime.reopen", {})),
    ("Not now, Jarvis.", ("proactive.quiet", {})),
    ("not right now", ("proactive.quiet", {})),
])
def test_the_day_rules(words, expected):
    assert rules.match(words) == expected


def test_the_day_rules_never_guess():
    assert rules.match("give me ten more minutes") is None  # a snooze is twenty: Claude answers this one
    assert rules.match("tell me a joke") is None and rules.match("how long does it take to work") is None
    assert day_rules.minutes("four hours") == 240 and day_rules.minutes("half an hour") == 30
    assert day_rules.minutes("lots") is None and rules.match("set my work limit to lots") is None


def test_claude_can_read_the_day_itself():
    # F197: Claude answered "I don't have a work-time tracker" and gave the uptime: the routine tool now has op day
    from jarvis.brain.claude import tools
    assert [(a.kind, a.args) for a in tools.to_actions("routine", {"op": "day"})] == [("day.status", {})]
    study = tools.to_actions("routine", {"op": "day", "what": "study"})
    assert [(a.kind, a.args) for a in study] == [("day.status", {"what": "study"})]
