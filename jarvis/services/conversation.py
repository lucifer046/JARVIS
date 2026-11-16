"""The conversation: one turn at a time — listen, decide, act (through the safety gate), speak.

A turn starts from your voice (Super+Z), typed text (ctl ask, web chat) or a direct action
(ctl do). The brain orchestrator decides who answers; anything that changes something goes through
the ONE safety gate (jarvis/actions/gate.py), which may ask you first. Questions are answered by a
spoken "yes"/"no", the overlay buttons, the web page or `ctl yes` — all the same path (safety.md §3).

This file also owns Jarvis's ears and voice (the Listener, the Speaker, the loaded voice model),
so main.py only has to start and stop the parts. Learning from you ("why?", "that was wrong", the
learned fast path, corrections) is in services/learning.py; dictation in services/dictation.py;
how words become sound (captions, streaming, the voice model) in services/speaking.py.
"""

import asyncio
import contextlib
import time
from collections import deque
from dataclasses import asdict

from jarvis.actions import builtin, desktop, registry, screen, system  # noqa: F401  (importing registers them)
from jarvis.actions.gate import Gate, Outcome
from jarvis.actions.registry import Action
from jarvis.audio import devices, voiceprint
from jarvis.audio.output import Speaker
from jarvis.brain import orchestrator
from jarvis.core import config, log
from jarvis.core.events import Bus, VoiceState
from jarvis.hands import hyprland, media, timers
from jarvis.hands import tools as hand_tools
from jarvis.services import brain_turn, controls, dictation, history, learning, speaking, whatsapp, whatsapp_reply
from jarvis.services.handsfree import HandsFree
from jarvis.stt.listen import Listener

logger = log.get("conversation")
VOICE_KEYS = ("voice.name", "voice.steps", "voice.speed")


class Conversation:
    """Turns, speech, and the safety gate, wired to the event bus and the voice state."""

    def __init__(self, bus: Bus, state: VoiceState):
        """Create the gate and the listener. Nothing is opened until start()."""
        self.bus, self.state = bus, state
        self.gate = Gate(self._gate_event)
        self.listener = Listener(on_partial=self._partial)
        self.speaker: Speaker | None = None
        self.speech = None  # jarvis.tts.streamer.Speech, once the voice model has loaded
        self.voice_loading: asyncio.Task | None = None
        self.warming: asyncio.Task | None = None  # Claude starting at key-down (kept so it isn't dropped)
        self.tasks: list[asyncio.Task] = []
        self.turn: asyncio.Task | None = None
        self.muted = False  # "text only": replies are shown, not spoken
        self.standby = False  # "go to sleep": answers when asked, never speaks on its own (timers only notify)
        self.on_quit = None  # main.py sets this to the daemon's one shutdown path ("shut yourself down")
        self.last_reply = ""  # for "say that again"
        self.loop: asyncio.AbstractEventLoop | None = None
        self.current: dict | None = None  # the turn being timed (see mark() / _turn())
        self.last_heard = ""  # what the last voice turn heard, for "no, I said …"
        self.dictating = False  # "start dictation": voice turns are typed, not obeyed (services/dictation.py)
        self.dictation_start = True  # the next dictated word starts a sentence (gets a capital)
        self.history: deque = deque(history.load_turns(), maxlen=history.HISTORY_SIZE)
        self.said: deque = deque(maxlen=8)  # (when, text) of recent replies: hands-free's echo ledger
        self.handsfree = HandsFree(self)
        self.whatsapp = None  # the WhatsApp extension's link (whatsapp/channel.py), set by the daemon (main.py)
        builtin.SETTING_HOOKS[:] = [self._setting_changed]  # one conversation per daemon
        timers.ON_DUE[:] = [self._timer_due]

    # ---------- start / stop ----------

    def start(self) -> None:
        """Open the sound output and load the voice in the background; start the small timers."""
        self.loop = asyncio.get_running_loop()
        if config.get("voice.enabled"):
            try:  # like the web UI, a missing sound card never stops Jarvis
                self.speaker = Speaker()
                self.speaker.start()
                self.voice_loading = asyncio.create_task(speaking.load_voice(self))
            except Exception as error:
                logger.error("audio output did not start: %s", error)
                self.speaker = None
        self.tasks = [asyncio.create_task(speaking.publish_levels(self)), asyncio.create_task(self._housekeeping()),
                      asyncio.create_task(whatsapp.periodic_checks(self))]  # WhatsApp checks by themselves (if on)
        self.loop.run_in_executor(None, apply_share_setting)  # the companion's share rule matches your setting
        if config.get("voice.enabled"):  # real sound devices (tests run without): follow changes and sleep (D57)
            self.loop.run_in_executor(None, devices.cleanup)  # an echo canceller left by a crash goes away
            self.tasks += [asyncio.create_task(devices.watch_devices(self.handsfree.device_changed)),
                           asyncio.create_task(devices.watch_sleep(self.handsfree.sleeping, self.handsfree.woke))]
        timers.start()  # saved timers and reminders resume (late ones fire now)

    async def close(self) -> None:
        """Stop the turn, the mic, the voice and the timers (daemon shutdown)."""
        await self.cancel("daemon")
        await self.handsfree.stop("daemon")  # your audio devices go back before Jarvis exits
        await orchestrator.close()
        timers.stop()
        await self.listener.cancel()
        if self.speech:
            self.speech.close()
        if self.speaker:
            self.speaker.close()
        for task in [*self.tasks, self.voice_loading]:
            if task:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task

    def info(self) -> dict:
        """What the UIs show next to the state: muted, safety level, open questions."""
        return {"muted": self.muted, "standby": self.standby, "dictating": self.dictating,
                "hands_free": self.handsfree.on, "hands_free_output": self.handsfree.output,
                "voice_enrolled": voiceprint.enrolled(),
                "safety_level": config.get("safety.level"),
                "questions": self.gate.questions(), "user_name": config.user_name(), "voice": config.get("voice.name")}

    # ---------- turns ----------

    def begin(self, work, origin: str = "cli", kind: str = "turn") -> None:
        """Run `work` (a coroutine) as the current turn, timed from now (for the Timeline page)."""
        self.current = {"id": f"{int(time.time() * 1000)}", "at": round(time.time(), 3), "origin": origin,
                        "kind": kind, "start": time.perf_counter(), "marks": {}}
        self.turn = asyncio.create_task(self._turn(work, self.current))

    def mark(self, name: str, **facts) -> None:
        """Note when a stage of the current turn happened (ms since it began) and any facts about it."""
        if self.current is not None:
            self.current["marks"].setdefault(name, round((time.perf_counter() - self.current["start"]) * 1000, 1))
            self.current.update(facts)

    async def _turn(self, work, record: dict) -> None:
        """Wrapper for every turn: always clears the turn state, then records how the turn went."""
        status = "done"
        try:
            await work
        except asyncio.CancelledError:
            status = "cancelled"
            raise
        finally:
            self.state.update(turn=None)
            self._record(record, status)
            self.handsfree.turn_finished(record, status)  # may open the follow-up window (v1.17)

    async def cancel(self, origin: str) -> str:
        """Stop the running turn (and its speech, and Claude's answer) now. A background WhatsApp check keeps
        going (a new request replaces the turn, not the check); only an explicit stop ends it (stop_all)."""
        await orchestrator.interrupt()  # first, while the turn still holds Claude's request
        if self.turn and not self.turn.done():
            self.turn.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.turn
            self.bus.publish("cancelled", origin=origin)
            return "cancelled"
        return "nothing to cancel"

    async def stop_all(self, origin: str) -> str:
        """An explicit stop ("cancel", "stop everything", the Stop buttons): the turn AND a WhatsApp check."""
        stopped = await whatsapp.stop()
        whatsapp_reply.end()  # and the reply loop: nothing more is asked
        if stopped:
            self.bus.publish("log", level="info", text="WhatsApp check stopped")
        said = await self.cancel(origin)
        return "cancelled" if stopped else said

    async def talk(self, action: str, origin: str, source=None) -> str:
        """Push-to-talk: start (key down) opens the mic and interrupts Jarvis; stop (key up) runs the turn.

        source: hands-free's Tap for a wake-word command. While hands-free is on, Super+Z also reads
        its always-open mic (one mic, no second stream).
        """
        opening = not self.listener.listening if action == "toggle" else action == "start"
        if opening:
            if self.listener.listening:
                return "already listening"
            await self.cancel(origin)  # barge-in: pressing talk while Jarvis speaks stops it
            self.warming = asyncio.create_task(orchestrator.warm())  # D47: Claude starts while you talk
            if source is None and self.handsfree.on:
                source = self.handsfree.open_tap(ends_itself=False)  # the key ends it, not silence
            await self.listener.start(source)
            self.state.update(mic_open=True)
            if self.speech:
                asyncio.create_task(self.speech.earcon("listen"))
            return "listening"
        if not self.listener.listening:
            return "was not listening"
        from_wake = self.handsfree.command_open()  # a wake-word / follow-up command (not Super+Z)
        self.begin(self._voice_turn(origin, from_wake), origin, "voice")
        self.handsfree.close_tap()  # the listener has what it needs; the mic goes back to the wake word
        return "stopped listening"

    async def _voice_turn(self, origin: str, from_wake: bool = False) -> None:
        """Key released (or the command ended): what did you say? Then answer it.

        from_wake: the command came from the wake word or the follow-up window, so the speaker check
        runs (v1.17): a voice that isn't yours is answered as "guest" and can't change anything.
        """
        self.state.update(mic_open=False, turn="thinking")
        heard = await self.listener.stop()
        self.last_heard = heard.text or self.last_heard
        self.mark("heard", engine=heard.engine, confidence=heard.confidence, repaired=heard.repaired,
                  audio_s=heard.audio_s, stt=heard.timings)
        self.bus.publish("heard", origin=origin, **asdict(heard))
        if heard.mic.get("verdict", "ok") not in ("ok", "no audio"):
            self.bus.publish("log", level="warning", text=f"microphone: {heard.mic['verdict']}")
        if not heard.text:
            await self.speak("Sorry, I didn't catch that.")
            return
        if self.handsfree.on and self.handsfree.is_echo(heard.text):  # Jarvis heard its own words
            self.bus.publish("log", level="info", text="ignored my own voice (echo)")
            self.mark("decided", text=heard.text, tier="echo", action="")
            return
        if from_wake:
            origin = await self.handsfree.check_speaker(bytes(self.listener.audio))
        await self.respond(heard.text, origin if origin == "guest" else "voice", unsure=heard.unsure)

    async def typed(self, text: str, origin: str) -> None:
        """A typed request (ctl ask, web chat): answered exactly like a spoken one."""
        self.state.update(mic_open=False, turn="thinking")
        await self.respond(text, origin)

    async def respond(self, text: str, origin: str, unsure: bool = False) -> None:
        """Answer a request: the orchestrator decides who handles it; control words are done here."""
        # the WhatsApp reply loop is waiting for your answer (or you said "reply to them"): it takes the words
        if await whatsapp_reply.handle(self, text, origin, unsure):
            self.mark("decided", text=text, tier="whatsapp", action="reply")
            return
        if self.dictating and origin == "voice":  # dictation: typed where the cursor is, not obeyed
            await dictation.dictate(self, text, origin)
            return
        decision = orchestrator.decide(text)
        if decision.tier in ("agent", "placeholder"):  # no rule knew it: the local classifier (T1a) may
            decision = await orchestrator.classify(decision)
        self.mark("decided", text=text, tier=decision.tier, action=decision.action, speculative=decision.speculative)
        self.bus.publish("turn", origin=origin, text=text, tier=decision.tier, action=decision.action)
        logger.info("turn from %s: %r -> %s %s", origin, text, decision.tier, decision.action)
        if decision.tier == "control":  # harmless, so they act even when the hearing was unsure
            await self.control(decision.action, origin, decision.arg)
        elif decision.tier == "rule" and decision.action == "say":  # a fixed reply ("me or the computer?")
            await self.speak(decision.args["text"])
        elif decision.tier in ("rule", "learned") and (not unsure or registry.get(decision.action).risk == "read"):
            await self.act(Action(decision.action, decision.args, origin))  # the gate decides; questions are harmless
        elif decision.tier == "classifier" and (not unsure or all(
                registry.get(a.kind).risk == "read" for a in decision.actions)):
            for action in decision.actions:  # one by one, each through the gate (Kayra: never concurrently)
                await self.act(action)
        elif unsure:  # layer L5: low confidence -> ask instead of acting
            await self.speak(f"Did you say: {text}?")
        elif decision.tier == "agent":  # T2/T3: a model brain answers; its tool calls come back through the gate
            await brain_turn.think(self, text, origin, hard=decision.action == "sonnet")
        else:  # no model brain can answer: say why, plainly
            await self.speak(f"I can't answer that right now: {orchestrator.unavailable(decision.action == 'sonnet')}.")

    async def run_tool(self, name: str, given: dict) -> tuple[str, bool]:
        """A tool call from Claude (via the brain's MCP server): through the gate. (text, is_error)."""
        return await brain_turn.run_tool(self, name, given)

    async def control(self, action: str, origin: str, arg: str = "") -> None:
        """Carry out a control word (T0): see services/controls.py."""
        await controls.run(self, action, origin, arg)

    # ---------- actions, questions, safety level ----------

    async def act(self, action: Action) -> Outcome:
        """Send one action through the gate and tell the user how it went."""
        outcome = await self.gate.submit(action)
        learning.acted(self, action, outcome)
        await self.report(outcome)
        return outcome

    async def answer(self, yes: bool, origin: str, token: str | None = None) -> list[Outcome]:
        """Your yes/no to the newest (or a specific) question; runs or drops what was asked."""
        asked = self.gate.pending.get(token) if token else self.gate.latest()
        whatsapp_reply.answering(asked.token if asked else "")  # a second yes meanwhile is not a new reply
        if yes and origin == "voice" and (why := self.handsfree.spoken_yes_refused(asked)):
            await self.speak(why)  # D63: media is playing; the question stays open for the key or a button
            return [Outcome("denied", why)]
        outcomes = await self.gate.answer(token, yes, origin)
        if asked and yes:
            for action, outcome in zip(asked.actions, outcomes, strict=False):
                learning.acted(self, action, outcome)
        if asked:  # Claude may have asked it: tell it how it ended (your answer never passes through it)
            orchestrator.note(f"The user said {'yes' if yes else 'no'} to \"{asked.question}\"; result: "
                              + "; ".join(o.message for o in outcomes))
        for outcome in outcomes:
            await self.report(outcome)
        if asked:  # the WhatsApp reply loop's read-back: it goes on, whether you spoke or pressed a button
            await whatsapp_reply.after_answer(self, asked.token, yes, outcomes, origin)
        return outcomes

    async def report(self, outcome: Outcome) -> None:
        """Say how an action ended: a question, done, or failed/refused (with an earcon)."""
        if not outcome.message:  # nothing to say (e.g. a yes whose answer was already spoken)
            return
        if outcome.status == "asked":
            if self.speech:
                await self.speech.earcon("question")
            await self.speak(f"{outcome.message} Say yes or no.")
        elif outcome.status == "done":
            if outcome.message == "Done." and self.speech and not self.muted:
                await self.speech.earcon("done")  # tts.md §8b: a sound instead of a spoken "Done."
            else:
                await self.speak(outcome.message)
        else:
            if self.speech:
                await self.speech.earcon("fail")
            await self.speak(outcome.message)

    async def set_level(self, level: str, origin: str) -> str:
        """Change the safety level. Only you can (no action/tool does this); lowering to 'free' asks first."""
        async def apply() -> str:
            """Write the level and tell every UI."""
            config.set_value("safety.level", level)
            self.bus.publish("setting", key="safety.level", value=level, origin=origin)
            logger.info("safety level set to %s by %s", level, origin)
            return f"Safety level is now {level}."

        if level == "free" and config.get("safety.level") != "free":
            await self.report(self.gate.ask([Action("jarvis.safety_level", {"level": "free"}, origin)],
                                            "Switch to free mode, with the fewest questions?", origin,
                                            "lowering the safety level", on_yes=apply))
            return "asked"
        message = await apply()
        await self.speak(message)
        return message

    def _partial(self, text: str) -> None:
        """A live partial transcript: show it, and let the classifier start guessing early (D50)."""
        self.bus.publish("partial", text=text)
        orchestrator.speculate(text)

    def _gate_event(self, event: str, **data) -> None:
        """Pass gate events to the UIs and keep the 'confirm' state in step with open questions."""
        self.bus.publish(event, **data)
        if event in ("confirm", "confirm_done"):
            latest = self.gate.latest()
            self.state.update(confirm=latest.question if latest else None)

    def status(self) -> str:
        """'Safety level task. Voice M1, text only, standby.' — how Jarvis is set right now."""
        extras = [f"Voice {config.get('voice.name')}"] + ["text only"] * self.muted + ["standby"] * self.standby
        return f"Safety level {config.get('safety.level')}. {', '.join(extras)}."

    async def _quit(self) -> str:
        """Yes to "shut yourself down": say goodbye, then the daemon's normal shutdown."""
        if self.on_quit:
            asyncio.get_running_loop().call_later(1.5, self.on_quit)  # time to say it before stopping
        return "Goodbye. Run python run.py to start me again."

    async def may_speak_unprompted(self) -> str:
        """'' if Jarvis may speak now without being asked, else why not (automation-catalog N).

        Not in standby, not while another app records the mic (a call), and never over a turn:
        a turn in progress is waited for (up to a minute).
        """
        if self.standby:
            return "standby"
        if await asyncio.get_running_loop().run_in_executor(None, media.mic_in_use):
            return "in a call"
        for _ in range(120):
            if not (self.turn and not self.turn.done()) and not self.listener.listening:
                return ""
            await asyncio.sleep(0.5)
        return "busy"

    def _timer_due(self, timer: timers.Timer) -> None:
        """Called (from the timer's thread) when a timer or reminder is due: chime, then say it.

        The notification is already on screen (hands/timers.py); speaking is skipped in standby
        or during a call, so a reminder never talks over your meeting.
        """
        async def announce() -> None:
            """The question earcon gets attention; then the words (also shown as a caption)."""
            why_not = await self.may_speak_unprompted()
            if why_not:
                self.bus.publish("log", level="info", text=f"timer shown, not spoken ({why_not})")
                return
            if self.speech:
                await self.speech.earcon("question")
            await self.speak(timer.words())

        self.bus.publish("timer", id=timer.id, text=timer.text, late=timer.late)
        if self.loop:
            self.loop.call_soon_threadsafe(lambda: asyncio.ensure_future(announce()))

    def _setting_changed(self, key: str, value) -> None:
        """Called (from a worker thread) when an action or its undo changed a setting: apply it live."""
        if self.loop:
            self.loop.call_soon_threadsafe(self.apply_setting, key, value)

    def apply_setting(self, key: str, value) -> None:
        """Make a changed setting take effect (the voice now; brain settings on the next request) and tell the UIs."""
        if self.speech and key in VOICE_KEYS:
            self.speech.voice.configure(**{key.split(".")[1]: value})
            asyncio.get_running_loop().run_in_executor(self.speech.worker, self.speech.voice.prewarm)
        if key.startswith("brain."):
            orchestrator.settings_changed()  # the next request starts Claude with the new model / manner
        if key == "companion.show_in_shares":
            self.loop.run_in_executor(None, apply_share_setting)  # Hyprland's rule, now (not only at next login)
        self.bus.publish("setting", key=key, value=value)

    # ---------- turn history ----------

    def _record(self, record: dict, status: str) -> None:
        """A finished turn: let it teach the fast path, keep its summary (Timeline, turns.jsonl), tell the UIs."""
        try:
            learning.after_turn(self, record, status)
        except Exception as error:  # learning must never break a turn (e.g. a locked learning.db)
            logger.warning("learning after a turn failed: %s", error)
        summary = history.summarise(record, status)
        if summary:
            self.history.append(summary)
            history.append_jsonl("turns.jsonl", summary)
            self.bus.publish("turn_done", **summary)

    # ---------- speaking ----------

    async def speak(self, text: str) -> None:
        """Say text out loud (or only show it, if muted). Captions and 'speaking' follow each clause.

        Inside a turn, the turn clears the 'speaking' state when it ends. Outside one (an answer from
        the web page's Yes/No, `ctl undo` …) nothing else would, so speak() clears it itself.
        """
        if asyncio.current_task() is not self.turn:
            try:
                await speaking.say(self, text)
            finally:
                self.state.update(turn=None)
            return
        await speaking.say(self, text)

    async def _housekeeping(self) -> None:
        """Once a minute: unload the idle local speech model (D43) and expire old questions."""
        while True:
            await asyncio.sleep(60)
            self.listener.local.unload_if_idle()
            await orchestrator.housekeeping()  # an idle Claude process exits (D47)
            if not self.gate.latest():
                self.state.update(confirm=None)


def apply_share_setting() -> None:
    """Make Hyprland's no-screen-share rule follow companion.show_in_shares (without Hyprland: nothing to do)."""
    try:
        hyprland.show_in_shares(bool(config.get("companion.show_in_shares")))
    except (hand_tools.Unavailable, RuntimeError) as error:
        logger.info("share setting not applied: %s", error)


def known_actions() -> list[dict]:
    """Every registered action, for UIs and `ctl actions`: kind, title, risk, arguments, undo."""
    return [{"kind": s.kind, "title": s.title, "risk": s.risk, "args": s.args, "can_undo": s.undo is not None}
            for s in registry.specs()]
