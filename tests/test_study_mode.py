"""Study mode (v1.37, D203): the session, warnings firmer each time, the put-away at 15 minutes, breaks, "this is
for study", what never counts, and the end summary. Hyprland, Chrome's tabs and the banners are fakes; nothing on
the desktop is moved or closed."""

import asyncio
import time

import pytest

from jarvis.actions import day, focus, registry, study_mode
from jarvis.actions.gate import Outcome
from jarvis.brain.fastpath import rules
from jarvis.core import config
from jarvis.hands import hyprland, media
from jarvis.services import study_push
from tests.test_proactive import FakeConv

M = 60
YOUTUBE = day.Seen("other", "Chrome", "Personal", ("0x2", "Funny cats - YouTube - Google Chrome"))
INSTAGRAM = day.Seen("other", "Chrome", "Personal", ("0x4", "Instagram - Google Chrome"))
LECTURE = day.Seen("study", "Chrome", "Study", ("0x3", "DBMS lecture - Google Chrome"))
PDF = day.Seen("other", "zathura", "", ("0x5", "dbms-notes.pdf"))
JARVIS = day.Seen("other", "jarvis-panel", "", ("0x6", "Jarvis"))
WHATSAPP = day.Seen("other", "chrome-web.whatsapp.com__-Profile_1", "Work", ("0x7", "WhatsApp"))


@pytest.fixture
def session(monkeypatch):
    """A running two-hour session; the banners and the mic are fakes."""
    monkeypatch.setattr(media, "dnd", lambda: False)
    monkeypatch.setattr(media, "set_dnd", lambda on: None)
    monkeypatch.setattr(media, "mic_in_use", lambda: False)
    monkeypatch.setattr(media, "playing_track", lambda: ("", ""))  # nothing plays unless a test says so
    day.forget_loaded()
    said = registry.get("studymode.start").run({"minutes": 120})
    assert said.startswith("Study mode until ") and study_mode.active() and focus.active()
    return study_mode.load()


def look(s: dict, seen: day.Seen, at: float):
    """One look at `at`, as the watcher does it."""
    return study_mode.step(s, seen, study_mode.counts_as(seen, s), at)


def test_warnings_at_two_five_and_eight_then_it_is_put_away_at_ten(session):
    """D212 (owner 11-30): the first warning at 2 minutes, then every 3, put away at 10 (was 2, 7, 12 and 15)."""
    t0 = time.time()
    assert look(session, YOUTUBE, t0) is None  # just opened
    assert look(session, YOUTUBE, t0 + 1 * M) is None
    assert look(session, YOUTUBE, t0 + 2 * M) == ("warn", 1, 2, 8)
    assert look(session, YOUTUBE, t0 + 3 * M) is None  # not on every look
    assert look(session, INSTAGRAM, t0 + 5 * M) == ("warn", 2, 5, 5)  # hopping still counts as one drift
    assert look(session, YOUTUBE, t0 + 8 * M) == ("warn", 3, 8, 2)
    assert look(session, YOUTUBE, t0 + 10 * M) == ("close", "YouTube", 10)
    assert session["warnings"] == 3


def test_the_last_warning_says_one_minute_not_one_minutes():
    """D212: a last warning a minute before the put-away (a changed setting) says "1 minute"."""
    for text in study_push.WARNINGS[3]:
        said = text.format(app="YouTube", drifted=9, left=study_push.in_minutes(1))
        assert "1 minute" in said and "1 minutes" not in said


def test_two_minutes_back_on_study_start_the_count_again(session):
    t0 = time.time()
    look(session, YOUTUBE, t0)
    look(session, LECTURE, t0 + 1 * M)  # a short look back: the count goes on
    assert look(session, YOUTUBE, t0 + 2 * M)[0] == "warn"
    look(session, LECTURE, t0 + 3 * M)
    look(session, LECTURE, t0 + 5 * M)  # two minutes of study: a fresh start
    assert session["drift"] == {} and session["drifted_s"] == pytest.approx(3 * M)
    assert look(session, YOUTUBE, t0 + 6 * M) is None


def test_documents_jarvis_a_call_and_allowed_apps_never_count(session):
    assert study_mode.counts_as(PDF, session) == "study"  # a PDF open in front is reading
    assert study_mode.counts_as(JARVIS, session) == "neutral"
    assert study_mode.counts_as(YOUTUBE, session, in_call=True) == "neutral"
    assert study_mode.counts_as(day.Seen("other", "obsidian", "", ("0x8", "Notes")), session) == "study"
    assert study_mode.counts_as(YOUTUBE, session) == "drift"


def test_this_is_for_study_counts_the_window_in_front(session, monkeypatch):
    monkeypatch.setattr(day, "look", lambda: YOUTUBE)
    said = registry.get("studymode.allow").run({})
    assert said == "Noted, sir: YouTube counts as study until this session ends, and this page from now on."
    assert study_mode.counts_as(YOUTUBE, study_mode.load()) == "study"


LECTURE_TUBE = day.Seen("other", "Chrome", "Personal", ("0x9", "(2) OS Concepts Week 7 - YouTube - Google Chrome"))


@pytest.mark.parametrize("title, course", [
    ("OS Concepts Week 7", "OS Concepts"), ("DBMS - Lecture 12 | IIKT", "DBMS"), ("Maths 2 Lec 3", "Maths 2"),
    ("Python Part 2", "Python"), ("Statistics #5", "Statistics"), ("Linear algebra", "Linear algebra"),
    ("Week 3", ""),
])
def test_the_course_is_the_title_without_its_number(title, course):
    assert study_mode.course_name(title) == course


def test_a_playing_lectures_course_is_remembered_for_good(session, monkeypatch):
    """F242 (11-30 01:23): "OS Concepts Week 7" on YouTube was warned about; "this is study" now teaches its course,
    so next week's video counts too, and undo forgets it again."""
    monkeypatch.setattr(day, "look", lambda: LECTURE_TUBE)
    monkeypatch.setattr(media, "playing_track", lambda: ("OS Concepts Week 7", "IIKT North"))
    spec = registry.get("studymode.allow")
    before = spec.snapshot({})
    assert spec.run({}) == "Noted, sir: OS Concepts counts as study from now on."
    assert "OS Concepts" in config.get("worktime.study_words")
    assert day.kind_of("Personal", "youtube.com", "OS Concepts Week 8 - YouTube - Google Chrome") == "study"
    assert study_mode.load()["allowed"] == []  # not all of YouTube
    spec.run({})
    assert config.get("worktime.study_words").count("OS Concepts") == 1  # said twice, kept once
    spec.undo({}, before)
    assert "OS Concepts" not in config.get("worktime.study_words")


def test_the_first_warning_names_the_video_and_how_to_correct_it(session):
    """F243: the first warning says what to say if it is a lecture; the log line has no page title."""
    conv = FakeConv()
    s = study_mode.load()
    s["drift"] = {"since": time.time() - 2 * M - 5, "warned": 0}
    study_mode.save(s)
    asyncio.run(study_push.guard(conv, LECTURE_TUBE, True, time.time()))
    assert conv.said[0].endswith(" If OS Concepts Week 7 is a lecture, say: this is a lecture.")


def test_a_break_counts_nothing_and_its_end_is_said(session, monkeypatch):
    assert registry.get("studymode.break").run({"minutes": 10}).startswith("A 10-minute break, sir.")
    s = study_mode.load()
    assert look(s, YOUTUBE, time.time() + 20 * M) is None  # nothing counted on a break
    conv = FakeConv()
    later = time.time() + 11 * M
    monkeypatch.setattr(study_mode, "active", lambda now=None: True)
    asyncio.run(study_push.guard(conv, LECTURE, True, later))
    assert conv.said == [study_push.BREAK_OVER]
    asyncio.run(study_push.guard(conv, LECTURE, True, later + 30))
    assert len(conv.said) == 1  # said once


def test_the_watcher_warns_out_loud_through_focus(session):
    conv = FakeConv()
    s = study_mode.load()
    s["drift"] = {"since": time.time() - 2 * M - 5, "warned": 0}
    study_mode.save(s)
    asyncio.run(study_push.guard(conv, YOUTUBE, True, time.time()))
    assert len(conv.said) == 1 and "YouTube" in conv.said[0]  # urgent: it cuts through the focus session


def test_away_from_the_pc_nothing_is_counted(session):
    conv = FakeConv()
    asyncio.run(study_push.guard(conv, YOUTUBE, False, time.time() + 30 * M))
    assert conv.said == [] and study_mode.load()["drift"] == {}


class GateConv(FakeConv):
    """A conversation whose gate runs the action (safety level task)."""

    def __init__(self):
        super().__init__()
        self.submitted = []

    async def submit(self, action):
        self.submitted.append(action)
        return Outcome("done", registry.get(action.kind).run(action.args), kind=action.kind)


def test_at_ten_minutes_a_tab_is_saved_and_emptied_and_study_comes_back(session, monkeypatch):
    window = hyprland.Window("0x2", "chrome", "Funny cats - YouTube - Google Chrome", "2", False, 0, False, 0)
    study_window = hyprland.Window("0x3", "chrome", "DBMS lecture", "1", False, 0, False, 1)
    monkeypatch.setattr(hyprland, "active", lambda: window)
    monkeypatch.setattr(hyprland, "find", lambda address: study_window if address == "0x3" else None)
    brought = []
    monkeypatch.setattr(hyprland, "focus", lambda w: brought.append(w.address))
    monkeypatch.setattr(study_mode.browser, "front_tab", lambda: ("Profile 2", 7, "https://youtube.com/watch?v=1"))
    went = []
    monkeypatch.setattr(study_mode.obu, "navigate", lambda d, tab, url: went.append((d, tab, url)))
    s = study_mode.load()
    s.update(study_window="0x3", drift={"since": time.time() - 10 * M, "warned": 3, "label": "YouTube"})
    study_mode.save(s)
    conv = GateConv()
    asyncio.run(study_push.guard(conv, YOUTUBE, True, time.time()))
    assert [a.kind for a in conv.submitted] == ["studymode.put_away"] and conv.submitted[0].origin == "proactive"
    assert went == [("Profile 2", 7, "about:blank")] and brought == ["0x3"]
    assert conv.reported == ["That's 10 minutes on YouTube, sir. I've put it away. Back to study, please."]
    s = study_mode.load()
    assert s["tabs"][0]["url"] == "https://youtube.com/watch?v=1" and s["drift"] == {}


def test_another_app_is_hidden_and_comes_back_at_the_end(session, monkeypatch):
    game = hyprland.Window("0x9", "steam", "Steam", "3", False, 0, False, 0)
    moved = []
    monkeypatch.setattr(hyprland, "active", lambda: game)
    monkeypatch.setattr(hyprland, "find", lambda address: game if address == "0x9" else None)
    monkeypatch.setattr(hyprland, "move_to_workspace", lambda w, name: moved.append((w.address, name)))

    def no_chrome():
        raise LookupError("Chrome isn't the window in front")
    monkeypatch.setattr(study_mode.browser, "front_tab", no_chrome)
    registry.get("studymode.put_away").run({"label": "Steam", "minutes": 15})
    assert moved == [("0x9", study_mode.HIDDEN)]
    said = registry.get("studymode.stop").run({"reason": "done for today"})  # you can always stop it
    assert said.startswith("Study mode off, sir: ") and moved[-1] == ("0x9", "3") and not study_mode.active()
    assert not focus.active()  # the focus session it started ends with it


def test_whatsapp_is_warned_about_but_never_put_away(session):
    conv = GateConv()
    s = study_mode.load()
    s["drift"] = {"since": time.time() - 15 * M, "warned": 3}
    study_mode.save(s)
    asyncio.run(study_push.guard(conv, WHATSAPP, True, time.time()))
    assert conv.submitted == [] and "WhatsApp" in conv.said[0]


def test_put_away_outside_a_session_changes_nothing():
    with pytest.raises(RuntimeError, match="not in study mode"):
        registry.get("studymode.put_away").run({"label": "YouTube", "minutes": 15})


def test_the_end_by_itself_is_said_with_a_summary(session):
    s = study_mode.load()
    s.update(until=time.time() - 1, warnings=2, tabs=[{"directory": "P", "url": "https://x.com", "title": "X"}])
    study_mode.save(s)
    conv = FakeConv()
    asyncio.run(study_push.guard(conv, LECTURE, True, time.time()))
    assert conv.said[0].startswith("Study mode's over, sir: ") and "2 warnings" in conv.said[0]
    assert "reopen my study tabs" in conv.said[0] and not study_mode.active()
    asyncio.run(study_push.guard(conv, LECTURE, True, time.time()))
    assert len(conv.said) == 1


def test_lengths_out_of_range_are_refused():
    with pytest.raises(ValueError):
        study_mode._check_start({"minutes": 9999})
    with pytest.raises(ValueError):
        study_mode._check_start({"until": time.time() - 60})


@pytest.mark.parametrize("text,kind,args", [
    ("study mode for two hours", "studymode.start", {"minutes": 120}),
    ("start study mode", "studymode.start", {}),
    ("stop study mode", "studymode.stop", {}),
    ("am i in study mode", "studymode.status", {}),
    ("give me a ten minute break", "studymode.break", {"minutes": 10}),
    ("i need a break", "studymode.break", {}),
    ("that's for study", "studymode.allow", {}),
    ("this is lecture which i am playing right", "studymode.allow", {}),  # F241: "… right now", as heard
    ("this is a lecture", "studymode.allow", {}),
    ("this video is a lecture", "studymode.allow", {}),
    ("i am studying this", "studymode.allow", {}),
    ("reopen my study tabs", "studymode.reopen", {}),
    ("this isn't study", "studymode.not_study", {}),  # F302
    ("this is not for study", "studymode.not_study", {}),  # never "this is for study"
    ("that's not a lecture", "studymode.not_study", {}),
    ("this doesn't count as study", "studymode.not_study", {}),
    ("i'm not studying", "studymode.not_study", {}),
])
def test_the_voice_rules(text, kind, args):
    assert rules.match(text) == (kind, args)


def test_take_a_break_stays_the_standby_word_and_a_coffee_break_goes_to_claude():
    assert rules.match("give me a coffee break") is None
    assert rules.match("take a break") != ("studymode.break", {})


def test_the_end_line_says_the_session_and_the_day_apart(session):
    """F232: "40 minutes" read like the day's study while the panel said 3 hours 8 minutes."""
    s = study_mode.load()
    now = time.time()
    s.update(since=now - 1 - 69 * M, until=now - 1, studied_from=7770.0)  # 14:51 to 16:00
    study_mode.save(s)
    day.today()["study"] = 7770.0 + 40 * M  # the day in memory, as the watcher keeps it
    said = study_mode.summary(study_mode.load())
    assert said.startswith("40 minutes of study out of 1 hour 9 minutes, 2 hours 49 minutes today by ")


@pytest.mark.parametrize("said,hour,minute", [("16:00", 16, 0), ("4 pm", 16, 0), ("4:30pm", 16, 30),
                                              ("9 a.m.", 9, 0), ("16", 16, 0)])
def test_a_clock_time_is_taken_for_until(said, hour, minute):
    """F234: Claude sent "16:00" for "till 4 pm" and the start failed."""
    from datetime import datetime
    end = datetime.fromtimestamp(focus.end_time(said))
    assert (end.hour, end.minute) == (hour, minute) and end > datetime.now()
    assert focus.end_time(1795948245.5) == 1795948245.5  # epoch seconds stay as they are
    with pytest.raises(ValueError):
        focus.end_time("teatime")


def test_study_mode_till_a_time_from_claude_starts(session):
    """F234: the start Claude sent at 14:51 on 2026-11-29, now accepted."""
    soon = time.strftime("%H:%M", time.localtime(time.time() + 60 * M))  # an hour from now, as a clock time
    study_mode._check_start({"until": soon})
    assert registry.get("studymode.start").run({"until": soon}).startswith(f"Study mode until {soon}")


@pytest.mark.parametrize("text", ["turn on study mode for till 4 pm only", "study mode for till 4 pm"])
def test_for_till_and_only_are_understood(text):
    """F234: "turn on study mode for till 4 pm only" went to Claude."""
    kind, args = rules.match(text)
    assert kind == "studymode.start" and "until" in args


@pytest.mark.parametrize("text, expected", [
    ("Turn on study mode for next 2 hours.", ("studymode.start", {"minutes": 120})),  # the owner's words, 23:50
    ("turn on study mode for the next hour", ("studymode.start", {"minutes": 60})),
    ("start focus for the next 30 minutes", ("focus.start", {"minutes": 30})),
])
def test_for_the_next_hours_is_understood(text, expected):
    """F240 (11-29 23:50): "for next 2 hours" went to Claude, and Claude's call failed."""
    assert rules.match(text) == expected


def test_claude_sending_an_action_as_the_routine_op_still_runs_it():
    """F240: an op that is an action's kind (run_action's job) runs as that action; any other op is a clear error,
    never a bare KeyError."""
    from jarvis.brain.claude import tools
    found = tools.to_actions("routine", {"op": "studymode.start", "minutes": 120})
    assert [(a.kind, a.args) for a in found] == [("studymode.start", {"minutes": 120})]
    with pytest.raises(ValueError, match="run_action"):
        tools.to_actions("routine", {"op": "teatime"})
    with pytest.raises(KeyError):  # not an action at all: the tool's error, as before
        tools.to_actions("routine", {"op": "no.such_action"})


def test_a_tool_call_that_cannot_run_is_logged(caplog):
    """F240: the failed call at 23:50 was told only to Claude; the log now says which tool, op and why."""
    from types import SimpleNamespace

    from jarvis.services import brain_turn
    conv = SimpleNamespace(current={})
    with caplog.at_level("WARNING"):
        text, failed = asyncio.run(brain_turn._run_step(conv, "routine", {"op": "teatime", "name": "my words"}))
    assert failed and text.startswith("error")
    assert "tool routine" in caplog.text and "op 'teatime'" in caplog.text and "my words" not in caplog.text


def test_reading_an_answer_counts_as_study_and_ends_a_drift(session):
    """F280 (12-02 14:24): the reader drew a warning while the owner read an answer about the assignment. It counts as
    study, so it ends a drift too; but a put-away still goes back to the assignment, not to the reader."""
    reader = day.Seen("study", "Answer reader", "", ("0x8", "Answers"))
    t0 = time.time()
    look(session, LECTURE, t0)
    for minute in range(1, 12):
        assert look(session, reader, t0 + minute * M) is None
    assert session["warnings"] == 0 and session["study_window"] == "0x3"
    look(session, YOUTUBE, t0 + 12 * M)
    look(session, reader, t0 + 13 * M)
    assert look(session, reader, t0 + 13 * M + study_mode.RESET_S) is None
    assert session["drift"] == {}


PRACTICE = day.Seen("other", "Chrome", "Personal",
                    ("0xa", "Practice OSConcepts questions : Introduction To Deep Learning 06 Apr 26 - َQuizHub - "
                            "Google Chrome"), "quizhub.example")
CHATGPT = day.Seen("other", "Chrome", "Personal", ("0xb", "BLEU score example - ChatGPT - Google Chrome"),
                   "chatgpt.com")


def test_practice_questions_and_study_sites_count_as_study_but_never_in_work(monkeypatch):
    """F300 (the owner, 12-04): a day of PYQ practice in Personal counted 0 minutes of study. A practice page's title
    has a study word now ("Practice … questions"), and a site in worktime.study_sites is study whatever its title
    (ChatGPT names a chat after its question). The Work profile stays work: the limit can't be dodged."""
    words = config.DEFAULTS["worktime"]["study_words"]
    monkeypatch.setattr(config, "get", lambda key: {"worktime.study_words": words,
                                                    "worktime.study_sites": ["chatgpt.com"],
                                                    "worktime.profiles": ["Work"]}.get(key))
    assert day.kind_of("Personal", "quizhub.example", PRACTICE.key[1]) == "study"
    assert day.kind_of("Personal", "", "Gate 2024 PYQs solved - Google Chrome") == "study"
    assert day.kind_of("Personal", "chatgpt.com", CHATGPT.key[1]) == "study"
    assert day.kind_of("Personal", "www.chatgpt.com", "New chat - Google Chrome") == "study"
    assert day.kind_of("Personal", "youtube.com", "Funny cats - YouTube - Google Chrome") == "other"
    assert day.kind_of("Personal", "", "An example of a cat - Google Chrome") == "other"  # "exam" is a whole word
    assert day.kind_of("Work", "chatgpt.com", CHATGPT.key[1]) == "work"


def test_this_is_for_study_remembers_a_site_for_good_even_outside_study_mode(monkeypatch):
    """F300: "these count under study" in front of the practice site was kept only until the session ended, and the
    day's study time never saw it. A site is now a study site for good (in study mode or not); the spoken name has no
    stray mark ("َQuizHub" starts with an Arabic vowel sign); undo forgets it. YouTube is never a study site
    (F242); only that page is remembered (F301)."""
    monkeypatch.setattr(media, "playing_track", lambda: ("", ""))
    monkeypatch.setattr(day, "look", lambda: PRACTICE)
    assert not study_mode.active()
    spec = registry.get("studymode.allow")
    before = spec.snapshot({})
    assert spec.run({}) == "Noted, sir: QuizHub counts as study from now on."
    assert config.get("worktime.study_sites") == ["quizhub.example"]
    assert day.kind_of("Personal", "quizhub.example", "Results - QuizHub - Google Chrome") == "study"
    spec.run({})
    assert config.get("worktime.study_sites") == ["quizhub.example"]  # said twice, kept once
    spec.undo({}, before)
    assert config.get("worktime.study_sites") == []
    tube = day.Seen("other", "Chrome", "Personal", YOUTUBE.key, "www.youtube.com")
    monkeypatch.setattr(day, "look", lambda: tube)
    assert spec.run({}) == "Noted, sir: this YouTube page counts as study from now on."  # F301: this page only
    assert config.get("worktime.study_sites") == [] and day.judged(tube) == "study"  # never all of YouTube


def test_what_study_mode_counts_as_study_counts_in_the_days_study_time(session, monkeypatch):
    """F300: during study mode an app you allowed, or a PDF in front, was study for the warnings but "other" in the
    day's time, so a session of practice showed 0 minutes of study. Now both agree; outside study mode a PDF is
    still other (it could be anything)."""
    from jarvis.services import proactive
    obsidian = day.Seen("other", "obsidian", "", ("0x8", "Notes"))
    monkeypatch.setattr(day, "look", lambda: obsidian)
    registry.get("studymode.allow").run({})  # an app: until the session ends
    watch = proactive.Watch()
    assert asyncio.run(proactive._studying(watch, obsidian)).kind == "study"
    assert asyncio.run(proactive._studying(watch, PDF)).kind == "study"
    assert asyncio.run(proactive._studying(watch, YOUTUBE)).kind == "other"
    registry.get("studymode.stop").run({"reason": "done for today"})
    assert asyncio.run(proactive._studying(watch, PDF)).kind == "other"


def test_any_window_the_rules_leave_as_other_is_judged_once_by_its_title(monkeypatch):
    """F301 (the owner, 12-04: "the study count should be done system wide"): a VLC lecture without a study word,
    a PDF or a question in the Claude app counted as other. Claude Haiku judges such a window from its app, site and
    title only, once per title (the unread count and the browser's name left out), and day.look() then counts it."""
    from jarvis.brain import orchestrator
    from jarvis.services import study_judge
    asked = []

    async def answer(system, text, model="haiku"):
        asked.append(text)
        return "Study." if "Backprop" in text else "other"
    monkeypatch.setattr(orchestrator, "ask_once", answer)
    study_judge._STATE.update(busy=False, asked=[], paused_until=0.0)
    vlc = day.Seen("other", "vlc", "", ("0xc", "Backprop by hand.mp4 - VLC media player"))
    cats = day.Seen("other", "Chrome", "Personal", ("0xd", "(3) Funny cats - YouTube - Google Chrome"), "youtube.com")
    now = time.time()
    assert study_judge.needs(vlc, now) and asyncio.run(study_judge.judge(vlc)) == "study"
    assert asyncio.run(study_judge.judge(cats)) == "other"
    assert asked[1] == "App: Chrome\nSite: youtube.com\nTitle: Funny cats - YouTube"  # no screen, no page
    assert day.judged(vlc) == "study" and not study_judge.needs(vlc, now)  # never asked twice
    assert not study_judge.needs(day.Seen("other", "Chrome", "Personal", ("0xe", "(4) Funny cats - YouTube - "
                                                                           "Google Chrome")), now)
    # never work, never Jarvis's own windows, never a window that is already study
    assert not study_judge.needs(day.Seen("work", "Chrome", "Work", ("0xf", "Jira")), now)
    assert not study_judge.needs(day.Seen("other", "jarvis-panel", "", ("0x6", "Jarvis")), now)
    assert not study_judge.needs(LECTURE, now)
    # day.look() counts a judged window as study from then on
    monkeypatch.setattr(hyprland, "active", lambda: hyprland.Window("0xc", "vlc", vlc.key[1], "1", False, 0, False, 0))
    day.forget_look()
    assert day.look().kind == "study"
    # off: nothing is sent
    monkeypatch.setattr(config, "get", lambda key: False if key == "worktime.study_judge" else None)
    assert not study_judge.needs(day.Seen("other", "vlc", "", ("0x10", "New film.mp4")), now)


def test_the_judge_stays_rare_and_pauses_after_a_failure(monkeypatch):
    """F301: ask_once is the voice brain's own channel; a failure there rests it. So the judge asks one question at
    a time, at most MAX_PER_HOUR, and after a failure waits PAUSE_AFTER_FAIL_S. An odd answer is not kept."""
    from jarvis.brain import orchestrator
    from jarvis.services import study_judge

    async def down(system, text, model="haiku"):
        raise orchestrator.BrainError("Claude is down")
    monkeypatch.setattr(orchestrator, "ask_once", down)
    study_judge._STATE.update(busy=False, asked=[], paused_until=0.0)
    pdf = day.Seen("other", "zathura", "", ("0x11", "unit-3-rnn.pdf"))
    now = time.time()
    assert asyncio.run(study_judge.judge(pdf)) == "" and day.judged(pdf) == ""
    assert not study_judge.needs(pdf, now) and study_judge.needs(pdf, now + study_judge.PAUSE_AFTER_FAIL_S + 1)

    async def chatty(system, text, model="haiku"):
        return "It looks like study material about RNNs."
    monkeypatch.setattr(orchestrator, "ask_once", chatty)
    assert asyncio.run(study_judge.judge(pdf)) == "" and day.judged(pdf) == ""
    study_judge._STATE.update(paused_until=0.0, asked=[now] * study_judge.MAX_PER_HOUR)
    assert not study_judge.needs(pdf, now)  # the hour's questions are used up
    study_judge._STATE.update(asked=[], busy=True)
    assert not study_judge.needs(pdf, now)  # one at a time
    study_judge._STATE.update(busy=False)


def test_this_is_for_study_overrides_the_judges_verdict_for_an_app(monkeypatch):
    """F301: the judge said a VLC title is other; "this is for study" in front of it makes it study for good, even
    outside study mode, and undo gives the judge's verdict back."""
    monkeypatch.setattr(media, "playing_track", lambda: ("", ""))
    vlc = day.Seen("other", "vlc", "", ("0x12", "week-4.mkv - VLC media player"))
    day.remember(vlc, "other")
    monkeypatch.setattr(day, "look", lambda: vlc)
    spec = registry.get("studymode.allow")
    before = spec.snapshot({})
    assert spec.run({}) == "Noted, sir: this vlc window counts as study from now on."
    assert day.judged(vlc) == "study"
    spec.undo({}, before)
    assert day.judged(vlc) == "other"


def test_this_isnt_study_wins_over_the_rules_and_the_judge_but_never_over_work(monkeypatch):
    """F302 (the owner, 12-04): the study judge (F301) could call a window study wrongly and nothing said otherwise.
    "This isn't study" makes the window's title other for good: over Claude's verdict, a study word in the title and
    a study site, and in study mode it is a drift again even if it was allowed. Work stays work; undo puts it back."""
    monkeypatch.setattr(media, "playing_track", lambda: ("", ""))
    monkeypatch.setattr(media, "dnd", lambda: False)
    monkeypatch.setattr(media, "set_dnd", lambda on: None)
    config.set_value("worktime.study_sites", ["quizhub.example"])
    practice = hyprland.Window("0xa", "google-chrome", PRACTICE.key[1], "1", False, 0, False, 0)
    monkeypatch.setattr(hyprland, "active", lambda: practice)
    # Chrome's profile and site for the window, as Open Browser Use would say them
    monkeypatch.setattr("jarvis.actions.day_look.chrome_profile", lambda window: ("Personal", "quizhub.example"))
    day.forget_look()
    assert day.look().kind == "study"  # a study site and a study word
    registry.get("studymode.start").run({"minutes": 60})
    registry.get("studymode.allow").run({})  # first said it was study …
    spec = registry.get("studymode.not_study")
    before = spec.snapshot({})
    assert spec.run({}) == "Noted, sir: this QuizHub page doesn't count as study from now on."
    seen = day.look()
    assert seen.kind == "other" and day.judged(seen) == "other"
    assert study_mode.counts_as(seen, study_mode.load()) == "drift"  # a drift again in study mode
    spec.undo({}, before)
    assert day.look().kind == "study"
    # a PDF: study by study mode's own rule, not after "this isn't study"
    monkeypatch.setattr(day, "look", lambda: PDF)
    spec.run({})
    assert study_mode.counts_as(PDF, study_mode.load()) == "drift"
    monkeypatch.setattr(day, "look", lambda: day.Seen("work", "Chrome", "Work", ("0xf", "Jira")))
    assert spec.run({}) == "That's work, sir: it never counts as study."


def test_stopping_study_mode_asks_why_first_but_never_locks_it(session, monkeypatch):
    """F303 (the owner, 12-04: "turn off study mode … it won't ask why you are turning it off … it's not that much
    strict"): a stop without a reason asks why and says what is left; a reason ends it and is kept. Never locked
    (D203): a second "stop study mode" within three minutes ends it, and in the last five minutes it just ends."""
    stop = registry.get("studymode.stop")
    said = stop.run({})
    assert said.startswith("Study mode has ") and "Why do you want to stop?" in said and "break" in said
    assert study_mode.active() and study_mode.asked_why()
    assert stop.run({"reason": "dinner"}).startswith("Study mode off, sir: ")
    assert study_mode.load()["stop_reason"] == "dinner" and not study_mode.asked_why()
    # asked twice: it ends
    registry.get("studymode.start").run({"minutes": 60})
    stop.run({})
    assert stop.run({}).startswith("Study mode off, sir: ") and study_mode.load()["stop_reason"] == "asked twice"
    # the question goes stale after three minutes: then it asks again
    registry.get("studymode.start").run({"minutes": 60})
    stop.run({})
    s = study_mode.load()
    s["asked_why"] -= study_mode.ASK_WHY_S + 1
    study_mode.save(s)
    assert "Why do you want to stop?" in stop.run({})
    # nearly over: no question
    s = study_mode.load()
    s.pop("asked_why")
    s["until"] = time.time() + 4 * M
    study_mode.save(s)
    assert stop.run({}).startswith("Study mode off, sir: ")


def test_the_answer_to_why_goes_to_claude_with_how_to_judge_it(session, monkeypatch):
    """F303: the next words after "why do you want to stop?" reach Claude with a note: a real reason ends it, a
    distraction gets one push-back. "Stop study mode because I'm going for dinner" is not a fast rule, so it goes to
    Claude with its reason too."""
    from jarvis.brain import orchestrator
    from jarvis.services import brain_turn
    notes = []
    monkeypatch.setattr(orchestrator, "note", notes.append)
    registry.get("studymode.stop").run({})
    # the turn stops right after the notes: only they matter here
    monkeypatch.setattr(orchestrator, "about_screen", lambda text: (_ for _ in ()).throw(RuntimeError("stop here")))
    with pytest.raises(RuntimeError):
        asyncio.run(brain_turn.think(None, "because i'm going for dinner", "voice"))
    assert brain_turn.STOP_WHY in notes and "studymode.stop with reason" in brain_turn.STOP_WHY
    assert rules.match("stop study mode because i'm going for dinner") is None
