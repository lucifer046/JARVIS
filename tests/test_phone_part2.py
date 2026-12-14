"""The rest of v1.32 on the PC (D179, docs/planning/phone-app-part2.md): the status card's numbers, the
clipboard no longer shared (D192), the inbox under the phone's bell.

No real battery, player or phone: sysfs is a temporary folder, the player and tasks are faked.
"""

import asyncio
import json
from types import SimpleNamespace

import pytest

from jarvis.actions import registry
from jarvis.brain.fastpath import rules
from jarvis.core import config, paths, tasks
from jarvis.hands import media, system
from jarvis.ipc import devices, phone, phone_inbox
from jarvis.ipc.commands import Commands
from jarvis.ipc.phone import Link, PhoneServer
from tests.test_conversation import quiet_conversation

pytestmark = pytest.mark.linux_only  # F396: reads Linux's own files; GitHub's Linux runs it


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

def _sensor(folder, name: str, milli: str) -> None:
    """One fake /sys/class/hwmon sensor."""
    sensor = folder / "hwmon0"
    sensor.mkdir()
    (sensor / "name").write_text(name)
    (sensor / "temp1_input").write_text(milli)


def test_pc_status_has_heat(sysfs, tmp_path, monkeypatch):
    """D207: the PC page's Heat meter: the CPU temperature as whole degrees."""
    hwmon = tmp_path / "hwmon"
    hwmon.mkdir()
    monkeypatch.setattr(system, "HWMON", hwmon)
    _sensor(hwmon, "k10temp", "61400")
    assert system.numbers()["heat"] == 61
    (hwmon / "hwmon0" / "temp1_input").write_text("61600")
    assert system.numbers()["heat"] == 62  # rounded, not cut


def test_pc_status_heat_is_none_without_a_sensor(sysfs, tmp_path, monkeypatch):
    monkeypatch.setattr(system, "HWMON", tmp_path / "none")
    assert system.numbers()["heat"] is None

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
    assert set(status) == {"battery", "charging", "cpu", "memory", "heat", "playing", "tasks", "level", "day"}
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


# ---------- the clipboard (D192: no longer shared with the phone) ----------

def test_the_clipboard_is_not_shared_with_the_phone_any_more():
    """D192 removed D179's buttons and D180's automatic copy: no action, rule, command or route is left."""
    assert "clipboard.to_phone" not in {s.kind for s in registry.specs()}
    assert rules.match("send my clipboard to my phone") != ("clipboard.to_phone", {})
    assert "clipboard_sync" not in phone.PHONE_OK | phone.SIGNED_OK
    assert not hasattr(PhoneServer, "send_clipboard")


def test_a_phone_paired_before_d192_still_loads():
    """Its saved entry still has the old clipboard_sync field: it is skipped, so the pairing keeps working."""
    devices.devices_file().parent.mkdir(parents=True, exist_ok=True)
    devices.devices_file().write_text(json.dumps([{"id": "abc", "name": "Phone", "model": "m", "token_hash": "h",
                                                    "key": "k", "paired": 1.0, "clipboard_sync": True}]))
    assert devices.get("abc").name == "Phone"


def test_text_copied_to_the_pc_is_capped():
    assert registry.get("clipboard.copy").args  # Jarvis's own copy on the PC stays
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


def test_a_question_keeps_its_words_in_the_inbox(inbox):
    """D207 (the owner, 2026-11-30): a "needs your yes" item says what was asked."""
    item = inbox.add("confirm", "Jarvis needs your yes", detail="Close 3 windows on workspace 2?")
    assert item["detail"] == "Close 3 windows on workspace 2?"
    assert "Close 3 windows" in (paths.folder("data") / "phone-inbox.json").read_text()


def test_only_questions_carry_words(inbox):
    assert "detail" not in inbox.add("timer", "Reminder")


def test_a_question_event_keeps_its_words_but_the_push_stays_title_only(inbox, monkeypatch):
    from jarvis.actions import notes
    sent = []
    monkeypatch.setattr(notes, "send_push", lambda title, by: sent.append(title))
    monkeypatch.setattr(devices, "listing", lambda: [{"confirmed": True}])
    monkeypatch.setattr(config, "secret", lambda key: "topic")
    from jarvis.core.events import Bus
    server = PhoneServer({}, Bus(), lambda: {}, None)

    async def run():
        server.loop = asyncio.get_running_loop()
        watching = asyncio.create_task(server.alerts.watch())
        await asyncio.sleep(0)
        server.bus.publish("confirm", token="t", question="Close 3 windows?", origin="voice")
        for _ in range(50):
            await asyncio.sleep(0.01)
            if sent:
                break
        watching.cancel()

    asyncio.run(run())
    assert inbox.after(0)[-1]["detail"] == "Close 3 windows?"
    assert sent == ["Jarvis needs your yes"]  # never the question's words


def test_modes_command(monkeypatch):
    """D207: what is running, for Home's line under the greeting."""
    from jarvis.actions import focus, study_mode
    commands = Commands(quiet_conversation(), lambda: {}, asyncio.Event())
    monkeypatch.setattr(study_mode, "active", lambda now=None: True)
    monkeypatch.setattr(study_mode, "load", lambda: {"until": 1795990000.4})
    monkeypatch.setattr(focus, "active", lambda now=None: True)
    monkeypatch.setattr(focus, "until", lambda: 1795980000.0)
    assert asyncio.run(commands.cmd_modes({}, "remote:abc")) == {"study_until": 1795990000, "focus_until": 1795980000}
    monkeypatch.setattr(study_mode, "active", lambda now=None: False)
    monkeypatch.setattr(focus, "active", lambda now=None: False)
    assert asyncio.run(commands.cmd_modes({}, "remote:abc")) == {"study_until": 0, "focus_until": 0}
    assert "modes" in phone.PHONE_OK


def test_a_new_inbox_item_reaches_an_open_app_live(inbox):
    """Live test 11-25: a reminder while the app was open never showed (the app read the inbox only on connect)."""
    server = PhoneServer({}, None, lambda: {}, None)
    mine, other = (Link(SimpleNamespace(id=name), SimpleNamespace(closed=False)) for name in ("abc", "xyz"))
    server.links = {mine, other}
    server.alerts.timer_due(None)
    for link in (mine, other):  # every phone connected gets it
        message = json.loads(link.out.get_nowait())
        assert message["event"] == "inbox" and message["item"]["title"] == "Reminder"


def test_tailscale_down_is_logged_once_not_at_every_bind(monkeypatch, caplog):
    """F443 (27 lines in the log): rebind_loop binds every minute; Tailscale staying down is said once."""
    import logging

    from jarvis.ipc import devices
    from jarvis.ipc.phone import PhoneServer

    caplog.set_level(logging.INFO, logger="jarvis")
    monkeypatch.setattr(devices, "addresses", lambda: {"lan": None, "tailscale": None})
    server = PhoneServer({}, None, lambda: {}, None)
    for _ in range(3):
        asyncio.run(server.bind())
    assert len([r for r in caplog.records if "Tailscale isn't up" in r.getMessage()]) == 1
