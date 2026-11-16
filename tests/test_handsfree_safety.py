"""v1.17 hands-free safety and comfort: the voiceprint, guests can't act, a spoken "yes" while media
plays, the follow-up window, and the Super+Y key lines. No real mic, model or pactl."""

import asyncio
import json
import os

import numpy as np
import pytest

import setup
from jarvis.actions import policy, registry
from jarvis.actions.registry import Action
from jarvis.audio import devices, voiceprint
from jarvis.core import config
from jarvis.services import conversation  # noqa: F401  (registers the actions)
from jarvis.services import handsfree as handsfree_module  # noqa: F401
from jarvis.stt.listen import Heard
from tests.test_brain import run_daemon
from tests.test_handsfree import FakeMic, fake_audio, feed, pactl  # noqa: F401  (fixtures used by name)

SECOND = b"\0\0" * 16000  # one second of 16 kHz 16-bit audio


@pytest.fixture
def fake_voices(monkeypatch):
    """A model stand-in: audio starting with b'A' is your voice, b'B' someone else's."""
    you, other = np.array([1.0, 0.0], np.float32), np.array([0.0, 1.0], np.float32)
    monkeypatch.setattr(voiceprint, "embed", lambda pcm: you if pcm[:1] == b"A" else other)
    voiceprint.model_path().write_bytes(b"model")
    return lambda who, seconds=1.0: (b"A" if who == "you" else b"B") + b"\0" * int(32000 * seconds - 1)


# ---------- the voiceprint ----------

def test_enrol_keeps_only_a_vector_and_judges_in_bands(fake_voices):
    assert voiceprint.verdict(fake_voices("you"))[0] == "off"  # not enrolled: everyone allowed
    summary = voiceprint.enrol([fake_voices("you"), fake_voices("you")])
    stored = json.loads(voiceprint.owner_file().read_text())
    assert summary["recordings"] == 2 and len(stored["vector"]) == 2 and "audio" not in stored
    assert oct(voiceprint.owner_file().stat().st_mode & 0o777) == "0o600"
    assert voiceprint.verdict(fake_voices("you")) == ("you", 1.0)
    assert voiceprint.verdict(fake_voices("other")) == ("other", 0.0)
    assert voiceprint.verdict(fake_voices("you", seconds=0.3))[0] == "unsure"  # too short to judge
    config.set_value("handsfree.voice_reject", -1.0)
    assert voiceprint.verdict(fake_voices("other"))[0] == "unsure"  # between the bands
    config.set_value("handsfree.verify_voice", False)
    assert voiceprint.verdict(fake_voices("other"))[0] == "off"


def test_a_guest_may_read_but_never_change():
    speak = Action("jarvis.setting", {"key": "voice.speed", "value": 1.2}, "guest")
    look = Action("device.info", {"topic": "time"}, "guest")
    assert policy.classify(speak, registry.get("jarvis.setting"), "free").decision == "DENY"
    assert policy.classify(look, registry.get("device.info"), "task").decision == "ALLOW"


# ---------- in a running daemon ----------

def hands_free_command(monkeypatch, conv, said: str, voice: bytes):
    """Make the next hands-free command hear `said` in `voice` (the speech engine is faked)."""
    async def stop():
        conv.listener.source = None
        conv.listener.audio = bytearray(voice)
        return Heard(text=said, engine="cloud", confidence=0.95)

    monkeypatch.setattr(conv.listener, "stop", stop)
    monkeypatch.setattr(conv.listener, "_connect", lambda: asyncio.sleep(0))


async def wake_and_say(hands, conv):
    """'Jarvis' + a command + silence, through the fake mic; waits for the turn."""
    await feed(hands, [(True, ["jarvis"])])
    await asyncio.sleep(0.1)
    await feed(hands, [(True, [])] * 3 + [(False, [])] * 16)
    await asyncio.sleep(0.2)
    if conv.turn:
        await conv.turn


@pytest.mark.parametrize("who, status", [("you", "done"), ("other", "denied")])
def test_only_your_voice_changes_things(fake_audio, fake_voices, monkeypatch, who, status):  # noqa: F811
    voiceprint.enrol([fake_voices("you")])
    config.set_value("handsfree.follow_up_s", 0)

    async def check(daemon):
        conv = daemon.conversation
        hands_free_command(monkeypatch, conv, "speak faster", fake_voices(who))
        await conv.handsfree.start("ui")
        await wake_and_say(conv.handsfree, conv)
        return conv.history[-1], conv.last_reply

    turn, reply = run_daemon(check)
    assert turn["actions"][0]["status"] == status
    if who == "other":
        assert "only your own voice" in reply and config.get("voice.speed") == 1.0
    else:
        assert config.get("voice.speed") == 1.1


def test_a_guest_cannot_answer_or_undo(fake_audio, fake_voices, monkeypatch):  # noqa: F811
    voiceprint.enrol([fake_voices("you")])

    async def check(daemon):
        conv = daemon.conversation
        replies = []
        for word in ("undo", "status"):
            hands_free_command(monkeypatch, conv, word, fake_voices("other"))
            if not conv.handsfree.on:
                await conv.handsfree.start("ui")
            await wake_and_say(conv.handsfree, conv)
            replies.append(conv.last_reply)
        return replies

    undo, status = run_daemon(check)
    assert undo.startswith("Only ") and "can ask me that" in undo
    assert status.startswith("Safety level")  # harmless words still work


@pytest.mark.parametrize("playing, answered", [(True, False), (False, True)])
def test_spoken_yes_while_media_plays(fake_audio, monkeypatch, playing, answered):  # noqa: F811
    monkeypatch.setattr(devices, "media_playing", lambda: playing)
    config.set_value("handsfree.follow_up_s", 0)

    async def check(daemon):
        conv = daemon.conversation
        conv.gate.ask([Action("power.action", {"op": "shutdown"}, "voice")], "Shut down the computer?", "voice")
        hands_free_command(monkeypatch, conv, "yes", b"A" * 32000)
        await conv.handsfree.start("ui")
        await wake_and_say(conv.handsfree, conv)
        return len(conv.gate.pending), conv.last_reply

    still_open, reply = run_daemon(check)
    assert (still_open == 0) == answered
    if playing:
        assert reply == "Something is playing, so for this one press Super Y or click Yes."


def test_media_playing_skips_effects_and_jarvis(monkeypatch):
    streams = [{"corked": False, "properties": {"media.name": "Laptop Speaker Studio"}},  # EQ: no program
               {"corked": False, "properties": {"application.process.id": str(os.getpid())}},  # Jarvis
               {"corked": True, "properties": {"application.process.id": "4242"}}]  # a paused video
    monkeypatch.setattr(devices, "_pactl", lambda *args: json.dumps(streams))
    assert not devices.media_playing()
    streams.append({"corked": False, "properties": {"application.process.id": "4242"}})  # now playing
    assert devices.media_playing()


def test_follow_up_window(fake_audio, monkeypatch):  # noqa: F811
    config.set_value("handsfree.follow_up_s", 0.6)

    async def check(daemon):
        conv = daemon.conversation
        queue = daemon.bus.subscribe()
        hands_free_command(monkeypatch, conv, "what time is it", b"A" * 32000)
        hands = conv.handsfree
        await hands.start("ui")
        await wake_and_say(hands, conv)
        await asyncio.sleep(0.4)
        opened = hands.follow_until > 0
        await feed(hands, [(True, [])])  # you speak again, no wake word: a new command opens
        await asyncio.sleep(0.1)
        followed = conv.listener.listening
        await feed(hands, [(True, [])] * 2 + [(False, [])] * 16)
        await asyncio.sleep(0.4)
        if conv.turn:
            await conv.turn
        await asyncio.sleep(0.4)
        await feed(hands, [(False, [])] * 16)  # silence through the whole window: it closes
        events = [queue.get_nowait() for _ in range(queue.qsize())]
        return opened, followed, len(conv.history), hands.follow_until, events

    opened, followed, turns, still_open, events = run_daemon(check)
    assert opened and followed and turns == 2 and still_open == 0
    windows = [e["seconds"] for e in events if e["event"] == "follow_up"]
    assert windows[0] == 0.6 and windows[-1] == 0


# ---------- Super+Y in your Hyprland bindings ----------

def test_super_y_is_added_inside_the_jarvis_block_and_removed_with_it():
    before = ["bind A", "", setup.BIND_MARK, setup.key_lines()[0], "bind B"]  # an older install: Super+Z only
    after, added = setup.add_keys(before)
    assert added == ["Super+Y", "Super+Shift+J", "the no-screen-share rule"]  # v1.18 added the last two
    assert after.index(setup.key_lines()[1]) == after.index(setup.key_lines()[0]) + 1
    assert setup.add_keys(after)[1] == []  # safe to run again
    assert setup.remove_keys(after) == ["bind A", "", "bind B"]
    fresh, added = setup.add_keys(["bind A"])
    assert added == ["Super+Z", "Super+Y", "Super+Shift+J", "the no-screen-share rule"]
    assert fresh[-5] == setup.BIND_MARK
