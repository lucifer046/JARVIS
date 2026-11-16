"""Every command a client can send — over jarvis.sock (ctl, overlay, bar widget) or POST /api/<command> (web UI).

Each command is `async def cmd_<name>(args, origin)`; its docstring is the help text (`ctl help`).
Commands only translate requests into calls on the Conversation (turns, actions, answers); the
logic lives there and in the safety gate. Changing the safety level is a command because only YOU
send commands: the brain can never reach these (it only produces Actions, which go through the gate).
"""

import asyncio
import time
from collections.abc import Callable

from jarvis.actions import gate as gate_module
from jarvis.actions.policy import LEVELS
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.core import config, log, paths
from jarvis.services import controls, history, learning, speaking
from jarvis.services.conversation import Conversation, known_actions
from jarvis.stt import repair
from jarvis.tts.supertonic import VOICES
from jarvis.whatsapp import community
from jarvis.whatsapp.channel import Channel

# the panel's on/off switches -> the control words that turn them (on, off); services/controls.py
SWITCHES = {"text_only": ("mute_voice", "unmute_voice"), "standby": ("standby", "wake")}
# going through the whole WhatsApp chat list (finding the community, its groups, unread counts) takes a while,
# longer while WhatsApp is in the background
SCAN_TIMEOUT_S = 150
# API keys the web UI may set (write-only: their values are never sent back to any client)
SECRET_NAMES = ("ASSEMBLYAI_API_KEY", "GROQ_API_KEY", "ANTHROPIC_API_KEY")

logger = log.get("commands")


class Commands:
    """The command table: name -> handler. Built by the daemon, served by ipc/socket.py and ipc/web.py."""

    def __init__(self, conversation: Conversation, snapshot: Callable[[], dict], stop: asyncio.Event,
                 whatsapp: Channel | None = None):
        """Keep what the handlers need; `table` maps each command name to its handler."""
        self.conv, self.snapshot, self.stop = conversation, snapshot, stop
        self.whatsapp = whatsapp or Channel()  # the WhatsApp extension's link (a fresh, unconnected one in tests)
        self.table = {name.removeprefix("cmd_"): getattr(self, name) for name in dir(self) if name.startswith("cmd_")}

    # ---------- basics ----------

    async def cmd_help(self, args: dict, origin: str) -> dict:
        """list the commands"""
        return {name: (fn.__doc__ or "").strip() for name, fn in sorted(self.table.items())} | {
            "subscribe": "receive every event (state, caption, turn, action, confirm …), starting with a snapshot"}

    async def cmd_ping(self, args: dict, origin: str) -> str:
        """check that Jarvis answers"""
        return "pong"

    async def cmd_status(self, args: dict, origin: str) -> dict:
        """state, version, uptime, safety level, open questions"""
        return self.snapshot()

    async def cmd_shutdown(self, args: dict, origin: str) -> str:
        """stop the Jarvis daemon"""
        logger.info("shutdown requested by %s", origin)
        self.stop.set()
        return "stopping"

    # ---------- talking ----------

    async def cmd_talk(self, args: dict, origin: str) -> str:
        """push-to-talk: action=start (key down) | stop (key up) | toggle"""
        return await self.conv.talk(args.get("action", "toggle"), origin)

    async def cmd_ask(self, args: dict, origin: str) -> str:
        """text=… a typed request (control words work; the brain answers from v1.12)"""
        text = _text(args, "ask")
        await self.conv.cancel(origin)  # a new request replaces the one still running
        self.conv.begin(self.conv.typed(text, origin), origin, "typed")
        return "started"

    async def cmd_say(self, args: dict, origin: str) -> str:
        """text=… speak this text out loud (replaces anything Jarvis is doing)"""
        text = _text(args, "say")
        await self.conv.cancel(origin)
        self.conv.begin(self.conv.speak(text), origin, "say")
        return "speaking"

    async def cmd_earcon(self, args: dict, origin: str) -> str:
        """name=done|fail|question|listen|stop play a short sound"""
        if not self.conv.speech:
            return "voice not ready"
        await self.conv.speech.earcon(str(args.get("name", "done")))
        return "played"

    async def cmd_cancel(self, args: dict, origin: str) -> str:
        """stop whatever Jarvis is doing now (a WhatsApp check too)"""
        return await self.conv.stop_all(origin)

    # ---------- actions and safety (v1.9) ----------

    async def cmd_tool(self, args: dict, origin: str) -> dict:
        """name=… input={…} one cloud-brain tool call (sent by the brain's MCP server; runs through the gate)"""
        text, failed = await self.conv.run_tool(str(args.get("name", "")), dict(args.get("input") or {}))
        return {"text": text, "error": failed}

    async def cmd_do(self, args: dict, origin: str) -> dict:
        """kind=… args={…} run one action through the safety gate (it may ask first)"""
        action = Action(str(args.get("kind", "")), dict(args.get("args") or {}), origin)
        await self.conv.cancel(origin)
        task = asyncio.get_running_loop().create_future()

        async def work() -> None:
            """The action as a turn: working -> gate -> spoken result. Always answers the caller."""
            try:
                self.conv.mark("decided", text=action.kind, tier="action", action=action.kind)
                self.conv.state.update(turn="working")
                outcome = await self.conv.act(action)
                task.set_result({"status": outcome.status, "message": outcome.message, "token": outcome.token})
            finally:
                if not task.done():  # cancelled (e.g. Super+Z pressed): still reply
                    task.set_result({"status": "cancelled", "message": "Cancelled.", "token": ""})

        self.conv.begin(work(), origin, "action")
        return await asyncio.wait_for(task, timeout=60)

    async def cmd_yes(self, args: dict, origin: str) -> list:
        """token=… (optional) answer yes to the newest (or that) question"""
        return [o.message for o in await self.conv.answer(True, origin, args.get("token"))]

    async def cmd_no(self, args: dict, origin: str) -> list:
        """token=… (optional) answer no to the newest (or that) question"""
        return [o.message for o in await self.conv.answer(False, origin, args.get("token"))]

    async def cmd_answer(self, args: dict, origin: str) -> list:
        """token=… yes=true|false answer one question (the overlay and web buttons use this)"""
        yes = args.get("yes") in (True, "true", "yes", 1)
        return [o.message for o in await self.conv.answer(yes, origin, args.get("token"))]

    async def cmd_undo(self, args: dict, origin: str) -> str:
        """undo the last action that can be undone"""
        outcome = await self.conv.gate.undo()
        await self.conv.report(outcome)
        return outcome.message

    async def cmd_level(self, args: dict, origin: str) -> str:
        """level=ask|task|free change the safety level (free asks first); no level = show it"""
        level = args.get("level")
        if not level:
            return str(config.get("safety.level"))
        if level not in LEVELS:
            raise ValueError(f"level must be one of {', '.join(LEVELS)}")
        return await self.conv.set_level(level, origin)

    async def cmd_actions(self, args: dict, origin: str) -> list:
        """list every action Jarvis can do, with its risk class"""
        return known_actions()

    async def cmd_audit(self, args: dict, origin: str) -> list:
        """count=… the last entries of the audit log (what was allowed, asked, refused, run)"""
        return gate_module.audit_tail(int(args.get("count", 30)))

    # ---------- settings and UI ----------

    async def cmd_set(self, args: dict, origin: str) -> dict:
        """key=… value=… change a setting, e.g. voice.name F2 (safety.level: use `level`)"""
        key, value = args.get("key"), args.get("value")
        if key == "safety.level":
            return {key: await self.cmd_level({"level": value}, origin)}
        config.set_value(key, value)
        self.conv.apply_setting(key, value)
        logger.info("setting %s = %r (from %s)", key, value, origin)
        return {key: config.get(key)}

    async def cmd_settings(self, args: dict, origin: str) -> dict:
        """all settings + the choices for them (voices, engines, levels) + which API keys are set (never values)"""
        return {"settings": config.load(), "voices": VOICES, "stt_engines": ["auto", "cloud", "local"],
                "levels": list(LEVELS), "secrets": {name: bool(config.secret(name)) for name in SECRET_NAMES}}

    async def cmd_set_secret(self, args: dict, origin: str) -> str:
        """name=… value=… store an API key in ~/.jarvis/config/secrets.env (empty value removes it)"""
        name, value = str(args.get("name", "")), str(args.get("value", "")).strip()
        if name not in SECRET_NAMES:
            raise ValueError(f"name must be one of {', '.join(SECRET_NAMES)}")
        file = paths.secrets_file()
        lines = [line for line in (file.read_text().splitlines() if file.exists() else [])
                 if not line.strip().startswith(f"{name}=")]
        if value:
            lines.append(f"{name}={value}")
        paths.write_text_atomic(file, "\n".join(lines) + "\n")  # 0600, atomic
        logger.info("API key %s %s (from %s)", name, "set" if value else "removed", origin)  # never the value
        orchestrator.settings_changed()  # a new key: a brain resting after "key refused" may be tried again
        return "saved" if value else "removed"

    async def cmd_history(self, args: dict, origin: str) -> list:
        """count=… the last turns with their timings (the Timeline page)"""
        return list(self.conv.history)[-int(args.get("count", 50)):]

    async def cmd_audition(self, args: dict, origin: str) -> str:
        """voice=F1…M5 hear a sample in that voice (your setting doesn't change)"""
        voice = str(args.get("voice", ""))
        if voice not in VOICES:
            raise ValueError(f"voice must be one of {', '.join(VOICES)}")
        await self.conv.cancel(origin)
        self.conv.begin(speaking.audition(self.conv, voice), origin, "say")
        return "speaking"

    async def cmd_vocab(self, args: dict, origin: str) -> list:
        """names=[…] replace your name list (vocab.txt); no names = show it"""
        if "names" in args:
            repair.save_vocabulary([str(n) for n in args["names"]])
        return repair.vocabulary()

    async def cmd_correct(self, args: dict, origin: str) -> str:
        """heard=… meant=… tell Jarvis what you really said (the name is remembered)"""
        return learning.correct(self.conv, str(args.get("heard", "")), str(args.get("meant", "")), origin)

    # ---------- learning and history (v1.13) ----------

    async def cmd_turns(self, args: dict, origin: str) -> list:
        """query=… before=<turn id> count=… search every saved turn, newest first (the History page)"""
        return history.search(str(args.get("query", "")), args.get("before"), int(args.get("count", 50)))

    async def cmd_wrong(self, args: dict, origin: str) -> str:
        """id=… (optional) mark the last turn (or that one) as wrong: noted, never learned, Claude told"""
        return await learning.wrong(self.conv, origin, args.get("id"))

    async def cmd_learned(self, args: dict, origin: str) -> list:
        """what the learned fast path knows: sentence, action, count, learned/blocked (the Memory page)"""
        return orchestrator.learned_entries()

    async def cmd_unlearn(self, args: dict, origin: str) -> str:
        """sentence=… forget one learned sentence completely (it may be learned again later)"""
        orchestrator.learned_remove(str(args.get("sentence", "")))
        self.conv.bus.publish("learned", sentence=str(args.get("sentence", "")), kind="")
        return "forgotten"

    async def cmd_handsfree(self, args: dict, origin: str) -> str:
        """on=true|false hands-free listening ("Jarvis, …") on or off; no argument = say which"""
        if "on" not in args:
            return "on" if self.conv.handsfree.on else "off"
        on = args["on"] in (True, "true", "on", 1)
        said = await (self.conv.handsfree.start(origin) if on else self.conv.handsfree.stop(origin))
        self.conv.bus.publish("log", level="info", text=said)
        return said

    async def cmd_brains(self, args: dict, origin: str) -> list:
        """each model brain (Claude, Sonnet, Groq, local) and whether it can answer now, or why not"""
        return orchestrator.brains()

    async def cmd_corrections(self, args: dict, origin: str) -> list:
        """count=… your heard-text corrections, newest first"""
        return history.corrections(int(args.get("count", 100)))

    async def cmd_open_ui(self, args: dict, origin: str) -> str:
        """page=… (optional) open the web UI logged in, in a Chrome app window (D101), e.g. page=history"""
        from jarvis.ipc import web

        url = web.ui_url(str(args.get("page", "")))
        await asyncio.create_subprocess_exec(*web.open_command(url), stdout=asyncio.subprocess.DEVNULL,
                                             stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
        return "opening"

    # ---------- the desktop companion (v1.18) ----------

    async def cmd_fresh(self, args: dict, origin: str) -> str:
        """start a fresh conversation (Claude forgets the last exchanges; "it" points at nothing)"""
        await self.conv.cancel(origin)
        orchestrator.fresh()
        logger.info("fresh conversation (from %s)", origin)
        return "fresh conversation"

    async def cmd_switch(self, args: dict, origin: str) -> str:
        """name=text_only|standby on=true|false the panel's switches; the same as saying "text only" / "go to sleep" """
        name, on = str(args.get("name", "")), args.get("on") in (True, "true", "on", 1)
        words = SWITCHES.get(name)
        if not words:
            raise ValueError(f"name must be one of {', '.join(SWITCHES)}")
        await self.conv.cancel(origin)
        self.conv.begin(controls.run(self.conv, words[0] if on else words[1], origin), origin, "say")
        return "on" if on else "off"

    async def cmd_today(self, args: dict, origin: str) -> dict:
        """today's numbers: requests, which brain answered, actions run, median time to the first words"""
        return await asyncio.get_running_loop().run_in_executor(None, history.today)  # reads a file (D59)

    # ---------- the WhatsApp assistant (v1.19) ----------

    async def cmd_whatsapp(self, args: dict, origin: str) -> dict:
        """the WhatsApp assistant's community, its groups and their modes (from your private whatsapp.toml)"""
        settings = community.load()
        return {"community": settings["community"], "groups": settings["groups"],
                "periodic": settings["periodic"], "limits": settings["limits"],
                "always_ask_people": settings["always_ask_people"], "context_messages": settings["context_messages"],
                "connected": self.whatsapp.connected, "extension": self.whatsapp.hello.get("version", "")}

    async def cmd_whatsapp_community(self, args: dict, origin: str) -> dict:
        """name=… switch the WhatsApp assistant to this community (another one starts with no groups)"""
        settings = community.set_community(str(args.get("name", "")))
        logger.info("WhatsApp community changed (from %s)", origin)  # never the name (whatsapp.md §5)
        await self.whatsapp.send_allowed()  # the extension's own boundary follows at once
        return {"community": settings["community"], "groups": settings["groups"]}

    async def cmd_whatsapp_health(self, args: dict, origin: str) -> dict:
        """is WhatsApp open and connected, and does Jarvis still recognise every part of its page?"""
        return await self.whatsapp.request("health")

    async def cmd_whatsapp_find_community(self, args: dict, origin: str) -> dict:
        """look for your typed community in WhatsApp; exactly one match is saved with WhatsApp's own spelling"""
        typed = community.load()["community"]
        if not typed:
            raise ValueError("type your community's name in Settings first")
        found = await self.whatsapp.request("list_communities", timeout=SCAN_TIMEOUT_S)
        matches = community.match_community(typed, found["communities"])
        if len(matches) == 1 and matches[0] != typed:
            community.set_community(matches[0])  # the same community (same key): its groups are kept
        logger.info("WhatsApp community search: %d communities, %d match (from %s)",
                    len(found["communities"]), len(matches), origin)  # never the names
        return {"matches": matches, "communities": found["communities"], "scanned": found["scanned"],
                "community": community.load()["community"]}

    async def cmd_whatsapp_groups(self, args: dict, origin: str) -> dict:
        """your community's groups as WhatsApp lists them: {groups, scanned} (to confirm in Settings; nothing saved)"""
        name = community.load()["community"]
        if not name:
            raise ValueError("choose your community in Settings first")
        return await self.whatsapp.request("list_groups", {"community": name}, timeout=SCAN_TIMEOUT_S)

    async def cmd_whatsapp_confirm(self, args: dict, origin: str) -> dict:
        """groups=[{name, announcements}] the groups you confirmed: only these are inside (each starts read-only)"""
        groups = [{"name": str(g["name"]), "announcements": bool(g.get("announcements"))}
                  for g in args.get("groups") or [] if isinstance(g, dict) and str(g.get("name", "")).strip()]
        settings = community.confirm(community.load()["community"], groups)
        await self.whatsapp.send_allowed()
        logger.info("WhatsApp groups confirmed: %d (from %s)", len(groups), origin)  # never their names
        return {"community": settings["community"], "groups": settings["groups"]}

    async def cmd_whatsapp_unread(self, args: dict, origin: str) -> list:
        """unread messages in each confirmed group"""
        return await self.whatsapp.request("unread", timeout=SCAN_TIMEOUT_S)

    async def cmd_whatsapp_read(self, args: dict, origin: str) -> dict:
        """group=… count=… the last messages of one confirmed group (opens it in WhatsApp)"""
        count = int(args.get("count") or community.load()["context_messages"])
        return await self.whatsapp.request("read", {"group": str(args.get("group", "")), "count": count}, timeout=60)

    async def cmd_whatsapp_dry_check(self, args: dict, origin: str) -> dict:
        """the whole check with nothing sent: the digest, what auto mode would send, what would be offered"""
        from jarvis.services import whatsapp

        return await whatsapp.dry_check(self.conv)

    async def cmd_whatsapp_check(self, args: dict, origin: str) -> str:
        """group=… (optional) the WhatsApp digest (every group with news), or what's new in one group, and the offer
        to reply; read-only (auto mode sends only from a spoken check)"""
        from jarvis.services import whatsapp, whatsapp_reply

        if args.get("group"):
            said = await whatsapp.summary(self.conv, str(args["group"]))
        else:
            said = await whatsapp.check(self.conv)
        return said + whatsapp_reply.offer(whatsapp.LAST.get("groups") or [])

    async def cmd_whatsapp_mode(self, args: dict, origin: str) -> dict:
        """group=… mode=off|read|draft|auto one group's mode (yours to change: the web UI; never a brain)"""
        if origin not in gate_module.LOCAL_ORIGINS:  # like the safety level: only you, on this computer
            raise PermissionError("a WhatsApp group's mode can only be changed on this computer")
        name, mode = str(args.get("group", "")), str(args.get("mode", ""))
        group = community.find_group(community.load(), name)
        if mode == "auto" and group["announcements"]:  # the owner's answer (D103 #5): never auto there
            raise ValueError("the announcements group never sends by itself")
        settings = community.set_mode(name, mode)
        logger.info("WhatsApp %s set to %s (from %s)", community.label(settings, name), mode, origin)
        await self.whatsapp.send_allowed()  # an "off" group is outside for the extension too, at once
        return {"groups": settings["groups"]}

    async def cmd_whatsapp_periodic(self, args: dict, origin: str) -> dict:
        """enabled=true|false minutes=15|30|60 WhatsApp checks by themselves (yours only; off by default)"""
        if origin not in gate_module.LOCAL_ORIGINS:  # like the modes: only you, on this computer
            raise PermissionError("WhatsApp's periodic checks can only be switched on this computer")
        settings = community.set_periodic(args.get("enabled") in (True, "true", 1, "on"), int(args.get("minutes", 30)))
        logger.info("WhatsApp periodic checks %s (from %s)", "on" if settings["periodic"]["enabled"] else "off", origin)
        return {"periodic": settings["periodic"]}

    async def cmd_whatsapp_limits(self, args: dict, origin: str) -> dict:
        """limits={…} change auto mode's limits, always-ask topics and people, messages read per group (yours only)"""
        if origin not in gate_module.LOCAL_ORIGINS:  # like the modes: only you, on this computer
            raise PermissionError("WhatsApp limits can only be changed on this computer")
        settings = community.set_limits(dict(args.get("limits") or {}))
        logger.info("WhatsApp limits changed (from %s)", origin)  # never the topics or people themselves
        return {"limits": settings["limits"], "always_ask_people": settings["always_ask_people"],
                "context_messages": settings["context_messages"]}

    async def cmd_whatsapp_test(self, args: dict, origin: str) -> dict:
        """op=chat|probe|dry|send|delete|last|reload (name=…, text=…) try sending on YOUR OWN test chat only (usertest);
        reload = the extension re-reads its files after an update"""
        from jarvis.actions import whatsapp as whatsapp_actions

        if origin not in gate_module.LOCAL_ORIGINS:
            raise PermissionError("WhatsApp tests can only be run on this computer")
        op, settings = str(args.get("op", "")), community.load()
        if op == "chat":  # set the test chat: never one of the community's groups (those are never for tests)
            name = str(args.get("name", "")).strip()
            if name and any(g["name"] == name for g in settings["groups"]):
                raise ValueError("the test chat must not be one of your community's groups")
            settings["test_chat"] = name
            community.save(settings)
            await self.whatsapp.send_allowed()  # the extension learns it at once
            return {"test_chat": name}
        group, text = settings["test_chat"], str(args.get("text", ""))
        if op == "clear":  # empty the test chat's message box (a stopped try may leave text there)
            return await self.whatsapp.request("clear_box", {"group": group}, timeout=30, test=True)
        if op == "last":  # read only: your newest message there (what "delete the last message I sent" finds)
            return await self.whatsapp.request("last_own", {"group": group}, timeout=40, test=True)
        if op == "reload":  # the extension answers, then reloads itself (and reconnects within ~30 s)
            return await self.whatsapp.request("reload", timeout=10)
        if op == "probe":  # structure only: which sending parts are found; a message's menu opened and closed
            return await self.whatsapp.request("probe_send", {"group": group}, timeout=40, test=True)
        if op == "dry":  # typed, checked and cleared again: nothing is sent
            return await self.whatsapp.request("send", {"group": group, "text": whatsapp_actions.tidy(text),
                                                        "dry": True}, timeout=60, test=True)
        async def tried(work, *given) -> str:
            """Run a test send/delete in a worker thread (it waits for WhatsApp); a failure is said, not raised."""
            try:
                return await asyncio.get_running_loop().run_in_executor(None, work, *given)
            except Exception as error:
                return f"That didn't work: {error}"

        if op == "send":  # a real send: through the gate, which asks you first
            async def send() -> str:
                return await tried(whatsapp_actions.test_send, text)
            outcome = self.conv.gate.ask([Action("whatsapp.test_send", {"text": text}, origin)],
                                         f"Send \"{whatsapp_actions.tidy(text)}\" to your test chat?", origin,
                                         "a test send to your own chat", on_yes=send)
        elif op == "delete":
            async def delete() -> str:
                return await tried(whatsapp_actions.test_delete)
            outcome = self.conv.gate.ask([Action("whatsapp.test_delete", {}, origin)],
                                         "Delete your last test message for everyone?", origin,
                                         "deleting a test send", on_yes=delete)
        else:
            raise ValueError("op must be chat, probe, dry, send, delete, last or reload")
        return {"status": outcome.status, "message": outcome.message, "token": outcome.token}

    async def cmd_whatsapp_sent(self, args: dict, origin: str) -> list:
        """what Jarvis sent in WhatsApp today (kept in memory only): [{time, group, text, status, deleted}]"""
        from jarvis.actions import whatsapp as whatsapp_actions

        return [{"time": time.strftime("%H:%M", time.localtime(s["at"])), "group": s["group"], "text": s["text"],
                 "status": s["status"], "deleted": s["deleted"]} for s in whatsapp_actions.sent_today()]

    async def cmd_whatsapp_probe(self, args: dict, origin: str) -> dict:
        """how the WhatsApp page is built (ids, roles, control names; never message text): to fix its selectors"""
        return await self.whatsapp.request("probe")


def _text(args: dict, command: str) -> str:
    """The non-empty `text` argument, or a clear error."""
    text = str(args.get("text", "")).strip()
    if not text:
        raise ValueError(f"{command} needs text")
    return text
