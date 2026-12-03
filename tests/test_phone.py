"""Phone access, PC side (v1.28, D163): pairing, device tokens, fingerprint approvals, the output router,
the phone server (login, commands, live events, voice), files, the screen, alerts and phone access words.

Nothing here opens a real network port to the outside or runs a desktop program: the server is tested through
aiohttp's test client on 127.0.0.1, and programs (openssl, qrencode, grim) are fakes.
"""

import asyncio
import hashlib
import hmac
import json
import subprocess
import time

import numpy as np
import pytest

from jarvis.actions import policy, registry
from jarvis.actions.registry import Action
from jarvis.core import config, paths
from jarvis.hands import tools
from jarvis.ipc import devices

# ---------- helpers ----------

FAKE_CERT = """-----BEGIN CERTIFICATE-----
MIIBfjCCASWgAwIBAgIUQn0e4tq8n0v1k0VQh3m0Hk8hWvYwCgYIKoZIzj0EAwIw
FzEVMBMGA1UEAwwMamFydmlzLXBob25lMB4XDTI2MTEyNDAwMDAwMFoXDTM2MTEy
-----END CERTIFICATE-----
"""


def fake_openssl(calls: list):
    """A tools.EXEC that pretends to be openssl: writes a certificate and a key where it was told to."""
    def run(args, timeout, stdin):
        calls.append(args)
        if args[0] == "openssl":
            key, cert = args[args.index("-keyout") + 1], args[args.index("-out") + 1]
            open(key, "w").write("KEY")
            open(cert, "w").write(FAKE_CERT)
            return subprocess.CompletedProcess(args, 0, "", "")
        raise tools.Unavailable(f"tests never run {args[0]}")
    return run


def pair(name: str = "Pixel") -> dict:
    """Pair and confirm one phone; returns what the phone got."""
    got = devices.finish_pairing(devices.start_pairing(), name, "Pixel 8")
    devices.confirm(got["device_id"])
    return got


def sign(key: str, token: str, question: str, nonce: str, at: int) -> str:
    """What the phone's Keystore does after the fingerprint: HMAC-SHA256 over the approval message."""
    return hmac.new(bytes.fromhex(key), devices.approval_message(token, question, nonce, at), "sha256").hexdigest()


# ---------- Task 1: devices, pairing, approvals, the certificate ----------

def test_a_pairing_code_works_once_and_expires(monkeypatch):
    code = devices.start_pairing()
    got = devices.finish_pairing(code, "Pixel", "Pixel 8")
    assert got["token"] and len(got["approval_key"]) == 64
    assert got["check"] == devices.check_number(code, got["device_id"]) and len(got["check"]) == 6
    with pytest.raises(PermissionError):
        devices.finish_pairing(code, "Pixel", "Pixel 8")  # used up
    late = devices.start_pairing()
    now = time.time()
    monkeypatch.setattr(devices.time, "time", lambda: now + 121)
    with pytest.raises(PermissionError):
        devices.finish_pairing(late, "Pixel", "Pixel 8")  # expired
    devices.start_pairing()
    with pytest.raises(PermissionError):
        devices.finish_pairing("guess", "Pixel", "Pixel 8")  # wrong (and that code is now gone too)


def test_only_a_confirmed_unrevoked_device_logs_in():
    got = devices.finish_pairing(devices.start_pairing(), "Pixel", "Pixel 8")
    assert devices.authenticate(got["token"]) is None  # not confirmed yet
    devices.confirm(got["device_id"])
    assert devices.authenticate(got["token"]).id == got["device_id"]
    assert devices.authenticate("wrong") is None
    file = devices.devices_file()
    assert file.stat().st_mode & 0o777 == 0o600 and got["token"] not in file.read_text()
    assert all("key" not in row and "token_hash" not in row for row in devices.listing())
    closed = []
    devices.REVOKED.append(closed.append)
    try:
        assert devices.revoke(got["device_id"]) and closed == [got["device_id"]]
    finally:
        devices.REVOKED.clear()
    assert devices.authenticate(got["token"]) is None and devices.listing() == []


def test_an_approval_needs_the_right_key_a_fresh_time_and_a_new_nonce():
    one, two = pair("one"), pair("two")
    device = devices.authenticate(one["token"])
    at = int(time.time())
    good = sign(one["approval_key"], "tok", "Shut down?", "n1", at)
    assert devices.verify_approval(device, "tok", "Shut down?", "n1", at, good)
    assert not devices.verify_approval(device, "tok", "Shut down?", "n1", at, good)  # replayed nonce
    old = at - 121
    assert not devices.verify_approval(device, "tok", "Shut down?", "n2", old,
                                       sign(one["approval_key"], "tok", "Shut down?", "n2", old))
    assert not devices.verify_approval(device, "tok", "Delete everything?", "n3", at,
                                       sign(one["approval_key"], "tok", "Shut down?", "n3", at))  # other words
    assert not devices.verify_approval(device, "tok", "Shut down?", "n4", at,
                                       sign(two["approval_key"], "tok", "Shut down?", "n4", at))  # other phone


def test_the_certificate_is_made_once_with_openssl(monkeypatch):
    calls = []
    monkeypatch.setattr(tools, "EXEC", fake_openssl(calls))
    monkeypatch.setattr(devices.ssl, "PEM_cert_to_DER_cert", lambda text: b"der bytes")
    cert, key, fingerprint = devices.certificate()
    digest = hashlib.sha256(b"der bytes").hexdigest().upper()
    assert fingerprint == ":".join(digest[i:i + 2] for i in range(0, 64, 2))
    assert key.stat().st_mode & 0o777 == 0o600 and calls[0][:3] == ["openssl", "req", "-x509"]
    assert devices.certificate()[2] == fingerprint and len(calls) == 1  # the second call runs nothing


def test_phone_access_is_protected_from_actions():
    spec = registry.get("jarvis.setting")
    for key in ("phone.enabled", "phone.file_folders", "safety.level"):
        verdict = policy.classify(Action("jarvis.setting", {"key": key, "value": True}, "claude"), spec, "free")
        assert verdict.decision == "DENY", key


def test_the_phone_settings_have_their_defaults():
    assert config.get("phone.enabled") is False and config.get("phone.port") == 8766
    buttons = config.get("phone.quick_buttons")
    assert {"label": "Volume up", "text": "volume up"} in buttons and all(b["label"] and b["text"] for b in buttons)
    # the owner, 11-26 (D190, replacing 11-25's Unmute beside Mute): no Mute / Unmute or Play / Pause pairs; the app
    # has one toggle tile each for the sound, the mic and the music
    labels = [b["label"] for b in buttons]
    assert not {"Mute", "Unmute", "Play", "Pause"} & set(labels)
    assert paths.config_file().exists()


# ---------- Task 2: signed answers in the gate; phone turns keep their origin ----------

def quiet_conversation():
    """A Conversation whose spoken replies are collected in conv.said_text instead of being spoken."""
    from jarvis.core.events import Bus, VoiceState
    from jarvis.services.conversation import Conversation

    bus = Bus()
    conv = Conversation(bus, VoiceState(bus))
    conv.said_text = []

    async def speak(text, *args, **kwargs):
        """Stand-in for speak(): remember what would have been said."""
        conv.said_text.append(text)
    conv.speak = speak
    return conv


def test_a_phone_yes_needs_a_signature_but_a_no_does_not():
    async def scenario():
        conv = quiet_conversation()
        asked = conv.gate.ask([Action("shell.run", {"command": "true"}, "voice")], "Run true?", "voice")
        refused = await conv.answer(True, "remote:abc", asked.token)
        still_open = asked.token in conv.gate.pending
        done = await conv.answer(True, "remote:abc", asked.token, signed=True)
        second = conv.gate.ask([Action("shell.run", {"command": "true"}, "voice")], "Run true again?", "voice")
        declined = await conv.answer(False, "remote:abc", second.token)
        return refused, still_open, done, declined, conv.gate.pending, conv.said_text

    refused, still_open, done, declined, pending, said = asyncio.run(scenario())
    assert refused[0].status == "denied" and "fingerprint" in refused[0].message and still_open
    assert done[0].status == "done"  # a signed yes may answer the PC's own question
    assert declined[0].message == "Okay, I won't." and not pending
    assert "A yes from the phone needs your fingerprint." in said


def test_a_spoken_yes_from_the_phone_never_confirms():
    async def scenario():
        conv = quiet_conversation()
        asked = conv.gate.ask([Action("shell.run", {"command": "true"}, "voice")], "Run true?", "voice")
        await conv.respond("yes", "remote:abc")  # what a phone voice turn does with the words it heard
        return asked.token in conv.gate.pending

    assert asyncio.run(scenario())


def test_phone_voice_and_typed_turns_carry_the_phone_origin(monkeypatch):
    from jarvis.actions.gate import Outcome
    from jarvis.brain import orchestrator
    from jarvis.stt.listen import Heard, Listener

    async def scenario():
        conv = quiet_conversation()
        seen = []

        async def submit(action):
            """Spy on the gate: remember who asked, pretend it ran."""
            seen.append(action.origin)
            return Outcome("done", "Done.", kind=action.kind)

        monkeypatch.setattr(conv.gate, "submit", submit)
        await conv.typed("lock the screen", "remote:abc")
        state = {"on": False}
        monkeypatch.setattr(Listener, "listening", property(lambda self: state["on"]))

        async def start(source=None):
            state["on"] = True

        async def stop():
            state["on"] = False
            return Heard(text="lock the screen", engine="cloud", confidence=0.95)

        monkeypatch.setattr(conv.listener, "start", start)
        monkeypatch.setattr(conv.listener, "stop", stop)
        monkeypatch.setattr(orchestrator, "warm", lambda: asyncio.sleep(0))
        await conv.talk("start", "remote:abc", source=object())
        await conv.talk("stop", "remote:abc")
        await conv.turn
        return seen, conv.history[-1]["origin"]

    seen, saved = asyncio.run(scenario())
    assert seen == ["remote:abc", "remote:abc"] and saved == "remote:abc"
    spec = registry.get("app.close")  # D174: a "loss" action from the phone at "free": the fingerprint, no countdown
    verdict = policy.classify(Action("app.close", {"app": "x"}, "remote:abc"), spec, "free")
    assert verdict.decision == "FINGERPRINT"
    assert policy.classify(Action("app.close", {"app": "x"}, "remote:abc"), spec, "task").decision == "CONFIRM"


# ---------- Task 3: where the reply plays ----------

class FakeSpeaker:
    """Stands in for audio/output.py's Speaker: remembers what it played; finishes at once."""
    rate = 44100  # the voice's own rate (Supertonic, D227)

    def __init__(self):
        self.played, self.busy = [], False

    def play(self, samples):
        self.played.append(len(samples))
        future = asyncio.get_running_loop().create_future()
        future.set_result(True)
        return future

    def stop(self):
        self.played.append("stop")


def test_phone_pcm_is_24k_int16():
    from jarvis.audio.network import to_phone_pcm

    assert len(to_phone_pcm(np.zeros(44100, np.float32))) == 48000  # the voice's 44.1 kHz, resampled for the phone
    assert len(to_phone_pcm(np.zeros(24000, np.float32), 24000)) == 48000  # already the phone's rate
    loud = np.frombuffer(to_phone_pcm(np.full(441, 2.0, np.float32)), "<i2")
    assert loud.max() == 32767


def test_the_router_plays_where_it_is_told():
    from jarvis.audio.network import Outputs, PhoneSink

    async def scenario():
        pc, frames = FakeSpeaker(), []
        outputs = Outputs(pc)
        outputs.phone = PhoneSink(frames.append)
        samples = np.zeros(4410, np.float32)  # 0.1 s at 44.1 kHz
        results = {}
        for target in ("pc", "phone", "both"):
            pc.played.clear()
            frames.clear()
            outputs.target = target
            results[target] = (await outputs.play(samples), len(pc.played), len(frames))
        cut = outputs.play(samples)
        outputs.stop()
        return results, await cut, frames[-1]

    results, cut, last = asyncio.run(scenario())
    assert results["pc"] == (True, 1, 0)
    assert results["phone"][0] and results["phone"][1] == 0 and results["phone"][2] == 3  # 100 ms = 3 frames
    assert results["both"][1] == 1 and results["both"][2] == 3
    assert cut is False and last == b"S"  # stopped: the phone is told to drop its queue


def test_text_only_mutes_the_pc_but_the_phone_still_hears():
    from jarvis.audio.network import Outputs, PhoneSink

    async def scenario():
        pc, frames = FakeSpeaker(), []
        outputs = Outputs(pc)
        outputs.phone, outputs.pc_muted, outputs.target = PhoneSink(frames.append), True, "both"
        await outputs.play(np.zeros(441, np.float32))
        heard = (len(pc.played), all(f.startswith(b"A") for f in frames) and len(frames) > 0)
        outputs.target = "pc"
        return heard, outputs.silent()

    (pc_played, phone_heard), silent = asyncio.run(scenario())
    assert pc_played == 0 and phone_heard and silent


# ---------- Task 7: phone access words (the server, files, screen and alerts: test_phone_server.py) ----------

def test_phone_access_words_work_only_at_the_pc():
    from jarvis.services import controls

    calls = []

    async def switch(on):
        config.set_value("phone.enabled", on)
        calls.append(on)
        return "Phone access is off."

    controls.PHONE.update(switch=switch, forget=devices.revoke_all)
    config.set_value("phone.enabled", True)

    async def scenario():
        conv = quiet_conversation()
        await conv.respond("turn off phone access", "remote:abc")
        from_phone = (list(conv.said_text), config.get("phone.enabled"))
        await conv.respond("turn off phone access", "voice")
        pair("one"), pair("two")
        await conv.respond("forget my phone", "voice")
        return from_phone, conv.said_text, config.get("phone.enabled")

    (phone_said, still_on), said, now = asyncio.run(scenario())
    assert phone_said == ["Phone access can only be changed at the computer."] and still_on
    assert calls == [False] and not now
    assert said[-1] == "Forgot 2 phones. Pair again to use one." and devices.listing() == []


# ---------- Task 8: pairing from the PC ----------

def test_the_pair_command_gives_a_qr_and_refuses_the_phone(monkeypatch):

    calls = []
    openssl = fake_openssl(calls)

    def run(args, timeout, stdin):
        if args[0] == "qrencode":
            calls.append((args, stdin))
            return subprocess.CompletedProcess(args, 0, "##  ##\n  ##  \n", "")
        return openssl(args, timeout, stdin)

    monkeypatch.setattr(tools, "EXEC", run)
    monkeypatch.setattr(devices.ssl, "PEM_cert_to_DER_cert", lambda text: b"der")
    monkeypatch.setattr(devices, "addresses", lambda: {"lan": "192.168.1.5", "tailscale": None})
    commands = devices.DeviceCommands()

    result = asyncio.run(commands.cmd_phone_pair({}, "ui"))
    payload = __import__("json").loads(result["payload"])
    assert result["qr"] == ["101", "010"] and result["expires_in"] == 120
    assert payload["code"] and payload["port"] == 8766 and payload["lan"] == "192.168.1.5" and payload["fp"]
    assert calls[-1][1] == result["payload"]  # the code went on stdin, never on the command line
    assert devices.finish_pairing(payload["code"], "Pixel", "P8")["device_id"]
    with pytest.raises(PermissionError):
        asyncio.run(commands.cmd_phone_pair({}, "remote:abc"))


def test_devices_can_be_confirmed_and_revoked_from_the_pc(monkeypatch):

    monkeypatch.setattr(devices, "addresses", lambda: {"lan": None, "tailscale": None})
    commands = devices.DeviceCommands()
    got = devices.finish_pairing(devices.start_pairing(), "Pixel", "P8")

    async def scenario():
        await commands.cmd_device_confirm({"id": got["device_id"]}, "ui")
        listed = await commands.cmd_devices({}, "ui")
        revoked = await commands.cmd_device_revoke({"id": got["device_id"]}, "ui")
        with pytest.raises(PermissionError):
            await commands.cmd_device_revoke({"id": got["device_id"]}, "remote:abc")
        return listed, revoked, await commands.cmd_devices({}, "ui")

    listed, revoked, after = asyncio.run(scenario())
    row = listed["devices"][0]
    assert row["confirmed"] and row["connected"] is False and "key" not in row
    assert revoked == "revoked" and after["devices"] == []


def test_the_tailscale_check_speaks_up_only_when_no_phone_is_on_tailscale(monkeypatch):
    """F149 (2026-11-24): the phone connected on the home Wi-Fi but not on mobile data: the PC's Tailscale had no
    other device, so nothing could reach 100.x. Jarvis now says so, and is quiet once a phone has joined."""
    answer = {"text": json.dumps({"Self": {"OS": "linux"}, "Peer": {}})}
    monkeypatch.setattr(devices.tools, "read", lambda args, timeout: answer["text"])
    assert devices.tailscale_note(None) == ""  # no Tailscale on this PC: the Devices page says that already
    assert "install Tailscale on the phone" in devices.tailscale_note("100.101.102.103")
    answer["text"] = json.dumps({"Peer": {"k1": {"OS": "windows"}}})  # a laptop is not a phone
    assert devices.tailscale_note("100.101.102.103") != ""
    answer["text"] = json.dumps({"Peer": {"k1": {"OS": "windows"}, "k2": {"OS": "android"}}})
    assert devices.tailscale_note("100.101.102.103") == ""
    answer["text"] = "not json"
    assert devices.tailscale_note("100.101.102.103") == ""  # odd output: say nothing rather than guess


def test_the_firewall_check_names_the_commands_only_when_ufw_blocks_the_port(tmp_path, monkeypatch):
    """F146 (2026-11-24): phone access said "on", but ufw dropped every connection to port 8766; the phone just
    timed out. Jarvis now says so, with the two commands, and stays quiet when nothing blocks it."""
    ufw = tmp_path / "ufw"
    ufw.mkdir()
    monkeypatch.setattr(devices, "lan_network", lambda lan: "192.168.1.0/24")
    assert devices.firewall_note("192.168.1.124", 8766) == ""  # no ufw at all
    (ufw / "ufw.conf").write_text("ENABLED=yes\n")
    (ufw / "user.rules").write_text("-A ufw-user-input -p tcp --dport 53317 -j ACCEPT\n")
    note = devices.firewall_note("192.168.1.124", 8766)
    assert "blocks port 8766" in note and "sudo ufw allow from 192.168.1.0/24 to any port 8766 proto tcp" in note
    assert "allow in on tailscale0 to any port 8766" in note
    (ufw / "user.rules").write_text("-A ufw-user-input -p tcp --dport 8766 -s 192.168.1.0/24 -j ACCEPT\n")
    assert devices.firewall_note("192.168.1.124", 8766) == ""  # the rule is there
    (ufw / "ufw.conf").write_text("ENABLED=no\n")
    assert devices.firewall_note("192.168.1.124", 8766) == ""  # ufw is off



def test_a_brains_actions_in_a_phone_turn_are_the_phones():
    """F147 (2026-11-24): "turn on my screen share" from the phone went to Claude, whose share.start carried origin
    "claude" and got the PC's spoken countdown at level "free". During a phone's turn a brain's actions now carry
    the phone's origin: they ask (on the phone, fingerprint for a yes); outside it they stay the brain's."""
    from jarvis.actions import share  # noqa: F401  (importing registers share.start)
    from jarvis.actions.gate import Gate

    config.set_value("safety.level", "free")
    example = registry.get("share.start").example or {}

    async def scenario():
        gate = Gate()
        gate.turn_origin = lambda: "remote:abc"
        phone = await gate.submit(Action("share.start", example, "claude"))
        gate.turn_origin = lambda: ""
        pc = await gate.submit(Action("share.start", example, "claude"))
        return phone, pc, gate.pending

    phone, pc, pending = asyncio.run(scenario())
    assert phone.status == "asked" and pending[phone.token].origin == "remote:abc"
    assert pending[pc.token].origin == "claude"  # not a phone turn: unchanged (no countdown hook here, so it asks)
    audit = (paths.folder("logs") / "audit.jsonl").read_text()
    assert '"kind": "share.start", "origin": "remote:abc"' in audit


# ---------- D174: "free" asks no questions (F166) ----------

def test_free_asks_only_for_your_files_and_money_and_a_phone_uses_its_fingerprint():
    """F166 (2026-11-24, the owner: "for free mode it shouldn't ask me questions"): at "free" the PC counts down
    instead of asking, a phone gets a fingerprint prompt instead of a question, and only deleting or moving files
    or spending money still asks yes or no."""
    def decide(kind, args, origin, level="free"):
        return policy.classify(Action(kind, args, origin), registry.get(kind), level).decision

    share = {"surface": "screen"}
    assert decide("share.start", share, "claude") == "COUNTDOWN"  # was a question at "free" from the phone
    assert decide("share.start", share, "remote:abc") == "FINGERPRINT"
    assert decide("share.start", share, "remote:abc", "task") == "CONFIRM"  # "task" still asks
    assert decide("screen.click", {"text": "Send"}, "remote:abc") == "FINGERPRINT"
    for origin in ("voice", "claude", "remote:abc"):  # your files: a real question at every level and origin
        assert decide("files.trash", {"paths": ["/tmp/x"]}, origin) == "CONFIRM", origin
        assert decide("files.move", {"paths": ["/tmp/x"], "to": "/tmp/y"}, origin) == "CONFIRM", origin
        assert decide("screen.click", {"text": "Pay now"}, origin) == "CONFIRM", origin  # money
    assert decide("files.rename", {"path": "/tmp/x", "name": "y"}, "voice") == "ALLOW"  # renaming isn't moving
    assert policy.money_words(Action("screen.click", {"text": "Checkout"}, "voice"))
    assert not policy.money_words(Action("screen.click", {"text": "Payload viewer"}, "voice"))  # whole words only


def test_a_fingerprint_ask_tells_the_phone_and_asks_no_question(monkeypatch):
    """D174: the gate publishes the "confirm" with fingerprint=True (the app opens its prompt by itself), the
    spoken line is "Touch the fingerprint sensor." and a yes still has to be signed."""
    from jarvis.actions.gate import Gate

    monkeypatch.setattr(policy, "classify", lambda action, spec, level: policy.Verdict("FINGERPRINT", "test"))
    events = []
    gate = Gate(publish=lambda event, **data: events.append((event, data)))
    outcome = asyncio.run(gate.submit(Action("app.close", {"app": "x"}, "remote:abc")))
    assert outcome.status == "asked" and outcome.fingerprint
    assert events[-1][0] == "confirm" and events[-1][1]["fingerprint"] is True
    unsigned = asyncio.run(gate.answer(outcome.token, True, "remote:abc", signed=False))
    assert unsigned[0].status == "denied"  # the fingerprint is still required
