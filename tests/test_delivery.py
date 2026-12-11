"""v1.36 part 1 (D198): the delivery router. Everything Jarvis says by itself has an urgency; the moment (a call, a
screen share, a film, a focus session, away) decides whether it is said now or held, and what was held is said as
one summary afterwards. The conversation, the screen share and the speaker are fakes; nothing is spoken aloud."""

import asyncio
import re
import time

import pytest

from jarvis.actions import share
from jarvis.core.events import Bus
from jarvis.services import delivery
from jarvis.services.delivery import Item

REAL_CALL_WITH = delivery.call_with  # conftest fakes it for every test; the F271 tests use the real one


class Conv:
    """What the router needs of the conversation: the bus, a speaker, and why it may not speak now."""

    def __init__(self, why: str = ""):
        self.bus, self.speech, self.said, self.why = Bus(), None, [], why
        self.events = self.bus.subscribe()

    async def may_speak_unprompted(self) -> str:
        return self.why

    async def speak(self, text: str) -> None:
        self.said.append(text)

    def published(self, name: str) -> list[dict]:
        found = []
        while not self.events.empty():
            event = self.events.get_nowait()
            if event["event"] == name:
                found.append(event)
        return found


def deliver(conv, item, away=False):
    return asyncio.run(delivery.deliver(conv, item, away))


@pytest.fixture
def sharing():
    """A screen share running (actions/share.py's own state)."""
    share.STATE["sharing"] = {"what": "screen"}
    yield
    share.STATE["sharing"] = None


@pytest.mark.parametrize("urgency, why, away, said", [
    ("normal", "", False, True), ("normal", "in a call", False, False), ("normal", "", True, False),
    ("urgent", "", False, True), ("urgent", "in a call", False, False), ("urgent", "", True, False),
    ("low", "", False, False),
])
def test_each_urgency_at_each_moment(urgency, why, away, said):
    conv = Conv(why)
    outcome = deliver(conv, Item("test", "Something happened, sir.", urgency), away)
    assert (outcome == "said") is said and bool(conv.said) is said
    assert [e["text"] for e in conv.published("caption")] == ["Something happened, sir."]  # always on the screens


def test_a_share_holds_even_urgent_things(sharing):
    conv = Conv()
    assert deliver(conv, Item("agents", "Claude Code needs you, sir.", "urgent")) == "held" and conv.said == []


def test_urgent_cuts_through_a_focus_session_but_normal_waits(monkeypatch):
    from jarvis.actions import focus
    monkeypatch.setattr(focus, "active", lambda now=None: True)
    conv = Conv()
    assert deliver(conv, Item("timer", "Your timer is done.", "urgent")) == "said"
    assert deliver(conv, Item("jobs", "The download finished.", "normal")) == "held"


def test_after_the_call_everything_held_is_one_summary():
    conv = Conv("in a call")
    deliver(conv, Item("timer", "Reminder: drink water.", "urgent", brief="your reminder: drink water"))
    deliver(conv, Item("agents", "Claude Code finished in Jarvis.", "normal", brief="Claude Code finished in Jarvis"))
    deliver(conv, Item("jobs", "The download finished.", "low", brief="the download finished"))
    asyncio.run(delivery.tick(conv, away=False))  # still in the call: nothing yet
    assert conv.said == []
    conv.why = ""  # the call ended
    asyncio.run(delivery.tick(conv, away=False))
    assert conv.said == ["While you were in the call: your reminder: drink water, Claude Code finished in Jarvis, "
                         "and the download finished."]
    assert delivery.STATE["held"] == []
    asyncio.run(delivery.tick(conv, away=False))
    assert len(conv.said) == 1  # said once


def test_stale_and_old_items_are_left_out(monkeypatch):
    conv = Conv("in a call")
    deliver(conv, Item("break", "Time for a break, sir.", keep_s=600))
    deliver(conv, Item("agents", "Codex finished.", brief="Codex finished"))
    for held in delivery.STATE["held"]:
        held.at -= 1200  # twenty minutes ago: the break is stale, the agent's news is not
    conv.why = ""
    asyncio.run(delivery.tick(conv, away=False))
    assert re.fullmatch(r"While you were in the call, \d\d:\d\d to \d\d:\d\d: Codex finished\.", conv.said[0])
    deliver(Conv("in a call"), Item("agents", "Old news."))
    delivery.STATE["held"][0].at -= 4 * 3600  # past proactive.hold_max_hours
    assert delivery.take() == []


def test_low_items_wait_for_a_busy_moment_then_get_their_own_summary():
    conv = Conv()
    deliver(conv, Item("jobs", "The build finished.", "low", brief="the build finished"))
    asyncio.run(delivery.tick(conv, away=False))
    assert conv.said == []  # just held
    delivery.STATE["held"][0].at -= delivery.LOW_WAIT_S
    asyncio.run(delivery.tick(conv, away=False))
    assert conv.said == ["By the way, sir: the build finished."]


def test_a_long_summary_names_four_and_puts_the_rest_on_the_chat_page():
    items = [Item("jobs", f"Job {n} finished.", brief=f"job {n} finished") for n in range(6)]
    spoken, full = delivery.summary(items, "While you were away")
    assert spoken.endswith("job 3 finished, and 2 more things on the Chat page.") and full.count("- job") == 6
    assert delivery.summary([items[0], items[0]], "By the way, sir")[0] == "By the way, sir: job 0 finished."


def test_the_phone_gets_a_title_only_when_you_are_away_or_it_is_urgent():
    conv = Conv()
    deliver(conv, Item("agents", "Claude Code in Jarvis waits for your answer.", "urgent",
                       phone=delivery.AGENT_TITLE), away=True)
    assert [e["title"] for e in conv.published("nudge_phone")] == ["A coding agent needs you"]
    conv2 = Conv()
    deliver(conv2, Item("jobs", "The download finished.", "normal", phone=delivery.ALERT_TITLE))
    assert conv2.published("nudge_phone") == []  # you are here and free: said, not pushed


def test_a_timer_during_a_call_is_held_and_said_after(monkeypatch):
    """The timer path (conversation._timer_due) delivers an urgent Item: never over the call."""
    conv = Conv("in a call")
    deliver(conv, Item("timer", "Reminder: stand up.", "urgent"))
    conv.why = ""
    asyncio.run(delivery.tick(conv, away=False))
    assert conv.said == ["While you were in the call: Reminder: stand up."]


def test_a_routine_held_is_named_not_read_out():
    from jarvis.services import routines as routine_loop
    conv = Conv("in a call")
    asyncio.run(routine_loop.announce(conv, "Good morning. It's Saturday 28 November, 09:00. " * 3,
                                      routine_loop.BRIEF["routines.briefing_at"]))
    conv.why = ""
    asyncio.run(delivery.tick(conv, away=False))
    assert conv.said == ["While you were in the call: your briefing is ready (say brief me to hear it)."]


def test_the_phone_inbox_passes_on_only_jarvis_own_titles():
    """D179's rule: titles only, and only the router's fixed ones (never a message or an agent's words)."""
    from jarvis.ipc import phone_inbox
    assert phone_inbox.title_of({"event": "nudge_phone", "title": "A coding agent needs you"}) == \
        "A coding agent needs you"
    assert phone_inbox.title_of({"event": "nudge_phone", "title": "Mom: are you coming?"}) is None
    assert phone_inbox.title_of({"event": "confirm"}) == "Jarvis needs your yes"  # v1.32's alerts as before


@pytest.mark.parametrize("fullscreen, playing, app, expected", [
    (2, "Playing in Chrome: WEB 2 Live Session", "google-chrome", True),  # a lecture full screen (seen live)
    (2, "Playing in Spotify: a song", "code", False),  # music behind a full-screen editor
    (1, "Playing in Chrome: a film", "google-chrome", False),  # maximised is not full screen
    (2, "Nothing is playing.", "mpv", False),
])
def test_a_film_full_screen_is_the_window_in_front_playing(monkeypatch, fullscreen, playing, app, expected):
    from jarvis.hands import hyprland, media
    monkeypatch.setattr(hyprland, "active", lambda: type("W", (), {"fullscreen": fullscreen, "app": app})())
    monkeypatch.setattr(media, "now_playing", lambda: playing)
    assert delivery._fullscreen_media() is expected


# ---------- part 2: focus sessions ----------

@pytest.fixture
def banners(monkeypatch):
    """Omarchy's do-not-disturb, faked: {"on": …} and every change made."""
    from jarvis.hands import media
    state = {"on": False, "changes": []}
    monkeypatch.setattr(media, "dnd", lambda: state["on"])

    def set_dnd(on):
        state["on"] = on
        state["changes"].append(on)
    monkeypatch.setattr(media, "set_dnd", set_dnd)
    return state


def test_a_focus_session_silences_the_banners_and_ends_by_itself(banners):
    from jarvis.actions import focus, registry
    said = registry.get("focus.start").run({"minutes": 45})
    assert said.startswith("Focus until ") and focus.active() and banners["on"] is True
    assert "left" in registry.get("focus.status").run({})
    conv = Conv()
    deliver(conv, Item("agents", "Codex finished.", brief="Codex finished"))
    assert conv.said == []  # held: focus
    session = json_of(focus._file())
    session["until"] = time.time() - 1  # its time is up
    focus._save(session)
    asyncio.run(delivery.tick(conv, away=False))
    assert conv.said == ["Focus time's over, sir. During your focus time: Codex finished."]
    assert banners["on"] is False and not focus.active()  # this session turned them on, so it turns them off
    asyncio.run(delivery.tick(conv, away=False))
    assert len(conv.said) == 1


def test_focus_over_with_nothing_held_is_said_plainly(banners):
    from jarvis.actions import focus, registry
    registry.get("focus.start").run({"minutes": 10})
    session = json_of(focus._file())
    session["until"] = time.time() - 1
    focus._save(session)
    conv = Conv()
    asyncio.run(delivery.tick(conv, away=False))
    assert conv.said == ["Focus time's over, sir."]


def test_stop_focus_releases_what_was_held_and_leaves_banners_it_did_not_silence(banners):
    from jarvis.actions import registry
    banners["on"] = True  # already silenced before the session
    registry.get("focus.start").run({})
    conv = Conv()
    deliver(conv, Item("jobs", "The build finished.", brief="the build finished"))
    assert registry.get("focus.stop").run({}) == "Focus off, sir."
    asyncio.run(delivery.tick(conv, away=False))
    assert conv.said == ["During your focus time: the build finished."]
    assert banners["changes"] == [] and banners["on"] is True  # never touched
    assert registry.get("focus.stop").run({}) == "You're not in focus mode, sir."


def test_focus_start_can_be_undone_and_refuses_odd_lengths(banners):
    from jarvis.actions import focus, registry
    spec = registry.get("focus.start")
    with pytest.raises(ValueError):
        spec.check({"minutes": 9999})  # the usertest's example: refused before anything
    with pytest.raises(ValueError):
        spec.check({"until": time.time() - 60})
    before = spec.snapshot({})
    spec.run({"minutes": 30})
    spec.undo({}, before)
    assert not focus.active() and banners["on"] is False


@pytest.mark.parametrize("said, expected", [
    ("focus for 45 minutes", ("focus.start", {"minutes": 45})),
    ("i need to focus for two hours", ("focus.start", {"minutes": 120})),
    ("start focus mode", ("focus.start", {})),
    ("stop focus", ("focus.stop", {})),
    ("how long is left on my focus", ("focus.status", {})),
])
def test_focus_rules(said, expected):
    from jarvis.brain.fastpath import rules
    assert rules.match(said) == expected


def test_focus_until_a_clock_time_and_window_commands_stay_windows():
    from jarvis.brain.fastpath import rules
    kind, args = rules.match("focus mode until 6 pm")
    assert kind == "focus.start" and args["until"] > time.time()
    found = rules.match("focus on chrome")
    assert found is None or found[0] != "focus.start"


def json_of(path):
    import json
    return json.loads(path.read_text())


# ---------- part 3: important-only messages ----------

@pytest.fixture
def notes():
    """The notification log (actions/inbox.py), messages on, and Mom as an important person."""
    from jarvis.actions import inbox
    from jarvis.core import config
    config.set_value("routines.proactive", True)
    config.set_value("proactive.important_people", ["Mom"])
    delivery.STATE["notes_at"] = time.time() - 1
    yield inbox.NOTES
    inbox.NOTES.clear()


def note(who, app="WhatsApp", urgent=False):
    return {"at": time.time(), "app": app, "who": who, "urgent": urgent}


def test_a_message_from_someone_important_is_said_at_once(notes):
    conv = Conv()
    notes.extend([note("Mom ❤"), note("Robotics Club")])
    asyncio.run(delivery.messages(conv, away=False))
    assert conv.said == ["A message from Mom ❤ on WhatsApp, sir."]  # the club's banner was seen: not said
    asyncio.run(delivery.messages(conv, away=False))
    assert len(conv.said) == 1  # each notification once


def test_an_urgent_word_from_anyone_is_urgent_and_reaches_the_phone_when_away(notes):
    from jarvis.actions import inbox
    assert inbox.urgent("Ravi: please call me when you can") and not inbox.urgent("Ravi: callmeback.com")
    conv = Conv()
    notes.append(note("Ravi", urgent=True))
    asyncio.run(delivery.messages(conv, away=True))
    assert conv.said == [] and [e["title"] for e in conv.published("nudge_phone")] == ["Jarvis has an alert"]
    assert delivery.STATE["held"][0].urgency == "urgent"


def test_other_messages_while_busy_are_counted_in_the_summary(notes):
    conv = Conv("in a call")
    notes.extend([note("Asha"), note("Ravi"), note("Ana", app="Telegram"), note("Mom")])
    asyncio.run(delivery.messages(conv, away=False))
    conv.why = ""
    asyncio.run(delivery.tick(conv, away=False))
    assert conv.said == ["While you were in the call: a message from Mom on WhatsApp, 2 messages came in on "
                         "WhatsApp (1 from Asha and 1 from Ravi), and a message came in on Telegram."]  # F272


def test_messages_off_says_nothing_and_never_bursts_old_ones_later(notes):
    from jarvis.core import config
    config.set_value("proactive.kinds", ["welcome"])
    conv = Conv()
    notes.append(note("Mom"))
    asyncio.run(delivery.messages(conv, away=False))
    config.set_value("proactive.kinds", ["messages"])
    asyncio.run(delivery.messages(conv, away=False))
    assert conv.said == []


def test_important_people_match_whole_words(notes):
    assert delivery.important("Mom") and delivery.important("mom ❤") and not delivery.important("Momo Sushi")


def test_old_saved_kinds_get_the_v136_kinds_once(tmp_path):
    """D198: a proactive.kinds list saved before v1.36 gets the new kinds once; one turned off later stays off."""
    from jarvis.core import config, paths
    paths.config_file().write_text('[proactive]\nkinds = ["greeting", "welcome"]\n')
    assert config.upgrade()[:2] == ["messages", "agents"]
    assert config.get("proactive.kinds")[:3] == ["greeting", "welcome", "messages"]
    config.set_value("proactive.kinds", ["greeting"])  # you turned the rest off
    assert config.upgrade() == [] and config.get("proactive.kinds") == ["greeting"]


def test_one_rule_for_what_may_cut_through(monkeypatch):
    """F255: the router's rule is one function, so WhatsApp's checks follow it too: urgent through focus, a film
    and a long turn; nothing through a call, a share, standby or away."""
    assert delivery.may_say("", "normal") and delivery.may_say("focus", "urgent")
    assert delivery.may_say("full screen", "urgent") and delivery.may_say("busy", "urgent")
    assert not delivery.may_say("focus", "normal")
    for why in ("in a call", "sharing your screen", "standby", "away"):
        assert not delivery.may_say(why, "urgent")


# ---------- F258: what Jarvis said by itself lately ----------

def test_an_alert_held_in_a_call_is_remembered_once_said_and_kept_across_a_restart():
    """12-01: the port alert was said at 00:35 after a call; at 10:10, after a restart, "what's listening on those
    boards?" meant nothing to the brain. Now the line and its speech hints outlive the process (a file)."""
    conv = Conv("in a call")
    deliver(conv, Item("security", "Something new is listening on port 5173, sir: node vite.", "normal",
                       brief="port 5173 opened (node vite)", terms=("port", "5173")))
    assert delivery.lately() == []  # held, not heard yet
    conv.why = ""
    asyncio.run(delivery.tick(conv, away=False))
    assert "port 5173" in delivery.lately_line() and "boards" in delivery.lately_line()
    assert delivery.lately_terms() == ["port", "5173"]
    assert delivery.lately(now=time.time() + delivery.LATELY_KEEP_S + 1) == []  # stale by the next evening


def test_said_lately_keeps_only_the_newest_and_survives_a_damaged_file():
    conv = Conv()
    for n in range(delivery.LATELY_SIZE + 2):
        deliver(conv, Item("system", f"Line {n}."))
    texts = [e["text"] for e in delivery.lately()]
    assert len(texts) == delivery.LATELY_SIZE and texts[-1] == f"Line {delivery.LATELY_SIZE + 1}."
    delivery._lately_file().write_text("{not json")
    assert delivery.lately() == [] and delivery.lately_line() == "" and delivery.lately_terms() == []


# ---------- a real call, and the summary after it (F271, F272) ----------

@pytest.fixture
def mic(monkeypatch):
    """Who holds the mic, the browser's call tabs and the windows' titles, all faked; the real call check."""
    from jarvis.hands import hyprland, media
    state = {"user": "", "tabs": [], "titles": []}
    monkeypatch.setattr(delivery, "call_with", REAL_CALL_WITH)
    monkeypatch.setattr(media, "mic_user", lambda: state["user"])
    monkeypatch.setattr(delivery, "call_tabs", lambda: state["tabs"])
    monkeypatch.setattr(hyprland, "ask", lambda what: [{"address": f"0x{n}", "title": t}
                                                        for n, t in enumerate(state["titles"])])
    return state


def test_only_a_real_call_is_a_call(mic, caplog):
    """F271 (owner, 12-01): "why it is always saying while I was in a call". Today 13:17-14:40 a Chrome tab held
    the mic while the owner talked to Jarvis, and dictating to the Claude app counted too."""
    caplog.set_level("INFO", logger="jarvis.delivery")
    mic["user"] = "Claude"
    assert delivery.call_with() == ""  # dictating to an app is not a call
    mic["user"], mic["titles"] = "Google Chrome input", ["Courses :: IIKT Study - Google Chrome"]
    assert delivery.call_with() == ""  # a tab holding the mic, and no call open
    mic["titles"].append("Meet - abc-defg-hij - Google Chrome")
    assert delivery.call_with() == "Meet"  # a call window in front
    mic["titles"] = []
    mic["tabs"] = [("Default", 7, "https://zoom.us/wc/123/join", "zoom")]
    assert delivery.call_with() == "Zoom"  # a call tab, even behind other tabs
    mic["user"], mic["tabs"] = "", []
    assert delivery.call_with() == ""
    mic["user"] = "Discord"
    assert delivery.call_with() == "Discord"  # any other app on the mic is the call, by its name
    log = caplog.text
    assert "Google Chrome input has the mic, but that is not a call" in log and "in a call on Zoom" in log
    assert "call over (was Zoom)" in log


def test_the_summary_says_what_held_it_and_when():
    """F272: "While you were in the call" said nothing about which call or when."""
    start = time.mktime(time.strptime("2026-12-01 13:17", "%Y-%m-%d %H:%M"))
    items = [Item("agents", "Codex finished.", at=start + 600)]
    delivery.CALL.update({"with": "", "last": "Meet", "since": start})
    said = delivery.opening_for("in a call", items, start + 83 * 60)
    assert said == "While you were in the call on Meet, 13:17 to 14:40"
    assert delivery.opening_for("focus", items, start + 1200) == "During your focus time, 13:27 to 13:37"
    assert delivery.opening_for("focus", items, start + 620) == "During your focus time"  # the same minute
    assert delivery.opening_for("busy", items, start + 1200) == "By the way, sir"


def test_messages_are_counted_by_chat_and_the_chat_is_never_logged(notes, caplog):
    """F272: 29 messages were only "29 messages came in on WhatsApp". The busiest chats are named, the rest counted;
    chat names stay out of the log (D94)."""
    caplog.set_level("INFO", logger="jarvis.delivery")
    conv = Conv("in a call")
    notes.extend([note("PR Group")] * 3 + [note("Asha")] * 2 + [note("Ravi"), note("Ana"), note("Mia")])
    asyncio.run(delivery.messages(conv, away=False))
    conv.why = ""
    asyncio.run(delivery.tick(conv, away=False))
    assert conv.said == ["While you were in the call: 8 messages came in on WhatsApp (3 from PR Group, 2 from Asha, "
                         "1 from Ravi and 2 from others)."]
    assert "held messages (in a call)" in caplog.text  # the log was read …
    assert "PR Group" not in caplog.text and "Asha" not in caplog.text  # … and has no chat in it


def test_said_lately_keeps_what_was_said_once(notes):
    """F270: 24 held messages left 3 copies of "A message on WhatsApp." in the 5 lines, pushing the port alert out."""
    delivery.remember([Item("security", "Something new is listening on port 5173, sir.", terms=("port", "5173"))])
    conv = Conv("in a call")
    notes.extend([note("Asha")] * 4)
    asyncio.run(delivery.messages(conv, away=False))
    conv.why = ""
    asyncio.run(delivery.tick(conv, away=False))
    delivery.remember([Item("x", "Same line.")])
    delivery.remember([Item("x", "Same line."), Item("x", "Same line.")])
    texts = [e["text"] for e in delivery.lately()]
    assert texts == ["Something new is listening on port 5173, sir.",
                     "While you were in the call: 4 messages came in on WhatsApp (4 from Asha).", "Same line."]
    assert delivery.lately_terms() == ["port", "5173"]  # the port alert's hints are still there
