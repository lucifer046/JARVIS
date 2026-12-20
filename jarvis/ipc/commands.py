"""Every command a client can send — over jarvis.sock (ctl, overlay, bar widget) or POST /api/<command> (web UI).

Each command is `async def cmd_<name>(args, origin)`; its docstring is the help text (`ctl help`).
Commands only translate requests into calls on the Conversation (turns, actions, answers); the
logic lives there and in the safety gate. Changing the safety level is a command because only YOU
send commands: the brain can never reach these (it only produces Actions, which go through the gate).
"""

import asyncio
import json
import os
import re
from collections.abc import Callable

from jarvis.actions import agent_jobs, calendar, day, diagnose, focus, memory, policy, registry, research, study_mode
from jarvis.actions import gate as gate_module
from jarvis.actions.policy import LEVELS
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.core import config, log, paths, platform, tasks
from jarvis.hands import macos_system, media, shortcuts, system
from jarvis.ipc import phone_inbox
from jarvis.ipc.devices import DeviceCommands
from jarvis.ipc.panel_commands import PanelCommands
from jarvis.ipc.reader import ReaderCommands
from jarvis.ipc.update_commands import UpdateCommands
from jarvis.ipc.whatsapp_commands import WhatsAppCommands
from jarvis.services import browser as browser_service
from jarvis.services import controls, history, learning, mind, speaking
from jarvis.services.conversation import Conversation
from jarvis.stt import listen, repair
from jarvis.tts.engine import VOICES
from jarvis.whatsapp.channel import Channel

# the panel's on/off switches -> the control words that turn them (on, off); services/controls.py
SWITCHES = {"text_only": ("mute_voice", "unmute_voice"), "standby": ("standby", "wake"),
            "gestures": ("gesture_on", "gesture_off")}  # v1.27: the companion panel's Gestures button
# API keys the web UI may set (write-only: their values are never sent back to any client)
# NTFY_TOPIC: v1.26; CALENDAR_ICS (v1.36 part 10): your Google Calendar's secret iCal address; v1.41 (D273): up to
# four calendars, CALENDAR_ICS_2 … _4 (set from Settings → Day → Calendars, each beside its Chrome profile)
SECRET_NAMES = ("ASSEMBLYAI_API_KEY", "GROQ_API_KEY", "ANTHROPIC_API_KEY", "NTFY_TOPIC", "CALENDAR_ICS",
                "CALENDAR_ICS_2", "CALENDAR_ICS_3", "CALENDAR_ICS_4")
# each desktop character's voice and hello (owner's choices, D111), used while companion.voice_follows is on; the
# bar panel (ui/quickshell/Panel.qml) shows the same voices. F339/F341: here, so every screen's pick does both.
CHARACTER_VOICES = {"jarvis": ("M1", "Jarvis here. At your service."), "panda": ("F1", "Hi, I'm Panda."),
                    "owl": ("M3", "Hoo! Owl here, ready to help."), "penguin": ("F3", "Penguin reporting for duty!")}

logger = log.get("commands")


def voice_follows(conv: Conversation, character: str, origin: str) -> None:
    """A new character brings its voice and says hello in it, when "voice follows character" is on (D111).

    F339: this lived only in the bar panel, so a pick in the web deck or on the phone left the old voice.
    F341: the hello is said here, right after the switch, and only when Jarvis is quiet (not busy, muted or asleep).
    A voice picked by hand afterwards stays until the next character change.
    """
    voice, hello = CHARACTER_VOICES.get(character, ("", ""))
    if not voice or not config.get("companion.voice_follows"):
        return
    if voice != config.get("voice.name"):
        config.set_value("voice.name", voice)
        conv.apply_setting("voice.name", voice)  # the voice changes now, and the UIs show it
        logger.info("setting voice.name = %r (follows the character %s, from %s)", voice, character, origin)
    if conv.speech and not (conv.muted or conv.standby or (conv.turn and not conv.turn.done())):
        conv.begin(conv.speak(hello), origin, "say")


class Commands(WhatsAppCommands, DeviceCommands, PanelCommands, ReaderCommands, UpdateCommands):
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

    async def cmd_restart(self, args: dict, origin: str) -> str:
        """restart Jarvis so it uses updated code (the web UI's "Restart to update"); not while a request runs"""
        if self.conv.turn and not self.conv.turn.done():  # F88: never cut a running request or share short
            return "busy: a request is running; restart after it"
        return await controls.restart(self.conv)

    async def cmd_sleep_wake(self, args: dict, origin: str) -> str:
        """state=sleep | wake: the Mac is going to sleep or woke up (the Jarvis app sends it there, D305; on Linux
        logind tells Jarvis itself, audio/devices.py watch_sleep)"""
        handsfree = self.conv.handsfree
        await (handsfree.sleeping() if args.get("state") == "sleep" else handsfree.woke())
        return "ok"

    async def cmd_permissions(self, args: dict, origin: str) -> dict:
        """a Mac's permissions as the Jarvis app's process has them ({} elsewhere; v1.45 part 7): doctor and the
        first run ask here, because the terminal they run in has permissions of its own"""
        if platform.system() != "macos":
            return {}
        from jarvis.hands import macos

        return await asyncio.to_thread(macos.permissions)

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

    async def cmd_stop(self, args: dict, origin: str) -> str:
        """stop EVERYTHING now: speech, the turn, a WhatsApp check, countdowns, open questions (Super+A, D130)"""
        return await self.conv.stop_everything(origin)

    async def cmd_cancel(self, args: dict, origin: str) -> str:
        """stop whatever Jarvis is doing now (a WhatsApp check too)"""
        return await self.conv.stop_all(origin)

    # ---------- actions and safety (v1.9) ----------

    async def cmd_tool(self, args: dict, origin: str) -> dict:
        """name=… input={…} one cloud-brain tool call (sent by the brain's MCP server; runs through the gate)"""
        name, given = str(args.get("name", "")), dict(args.get("input") or {})
        if origin == policy.PROACTIVE:  # D325: the proactive mind's own call: its narrower list and hard lines
            text, failed = await mind.run_tool(self.conv, name, given)
        else:
            text, failed = await self.conv.run_tool(name, given)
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
        return registry.known_actions()

    async def cmd_audit(self, args: dict, origin: str) -> list:
        """count=… the last entries of the audit log (what was allowed, asked, refused, run)"""
        return gate_module.audit_tail(int(args.get("count", 30)))

    # ---------- settings and UI ----------

    async def cmd_set(self, args: dict, origin: str) -> dict:
        """key=… value=… change a setting, e.g. voice.name F2 (safety.level: use `level`)"""
        key, value = args.get("key"), args.get("value")
        if key == "safety.level":
            return {key: await self.cmd_level({"level": value}, origin)}
        if origin.startswith("remote:") and day.loosens(key, value):
            # D183, the no-cheat rule: once today's work time is used up, a phone loosens the limit only with the
            # owner's fingerprint (the `worklimit` command through /api/signed)
            raise PermissionError("your work time is used up today: loosening the limit needs your fingerprint")
        if key == "user.gender" and value not in config.GENDERS:  # v1.39: male, female or blank, nothing else
            raise ValueError("gender must be male, female or blank")
        if key == "assistant.name":  # v1.42 (D274): a name to say and to be called by; blank = Jarvis again
            value = config.clean_name(value) or config.NAME_DEFAULT
            if not re.search(r"[^\W\d_]", value):
                raise ValueError("the name needs at least one letter")
        if str(key).startswith("keys."):  # D218: a usable, free shortcut, written Hyprland's way (or ValueError)
            value = shortcuts.check(str(key).removeprefix("keys."), str(value or ""))
        config.set_value(key, value)
        self.conv.apply_setting(key, value)
        if key == "calendar.profiles":  # v1.41: the calendars' profiles changed: read them again at the next look
            calendar.forget()
        if key == "assistant.name" and self.conv.handsfree.on:  # v1.42: the wake word follows the new name now
            await self.conv.handsfree.stop(origin)
            await self.conv.handsfree.start(origin)
        if key == "companion.character":
            voice_follows(self.conv, str(value), origin)
        if str(key).startswith("keys."):  # D218: Hyprland gets the new key now, not at the next login
            if (loaded := await asyncio.to_thread(shortcuts.apply)) != "ok":
                logger.warning("shortcuts: %s", loaded)
        logger.info("setting %s = %r (from %s)", key, value, origin)
        return {key: config.get(key)}

    async def cmd_settings(self, args: dict, origin: str) -> dict:
        """all settings + the choices for them (voices, levels) + which API keys are set
        (never values)"""
        return {"settings": config.load(), "voices": VOICES,
                "levels": list(LEVELS), "secrets": {name: bool(config.secret(name)) for name in SECRET_NAMES},
                # F493: whether each key's service last took or refused it (never the key itself)
                "key_health": {name: {"ok": bool(v.get("ok")), "reason": str(v.get("reason") or "")}
                               for name, v in config.key_health().items() if name in SECRET_NAMES}}

    async def cmd_worklimit(self, args: dict, origin: str) -> dict:
        """key=worktime.… value=… one work-limit setting (D183): what the phone sends signed with the fingerprint
        when a change would loosen today's used-up limit; otherwise the same as `set`"""
        if not str(args.get("key", "")).startswith("worktime."):
            raise ValueError("worklimit changes only the worktime settings")
        return await self.cmd_set(args, origin)  # signed: origin "signed:<id>", which the no-cheat check lets through

    async def cmd_day(self, args: dict, origin: str) -> dict:
        """today at the PC (v1.35, D183): work_s, study_s, other_s, limit_s, enabled, on, reached, snoozes_left"""
        return day.status()

    async def cmd_settings_schema(self, args: dict, origin: str) -> list:
        """what each setting is (kind, choices, range, a help line, protected): the phone's Advanced section"""
        from jarvis.ipc import settings_schema  # here: only the phone asks for it

        return settings_schema.schema()

    async def cmd_shortcuts(self, args: dict, origin: str) -> dict:
        """your keyboard shortcuts (D218): [{name, keys, default, does, shown, default_shown}], whether Hyprland
        loads them (installed), and mac (D305: Super is shown as Cmd+Option there, and plain Cmd can't be a shortcut)"""
        return {"installed": await asyncio.to_thread(shortcuts.installed), "mac": platform.system() == "macos",
                "keys": [{"name": name, "keys": keys, "default": shortcuts.ACTIONS[name][0],
                          "does": shortcuts.ACTIONS[name][1].removeprefix("Jarvis: "),
                          "shown": shortcuts.shown(keys), "default_shown": shortcuts.shown(shortcuts.ACTIONS[name][0])}
                         for name, keys in shortcuts.current().items()]}

    async def cmd_set_secret(self, args: dict, origin: str) -> str:
        """name=… value=… store an API key in ~/.jarvis/config/secrets.env (empty value removes it)"""
        name, value = str(args.get("name", "")), str(args.get("value", "")).strip()
        if name not in SECRET_NAMES:
            raise ValueError(f"name must be one of {', '.join(SECRET_NAMES)}")
        config.set_secret(name, value)  # 0600, atomic (v1.29: the one writer, shared with the first-run wizard)
        config.key_forget(name)  # F493: the old key's "not working" says nothing about the new one
        if name.startswith("CALENDAR_ICS"):  # v1.41: a new or removed calendar address is read at the next look
            calendar.forget()
        logger.info("API key %s %s (from %s)", name, "set" if value else "removed", origin)  # never the value
        orchestrator.settings_changed()  # a new key: a brain resting after "key refused" may be tried again
        if value and name in listen.KEY_CHECKS:  # F493: checked as it is saved, so a wrong key shows at once
            return f"saved ({await listen.check_key(name)})"
        return "saved" if value else "removed"

    async def cmd_check_secret(self, args: dict, origin: str) -> str:
        """name=… F493 (Settings → API keys' Test button): ok, refused, not set, or why it couldn't be checked"""
        return await listen.check_key(str(args.get("name", "")))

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

    async def cmd_agents(self, args: dict, origin: str) -> dict:
        """the coding agents (v1.34): each with its state, and the latest prompts with their answers"""
        return await asyncio.get_running_loop().run_in_executor(None, agent_jobs.overview)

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
        command = web.open_command(url)
        logger.info("opening the web UI with %s", command[0])
        await asyncio.create_subprocess_exec(*command, stdout=asyncio.subprocess.DEVNULL, stderr=web.ui_errors(),
                                             start_new_session=True)
        return "opening"

    # ---------- the desktop companion (v1.18) ----------

    async def cmd_fresh(self, args: dict, origin: str) -> str:
        """start a fresh conversation (Claude forgets the last exchanges; "it" points at nothing)"""
        await self.conv.cancel(origin)
        orchestrator.fresh()
        logger.info("fresh conversation (from %s)", origin)
        return "fresh conversation"

    async def cmd_switch(self, args: dict, origin: str) -> str:
        """name=text_only|standby|gestures on=true|false the panel's switches; the same as saying "text only" … """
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

    async def cmd_pc_status(self, args: dict, origin: str) -> dict:
        """the PC's state for the phone's status card (v1.32, D179): battery, charging, cpu, memory (percent),
        playing ("" when nothing plays), tasks (running), level"""
        loop = asyncio.get_running_loop()
        found = await loop.run_in_executor(None, system.numbers)  # /proc and sysfs reads plus a 0.2 s CPU sample
        try:
            playing = await loop.run_in_executor(None, media.now_playing)  # a D-Bus call per player
        except Exception:  # no session bus or no player: the card just shows no music line
            playing = ""
        # "Playing in Spotify: Song by Artist." -> "Song by Artist"; paused or nothing -> ""; a player that gives no
        # title ("Playing in Chrome: something.") -> its name (live test 11-25: the card said "something")
        found_music = re.fullmatch(r"Playing in (.+?): (.+?)\.?", playing.strip())
        playing = "" if not found_music else (found_music.group(1) if found_music.group(2) == "something"
                                              else found_music.group(2))
        running = sum(1 for t in tasks.listing() if t.get("status") == "running")
        return {**found, "playing": playing, "tasks": running, "level": str(config.get("safety.level")),
                "day": day.status()}  # v1.35: the card's work line

    async def cmd_modes(self, args: dict, origin: str) -> dict:
        """what is running for the phone's Home line (D207): study_until, focus_until (epoch s, 0 = not running)"""
        study = round(float(study_mode.load().get("until") or 0)) if study_mode.active() else 0
        return {"study_until": study, "focus_until": round(focus.until()) if focus.active() else 0}

    async def cmd_quick_state(self, args: dict, origin: str) -> dict:
        """what the phone's toggle tiles show (D190): speaker_muted, mic_muted, playing (true / false, or null when
        the PC can't tell, e.g. no player running)"""
        def read(look) -> bool | None:
            """One state; None instead of an error (the tile then shows its plain look)."""
            try:
                return bool(look())
            except Exception:  # no sound server, no session bus, a tool missing
                return None

        def all_three() -> dict:
            """The three reads (a few ms each: pactl / wpctl and one D-Bus call per player)."""
            return {"speaker_muted": read(lambda: media.audio(media.SPEAKER)[1]),
                    "mic_muted": read(lambda: media.audio(media.MIC)[1]), "playing": read(media.playing)}
        return await asyncio.get_running_loop().run_in_executor(None, all_three)

    async def cmd_inbox(self, args: dict, origin: str) -> list:
        """the phone's inbox under the bell (D179): items newer than after=<id>, titles only, oldest first"""
        return phone_inbox.after(int(args.get("after") or 0))

    async def cmd_ram(self, args: dict, origin: str) -> dict:
        """memory Jarvis uses now: the daemon and everything it started (the overlay, helpers), in MB"""
        # a few hundred small /proc reads (~5 ms): kept off the event loop so the voice path never waits
        kb = await asyncio.get_running_loop().run_in_executor(None, own_memory_kb)
        return {"mb": round(kb / 1024)}

    # ---------- long-term memory (v1.24) ----------

    async def cmd_memories(self, args: dict, origin: str) -> dict:
        """everything Jarvis remembers: active, past (expired events) and replaced memories"""
        return await asyncio.get_running_loop().run_in_executor(None, memory.everything)

    async def cmd_memory_add(self, args: dict, origin: str) -> dict:
        """remember text (typed in the Memory page; a same-subject memory is replaced)"""
        new_id, replaced = await asyncio.get_running_loop().run_in_executor(
            None, lambda: memory.save(_text(args, "memory_add"), origin, replace=False))
        return {"id": new_id, "replaced": replaced}

    async def cmd_memory_edit(self, args: dict, origin: str) -> str:
        """change a memory's words: id, text"""
        await asyncio.get_running_loop().run_in_executor(None, memory.edit, int(args.get("id", 0)),
                                                         _text(args, "memory_edit"))
        return "saved"

    async def cmd_memory_delete(self, args: dict, origin: str) -> str:
        """delete one memory for good: id"""
        return await asyncio.get_running_loop().run_in_executor(None, memory.delete, int(args.get("id", 0)))

    # ---------- tasks and diagnostics (v1.26) ----------

    async def cmd_tasks(self, args: dict, origin: str) -> list:
        """the background tasks: running first, then the last finished ones"""
        return tasks.listing()

    async def cmd_task_cancel(self, args: dict, origin: str) -> str:
        """ask one background task to stop: id"""
        return "stopping" if tasks.cancel(int(args.get("id", 0))) else "not running"

    async def cmd_about(self, args: dict, origin: str) -> dict:
        """v1.29 (D242): this install for the About page: version, where the code and your data are, the voice"""
        import platform as python_platform

        from jarvis import __version__
        from jarvis.actions import update
        from jarvis.tts import engine

        return {"version": __version__, "code": str(update.ROOT), "data": str(paths.home()),
                "python": python_platform.python_version(), "voice": engine.current() or "none"}

    async def cmd_diagnosis(self, args: dict, origin: str) -> dict:
        """the last "why is my PC slow" report (run=true: check again now, ~1 s, read only)"""
        if args.get("run"):
            return await asyncio.get_running_loop().run_in_executor(None, diagnose.diagnose)
        file = paths.folder("data") / "diagnosis.json"
        return json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}

    # ---------- research (v1.25) ----------

    async def cmd_research_list(self, args: dict, origin: str) -> list:
        """the saved research reports, newest first"""
        return await asyncio.get_running_loop().run_in_executor(None, research.reports)

    async def cmd_research_get(self, args: dict, origin: str) -> str:
        """one research report's text: name"""
        return await asyncio.get_running_loop().run_in_executor(None, research.report, str(args.get("name", "")))

    async def cmd_browser(self, args: dict, origin: str) -> dict:
        """the Screen & browser page: profiles, Jarvis's tabs, recipes, the last benchmark, the share trace"""
        return await asyncio.get_running_loop().run_in_executor(None, browser_service.page_status)

    async def cmd_browser_look(self, args: dict, origin: str) -> dict:
        """an annotated screenshot of the tab Jarvis is driving (stays on this computer)"""
        return await asyncio.get_running_loop().run_in_executor(None, browser_service.look_now)

def own_memory_kb(root: int | None = None) -> int:
    """Memory of process `root` (default: this daemon) and all its descendants, in kB, from /proc.

    Uses PSS (each shared library page split between the processes that share it), so the daemon and
    the overlay are not both charged for the same Qt or Python pages; falls back to RSS when a
    process's smaps_rollup can't be read. A process that ends while being read is skipped.
    F430 (12-12): a Mac has no /proc ("No such file or directory"); there one `ps` gives every parent and RSS
    (a Mac shows no PSS, so shared pages count in each process).
    """
    root = os.getpid() if root is None else root
    if platform.system() == "macos":
        return _mac_memory_kb(root)
    # 1. who started whom: one pass over /proc/<pid>/stat (field 4 is the parent pid)
    children: dict[int, list[int]] = {}
    for entry in os.scandir("/proc"):
        if not entry.name.isdigit():
            continue
        try:
            with open(f"/proc/{entry.name}/stat") as f:
                # the name (field 2) is in brackets and may hold spaces: split after the last ")"
                parent = int(f.read().rsplit(")", 1)[1].split()[1])
        except (OSError, IndexError, ValueError):
            continue
        children.setdefault(parent, []).append(int(entry.name))
    # 2. walk the tree from root and add up each process's memory
    total, todo = 0, [root]
    while todo:
        pid = todo.pop()
        todo.extend(children.get(pid, []))
        total += _process_kb(pid)
    return total


def _mac_memory_kb(root: int) -> int:
    """own_memory_kb on a Mac: the RSS of `root` and everything it started, from one ps."""
    rows = macos_system.processes()
    children: dict[int, list[int]] = {}
    for row in rows:
        children.setdefault(row["ppid"], []).append(row["pid"])
    rss = {row["pid"]: row["rss"] for row in rows}
    total, todo = 0, [root]
    while todo:
        pid = todo.pop()
        todo.extend(children.get(pid, []))
        total += rss.get(pid, 0)
    return total


def _process_kb(pid: int) -> int:
    """One process's memory in kB: PSS if the kernel shows it, else RSS, else 0 (it has ended)."""
    for file, field in ((f"/proc/{pid}/smaps_rollup", "Pss:"), (f"/proc/{pid}/status", "VmRSS:")):
        try:
            with open(file) as f:
                for line in f:
                    if line.startswith(field):
                        return int(line.split()[1])
        except (OSError, ValueError):
            continue
    return 0


def _text(args: dict, command: str) -> str:
    """The non-empty `text` argument, or a clear error."""
    text = str(args.get("text", "")).strip()
    if not text:
        raise ValueError(f"{command} needs text")
    return text
