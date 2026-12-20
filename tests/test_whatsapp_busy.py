"""WhatsApp while you are busy (F502 to F505, D332): a call, a restart and quiet hours change how Jarvis tells you
what it found, never whether it keeps working.

  F502  during a call: news shown in names and counts only, the phone told, the round-up right after the call
  F503  what is held (WhatsApp's round-up, lines not said yet, the delivery queue) survives a restart
  F504  the last hour's sends by themselves survive a restart too, so the send limits can't start afresh
  F505  quiet hours: checks still run, in silence; a check that finds nothing leaves a line in the log

Every name here is made up. No test touches WhatsApp, the screen or the phone.
"""

import asyncio
import json
import logging
import time

import pytest

from jarvis.actions import share
from jarvis.actions import whatsapp as wa_actions
from jarvis.core import paths
from jarvis.ipc import panel_commands
from jarvis.services import delivery, whatsapp, whatsapp_auto, whatsapp_due, whatsapp_reply
from jarvis.whatsapp import community
from tests.test_whatsapp_addons import Free, Speaker, by_itself, group
from tests.test_whatsapp_reply import EVENTS


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    """Nothing held, nothing sent, no call, no film full screen; a confirmed community; never quiet unless a test
    says so."""
    monkeypatch.setattr(delivery, "_fullscreen_media", lambda: False)
    whatsapp_reply.end()
    wa_actions.SENT.clear()
    wa_actions.EARLIER.clear()
    whatsapp_auto.HELD.update(groups=[], said_at=0.0)
    whatsapp_auto.AWAY["lines"] = []
    delivery.STATE["held"] = []
    delivery.CALL.update({"with": "", "since": 0.0})
    community.confirm("Demo Council", [{"name": EVENTS}, {"name": "Tech Wing"}])
    community.set_limits({"quiet_from": "00:00", "quiet_to": "00:00"})
    yield
    whatsapp_reply.end()
    wa_actions.SENT.clear()
    wa_actions.EARLIER.clear()
    whatsapp_auto.HELD.update(groups=[], said_at=0.0)
    whatsapp_auto.AWAY["lines"] = []
    delivery.STATE["held"] = []


def item(n: int, category: str, sender: str = "Asha", **more) -> dict:
    """One sorted message as a check keeps it."""
    return {"category": category, "message_id": f"false_b_{n}", "sender": sender, "text": f"message {n}",
            "question": "Is the hall booked?" if category == "needs_you" else "", "reason": "",
            "mentions_you": False, "time": time.strftime("%H:%M, %d/%m/%Y"), **more}


class Bus:
    """The event bus: what was published, written down."""

    def __init__(self):
        self.events = []

    def publish(self, event, **data):
        self.events.append((event, data))


class InCall(Speaker):
    """A conversation in a Meet call: Jarvis may not speak; its bus is written down."""

    def __init__(self):
        super().__init__()
        self.bus = Bus()

    async def may_speak_unprompted(self):
        return "in a call"


# ---------- F502: during a call ----------

def test_news_in_a_call_is_shown_in_names_and_counts_and_said_right_after():
    """F502 (12-21: a Meet call held every check's news unseen for 1 h 40 min): shown quietly, never a sender or a
    word of a message; the phone gets its fixed title; nothing is said; the round-up waits for the first check after
    the call, not for the hour."""
    conv = InCall()
    whatsapp_auto.HELD["said_at"] = time.time()  # a round-up was just said: the hour would normally wait
    by_itself(conv, [group(EVENTS, item(1, "needs_you"), item(2, "fyi"), new=3), group("Tech Wing", item(3, "fyi"))])
    assert conv.said == []
    captions = [data["text"] for event, data in conv.bus.events if event == "caption"]
    assert captions == ["WhatsApp: 3 new in Events Team, 1 new in Tech Wing; 1 needs you."]
    assert "Asha" not in captions[0] and "hall" not in captions[0]
    assert ("nudge_phone", {"title": "WhatsApp needs you"}) in conv.bus.events
    assert whatsapp_auto.HELD["said_at"] == 0.0 and whatsapp_auto.roundup_due()
    free = Speaker()
    by_itself(free, [])  # the first check after the call, with nothing new of its own
    assert free.said and free.said[0].startswith("WhatsApp: 4 new messages in 2 groups. 1 needs you.")


def test_nothing_shows_on_screen_while_jarvis_shares_it_and_chatter_never_reaches_the_phone():
    """F502: the screen is the call's while Jarvis shares it, so the line isn't shown there; news nobody needs to
    answer doesn't reach the phone."""
    conv = InCall()
    share.STATE["sharing"] = True
    try:
        by_itself(conv, [group(EVENTS, item(1, "fyi"), new=2)])
    finally:
        share.STATE["sharing"] = False
    assert conv.bus.events == []
    by_itself(conv, [group(EVENTS, item(2, "fyi"), new=2)])
    assert [event for event, _ in conv.bus.events] == ["caption"]


def test_a_check_starts_within_the_minute_after_a_call_ends(monkeypatch):
    """F502: the periodic loop sees the call end (delivery's view of it) and starts a check at once."""
    community.set_periodic(True, 30)
    whatsapp.LAST.clear()
    whatsapp_due.PERIODIC.update(at=time.time(), now=False, call=False)
    started = []

    async def nothing(conv):
        return ""
    monkeypatch.setattr(whatsapp_due, "reopen_if_closed", nothing)
    monkeypatch.setattr(whatsapp_due, "periodic_due", lambda conv: started.append(whatsapp_due.PERIODIC["now"]))
    ticks = iter([0, 1])

    async def sleep(seconds):
        step = next(ticks, None)
        if step is None:
            raise asyncio.CancelledError
        delivery.CALL["with"] = "Meet" if step == 0 else ""  # in a call at the first look, over at the second
    monkeypatch.setattr(whatsapp_due.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(whatsapp_due.periodic_checks(Free()))
    assert started == [False, True]
    whatsapp_due.PERIODIC.update(now=False, call=False)


def test_the_panel_names_the_call_jarvis_thinks_you_are_in():
    """F502: the web UI shows why Jarvis is quiet ("In a call on Meet since 22:19")."""
    assert panel_commands.panel_state()["call"] is None
    delivery.CALL.update({"with": "Meet", "since": 1000.4})
    assert panel_commands.panel_state()["call"] == {"with": "Meet", "since": 1000}


# ---------- F503, F504: a restart forgets nothing ----------

def test_held_news_lines_and_send_times_come_back_after_a_restart():
    """F503 (12-21: the midnight restart dropped two hours of news, and "check my WhatsApp" then said nothing new);
    F504: the last hour's sends by themselves still count after a restart."""
    whatsapp_auto.hold([group(EVENTS, item(1, "needs_you"), new=2)])
    whatsapp_auto.keep_for_later("Ravi tagged you in Tech Wing.")
    wa_actions.SENT.append({"at": time.time() - 120, "auto": True, "group": EVENTS, "text": "ok"})
    wa_actions.SENT.append({"at": time.time() - 7200, "auto": True, "group": EVENTS, "text": "old"})  # past the hour
    whatsapp_auto.save_held()
    file = paths.folder("data") / "whatsapp_held.json"
    assert file.stat().st_mode & 0o777 == 0o600  # it has message text: private, like the summaries
    # the restart: memory is empty, then the file is read
    whatsapp_auto.HELD.update(groups=[], said_at=0.0)
    whatsapp_auto.AWAY["lines"] = []
    wa_actions.SENT.clear()
    assert whatsapp_auto.load_held() == 1
    assert [g["name"] for g in whatsapp_auto.HELD["groups"]] == [EVENTS]
    assert whatsapp_auto.AWAY["lines"] == ["Ravi tagged you in Tech Wing."]
    assert wa_actions.auto_done() == 1 and wa_actions.auto_done(600) == 1
    # "check my WhatsApp" now includes what was held, not "nothing new"
    assert [g["name"] for g in whatsapp_auto.take_held()] == [EVENTS]
    assert json.loads(file.read_text())["groups"] == []  # taken: the file follows


def test_a_day_old_or_broken_file_is_not_loaded(caplog):
    """F503: news saved more than a day ago is stale; a broken file starts empty and says so in the log."""
    file = paths.folder("data") / "whatsapp_held.json"
    file.write_text(json.dumps({"saved_at": time.time() - 2 * 86400, "groups": [group(EVENTS)], "away": ["x"]}))
    assert whatsapp_auto.load_held() == 0 and whatsapp_auto.HELD["groups"] == []
    file.write_text("{not json")
    with caplog.at_level(logging.WARNING):
        assert whatsapp_auto.load_held() == 0
    assert "not read" in caplog.text


def test_the_delivery_queue_comes_back_after_a_restart():
    """F503: a summary held during a call (12-20 22:30, the day's routine) is no longer lost to a restart."""
    class Conv:
        bus = Bus()
    delivery.hold(Conv(), delivery.Item("routine", "Today: 2 requests.", terms=("requests",)), "in a call")
    delivery.STATE["held"] = []
    assert delivery.load_held() == 1
    assert delivery.STATE["held"][0].text == "Today: 2 requests." and delivery.STATE["held"][0].terms == ("requests",)
    assert [i.text for i in delivery.take()] == ["Today: 2 requests."] and delivery.load_held() == 0


# ---------- F505: quiet hours, and checks that find nothing ----------

def test_a_check_in_quiet_hours_reads_but_says_and_sends_nothing(monkeypatch):
    """F505: quiet hours no longer stop the checks; a check then keeps everything (a tag too) for the morning, and
    the lines kept for later wait while it is still quiet."""
    monkeypatch.setattr(community, "in_quiet_hours", lambda settings, hour, minute: True)
    conv = Speaker()
    tagged = item(1, "needs_you", mentions_you=True)
    by_itself(conv, [group(EVENTS, tagged, item(2, "fyi"), new=2)])
    assert conv.said == []
    assert whatsapp_auto.AWAY["lines"] and whatsapp_auto.HELD["groups"]
    assert whatsapp_due.quiet_now()


def test_quiet_hours_no_longer_stop_a_check_from_being_due(monkeypatch):
    """F505: periodic and real-time checks are due in quiet hours too (they stay silent there)."""
    monkeypatch.setattr(community, "in_quiet_hours", lambda settings, hour, minute: True)
    community.set_periodic(True, 5)
    community.set_mode(EVENTS, "auto")
    whatsapp.LAST.clear()
    whatsapp_due.PERIODIC.update(at=0.0, now=False)
    assert whatsapp_due.periodic_due(Free())
    assert whatsapp_due.realtime_due(Free(), community.load())


def test_a_check_that_finds_nothing_leaves_a_line_in_the_log(caplog):
    """F505 (12-21): checks with nothing new left no trace, so the log couldn't show they ran."""
    with caplog.at_level(logging.INFO, logger="jarvis.whatsapp"):
        by_itself(Speaker(), [])
    assert "check finished (0 groups" in caplog.text and "nothing new" in caplog.text
