"""The phone listener (v1.28, D163): how a paired Android phone reaches Jarvis, at home and over Tailscale.

    server = PhoneServer(commands, bus, snapshot, conversation)   # main.py, after the web UI
    await server.start()      # binds phone.port on the LAN and Tailscale addresses (only if phone.enabled)
    await server.stop()

A second aiohttp server inside the daemon, HTTPS with the self-signed certificate the phone pins (ipc/devices.py).
It never binds 0.0.0.0 or a public address: only this PC's LAN IP and its Tailscale IP (re-checked every minute).
Every request needs "Authorization: Bearer <device token>", except POST /api/pair (the one-time code from the QR).
Each phone request runs with origin "remote:<device id>", so the ONE gate and its policy apply (risky actions ask,
or at "free" wait for the fingerprint, D174; a yes from the phone needs the owner's fingerprint signature: POST
/api/answer). Changes only the owner may make (safety level, WhatsApp modes, watching, limits) come signed the same
way through POST /api/signed and run with origin "signed:<device id>" (D175).

Routes:
  POST /api/pair        {code, name, model} -> {device_id, token, approval_key, check}
  GET  /api/hello       the snapshot, both addresses, the quick buttons
  POST /api/answer      {token, yes, nonce, at, signature} a question card's answer (a yes must be signed)
  POST /api/signed      {payload, nonce, at, signature} an owner-only change, fingerprint-signed (SIGNED_OK, D175)
  POST /api/<command>   the same commands as the web UI, from an allowlist (PHONE_OK)
  GET  /ws              live events (the web UI's), plus voice: see `on_text` / `on_binary`
  files and the screen: ipc/phone_files.py
A screen peek's picture (D177) goes only to the phone it is for, as a "picture" message on that link
(send_picture), never through the bus.
"""

import asyncio
import base64
import contextlib
import json
import socket
import time
from collections import deque
from dataclasses import dataclass, field

from aiohttp import WSMsgType, web

from jarvis.actions import gate, policy
from jarvis.audio.handsfree import Tap
from jarvis.audio.network import PhoneSink
from jarvis.core import config, log, tasks
from jarvis.core.events import Bus
from jarvis.hands import timers
from jarvis.ipc import devices, phone_files, phone_inbox
from jarvis.ipc.web import read_json

logger = log.get("phone")
# The commands a phone may send. An allowlist, so a new PC command is never reachable from a phone by accident.
# Left out on purpose: the safety level, API keys, shutdown, pairing and devices, the raw tool call, WhatsApp's
# settings, and plain yes/no (a phone answers only through /api/answer, where a yes needs the fingerprint).
PHONE_OK = {"ping", "status", "ask", "say", "stop", "cancel", "do", "undo", "actions", "history", "turns", "tasks",
            "task_cancel", "settings", "set", "today", "ram", "brains", "earcon", "fresh", "switch", "wrong",
            "audition", "memories", "research_list", "research_get", "diagnosis", "whatsapp_unread",
            # v1.34 part 3 (D182): the Agents card (read-only; its buttons are "do" agent.* actions, read back first)
            "agents",
            # v1.32 part 1 (D175): the phone's Settings screen
            "settings_schema", "vocab", "handsfree", "whatsapp", "whatsapp_sent", "whatsapp_check",
            # the rest of v1.32 (D179): the status card on Home, the inbox under the bell
            "pc_status", "inbox",
            # D190: the toggle tiles on Home (speaker and mic mute, play / pause), read-only; the taps are "do"
            "quick_state",
            # v1.35 (D183): today's work and study time; worklimit = a work-limit setting (signed when it loosens)
            "day", "worklimit",
            # D207: what is running (study mode, focus), for the line under Home's greeting; read-only
            "modes",
            # v1.46 part 13 (D314): the WhatsApp page's Waiting and Later lists; read-only
            "whatsapp_waiting", "whatsapp_later"}
# D192: no clipboard between the PC and the phone any more (D179's buttons and D180's automatic copy were removed)
# D175: changes the PC keeps for the owner alone; from a phone only through POST /api/signed, with a fingerprint
# signature over exactly that command and its arguments (run with origin "signed:<device id>", gate.by_owner)
SIGNED_OK = {"level", "whatsapp_mode", "whatsapp_periodic", "whatsapp_limits", "whatsapp_people", "worklimit",
             # v1.46 part 13 (D314): send or skip a waiting reply, cancel a scheduled send
             "whatsapp_send_draft", "whatsapp_skip_draft", "whatsapp_cancel_later",
             # D336: how much Jarvis takes part in a group (Quiet, Normal, Active), set on the phone's Groups section
             "whatsapp_involve"}
# F199: how long a stop waits for a phone to answer the close (aiohttp: 10 s each; an asleep phone never answers),
# and for open requests (aiohttp: 60 s). A stop took 36 s with the phone app open
CLOSE_WAIT_S, SHUTDOWN_WAIT_S = 2.0, 1.0
RATE_PER_MIN = 120  # requests a minute per phone; more get 429 (a stuck or stolen app can't flood Jarvis)
MIC_CHUNK = 1600  # bytes = 50 ms of 16 kHz 16-bit mono: the chunk size the Listener expects
ANSWER_WAIT_S = 1.0  # how long /api/answer waits for the result before replying (the rest comes as events)
REBIND_S = 60  # how often the addresses are checked (Tailscale coming up, a new Wi-Fi address)
DEVICE = phone_files.DEVICE  # the logged-in phone, set by guard() on each request


# ---------- one phone's live connection ----------

@dataclass(eq=False)  # each connection is its own thing (compared by identity, so it can live in a set)
class Link:
    """One open /ws connection: the phone, its outgoing queue, its speech sink and its mic."""
    device: devices.Device
    ws: web.WebSocketResponse
    out: asyncio.Queue = field(default_factory=asyncio.Queue)  # str (JSON) or bytes, sent in order
    say_on: str = "phone"  # where this phone wants the reply: phone | pc | both
    tap: Tap | None = None  # set while the phone's mic is open
    buffer: bytearray = field(default_factory=bytearray)
    sink: PhoneSink | None = None
    claim: int = 0  # the voice claim of its current mic turn (PhoneServer.claim)

    @property
    def origin(self) -> str:
        """Who this phone is to the gate."""
        return f"remote:{self.device.id}"


class PhoneServer:
    """The phone listener. Owned by the daemon; nothing listens until start() with phone.enabled on."""

    def __init__(self, handlers: dict, bus: Bus, snapshot, conv):
        """handlers: the daemon's command table; conv: the Conversation (answers, turns, the output router)."""
        self.handlers, self.bus, self.snapshot, self.conv = handlers, bus, snapshot, conv
        self.links: set[Link] = set()
        self.runner: web.AppRunner | None = None
        self.sites: dict[str, web.SockSite] = {}
        self.jobs: list[asyncio.Task] = []
        self.calls: dict[str, deque] = {}  # device id -> times of its recent requests (rate limit)
        self.alerts = phone_inbox.Alerts(self)  # questions, reminders, tasks -> the inbox, the open app, a push
        self.viewing: dict[str, float] = {}  # device id -> until when it may see the screen (phone_files.py)
        self.claim_n = 0  # counts claims of the voice: a late release from an older turn can't undo a newer one
        self.loop: asyncio.AbstractEventLoop | None = None
        self.tailscale_down = False  # F443: "Tailscale isn't up" is logged when that starts, not at every bind

    # ---------- the app ----------

    def app(self) -> web.Application:
        """The routes behind one login check (also used by the tests, without TLS)."""
        app = web.Application(middlewares=[self.guard], client_max_size=phone_files.UPLOAD_MAX)
        app.add_routes([web.post("/api/pair", self.pair), web.get("/api/hello", self.hello),
                        web.post("/api/answer", self.answer), web.post("/api/signed", self.signed),
                        *phone_files.routes(self),
                        web.post("/api/{command}", self.command), web.get("/ws", self.websocket)])
        if self.revoked not in devices.REVOKED:
            devices.REVOKED.append(self.revoked)
        return app

    @web.middleware
    async def guard(self, request: web.Request, handler):
        """Every request: a known, confirmed, not revoked phone (except pairing), then the rate limit."""
        if request.path != "/api/pair":
            header = request.headers.get("Authorization", "")
            device = devices.authenticate(header.removeprefix("Bearer ").strip()) if header.startswith(
                "Bearer ") else None
            if device is None:
                return web.json_response({"ok": False, "error": "not paired, or this phone was removed"}, status=401)
            recent = self.calls.setdefault(device.id, deque())
            now = time.monotonic()
            while recent and now - recent[0] > 60:
                recent.popleft()
            if len(recent) >= RATE_PER_MIN:
                return web.json_response({"ok": False, "error": "too many requests; slow down"}, status=429)
            recent.append(now)
            request[DEVICE] = device
        response = await handler(request)
        if not isinstance(response, web.WebSocketResponse):
            response.headers["Cache-Control"] = "no-store"
        return response

    # ---------- listening on the network ----------

    async def start(self) -> list[str]:
        """Bind phone.port on the LAN and Tailscale addresses. Returns the addresses bound ([] when off)."""
        if not config.get("phone.enabled"):
            return []
        self.loop = asyncio.get_running_loop()
        if self.runner is None:
            # no access log: tokens never reach a file; F199: open requests get SHUTDOWN_WAIT_S at a stop
            self.runner = web.AppRunner(self.app(), access_log=None, shutdown_timeout=SHUTDOWN_WAIT_S)
            await self.runner.setup()
            self.jobs = [asyncio.create_task(self.rebind_loop()), asyncio.create_task(self.alerts.watch())]
            tasks.ON_FINISH.append(self.alerts.task_finished)
            timers.ON_DUE.append(self.alerts.timer_due)
        await self.bind()
        return sorted(self.sites)

    async def bind(self) -> None:
        """Listen on each current address; stop listening on addresses this PC no longer has."""
        found = await asyncio.get_running_loop().run_in_executor(None, devices.addresses)
        wanted = {ip for ip in found.values() if ip and ip not in ("0.0.0.0", "")}
        for ip in set(self.sites) - wanted:
            await self.sites.pop(ip).stop()
            logger.info("phone listener left %s", ip)
        context = await asyncio.get_running_loop().run_in_executor(None, devices.tls_context) if wanted - set(
            self.sites) else None
        for ip in wanted - set(self.sites):
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((ip, int(config.get("phone.port"))))
            except OSError as error:
                sock.close()
                logger.warning("phone listener could not use %s: %s", ip, error)
                continue
            site = web.SockSite(self.runner, sock, ssl_context=context)
            await site.start()
            self.sites[ip] = site
            logger.info("phone listener on https://%s:%s", ip, config.get("phone.port"))
        if not found["tailscale"] and not self.tailscale_down:
            # often only "not yet" at login: rebind_loop looks again every minute and logs the address it binds
            logger.info("Tailscale isn't up (yet): phones can reach Jarvis on this Wi-Fi only until it is")
        self.tailscale_down = not found["tailscale"]

    async def rebind_loop(self) -> None:
        """Every minute: follow address changes (Tailscale up or down, another Wi-Fi)."""
        while True:
            await asyncio.sleep(REBIND_S)
            with contextlib.suppress(Exception):  # a failed check must not end the loop; the next one tries again
                await self.bind()

    async def stop(self) -> None:
        """Close every phone connection and stop listening (phone access off, or shutdown)."""
        # F199: all at once, each waiting at most CLOSE_WAIT_S for its phone (one after another took 2 s a phone)
        await asyncio.gather(*(link.ws.close() for link in list(self.links)), return_exceptions=True)
        for job in self.jobs:
            job.cancel()
        self.jobs = []
        with contextlib.suppress(ValueError):
            tasks.ON_FINISH.remove(self.alerts.task_finished)
        with contextlib.suppress(ValueError):
            timers.ON_DUE.remove(self.alerts.timer_due)
        for site in self.sites.values():
            await site.stop()
        self.sites = {}
        if self.runner:
            await self.runner.cleanup()
            self.runner = None
        with contextlib.suppress(ValueError):
            devices.REVOKED.remove(self.revoked)

    async def switch(self, on: bool) -> str:
        """Phone access on or off (the Devices page, "turn off phone access"): the setting, then the listener.
        Returns the words to say."""
        config.set_value("phone.enabled", on)
        if not on:
            await self.stop()
            return "Phone access is off."
        bound = await self.start()
        if not bound:
            return "I couldn't start phone access: this computer has no network address right now."
        found = await asyncio.get_running_loop().run_in_executor(None, devices.addresses)
        blocked = devices.firewall_note(found["lan"], int(config.get("phone.port")))
        # Tailscale is optional (only for the phone away from home): its absence is said as a fact, not a problem
        return "Phone access is on." + ("" if found["tailscale"] else " It works on this Wi-Fi.") + (
            " But the firewall blocks it: the Devices page shows the two commands that let phones in."
            if blocked else "")

    def connected(self) -> set[str]:
        """The ids of phones with a live connection now."""
        return {link.device.id for link in self.links}

    def send(self, device_id: str | None, message: dict) -> bool:
        """One message on the phone links only, never on the bus (the web UI, the socket and other phones never get
        it): to that phone, or to every phone with device_id None. Safe from any thread (actions and timers run on
        worker threads; an asyncio queue is not thread-safe). False when no such phone is connected."""
        links = [link for link in self.links if device_id in (None, link.device.id) and not link.ws.closed]
        text = json.dumps({"v": 1, **message})
        for link in links:  # the same phone may have two links for a moment while it reconnects
            if self.loop:
                self.loop.call_soon_threadsafe(link.out.put_nowait, text)
            else:  # not started (tests): the caller is on the only thread there is
                link.out.put_nowait(text)
        return bool(links)

    def send_picture(self, device_id: str, caption: str, jpeg: bytes) -> bool:
        """A screen peek's picture to that one phone (D177, services/screen_peek.py)."""
        return self.send(device_id, {"event": "picture", "caption": caption, "at": round(time.time(), 3),
                                     "jpeg": base64.b64encode(jpeg).decode()})

    def revoked(self, device_id: str) -> None:
        """devices.revoke() hook: cut that phone's live connection at once (not at its next request)."""
        for link in list(self.links):
            if link.device.id == device_id:
                with contextlib.suppress(RuntimeError):  # the loop is gone (shutdown): nothing left to close
                    (self.loop or asyncio.get_running_loop()).call_soon_threadsafe(
                        lambda ws=link.ws: asyncio.ensure_future(ws.close()))

    # ---------- routes ----------

    async def pair(self, request: web.Request) -> web.Response:
        """The phone scanned the QR and sends its code: it gets its token and approval key (not confirmed yet)."""
        body = await read_json(request)
        try:
            got = devices.finish_pairing(str(body.get("code", "")), str(body.get("name", "")),
                                         str(body.get("model", "")))
        except PermissionError as error:
            return web.json_response({"ok": False, "error": str(error)}, status=403)
        # the PC shows the same 6 digits and asks you to confirm (Devices page, `python run.py phone pair`)
        self.bus.publish("phone_pairing", device_id=got["device_id"], name=str(body.get("name", ""))[:60],
                         model=str(body.get("model", ""))[:60], check=got["check"])
        return web.json_response({"ok": True, "result": got})

    async def hello(self, request: web.Request) -> web.Response:
        """What the app shows right after connecting, and both addresses (it remembers them for next time)."""
        found = await asyncio.get_running_loop().run_in_executor(None, devices.addresses)
        device = request[DEVICE]
        return web.json_response({"ok": True, "result": {
            "snapshot": self.snapshot(), "lan": found["lan"], "tailscale": found["tailscale"],
            "port": int(config.get("phone.port")), "quick_buttons": config.get("phone.quick_buttons"),
            "device": {"id": device.id, "name": device.name}}})

    async def answer(self, request: web.Request) -> web.Response:
        """A question card's Yes / No. A yes counts only with a valid fingerprint signature for that question."""
        body, device = await read_json(request), request[DEVICE]
        token, yes = str(body.get("token", "")), body.get("yes") in (True, "true", "yes", 1)
        pending = self.conv.gate.pending.get(token)
        signed = bool(yes and pending and devices.verify_approval(
            device, token, pending.question, str(body.get("nonce", "")), body.get("at"),
            str(body.get("signature", ""))))
        link = self.link_of(device.id)
        claim = self.claim(link)  # the result is said on the phone too
        work = asyncio.create_task(self.conv.answer(yes, f"remote:{device.id}", token or None, signed=signed))
        work.add_done_callback(lambda _: self.release(link, claim))
        # the answer also speaks the result, which takes seconds: the app gets its reply within ANSWER_WAIT_S, and
        # a slower result arrives as live events (action, caption) instead of holding the Yes button
        done, _ = await asyncio.wait({work}, timeout=ANSWER_WAIT_S)
        messages = [o.message for o in work.result()] if done and not work.exception() else []
        return web.json_response({"ok": True, "result": {"signed": signed, "messages": messages,
                                                         "pending": not done}})

    async def command(self, request: web.Request) -> web.Response:
        """POST /api/<command>: the web UI's commands from the allowlist, run with the phone's origin."""
        name, device = request.match_info["command"], request[DEVICE]
        if name not in PHONE_OK or name not in self.handlers:
            return web.json_response({"ok": False, "error": f"{name!r} can only be done at the PC"}, status=403)
        args = await read_json(request)
        if name == "set" and policy.protected(args.get("key")):
            return web.json_response({"ok": False, "error": f"{args.get('key')} can only be changed at the PC"},
                                     status=403)
        return await self.run(name, args or {}, device, f"remote:{device.id}")

    async def signed(self, request: web.Request) -> web.Response:
        """POST /api/signed (D175): a change only the owner may make (the safety level, WhatsApp's modes, watching
        and limits), signed on the phone with the fingerprint. Body: {payload, nonce, at, signature}; payload is the
        JSON text {"command": …, "args": {…}} that was signed, so the signature covers exactly this change, once."""
        body, device = await read_json(request), request[DEVICE]
        payload = str(body.get("payload", ""))
        if not devices.verify_approval(device, "signed", payload, str(body.get("nonce", "")), body.get("at"),
                                       str(body.get("signature", ""))):
            logger.warning("phone %s sent a change with a bad or used signature", device.id)
            return web.json_response({"ok": False, "error": "the fingerprint signature didn't match"}, status=403)
        try:
            change = json.loads(payload)
            name, args = str(change["command"]), dict(change.get("args") or {})
        except (ValueError, KeyError, TypeError):
            return web.json_response({"ok": False, "error": "a signed change needs a command and its args"},
                                     status=400)
        if name not in SIGNED_OK or name not in self.handlers:
            return web.json_response({"ok": False, "error": f"{name!r} can only be done at the PC"}, status=403)
        return await self.run(name, args, device, f"{gate.SIGNED}{device.id}")

    async def run(self, name: str, args: dict, device, origin: str) -> web.Response:
        """Run one allowed command for this phone (its reply plays where the phone asked) and answer in JSON.

        The voice is claimed before the command runs (a turn it starts may speak at once). F344: a command that
        starts no turn (the PC tab's cards ask every few seconds) gives the voice back exactly as it found it;
        releasing it sent the rest of a phone turn's reply to the laptop."""
        link, before = self.link_of(device.id), self.conv.turn
        kept = (self.conv.outputs.phone, self.conv.outputs.target, self.claim_n)
        claim = self.claim(link)
        try:
            result = await self.handlers[name](args, origin)
        except Exception as error:  # a bad command must never take the daemon down
            self.unclaim(kept, claim)
            return web.json_response({"ok": False, "error": str(error)}, status=400)
        turn = self.conv.turn
        if turn is not None and turn is not before and not turn.done():
            turn.add_done_callback(lambda _: self.release(link, claim))
        else:
            self.unclaim(kept, claim)
        return web.json_response({"ok": True, "result": result})

    # ---------- where the reply plays ----------

    def link_of(self, device_id: str) -> Link | None:
        """This phone's live connection (the newest), if it has one."""
        return next((link for link in self.links if link.device.id == device_id), None)

    def claim(self, link: Link | None) -> int:
        """A turn from this phone begins: its reply goes where the phone asked (phone, PC or both).
        Returns the claim's number, for release()."""
        self.claim_n += 1
        if link is not None:
            self.conv.outputs.phone, self.conv.outputs.target = link.sink, link.say_on
        return self.claim_n

    def release(self, link: Link | None, claim: int | None = None) -> None:
        """This phone's turn is over (or it went away): the voice goes back to the PC alone. With `claim`, only
        if no newer claim came since (a cancelled old turn finishing late must not take the voice back)."""
        outputs = self.conv.outputs
        if link is not None and outputs.phone is link.sink and claim in (None, self.claim_n):
            outputs.phone, outputs.target = None, "pc"

    def unclaim(self, kept: tuple, claim: int) -> None:
        """Undo a claim that started no turn: the voice goes back to where it was (a phone turn still speaking
        keeps the phone), unless a newer claim came meanwhile."""
        if claim == self.claim_n:
            self.conv.outputs.phone, self.conv.outputs.target, self.claim_n = kept

    def release_after_turn(self, link: Link | None, before, claim: int) -> None:
        """Release when the turn this request started ends; at once if it started none."""
        turn = self.conv.turn
        if turn is not None and turn is not before and not turn.done():
            turn.add_done_callback(lambda _: self.release(link, claim))
        else:
            self.release(link, claim)

    # ---------- the live connection ----------

    async def websocket(self, request: web.Request) -> web.WebSocketResponse:
        """Live events out (a snapshot first), voice both ways. Closed at once if the phone is revoked."""
        self.loop = asyncio.get_running_loop()
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=1 << 20, timeout=CLOSE_WAIT_S)  # F199
        await ws.prepare(request)
        link = Link(request[DEVICE], ws)
        link.sink = PhoneSink(link.out.put_nowait, self.conv.outputs.rate)
        self.links.add(link)
        # D198 part 20: where the app connected from (services/presence.py keeps it only when it is the home network;
        # "phone_" events stay on the PC: never sent to a phone)
        self.bus.publish("phone_seen", device=link.device.id, address=request.remote or "")
        events = self.bus.subscribe()
        writer = asyncio.create_task(self.write(link))
        forward = asyncio.create_task(self.forward(link, events))
        try:
            link.out.put_nowait(json.dumps({"v": 1, "event": "snapshot", **self.snapshot()}))
            async for message in ws:
                if message.type == WSMsgType.TEXT:
                    await self.on_text(link, message.data)
                elif message.type == WSMsgType.BINARY:
                    self.on_binary(link, message.data)
                elif message.type in (WSMsgType.CLOSE, WSMsgType.ERROR):
                    break
        finally:
            await self.dropped(link)
            self.bus.unsubscribe(events)
            writer.cancel()
            forward.cancel()
        return ws

    async def write(self, link: Link) -> None:
        """Send this phone's queue in order (events as text, audio as binary)."""
        with contextlib.suppress(ConnectionError, RuntimeError):
            while not link.ws.closed:
                item = await link.out.get()
                await (link.ws.send_bytes(item) if isinstance(item, bytes) else link.ws.send_str(item))

    async def forward(self, link: Link, events: asyncio.Queue) -> None:
        """Bus events -> the phone (the same ones the web UI gets; pairing events stay on the PC)."""
        while True:
            event = await events.get()
            if not str(event.get("event", "")).startswith("phone_"):
                link.out.put_nowait(json.dumps(event, default=str))

    async def on_text(self, link: Link, data: str) -> None:
        """A JSON message from the phone: mic start/end/cancel, cancel, where to speak, stop speaking, ping."""
        try:
            message = json.loads(data)
            kind = message.get("type")
        except (ValueError, AttributeError):
            return
        if kind == "audio_start" and link.tap is None:
            link.tap, link.buffer = Tap(), bytearray()
            said = await self.conv.talk("start", link.origin, source=link.tap)  # barge-in: stops what plays
            if said != "listening":  # the mic is busy with another turn: say so, keep nothing open
                link.tap = None
                link.out.put_nowait(json.dumps({"type": "error", "text": f"can't listen now ({said})"}))
                return
            link.claim = self.claim(link)  # after the barge-in, so the stopped turn can't take the voice back
        elif kind == "audio_end" and link.tap is not None:
            if link.buffer:  # the last part of a chunk, padded with silence to a whole chunk
                link.tap.push(bytes(link.buffer) + bytes(MIC_CHUNK - len(link.buffer)))
            link.tap, link.buffer = None, bytearray()
            before = self.conv.turn
            await self.conv.talk("stop", link.origin)
            self.release_after_turn(link, before, link.claim)
        elif kind == "audio_cancel" and link.tap is not None:  # v1.31: the app went to the background mid-talk
            await self.drop_mic(link)
            self.release(link)
        elif kind == "cancel":
            await self.conv.cancel(link.origin)
        elif kind == "say_on" and message.get("where") in ("phone", "pc", "both"):
            link.say_on = message["where"]
            if self.conv.outputs.phone is link.sink:  # mid-turn: follows the switch at once
                self.conv.outputs.target = link.say_on
        elif kind == "stop_speaking":
            self.conv.outputs.stop()  # only the sound stops (the barge-in rule)
        elif kind == "ping":
            link.out.put_nowait(json.dumps({"type": "pong"}))

    def on_binary(self, link: Link, data: bytes) -> None:
        """b"M" + 16 kHz PCM from the phone's mic, re-cut into the Listener's 50 ms chunks."""
        if not data.startswith(b"M") or link.tap is None:
            return
        link.buffer += data[1:]
        while len(link.buffer) >= MIC_CHUNK:
            link.tap.push(bytes(link.buffer[:MIC_CHUNK]))
            del link.buffer[:MIC_CHUNK]

    async def drop_mic(self, link: Link) -> None:
        """Close this phone's open mic without running what it heard (a half-said command is never acted on)."""
        if link.tap is not None:
            link.tap = None
            await self.conv.listener.cancel()
            self.conv.state.update(mic_open=False, turn=None)

    async def dropped(self, link: Link) -> None:
        """The phone went away: a half-said command is dropped (never run), its reply stops, the PC takes over."""
        self.links.discard(link)
        await self.drop_mic(link)
        if self.conv.outputs.phone is link.sink:
            link.sink.stop()
            self.release(link)
