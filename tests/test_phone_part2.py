"""The rest of v1.32 on the PC (D179, docs/planning/phone-app-part2.md): the status card's numbers and the
clipboard sent to a phone; the inbox under the phone's bell.

No real battery, player or phone: sysfs is a temporary folder, the player and tasks are faked.
"""

import asyncio
import json
from types import SimpleNamespace

import pytest

from jarvis.actions import desktop, policy, registry
from jarvis.actions.registry import Action
from jarvis.brain.fastpath import rules
from jarvis.core import config, paths, tasks
from jarvis.hands import keymouse, media, system
from jarvis.ipc import phone, phone_inbox
from jarvis.ipc.commands import Commands
from jarvis.ipc.phone import Link, PhoneServer
from tests.test_conversation import quiet_conversation


@pytest.fixture
def sysfs(tmp_path, monkeypatch):
    """A fake /sys/class/power_supply; returns a function that adds a battery."""
    monkeypatch.setattr(system, "POWER_SUPPLY", tmp_path)

    def battery(capacity: str, status: str) -> None:
        cell = tmp_path / "BAT0"
        cell.mkdir()
        (cell / "capacity").write_text(capacity)
        (cell / "status").write_text(status)

    return battery


# ---------- the status card ----------

def test_pc_status_numbers(sysfs):
    sysfs("80", "Charging")
    found = system.numbers()
    assert found["battery"] == 80 and found["charging"] is True
    assert 0 <= found["cpu"] <= 100 and 0 < found["memory"] <= 100


def test_pc_status_without_a_battery(sysfs):
    found = system.numbers()
    assert found["battery"] is None and found["charging"] is None
    assert isinstance(found["cpu"], int) and isinstance(found["memory"], int)


def test_pc_status_is_allowed_from_a_phone(sysfs, monkeypatch):
    sysfs("55", "Discharging")
    monkeypatch.setattr(media, "now_playing", lambda: "Playing in Spotify: Song by Artist.")
    monkeypatch.setattr(tasks, "listing", lambda: [{"status": "running"}, {"status": "done"}])
    config.set_value("safety.level", "task")
    assert "pc_status" in phone.PHONE_OK
    status = asyncio.run(Commands(quiet_conversation(), lambda: {}, asyncio.Event()).cmd_pc_status({}, "remote:abc"))
    assert set(status) == {"battery", "charging", "cpu", "memory", "playing", "tasks", "level", "day"}
    assert status["day"]["work_s"] == 0 and not status["day"]["on"]  # v1.35: the card's work line
    assert (status["battery"], status["charging"], status["tasks"], status["level"]) == (55, False, 1, "task")
    assert status["playing"] == "Song by Artist"


@pytest.mark.parametrize("said, line", [
    ("Playing in Spotify: Song by Artist.", "Song by Artist"),
    ("Playing in Chrome: something.", "Chrome"),  # live test 11-25: no title showed as "something"
    ("Paused in Spotify: Song by Artist.", ""),  # paused is not playing
])
def test_the_music_line(sysfs, monkeypatch, said, line):
    monkeypatch.setattr(media, "now_playing", lambda: said)
    monkeypatch.setattr(tasks, "listing", lambda: [])
    status = asyncio.run(Commands(quiet_conversation(), lambda: {}, asyncio.Event()).cmd_pc_status({}, "remote:abc"))
    assert status["playing"] == line


def test_nothing_playing_is_an_empty_line(sysfs, monkeypatch):
    monkeypatch.setattr(media, "now_playing", lambda: "Nothing is playing.")
    monkeypatch.setattr(tasks, "listing", lambda: [])
    status = asyncio.run(Commands(quiet_conversation(), lambda: {}, asyncio.Event()).cmd_pc_status({}, "remote:abc"))
    assert status["playing"] == "" and status["tasks"] == 0


# ---------- the clipboard to the phone ----------

@pytest.fixture
def clip(monkeypatch):
    """A fake PC clipboard and a fake phone sender; returns {"text", "sent", "connected"}."""
    state = {"text": "the copied text", "sent": [], "connected": {"abc"}}
    monkeypatch.setattr(keymouse, "clipboard", lambda: state["text"])

    def send(device, text):
        state["sent"].append((device, text))
        return device in state["connected"]

    monkeypatch.setitem(desktop.PHONE, "send", send)
    monkeypatch.setitem(desktop.PHONE, "connected", lambda: set(state["connected"]))
    return state


def test_the_clipboard_goes_only_to_that_phones_link():
    server = PhoneServer({}, None, lambda: {}, None)
    mine, other = (Link(SimpleNamespace(id=name), SimpleNamespace(closed=False)) for name in ("abc", "xyz"))
    server.links = {mine, other}
    assert server.send_clipboard("abc", "secret words") is True
    message = json.loads(mine.out.get_nowait())
    assert message["event"] == "clipboard" and message["text"] == "secret words" and other.out.qsize() == 0
    assert server.send_clipboard("gone", "x") is False


@pytest.mark.parametrize("level", ["ask", "task", "free"])
def test_from_a_phone_it_always_asks_at_every_level(level):
    spec = registry.get("clipboard.to_phone")
    verdict = policy.classify(Action("clipboard.to_phone", {}, "remote:abc"), spec, level)
    assert verdict.decision in ("CONFIRM", "FINGERPRINT")


def test_at_the_pc_it_just_runs(clip):
    async def scenario():
        conv = quiet_conversation()
        return await conv.gate.submit(Action("clipboard.to_phone", {}, "voice"))

    outcome = asyncio.run(scenario())
    assert outcome.status == "done" and "15 characters" in outcome.message
    assert clip["sent"] == [("abc", "the copied text")]


def test_a_named_phone_gets_it(clip):
    clip["connected"] = {"abc", "xyz"}
    assert "15 characters" in desktop.clipboard_to_phone({"device": "xyz"})
    assert clip["sent"] == [("xyz", "the copied text")]


@pytest.mark.parametrize("text, said", [("", "empty"), ("x" * 100_001, "too long")])
def test_an_empty_or_huge_clipboard_is_said_not_sent(clip, text, said):
    clip["text"] = text
    with pytest.raises(RuntimeError, match=said):
        desktop.clipboard_to_phone({})
    assert clip["sent"] == []


def test_no_phone_connected_is_said(clip):
    clip["connected"] = set()
    with pytest.raises(RuntimeError, match="No phone"):
        desktop.clipboard_to_phone({})


def test_the_text_never_reaches_the_log_or_the_audit(clip, caplog):
    clip["text"] = "hunter2-password"

    async def scenario():
        conv = quiet_conversation()
        return await conv.gate.submit(Action("clipboard.to_phone", {}, "voice"))

    with caplog.at_level("DEBUG"):
        asyncio.run(scenario())
    audit = (paths.folder("logs") / "audit.jsonl").read_text()
    assert "hunter2" not in caplog.text and "hunter2" not in audit


def test_the_clipboard_rule():
    assert rules.match("send my clipboard to my phone") == ("clipboard.to_phone", {})
    assert rules.match("send me my clipboard on the phone") == ("clipboard.to_phone", {})
    assert rules.match("copy hello to the clipboard") != ("clipboard.to_phone", {})


def test_phone_text_copied_to_the_pc_is_capped():
    assert registry.get("clipboard.copy").args  # exists (phone -> PC goes through "do clipboard.copy")
    with pytest.raises(ValueError, match="too long"):
        registry.get("clipboard.copy").run({"text": "x" * 100_001})


# ---------- the inbox under the bell ----------

@pytest.fixture
def inbox():
    """The inbox module with nothing loaded yet (each test has its own temporary JARVIS_HOME)."""
    phone_inbox.forget_loaded()
    yield phone_inbox
    phone_inbox.forget_loaded()


def test_the_inbox_keeps_the_newest_50(inbox):
    for n in range(60):
        inbox.add("timer", f"Reminder {n}")
    items = inbox.after(0)
    assert len(items) == 50 and items[0]["title"] == "Reminder 10" and items[-1]["title"] == "Reminder 59"


def test_after_returns_only_newer_items(inbox):
    first = inbox.add("timer", "Reminder")
    second = inbox.add("task", "Task finished")
    assert inbox.after(first["id"]) == [second]
    assert inbox.after(second["id"]) == []
    assert set(second) == {"id", "at", "kind", "title"}


def test_ids_keep_growing_after_a_restart(inbox):
    last = inbox.add("timer", "Reminder")["id"]
    inbox.forget_loaded()  # as after a restart: read back from ~/.jarvis/data/phone-inbox.json
    assert inbox.after(0)[-1]["id"] == last
    assert inbox.add("task", "Task failed")["id"] > last
    assert (paths.folder("data") / "phone-inbox.json").exists()


def test_titles_only_a_reminders_words_never_reach_the_file(inbox):
    server = PhoneServer({}, None, lambda: {}, None)
    server.alerts.timer_due(SimpleNamespace(text="call the bank about card 4111"))
    server.alerts.task_finished({"status": "done", "title": "research my secret plans"})
    text = (paths.folder("data") / "phone-inbox.json").read_text()
    assert "bank" not in text and "secret" not in text
    assert [i["title"] for i in inbox.after(0)] == ["Reminder", "Task finished"]


def test_items_are_added_whether_or_not_a_phone_is_connected(inbox):
    server = PhoneServer({}, None, lambda: {}, None)
    server.links = {Link(SimpleNamespace(id="abc"), SimpleNamespace(closed=False))}
    server.alerts.task_finished({"status": "failed"})
    assert [i["title"] for i in inbox.after(0)] == ["Task failed"]


def test_the_inbox_command_from_a_phone(inbox):
    inbox.add("confirm", "Jarvis needs your yes")
    assert "inbox" in phone.PHONE_OK
    commands = Commands(quiet_conversation(), lambda: {}, asyncio.Event())
    items = asyncio.run(commands.cmd_inbox({"after": 0}, "remote:abc"))
    assert [i["title"] for i in items] == ["Jarvis needs your yes"]


def test_a_new_inbox_item_reaches_an_open_app_live(inbox):
    """Live test 11-25: a reminder while the app was open never showed (the app read the inbox only on connect)."""
    server = PhoneServer({}, None, lambda: {}, None)
    mine, other = (Link(SimpleNamespace(id=name), SimpleNamespace(closed=False)) for name in ("abc", "xyz"))
    server.links = {mine, other}
    server.alerts.timer_due(None)
    for link in (mine, other):  # every phone connected gets it
        message = json.loads(link.out.get_nowait())
        assert message["event"] == "inbox" and message["item"]["title"] == "Reminder"
