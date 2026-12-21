"""v1.36 part 20 (D198; D325): leaving and arriving with your phone, from the home Wi-Fi (proactive.lock_on_leave).
Coming home is noticed for the proactive mind. The phone's answers on the network, the lock state, No-lock and the
conversation are fakes; nothing is pinged, locked or spoken for real."""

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
    presence.STATE.update(answered_at=0.0, quiet_since=0.0, left_at=0.0, asked=False, seen_at=0.0, probed_at=0.0)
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
    config.set_value("proactive.lock_on_leave", False)
    presence.seen("def", "192.168.1.40")
    assert "def" not in presence.phones()


def gate_conv(status="done"):
    """A FakeConv whose gate runs (or, at a strict safety level, asks about) what is submitted."""
    from jarvis.actions.gate import Outcome

    conv = FakeConv()
    conv.submitted = []

    async def submit(action):
        conv.submitted.append((action.kind, action.origin))
        return Outcome(status, "Locked." if status == "done" else "Lock the screen?", kind=action.kind)
    conv.submit = submit
    return conv


def test_leaving_with_the_phone_locks_the_pc_once_and_tells_the_phone(phone):
    """F352 (12-07 21:26): "You've left with your phone. Shall I lock the PC?" was shown on the PC that nobody was
    at. Leaving with the phone now locks the PC through the gate, and the phone's bell says so."""
    conv = gate_conv()
    look(conv, 1000)
    phone["answers"] = False
    look(conv, 1030)
    look(conv, 1030 + 9 * 60)
    assert conv.submitted == []  # nine quiet minutes: a sleeping phone may miss a probe or two
    look(conv, 1030 + 10 * 60)
    look(conv, 1030 + 20 * 60)
    assert conv.submitted == [("session.lock", "proactive")]  # once per leaving
    assert conv.asked == [] and conv.said == []  # no question on the PC, nothing said to the empty room
    assert [e["title"] for e in conv.published("nudge_phone")] == [delivery.LOCKED_TITLE]


def test_when_the_gate_asks_about_the_lock_the_phone_is_not_told_it_was_locked(phone):
    """A safety level that asks for a lock: the gate's question goes to the phone's bell; no "locked" title."""
    conv = gate_conv("asked")
    phone["answers"] = False
    look(conv, 1000)
    look(conv, 1000 + 11 * 60)
    assert conv.submitted == [("session.lock", "proactive")] and conv.published("nudge_phone") == []


def test_a_locked_pc_or_no_lock_asks_nothing(phone):
    conv = gate_conv()
    phone.update(answers=False, locked=True)
    look(conv, 1000)
    look(conv, 1000 + 11 * 60)
    presence.STATE.update(quiet_since=0.0, left_at=0.0, asked=False)
    phone.update(locked=False, no_lock=1e12)  # No-lock: you keep it unlocked on purpose
    look(conv, 5000)
    look(conv, 5000 + 11 * 60)
    assert conv.asked == [] and conv.submitted == []


def test_back_home_after_an_hour_is_noticed_for_the_mind(phone):
    conv = gate_conv()
    delivery.NOTICES.clear()
    phone["answers"] = False
    look(conv, 1000)
    look(conv, 1000 + 11 * 60)
    phone["answers"] = True
    look(conv, 1000 + 2 * 3600)
    found = [n["text"] for n in delivery.take_notices() if n["kind"] == "presence"]
    assert len(found) == 1 and found[0].startswith("the phone is back on the home Wi-Fi after")
    assert conv.said == []  # what to say when you are back is the mind's


def test_a_short_trip_is_not_noticed(phone):
    conv = gate_conv()
    delivery.NOTICES.clear()
    phone["answers"] = False
    look(conv, 1000)
    look(conv, 1000 + 11 * 60)
    phone["answers"] = True
    look(conv, 1000 + 20 * 60)  # back after twenty minutes: not home again
    assert [n for n in delivery.take_notices() if n["kind"] == "presence"] == [] and conv.said == []


def test_at_the_pc_or_no_address_known_nothing_is_probed(phone, monkeypatch):
    probed = []
    monkeypatch.setattr(presence, "answers", lambda address: probed.append(address) or False)
    conv = gate_conv()
    look(conv, 1000, away=False)
    look(conv, 1030, away=False)
    assert probed == [HOME]  # at the PC = home; F512: one probe per PRESENT_PROBE_S, to know the phone answers at all
    probed.clear()
    presence._file().unlink()
    look(conv, 2000)
    assert probed == [] and conv.asked == []  # no home address yet: unavailable


def test_a_phone_that_was_not_answering_anyway_never_locks_the_pc(phone):
    """F512 (12-21 03:25): the PC was locked while the owner was reading at it: a few still minutes and a phone asleep
    that didn't answer the probes were enough. Its silence counts only if it really answered shortly before."""
    conv = gate_conv()
    phone["answers"] = False
    look(conv, 1000, away=False)  # at the PC: the phone is probed, and doesn't answer
    look(conv, 1300)
    look(conv, 1300 + 11 * 60)
    assert conv.submitted == []  # one sign only: not locked
    look(conv, 5000, away=False)
    phone["answers"] = True
    look(conv, 5000 + presence.PRESENT_PROBE_S, away=False)  # a probe while at the PC finds it answering
    phone["answers"] = False
    look(conv, 5400)
    look(conv, 5400 + 10 * 60)
    assert conv.submitted == [("session.lock", "proactive")]  # it answered, then went quiet: left with it
