"""v1.16 hands-free: endpointing, the tap, echo cancelling, the echo ledger, wake -> command, barge-in,
device changes and sleep. No real mic, model or pactl: everything that touches the machine is faked."""

import asyncio
import json

import numpy as np
import pytest

from jarvis.audio import devices
from jarvis.audio.handsfree import Endpointer, Recent, Tap
from jarvis.core import paths
from jarvis.services import handsfree as handsfree_module
from jarvis.stt.listen import Heard
from tests.test_brain import run_daemon

CHUNK = np.zeros(800, np.int16).tobytes()  # 50 ms of silence


# ---------- the small parts ----------

def test_endpointer():
    end = Endpointer()
    end.start(now=0.0)
    assert end.update(False, now=1.0) is None
    assert end.update(False, now=4.1) == "no_speech"  # the wake word, then nothing
    end.start(now=0.0)
    assert end.update(True, now=0.5) is None and end.update(False, now=1.0) is None
    assert end.update(False, now=1.25) == "end"  # 0.7 s of silence after speech
    end.start(now=0.0)
    assert end.update(True, now=15.5) == "too_long"


def test_tap_keeps_preroll_and_early_chunks():
    tap = Tap([b"a", b"b"])
    tap.push(b"c")  # before the Listener started reading: kept
    got = []
    tap.start(got.append)
    tap.push(b"d")
    tap.stop()
    tap.push(b"e")  # after stop: dropped
    assert got == [b"a", b"b", b"c", b"d"]
    recent = Recent(0.1)  # two chunks of 50 ms
    for chunk in (b"1", b"2", b"3"):
        recent.add(chunk)
    assert recent.take() == [b"2", b"3"] and recent.take() == []


# ---------- devices (a fake pactl) ----------

class FakePactl:
    """Answers pactl like PipeWire would; records every call."""

    def __init__(self, sink="alsa_output.speakers", source="alsa_input.mic", sinks=None):
        self.sink, self.source, self.calls = sink, source, []
        self.sinks = sinks or [{"name": "alsa_output.speakers", "active_port": "analog-output-speaker",
                                "properties": {"device.bus": "pci"}},
                               {"name": "bluez_output.buds", "active_port": "headset-output",
                                "properties": {"device.bus": "bluetooth", "device.form_factor": "headset"}}]

    def __call__(self, *args):
        self.calls.append(args)
        if args[:3] == ("-f", "json", "info"):
            return json.dumps({"default_sink_name": self.sink, "default_source_name": self.source})
        if args[:4] == ("-f", "json", "list", "sinks"):
            return json.dumps(self.sinks)
        if args[:4] == ("-f", "json", "list", "modules"):
            return "[]"
        if args[0] == "load-module":
            return "77\n"
        if args[0] == "set-default-sink":
            self.sink = args[1]
        if args[0] == "set-default-source":
            self.source = args[1]
        return ""


@pytest.fixture
def pactl(monkeypatch):
    fake = FakePactl()
    monkeypatch.setattr(devices, "_pactl", fake)
    return fake


def test_output_kind(pactl):
    assert devices.output_kind("alsa_output.speakers") == "speakers"
    assert devices.output_kind("bluez_output.buds") == "headphones"
    assert devices.output_kind("effect_input.realme_buds_studio") == "headphones"  # your EQ'd buds
    assert devices.output_kind("effect_input.laptop_speaker_studio") == "speakers"
    assert devices.output_kind("something.unknown") == "speakers"  # unknown: cancel echo to be safe
    assert devices.is_bluetooth("bluez_input.88:0E") and not devices.is_bluetooth("alsa_input.mic")


def test_echo_cancel_puts_your_devices_back(pactl):
    echo = devices.EchoCancel()
    echo.start()
    load = next(c for c in pactl.calls if c[0] == "load-module")
    assert "sink_master=alsa_output.speakers" in load and "source_master=alsa_input.mic" in load
    assert "aec_args=webrtc.noise_suppression=false" in load  # D115: it cut words and changed your voice
    assert (pactl.sink, pactl.source) == (devices.ECHO_SINK, devices.ECHO_SOURCE)
    assert (paths.runtime_dir() / "echo-cancel.json").exists()  # survives a crash: cleanup() restores
    echo.stop()
    assert (pactl.sink, pactl.source) == ("alsa_output.speakers", "alsa_input.mic")
    assert ("unload-module", "77") in pactl.calls and not (paths.runtime_dir() / "echo-cancel.json").exists()


def test_a_device_you_picked_meanwhile_is_kept(pactl):
    echo = devices.EchoCancel()
    echo.start()
    pactl.sink = "bluez_output.buds"  # you switched to your buds while hands-free was on
    echo.stop()
    assert pactl.sink == "bluez_output.buds" and pactl.source == "alsa_input.mic"


def test_cleanup_after_a_crash(pactl):
    devices.EchoCancel().start()  # "crash": never stopped
    devices.cleanup()
    assert (pactl.sink, pactl.source) == ("alsa_output.speakers", "alsa_input.mic")


# ---------- the controller in a running daemon ----------

class FakeMic:
    """Stands in for capture.Mic: the test pushes chunks through `send`."""
    opened: list = []

    def start(self, on_chunk, loop=None):
        FakeMic.opened.append(self)
        self.on_chunk = on_chunk

    def stop(self):
        self.on_chunk = None


class FakeEars:
    """Stands in for audio.handsfree.Ears: returns what the test queued for each chunk."""

    def __init__(self, *args):
        self.script = []
        self.vad = type("V", (), {"reset": lambda self: None})()

    def feed(self, pcm):
        return self.script.pop(0) if self.script else (False, [])


@pytest.fixture
def fake_audio(monkeypatch, pactl):
    """Hands-free with a fake mic, fake ears, and the models 'present'."""
    FakeMic.opened = []
    monkeypatch.setattr(handsfree_module, "Mic", FakeMic)
    monkeypatch.setattr(handsfree_module, "Ears", FakeEars)
    monkeypatch.setattr(handsfree_module, "models_missing", lambda: "")
    monkeypatch.setattr(handsfree_module, "PAUSED", False)  # D176 pauses it for real use; the code is still tested
    return pactl


async def feed(hands, script, chunks=1):
    """Queue (speaking, heard) results and push that many chunks, 50 ms apart like the real mic."""
    hands.ears.script += script
    for _ in range(max(chunks, len(script))):
        FakeMic.opened[-1].on_chunk(CHUNK)
        await asyncio.sleep(0.05)


def test_on_off_by_voice_with_echo_cancel_on_speakers(fake_audio):
    async def check(daemon):
        conv = daemon.conversation
        await conv.respond("hands free", "voice")
        on = (conv.handsfree.on, conv.handsfree.output, conv.last_reply, daemon.snapshot()["hands_free"])
        sink_while_on = fake_audio.sink
        await conv.respond("push to talk", "voice")
        return on, sink_while_on, conv.handsfree.on, conv.last_reply

    on, sink_while_on, after, reply = run_daemon(check)
    assert on[:2] == (True, "speakers") and "cancelling echo" in on[2] and on[3] is True
    assert sink_while_on == devices.ECHO_SINK
    assert not after and reply == "Back to push to talk." and fake_audio.sink == "alsa_output.speakers"


def test_hands_free_is_paused(fake_audio, monkeypatch):
    """D176 (owner, 2026-11-25): hands-free is paused. Asking for it says so, and no mic or local ears open."""
    monkeypatch.setattr(handsfree_module, "PAUSED", True)

    async def check(daemon):
        conv = daemon.conversation
        await conv.respond("hands free", "voice")
        return conv.handsfree.on, conv.handsfree.ears, conv.last_reply

    on, ears, reply = run_daemon(check)
    assert not on and ears is None and FakeMic.opened == []
    assert reply == "Hands-free is paused for now. Use Super Z to talk."


def test_headphones_need_no_echo_cancel_and_a_bluetooth_mic_is_refused(fake_audio):
    fake_audio.sink = "bluez_output.buds"

    async def check(daemon):
        hands = daemon.conversation.handsfree
        said = await hands.start("ui")
        output = hands.output
        await hands.stop("ui")
        fake_audio.source = "bluez_input.buds"
        refused = await hands.start("ui")
        return said, output, refused, hands.on

    said, output, refused, on = run_daemon(check)
    assert output == "headphones" and "echo" not in said
    assert not any(c[0] == "load-module" for c in fake_audio.calls)
    assert "Bluetooth headset" in refused and not on


def test_wake_word_runs_a_command_and_silence_ends_it(fake_audio, monkeypatch):
    async def check(daemon):
        conv = daemon.conversation
        heard_audio = []

        async def stop():  # the speech engine: what the Tap delivered becomes "what time is it"
            heard_audio.extend(conv.listener.audio)
            conv.listener.source = None
            return Heard(text="what time is it", engine="cloud", confidence=0.95)

        monkeypatch.setattr(conv.listener, "stop", stop)
        monkeypatch.setattr(conv.listener, "_connect", lambda: asyncio.sleep(0))
        hands = conv.handsfree
        await hands.start("ui")
        await feed(hands, [(False, [])] * 4)  # pre-roll
        await feed(hands, [(True, ["jarvis"])])
        await asyncio.sleep(0.1)
        listening = conv.listener.listening
        await feed(hands, [(True, [])] * 6 + [(False, [])] * 16)  # speech, then 0.8 s of silence
        await asyncio.sleep(0.2)
        if conv.turn:
            await conv.turn
        return listening, conv.history[-1], len(heard_audio), hands.tap

    listening, turn, audio_bytes, tap = run_daemon(check)
    assert listening and turn["text"] == "what time is it" and turn["action"] == "device.info"
    assert audio_bytes >= 5 * len(CHUNK)  # the pre-roll and the command reached the speech engine
    assert tap is None  # back to listening for the wake word


def test_nothing_after_the_wake_word_closes_quietly(fake_audio, monkeypatch):
    monkeypatch.setattr(Endpointer, "NO_SPEECH_S", 0.3)

    async def check(daemon):
        conv = daemon.conversation
        monkeypatch.setattr(conv.listener, "_connect", lambda: asyncio.sleep(0))
        hands = conv.handsfree
        await hands.start("ui")
        await feed(hands, [(True, ["hey_jarvis"])])
        await asyncio.sleep(0.05)
        await feed(hands, [(False, [])] * 10)
        await asyncio.sleep(0.1)
        return conv.listener.listening, hands.tap, len(conv.history)

    listening, tap, turns = run_daemon(check)
    assert not listening and tap is None and turns == 0


def test_barge_in_only_stops_jarvis(fake_audio, monkeypatch):
    async def check(daemon):
        conv = daemon.conversation
        stopped = []

        async def cancel(origin):
            stopped.append(origin)
            return "cancelled"

        monkeypatch.setattr(conv, "cancel", cancel)
        conv.speaker = type("S", (), {"busy": True, "close": lambda self: None})()
        hands = conv.handsfree
        await hands.start("ui")
        await feed(hands, [(True, ["stop"])])
        conv.speaker.busy = False
        await feed(hands, [(True, ["stop"])])  # "stop" while Jarvis is quiet: nothing to stop
        return list(stopped), conv.listener.listening  # (a copy: the daemon's shutdown cancels too)

    stopped, listening = run_daemon(check)
    assert stopped == ["barge-in"] and not listening


def test_echo_ledger():
    class Conv:
        said = []

    hands = handsfree_module.HandsFree.__new__(handsfree_module.HandsFree)
    hands.conv = Conv()
    Conv.said = [(handsfree_module.time.monotonic(), "Volume is now at forty percent, sir.")]
    assert hands.is_echo("volume is now at forty percent")
    assert not hands.is_echo("open chrome on workspace two")
    assert not hands.is_echo("yes")  # too short to judge


def test_device_change_restarts_and_sleep_reopens(fake_audio):
    async def check(daemon):
        conv = daemon.conversation
        hands = conv.handsfree
        events = []
        conv.speaker = type("S", (), {"busy": False, "close": lambda self: events.append("close"),
                                      "start": lambda self: events.append("start")})()
        await hands.start("ui")
        await hands.device_changed()  # our own switch to the echo pair: nothing to do
        mics = len(FakeMic.opened)
        fake_audio.sink = "bluez_output.buds"  # you picked your buds
        await hands.device_changed()
        after_change = (hands.on, hands.output, len(FakeMic.opened))
        handsfree_module.asyncio.sleep, real_sleep = (lambda s: real_sleep(0)), asyncio.sleep
        try:
            await hands.sleeping()
            asleep = hands.on
            await hands.woke()
        finally:
            handsfree_module.asyncio.sleep = real_sleep
        return mics, after_change, asleep, hands.on, list(events)  # (a copy: shutdown closes the speaker too)

    mics, after_change, asleep, awake, events = run_daemon(check)
    assert mics == 1 and after_change == (True, "headphones", 2)
    assert not asleep and awake and events == ["close", "start"]


def test_sleep_watcher_reads_logind(monkeypatch):
    lines = [b"/org/freedesktop/login1: org.freedesktop.login1.Manager.PrepareForSleep (true,)\n",
             b"/org/freedesktop/login1: org.freedesktop.login1.Manager.PrepareForSleep (false,)\n"]

    class Proc:
        """gdbus monitor, replaying two signals, then ending."""
        def __init__(self):
            self.stdout = self

        async def readline(self):
            return lines.pop(0) if lines else b""

        def kill(self):
            pass

    async def spawn(*args, **kwargs):
        assert args[:3] == ("gdbus", "monitor", "--system")
        return Proc()

    async def scenario():
        seen = []

        async def asleep():
            seen.append("sleep")

        async def awake():
            seen.append("wake")
            raise asyncio.CancelledError  # stop the watcher after one round

        monkeypatch.setattr(devices.asyncio, "create_subprocess_exec", spawn)
        try:
            await devices.watch_sleep(asleep, awake)
        except asyncio.CancelledError:
            pass
        return seen

    assert asyncio.run(scenario()) == ["sleep", "wake"]


def test_its_own_jarvis_while_speaking_is_not_a_wake_word(fake_audio, monkeypatch):
    """F15 (11-19 17:15, 11-20 21:12): "wake word (barge-in)" 2.2 s after "Say Jarvis when you need me" was spoken.
    While Jarvis speaks and WAKE_QUIET_S after, "Jarvis" opens nothing; after that it does."""
    from jarvis.services import handsfree as service

    async def check(daemon):
        conv = daemon.conversation
        conv.speaker = type("S", (), {"busy": True, "close": lambda self: None})()
        hands = conv.handsfree
        await hands.start("ui")
        await feed(hands, [(True, ["jarvis"])])
        during = hands.tap is not None
        conv.speaker.busy = False
        hands.talked_at -= service.WAKE_QUIET_S + 0.1  # a moment later
        await feed(hands, [(True, ["jarvis"])])
        await asyncio.sleep(0.05)
        return during, hands.tap is not None

    during, after = run_daemon(check)
    assert not during and after


def test_misheard_hands_free_words_still_switch_it():
    """F15: "turn off hands to remove", "turn off handspring", "turn on hands pre mode" all fell through."""
    from jarvis.brain.fastpath import control

    assert control.match("turn off hands to remove") == control.match("turn off handspring") == "hands_free_off"
    assert control.match("turn on hands pre mode") == "hands_free"
