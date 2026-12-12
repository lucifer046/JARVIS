"""Phone access, PC side (v1.28, D163): the phone server over aiohttp's test client (no TLS, 127.0.0.1 only):
pairing over the network, login, the command allowlist, signed answers, revoking, binding, the rate limit, voice
over the WebSocket, files, the screen and the alerts sent while the app is closed. Helpers come from test_phone.py.
"""

import asyncio
import time

import numpy as np
import pytest
from test_phone import FakeSpeaker, pair, quiet_conversation, sign

from jarvis.actions.registry import Action
from jarvis.core import config, paths
from jarvis.ipc import devices

# ---------- Task 4: the phone server ----------

def run_phone(check, handlers=None, plain=False):
    """Serve PhoneServer.app() on 127.0.0.1 (no TLS) and run async check(client, server, conv)."""
    from aiohttp.test_utils import TestClient, TestServer

    from jarvis.core.events import Bus, VoiceState
    from jarvis.ipc.phone import PhoneServer
    from jarvis.services.conversation import Conversation

    async def scenario():
        if plain:  # a real Conversation whose speech goes through the output router (voice tests)
            bus = Bus()
            conv = Conversation(bus, VoiceState(bus))
        else:
            conv = quiet_conversation()
        server = PhoneServer(handlers or {}, conv.bus, lambda: {"state": "idle"}, conv)
        client = TestClient(TestServer(server.app()))
        await client.start_server()
        try:
            return await check(client, server, conv)
        finally:
            await client.close()
            await server.stop()

    return asyncio.run(scenario())


def auth(token: str) -> dict:
    """The login header a paired phone sends."""
    return {"Authorization": f"Bearer {token}"}


def test_pairing_over_the_network_then_hello():
    async def check(client, server, conv):
        events = conv.bus.subscribe()
        r = await client.post("/api/pair", json={"code": devices.start_pairing(), "name": "Pixel", "model": "P8"})
        got = (await r.json())["result"]
        event = await events.get()
        before = (await client.get("/api/hello", headers=auth(got["token"]))).status
        devices.confirm(got["device_id"])
        hello = await (await client.get("/api/hello", headers=auth(got["token"]))).json()
        again = (await client.post("/api/pair", json={"code": "nope"})).status
        return got, event, before, hello, again

    got, event, before, hello, again = run_phone(check)
    assert event["event"] == "phone_pairing" and event["check"] == got["check"]
    assert before == 401 and hello["result"]["snapshot"] == {"state": "idle"}
    assert hello["result"]["quick_buttons"] == config.get("phone.quick_buttons") and again == 403


def test_commands_run_with_the_phone_origin_and_pc_only_ones_are_refused():
    seen = []

    async def handler(args, origin):
        seen.append(origin)
        return "ok"

    handlers = {name: handler for name in ("ask", "level", "set_secret", "yes", "set", "phone_pair")}

    async def check(client, server, conv):
        token = pair()["token"]
        codes = {}
        for name, body in (("ask", {"text": "hi"}), ("level", {"level": "free"}), ("set_secret", {}), ("yes", {}),
                           ("phone_pair", {}), ("set", {"key": "phone.enabled", "value": True}),
                           ("set", {"key": "safety.level", "value": "free"}), ("set", {"key": "voice.name"})):
            codes[f"{name} {body.get('key', '')}".strip()] = (await client.post(
                f"/api/{name}", json=body, headers=auth(token))).status
        return codes, devices.authenticate(token).id

    codes, device_id = run_phone(check, handlers)
    assert codes == {"ask": 200, "level": 403, "set_secret": 403, "yes": 403, "phone_pair": 403,
                     "set phone.enabled": 403, "set safety.level": 403, "set voice.name": 200}
    assert seen == [f"remote:{device_id}"] * 2


def test_answer_checks_the_fingerprint_signature():
    async def check(client, server, conv):
        got = pair()
        asked = conv.gate.ask([Action("shell.run", {"command": "true"}, "voice")], "Run true?", "voice")
        at = int(time.time())
        bad = await (await client.post("/api/answer", headers=auth(got["token"]), json={
            "token": asked.token, "yes": True, "nonce": "a", "at": at, "signature": "00" * 32})).json()
        still = asked.token in conv.gate.pending
        good = await (await client.post("/api/answer", headers=auth(got["token"]), json={
            "token": asked.token, "yes": True, "nonce": "b", "at": at,
            "signature": sign(got["approval_key"], asked.token, "Run true?", "b", at)})).json()
        return bad, still, good, conv.gate.pending

    bad, still, good, pending = run_phone(check)
    assert not bad["result"]["signed"] and "fingerprint" in bad["result"]["messages"][0] and still
    assert good["result"]["signed"] and not pending


def test_revoking_closes_the_live_connection():
    async def check(client, server, conv):
        got = pair()
        ws = await client.ws_connect("/ws", headers=auth(got["token"]))
        first = await ws.receive_json()
        devices.revoke(got["device_id"])
        closed = await asyncio.wait_for(ws.receive(), 1)
        after = (await client.get("/api/hello", headers=auth(got["token"]))).status
        return first, closed.type, after, server.connected()

    import aiohttp

    first, closed, after, live = run_phone(check)
    assert first["event"] == "snapshot" and closed in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED)
    assert after == 401 and live == set()


@pytest.mark.linux_only
def test_the_server_binds_only_lan_and_tailscale_and_only_when_enabled(monkeypatch):
    from jarvis.core.events import Bus
    from jarvis.ipc import phone

    monkeypatch.setattr(devices, "addresses", lambda: {"lan": "127.0.0.2", "tailscale": "127.0.0.3"})
    monkeypatch.setattr(devices, "tls_context", lambda: None)  # plain sockets: this test checks the addresses
    config.set_value("phone.port", 0)

    async def scenario():
        server = phone.PhoneServer({}, Bus(), dict, None)
        off = await server.start()
        config.set_value("phone.enabled", True)
        on = await server.start()
        await server.stop()
        return off, on

    off, on = asyncio.run(scenario())
    assert off == [] and on == ["127.0.0.2", "127.0.0.3"]


def test_too_many_requests_are_slowed_down(monkeypatch):
    from jarvis.ipc import phone

    monkeypatch.setattr(phone, "RATE_PER_MIN", 5)

    async def check(client, server, conv):
        token = pair()["token"]
        return [(await client.get("/api/hello", headers=auth(token))).status for _ in range(6)]

    assert run_phone(check) == [200] * 5 + [429]


# ---------- Task 5: voice over the phone's WebSocket ----------

class FakeSpeech:
    """Stands in for tts/streamer.Speech: each reply is 0.1 s of silence played through the router."""

    voice = type("SupertonicLike", (), {"hindi": True})  # D237: speaking.for_voice asks whether it speaks Hindi

    def __init__(self, conv):
        self.conv = conv

    async def say(self, text, on_clause=None):
        return await self.conv.outputs.play(np.zeros(4410, np.float32))

    async def earcon(self, name):
        return True

    def stop(self):
        self.conv.outputs.stop()


def voice_turn_setup(conv, monkeypatch):
    """A fake Listener that keeps what the phone's Tap feeds it and hears "lock the screen"; a spied gate."""
    from jarvis.actions.gate import Outcome
    from jarvis.brain import orchestrator
    from jarvis.stt.listen import Heard, Listener

    got = {"chunks": [], "on": False, "cancelled": False}
    monkeypatch.setattr(Listener, "listening", property(lambda self: got["on"]))

    async def start(source=None):
        got["on"] = True
        source.start(got["chunks"].append)

    async def stop():
        got["on"] = False
        return Heard(text="lock the screen", engine="cloud", confidence=0.95)

    async def cancel():
        got["on"], got["cancelled"] = False, True

    async def submit(action):
        got["origin"] = action.origin
        return Outcome("done", "Locked.", kind=action.kind)

    monkeypatch.setattr(conv.listener, "start", start)
    monkeypatch.setattr(conv.listener, "stop", stop)
    monkeypatch.setattr(conv.listener, "cancel", cancel)
    monkeypatch.setattr(conv.gate, "submit", submit)
    monkeypatch.setattr(orchestrator, "warm", lambda: asyncio.sleep(0))
    conv.speech = FakeSpeech(conv)
    return got


async def frames_until(ws, seconds: float) -> list:
    """Every binary frame the phone gets within `seconds`."""
    import aiohttp

    found = []
    end = asyncio.get_running_loop().time() + seconds
    while (left := end - asyncio.get_running_loop().time()) > 0:
        try:
            message = await asyncio.wait_for(ws.receive(), left)
        except TimeoutError:
            break
        if message.type == aiohttp.WSMsgType.BINARY:
            found.append(message.data)
    return found


def test_a_phone_voice_turn_reaches_the_listener_and_the_reply_comes_back(monkeypatch):
    async def check(client, server, conv):
        got = voice_turn_setup(conv, monkeypatch)
        token = pair()["token"]
        ws = await client.ws_connect("/ws", headers=auth(token))
        await ws.send_json({"type": "audio_start", "rate": 16000})
        await ws.send_bytes(b"M" + bytes(16000))  # 0.5 s of 16 kHz 16-bit audio
        await ws.send_json({"type": "audio_end"})
        frames = await frames_until(ws, 0.6)
        if conv.turn:
            await conv.turn
        await asyncio.sleep(0.05)
        return got, frames, conv.outputs.target, conv.outputs.phone, devices.authenticate(token).id

    got, frames, target, phone_sink, device_id = run_phone(check, plain=True)
    assert len(got["chunks"]) == 10 and all(len(c) == 1600 for c in got["chunks"])
    assert got["origin"] == f"remote:{device_id}"
    assert frames and all(f.startswith(b"A") for f in frames)
    assert target == "pc" and phone_sink is None  # the voice is back on the PC after the turn


def test_say_on_pc_keeps_the_reply_on_the_pc(monkeypatch):
    async def check(client, server, conv):
        voice_turn_setup(conv, monkeypatch)
        conv.outputs.pc = FakeSpeaker()
        ws = await client.ws_connect("/ws", headers=auth(pair()["token"]))
        await ws.send_json({"type": "say_on", "where": "pc"})
        await ws.send_json({"type": "audio_start", "rate": 16000})
        await ws.send_bytes(b"M" + bytes(3200))
        await ws.send_json({"type": "audio_end"})
        frames = await frames_until(ws, 0.4)
        return frames, conv.outputs.pc.played

    frames, pc_played = run_phone(check, plain=True)
    assert frames == [] and pc_played


def test_the_pc_tabs_cards_asking_mid_reply_leave_the_voice_on_the_phone(monkeypatch):
    """F344: the reply to a phone turn went half to the phone, half to the laptop. The PC tab's cards ask every few
    seconds; each request started no turn and gave the voice back to the PC in the middle of the reply."""
    async def status(args, origin):
        return {"cpu": 3}

    async def check(client, server, conv):
        voice_turn_setup(conv, monkeypatch)
        token = pair()["token"]
        ws = await client.ws_connect("/ws", headers=auth(token))
        await ws.send_json({"type": "audio_start", "rate": 16000})
        await ws.send_bytes(b"M" + bytes(3200))
        await asyncio.sleep(0.05)
        during = (conv.outputs.target, conv.outputs.phone)
        await client.post("/api/pc_status", json={}, headers=auth(token))  # a card asks while the phone talks
        after = (conv.outputs.target, conv.outputs.phone)
        await ws.close()
        return during, after

    during, after = run_phone(check, handlers={"pc_status": status}, plain=True)
    assert during[0] == "phone" and during[1] is not None
    assert after == during  # still the phone's: the card's request changed nothing


def test_a_phone_that_drops_mid_turn_leaves_nothing_hanging(monkeypatch):
    async def check(client, server, conv):
        got = voice_turn_setup(conv, monkeypatch)
        ws = await client.ws_connect("/ws", headers=auth(pair()["token"]))
        await ws.send_json({"type": "audio_start", "rate": 16000})
        await ws.send_bytes(b"M" + bytes(3200))
        await asyncio.sleep(0.1)
        await ws.close()
        await asyncio.sleep(0.1)
        return got, conv.outputs.target, conv.outputs.phone, conv.turn, server.connected()

    got, target, phone_sink, turn, live = run_phone(check, plain=True)
    assert got["cancelled"] and "origin" not in got  # the half-said command never ran
    assert target == "pc" and phone_sink is None and turn is None and live == set()


# ---------- Task 6: files, screen ----------

@pytest.fixture
def fake_home(tmp_path, monkeypatch):
    """A home folder with Documents (a file, a sub folder, a hidden one) and an empty Downloads."""
    home = tmp_path / "home"
    (home / "Documents" / "sub").mkdir(parents=True)
    (home / "Documents" / ".ssh").mkdir()
    (home / "Documents" / ".ssh" / "id").write_text("secret")
    (home / "Documents" / "report.txt").write_text("hello report")
    (home / "Downloads").mkdir()
    (home / "Documents" / "etc").symlink_to("/etc")
    (home / "Documents" / "jarvis").symlink_to(paths.home())
    monkeypatch.setenv("HOME", str(home))
    return home


def test_files_are_listed_and_downloaded_only_inside_the_chosen_folders(fake_home):
    async def check(client, server, conv):
        token = pair()["token"]
        shared = await (await client.get("/files", headers=auth(token))).json()
        rows = await (await client.get("/files/Documents", headers=auth(token))).json()
        body = await (await client.get("/files/Documents/download", params={"path": "report.txt"},
                                       headers=auth(token))).read()
        part = await client.get("/files/Documents/download", params={"path": "report.txt"},
                                headers={**auth(token), "Range": "bytes=6-"})
        other = (await client.get("/files/Music", headers=auth(token))).status
        return shared, rows, body, part.status, await part.read(), other

    shared, rows, body, part_status, part, other = run_phone(check)
    assert shared["result"]["folders"] == ["Documents", "Downloads"]
    names = [r["name"] for r in rows["result"]]
    assert names[0] == "sub" and "report.txt" in names and ".ssh" not in names
    assert body == b"hello report" and part_status == 206 and part == b"report" and other == 403


def test_paths_that_escape_the_folders_are_refused(fake_home):
    async def check(client, server, conv):
        token = pair()["token"]
        codes = []
        for path in ("../Downloads", "/etc/passwd", "etc/passwd", ".ssh/id", "jarvis/config", "~/x"):
            r = await client.get("/files/Documents/download", params={"path": path}, headers=auth(token))
            codes.append(r.status)
        return codes

    assert run_phone(check) == [403] * 6


def test_an_upload_lands_in_from_phone_through_the_gate(fake_home):
    import aiohttp

    async def check(client, server, conv):
        token = pair()["token"]
        form = aiohttp.FormData()
        form.add_field("file", b"photo bytes", filename="../holiday.jpg", content_type="image/jpeg")
        result = await (await client.post("/files/upload", data=form, headers=auth(token))).json()
        landed = sorted(p.name for p in (fake_home / "Downloads" / "From phone").iterdir())
        undone = await conv.gate.undo()
        return result, landed, undone, list((fake_home / "Downloads" / "From phone").iterdir())

    result, landed, undone, after = run_phone(check)
    assert result["ok"] and landed == ["holiday.jpg"]  # only the name: "../" can't place it elsewhere
    assert undone.status == "done" and after == []
    audit = (paths.folder("logs") / "audit.jsonl").read_text()
    assert '"kind": "files.receive", "origin": "remote:' in audit


def test_the_screen_needs_the_fingerprint_once_and_never_shows_a_private_window(monkeypatch):
    from jarvis.hands import screen
    from jarvis.ipc import phone_files

    shown = {"private": ""}
    monkeypatch.setattr(screen, "phone_picture", lambda width: (b"" if shown["private"] else b"JPEG",
                                                                shown["private"]))
    monkeypatch.setattr(phone_files, "_tell_pc", lambda: None)

    async def check(client, server, conv):
        got = pair()
        events = conv.bus.subscribe()
        locked = (await client.get("/screen", headers=auth(got["token"]))).status
        at = int(time.time())
        unlocked = (await client.post("/api/screen_unlock", headers=auth(got["token"]), json={
            "nonce": "s1", "at": at, "signature": sign(got["approval_key"], "screen", "see the screen", "s1", at)
        })).status
        first = await client.get("/screen", headers=auth(got["token"]))
        second = await client.get("/screen", headers=auth(got["token"]))
        shown["private"] = "Bitwarden"
        private = await client.get("/screen", headers=auth(got["token"]))
        viewing = [e for e in [events.get_nowait() for _ in range(events.qsize())] if e["event"] == "phone_viewing"]
        return locked, unlocked, await first.read(), second.status, private.status, await private.text(), viewing

    locked, unlocked, first, second, private, text, viewing = run_phone(check)
    assert locked == 403 and unlocked == 200 and first == b"JPEG" and second == 200
    assert private == 409 and "Bitwarden" in text and len(viewing) == 1


# ---------- Task 7: alerts with the app closed ----------

def test_alerts_are_titles_only_and_only_when_the_app_is_closed(monkeypatch):
    from jarvis.actions import notes

    pushed = []
    monkeypatch.setattr(notes, "send_push", lambda text, title: pushed.append((text, title)))

    async def check(client, server, conv):
        pair()
        alerts = asyncio.create_task(server.alerts.watch())
        await asyncio.sleep(0)
        question = [Action("shell.run", {"command": "true"}, "voice")]
        conv.gate.ask(question, "Send 'secret plan' to Asha?", "voice")  # no topic yet: nothing
        await asyncio.sleep(0.05)
        monkeypatch.setenv("NTFY_TOPIC", "my-topic")
        conv.gate.ask(question, "Send 'secret plan' to Asha?", "voice")
        await asyncio.sleep(0.05)
        conv.gate.ask(question, "Again?", "voice")  # the same kind within 30 s: nothing
        await asyncio.sleep(0.05)
        server.alerts.sent.clear()
        ws = await client.ws_connect("/ws", headers=auth(pair("two")["token"]))
        await ws.receive_json()
        conv.gate.ask(question, "While the app is open?", "voice")  # a phone is connected: nothing
        await asyncio.sleep(0.05)
        alerts.cancel()
        return list(pushed)

    assert run_phone(check) == [("Jarvis needs your yes", "Jarvis")]


def test_audio_cancel_drops_a_half_said_command_and_keeps_the_connection(monkeypatch):
    """v1.31: the app goes to the background while you talk: the mic closes, nothing runs, the socket stays."""
    async def check(client, server, conv):
        got = voice_turn_setup(conv, monkeypatch)
        ws = await client.ws_connect("/ws", headers=auth(pair()["token"]))
        await ws.receive_json()
        await ws.send_json({"type": "audio_start", "rate": 16000})
        await ws.send_bytes(b"M" + bytes(3200))
        await ws.send_json({"type": "audio_cancel"})
        await ws.send_json({"type": "ping"})
        pong = await asyncio.wait_for(ws.receive_json(), 1)
        while pong.get("type") != "pong":
            pong = await asyncio.wait_for(ws.receive_json(), 1)
        return got, conv.outputs.target, conv.turn, server.connected()

    got, target, turn, live = run_phone(check, plain=True)
    assert got["cancelled"] and "origin" not in got and target == "pc" and turn is None and len(live) == 1


# ---------- v1.32 part 1 (D175): settings from the phone, owner-only changes signed ----------

def test_a_signed_change_runs_once_for_exactly_what_was_signed():
    """The safety level and WhatsApp's own-only settings come through POST /api/signed: the signature covers the
    exact payload, works once, and runs the command with origin "signed:<id>"."""
    import json

    seen = []

    async def handler(args, origin):
        seen.append((args, origin))
        return "ok"

    handlers = {name: handler for name in ("level", "whatsapp_mode", "set_secret", "whatsapp_forget")}

    async def check(client, server, conv):
        got = pair()
        key, token, at = got["approval_key"], got["token"], int(time.time())

        async def send(payload, nonce, signed_payload=None):
            signature = sign(key, "signed", signed_payload or payload, nonce, at)
            r = await client.post("/api/signed", headers=auth(token),
                                  json={"payload": payload, "nonce": nonce, "at": at, "signature": signature})
            return r.status

        free = json.dumps({"command": "level", "args": {"level": "free"}})
        task = json.dumps({"command": "level", "args": {"level": "task"}})
        return [await send(free, "n1"),  # good
                await send(free, "n1"),  # the same nonce again
                await send(free, "n2", signed_payload=task),  # signed "task", sent "free"
                await send(json.dumps({"command": "set_secret", "args": {}}), "n3"),  # not owner-only: PC only
                await send(json.dumps({"command": "whatsapp_forget", "args": {}}), "n4"),  # PC only
                (await client.post("/api/whatsapp_mode", headers=auth(token), json={})).status], got["device_id"]

    codes, device = run_phone(check, handlers)
    assert codes == [200, 403, 403, 403, 403, 403]
    assert seen == [({"level": "free"}, f"signed:{device}")]


def test_a_signed_free_is_not_asked_again_and_whatsapp_owner_checks_accept_it():
    """The fingerprint was the approval: set_level from "signed:<id>" applies at once; a plain phone origin still
    can't change a WhatsApp group's mode."""
    from jarvis.actions import gate

    async def scenario():
        conv = quiet_conversation()
        said = await conv.set_level("free", "signed:abc")
        return said, config.get("safety.level")

    said, level = asyncio.run(scenario())
    assert said == "Safety level is now free." and level == "free"
    assert gate.by_owner("signed:abc") and gate.by_owner("ui") and not gate.by_owner("remote:abc")


def test_the_settings_screen_may_read_its_parts_but_not_change_protected_keys():
    async def handler(args, origin):
        return "ok"

    names = ("settings_schema", "vocab", "handsfree", "whatsapp", "whatsapp_sent", "whatsapp_check", "set")
    handlers = {name: handler for name in names}

    async def check(client, server, conv):
        token = pair()["token"]
        codes = [(await client.post(f"/api/{name}", headers=auth(token), json={})).status for name in names[:-1]]
        codes.append((await client.post("/api/set", headers=auth(token),
                                        json={"key": "phone.enabled", "value": False})).status)
        codes.append((await client.post("/api/set", headers=auth(token),
                                        json={"key": "safety.level", "value": "free"})).status)
        return codes

    assert run_phone(check, handlers) == [200] * 6 + [403, 403]
