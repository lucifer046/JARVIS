"""v1.36 part 20 (D198): leaving and arriving with your phone, from the home Wi-Fi. The phone's answers on the
network, the lock state, No-lock and the conversation are fakes; nothing is pinged, locked or spoken for real."""

import asyncio
import json

import pytest

from jarvis.core import config
from jarvis.hands import hyprland, system
from jarvis.services import delivery, presence
from tests.test_proactive import FakeConv

HOME = "192.168.1.23"


def test_only_home_network_addresses_are_kept():
    assert presence.home_address(HOME) and presence.home_address("10.0.0.5")
    assert not presence.home_address("100.101.2.3")  # Tailscale: the app connecting from outside
    assert not presence.home_address("8.8.8.8") and not presence.home_address("127.0.0.1")
    assert not presence.home_address("::1") and not presence.home_address("")


@pytest.fixture
def phone(monkeypatch):
    """Presence on; one phone seen at home; its answers on the network as a switch; the PC unlocked."""
    config.set_value("routines.proactive", True)
    presence.STATE.update(answered_at=0.0, quiet_since=0.0, left_at=0.0, asked=False)
    presence.seen("abc", HOME)
    state = {"answers": True, "locked": False, "no_lock": 0.0}
    monkeypatch.setattr(presence, "answers", lambda address: state["answers"] and address == HOME)
    monkeypatch.setattr(hyprland, "locked", lambda: state["locked"])
    monkeypatch.setattr(system, "no_lock_until", lambda: state["no_lock"])
    return state


def look(conv, now, away=True):
    asyncio.run(presence.check(conv, away, now))


def test_the_address_is_kept_and_tailscale_or_switched_off_is_not(phone):
    assert json.loads(presence._file().read_text()) == {"abc": {"address": HOME, "at": pytest.approx(
        json.loads(presence._file().read_text())["abc"]["at"])}}
    presence.seen("xyz", "100.101.2.3")
    assert "xyz" not in presence.phones()
    config.set_value("proactive.kinds", ["greeting"])
    presence.seen("def", "192.168.1.40")
    assert "def" not in presence.phones()


def test_leaving_with_the_phone_asks_once_about_the_lock(phone):
    conv = FakeConv()
    look(conv, 1000)
    phone["answers"] = False
    look(conv, 1030)
    look(conv, 1030 + 9 * 60)
    assert conv.asked == []  # nine quiet minutes: a sleeping phone may miss a probe or two
    look(conv, 1030 + 10 * 60)
    look(conv, 1030 + 20 * 60)
    assert conv.asked == [("session.lock", "You've left with your phone, sir. Shall I lock the PC?", "proactive")]
    assert conv.said == []  # not said to the empty room: the question reaches the phone's bell


def test_a_locked_pc_or_no_lock_asks_nothing(phone):
    conv = FakeConv()
    phone.update(answers=False, locked=True)
    look(conv, 1000)
    look(conv, 1000 + 11 * 60)
    presence.STATE.update(quiet_since=0.0, left_at=0.0, asked=False)
    phone.update(locked=False, no_lock=1e12)  # No-lock: you keep it unlocked on purpose
    look(conv, 5000)
    look(conv, 5000 + 11 * 60)
    assert conv.asked == []


def test_back_home_after_an_hour_says_what_was_held(phone):
    conv = FakeConv()
    phone["answers"] = False
    look(conv, 1000)
    look(conv, 1000 + 11 * 60)
    delivery.STATE["held"].append(delivery.Item("agents", "x", brief="Codex finished in Jarvis", at=1000 + 1800))
    phone["answers"] = True
    look(conv, 1000 + 2 * 3600)
    assert conv.said == ["Welcome home, sir. While you were out: Codex finished in Jarvis."]
    assert delivery.STATE["held"] == []  # the welcome back at the PC won't say it again


def test_a_short_trip_or_nothing_held_says_nothing(phone):
    conv = FakeConv()
    phone["answers"] = False
    look(conv, 1000)
    look(conv, 1000 + 11 * 60)
    phone["answers"] = True
    look(conv, 1000 + 20 * 60)  # back after twenty minutes: no welcome home
    assert conv.said == []


def test_at_the_pc_or_no_address_known_nothing_is_probed(phone, monkeypatch):
    probed = []
    monkeypatch.setattr(presence, "answers", lambda address: probed.append(address) or False)
    conv = FakeConv()
    look(conv, 1000, away=False)
    assert probed == []  # at the PC = home: no probe at all
    presence._file().unlink()
    look(conv, 2000)
    assert probed == [] and conv.asked == []  # no home address yet: unavailable
