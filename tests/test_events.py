"""Tests for the voice state (priority, revision numbers) and the event bus."""

import asyncio

import pytest

from jarvis.core.events import STATES, Bus, VoiceState, resolve


def test_priority_order():
    base = {"running": True}
    assert resolve({})[0] == "off"
    assert resolve(base)[0] == "idle"
    assert resolve({**base, "mic_open": True})[0] == "listening"
    assert resolve({**base, "mic_open": True, "turn": "thinking"})[0] == "thinking"
    assert resolve({**base, "turn": "speaking", "confirm": "Send it?"})[0] == "confirm"
    assert resolve({**base, "confirm": "Send it?", "error": "mic gone"})[0] == "error"
    assert resolve({**base, "error": "x", "stopping": True})[0] == "stopping"


def test_every_resolved_state_is_known():
    for turn in (None, "thinking", "working", "speaking"):
        for mic in (False, True):
            assert resolve({"running": True, "turn": turn, "mic_open": mic})[0] in STATES


def test_revision_only_moves_on_real_change():
    async def scenario():
        bus = Bus()
        queue = bus.subscribe()
        voice = VoiceState(bus)
        assert voice.update(running=True) is True
        assert voice.update(mic_open=False) is False  # same state: no event, no new revision
        voice.update(turn="thinking")
        return voice.rev, [queue.get_nowait() for _ in range(queue.qsize())]

    rev, events = asyncio.run(scenario())
    assert rev == 2
    assert [e["state"] for e in events] == ["idle", "thinking"]
    assert [e["rev"] for e in events] == [1, 2]


def test_unknown_fact_is_refused():
    with pytest.raises(KeyError):
        VoiceState(Bus()).update(mood="happy")


def test_slow_listener_drops_oldest_not_blocks():
    async def scenario():
        bus = Bus()
        queue = bus.subscribe(size=2)
        for i in range(5):
            bus.publish("log", n=i)
        return [queue.get_nowait()["n"] for _ in range(queue.qsize())]

    assert asyncio.run(scenario()) == [3, 4]
