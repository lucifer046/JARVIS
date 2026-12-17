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

from jarvis.actions import (  # noqa: F401  (importing registers them)
    agent_jobs,
    agents,
    browser,
    browser_agent,
    browser_recipes,
    builtin,
    desktop,
    diagnose,
    file_edit,
    files,
    inbox,
    local_model,
    memory,
    music,
    notes,
    registry,
    research,
    routines,
    screen,
    share,
    study,
    sysadmin,
    system,
    web_skills,
)
from jarvis.actions.gate import Gate, Outcome
from jarvis.actions.registry import Action
from jarvis.audio import devices, voiceprint
from jarvis.audio.network import Outputs
from jarvis.audio.output import Speaker
from jarvis.brain import orchestrator
from jarvis.browser import obu
from jarvis.core import config, log
from jarvis.core.events import Bus, VoiceState
from jarvis.hands import desktop as hands_desktop  # the desktop layer (actions.desktop above is its actions)
from jarvis.hands import timers
from jarvis.hands.system import no_lock_until
from jarvis.services import (
    brain_turn,
    coding,
    controls,
    delivery,
    dictation,
    history,
    learning,
    screen_agent,
    screen_peek,
    speaking,
    whatsapp,
    whatsapp_due,
    whatsapp_readback,
    whatsapp_reply,
)
from jarvis.services.gesture import host as gesture_host
from jarvis.services.handsfree import HandsFree
from jarvis.stt.listen import UNHEARD_SAY, Listener

logger = log.get("conversation")
VOICE_KEYS = ("voice.name", "voice.steps", "voice.speed")


class Conversation:
    """Turns, speech, and the safety gate, wired to the event bus and the voice state."""

    def __init__(self, bus: Bus, state: VoiceState):
        """Create the gate and the listener. Nothing is opened until start()."""
        self.bus, self.state = bus, state
        self.gate = Gate(self._gate_event)
        self.listener = Listener(on_partial=self._partial)
        # F1 / F84: the cloud expects your WhatsApp group names, Chrome profile names and Gmail folders
        self.listener.extra_terms = lambda: (delivery.lately_terms()  # F258: "port" after a port alert
                                             + whatsapp.group_keyterms() + browser.spoken_terms())
        self.listener.is_answer = self._is_answer  # F50: a plain yes/no to an open question is used at once
        self.listener.is_command = lambda text: orchestrator.decide(text).tier in ("control", "rule")  # F102
        self.gate.on_slow = self._slow  # F49: a long action says it is still working
        # F147: whose turn is running (a phone's brain actions are the phone's: no "free", risky ones need its finger)
        self.gate.turn_origin = lambda: (self.current or {}).get("origin", "") \
            if self.turn and not self.turn.done() else ""
        self.speaker: Speaker | None = None
        self.outputs = Outputs(None)  # v1.28: the voice plays on the PC, a phone or both (speaking.load_voice)
        self.speech = None  # jarvis.tts.streamer.Speech, once the voice model has loaded
        self.voice_loading: asyncio.Task | None = None
        self.warming: asyncio.Task | None = None  # Claude starting at key-down (kept so it isn't dropped)
        self.tasks: list[asyncio.Task] = []
        self.turn: asyncio.Task | None = None
        self.muted = False  # "text only": replies are shown, not spoken
        self.standby = False  # "go to sleep": answers when asked, never speaks on its own (timers only notify)
        self.on_quit = None  # main.py sets this to the daemon's one shutdown path ("shut yourself down")
        self.last_reply = ""  # for "say that again"
        self.brain_said = (0.0, "")  # (when, text) of the brain's latest words, even a cut-off reply (controls.py)
        self.unsure_heard = (0.0, "")  # F143: (when, words) Jarvis asked "Did you say …?" about; a yes runs them
        self.cut_off = (0.0, "", "")  # F154: (when, words, origin) of a request that ended on "and" (controls.py)
        self.loop: asyncio.AbstractEventLoop | None = None
        self.current: dict | None = None  # the turn being timed (see mark() / _turn())
        self.last_heard = ""  # what the last voice turn heard, for "no, I said …"
        self.reasked = ""  # F11: the question already re-asked once after an unclear answer (its token)
        self.dictating = False  # "start dictation": voice turns are typed, not obeyed (services/dictation.py)
        self.dictation_start = True  # the next dictated word starts a sentence (gets a capital)
        self.history: deque = deque(history.load_turns(), maxlen=history.HISTORY_SIZE)
        self.said: deque = deque(maxlen=8)  # (when, text) of recent replies: hands-free's echo ledger
        self.later: dict[str, list] = {}  # F34: question token -> the request's steps that run after its yes
        self.countdown_stop = asyncio.Event()  # D128: set by "stop" or a key press during a countdown
        # D128 (services/controls.py); quiet = F103's short "Okay, sir."
        self.gate.countdown = lambda words, quiet=False, shown=False: controls.countdown(self, words, quiet, shown)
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
                self.speaker = Speaker(speaking.voice_rate())  # the voice's own rate: nothing is resampled (D237)
                self.speaker.start()
                self.voice_loading = asyncio.create_task(speaking.load_voice(self))
            except Exception as error:
                logger.error("audio output did not start: %s", error)
                self.speaker = None
        # WhatsApp checks by themselves (if on), auto groups watched as messages arrive (D131), a read-back (D299)
        jobs = (speaking.publish_levels(self), self._housekeeping(), whatsapp_due.periodic_checks(self),
                whatsapp_due.realtime_checks(self), whatsapp_readback.read_back_loop(self))
        self.tasks = [asyncio.create_task(job) for job in jobs]
        self.loop.run_in_executor(None, hands_desktop.apply_share_setting)  # the share rule follows your setting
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
                "camera": gesture_host.camera_on(),  # v1.27: the camera indicator
                "hands_free": self.handsfree.on, "hands_free_output": self.handsfree.output,
                "voice_enrolled": voiceprint.enrolled(),
                "safety_level": config.get("safety.level"), "assistant_name": config.assistant_name(),  # v1.42
                "questions": self.gate.questions(), "user_name": config.user_name(), "voice": config.get("voice.name"),
                "no_lock": no_lock_until()}  # D188: when No-lock mode ends (0 = off), for the phone's tile

    # ---------- turns ----------

    def begin(self, work, origin: str = "cli", kind: str = "turn") -> None:
        """Run `work` (a coroutine) as the current turn, timed from now (for the Timeline page)."""
        asked = self.gate.latest()  # F12: a question open when the turn began (its answer may arrive meanwhile)
        self.current = {"id": f"{int(time.time() * 1000)}", "at": round(time.time(), 3), "origin": origin,
                        "kind": kind, "start": time.perf_counter(), "marks": {},
                        "question": asked.token if asked else ""}
        self.turn = asyncio.create_task(self._turn(work, self.current))

    def mishap(self, kind: str) -> None:
        """Tell the desktop character something went wrong, so it crashes its head on its keyboard (D111).
        kind: "unheard" (nothing understood), "refused" (the safety gate or Jarvis said no),
        "failed" (an action or a brain failed). Display only: nothing else depends on it."""
        # F25: the owner saw "it crashed"; every crash animation is now in the log with the request it belongs to
        logger.info("mishap (the character crashes its head): %s, turn %r", kind, (self.current or {}).get("text", ""))
        self.bus.publish("mishap", kind=kind)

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
            # F33 (11-20 22:52-22:58): five turns that had asked their question or done their action were saved
            # "cancelled" because the owner's next words ("yes", a correction) cut off the speech. Only the speech
            # was cut: the turn did its job, so it counts as done
            done = any(a.get("status") in ("asked", "done") for a in record.get("actions") or [])
            status = "done" if done else "cancelled"
            record["interrupted"] = True
            raise
        finally:
            if status == "done" and record.get("step_failed"):  # F19: a step failed, so the request did not succeed
                status = "failed"
            self.state.update(turn=None)
            self._record(record, status)
            self.handsfree.turn_finished(record, status)  # may open the follow-up window (v1.17)
            if obu.USED:
                # Chrome was driven (by any action, a rule, a failed step or a tab search, F93): end Open Browser
                # Use's turn, so its "started debugging" bar and drawn cursor don't stay on screen (owner's report
                # 11-21); in the background, never delaying the next turn
                asyncio.get_running_loop().run_in_executor(None, obu.end_turns)

    async def cancel(self, origin: str) -> str:
        """Stop the running turn (and its speech, and Claude's answer) now. A background WhatsApp check keeps
        going (a new request replaces the turn, not the check); only an explicit stop ends it (stop_all)."""
        self.countdown_stop.set()  # D128: a countdown running now never goes ahead (it may be outside the turn)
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

    async def stop_everything(self, origin: str) -> str:
        """D130, Super+A (and "stop everything"): stop whatever Jarvis is doing, at once (controls.stop_everything)."""
        return await controls.stop_everything(self, origin)

    async def talk(self, action: str, origin: str, source=None) -> str:
        """Push-to-talk: start (key down) opens the mic and interrupts Jarvis; stop (key up) runs the turn.
        source: hands-free's Tap for a wake-word command (while hands-free is on, Super+Z reads its always-open mic).
        A phone (origin "remote:<id>", v1.28) brings its own Tap; its turn keeps the phone's origin for the gate."""
        phone = origin.startswith("remote:")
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
            controls.limit_listening(self, origin, phone)  # F392: a Mac's mic never stays open for minutes
            if self.speech:
                asyncio.create_task(self.speech.earcon("listen"))
            return "listening"
        if not self.listener.listening:
            return "was not listening"
        controls.unlimit_listening(self)
        from_wake = not phone and self.handsfree.command_open()  # a wake-word / follow-up command (not Super+Z)
        # F24: the turn is saved as "voice" (what you used), not the origin of the key press ("cli" from ctl)
        self.begin(self._voice_turn(origin, from_wake), origin if phone else "voice", "voice")
        if not phone:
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
            if from_wake:  # F15: a wake word or follow-up with nothing after it ends quietly (no apology each time)
                if self.speech:
                    await self.speech.earcon("stop")
                return
            self.mishap("unheard")
            # F215: no internet = both speech engines failed; "didn't catch that" made the owner repeat 7 times.
            # F330: every other known cause is said too, with what to do, instead of the same apology
            await self.speak(UNHEARD_SAY.get(heard.reason or ("no internet" if heard.offline else ""),
                                             "Sorry, I didn't catch that."))
            return
        # Jarvis heard its own words: hands-free's echo ledger, and (F23) push-to-talk while it spoke on speakers
        # F170: never for a phone: its mic is not the PC's, and "yes, and with a screenshot" was dropped as echo
        echo = self.handsfree.on and not origin.startswith("remote:") and self.handsfree.is_echo(heard.text)
        left = "" if echo else self.handsfree.without_echo(heard.text)
        if not left:
            self.bus.publish("log", level="info", text="ignored my own voice (echo)")
            self.mark("decided", text=heard.text, tier="echo", action="")
            return
        if left != heard.text:  # it began with Jarvis's words: only the owner's part is the request
            logger.info("dropped my own words at the start: %r -> %r", heard.text, left)
            heard.text = left
        if from_wake:
            origin = await self.handsfree.check_speaker(bytes(self.listener.audio))
        keep = origin == "guest" or origin.startswith("remote:")  # a guest or a phone keeps its origin (v1.28)
        await self.respond(heard.text, origin if keep else "voice", unsure=heard.unsure,
                           confidence=heard.confidence)

    async def typed(self, text: str, origin: str) -> None:
        """A typed request (ctl ask, web chat): answered exactly like a spoken one."""
        self.state.update(mic_open=False, turn="thinking")
        await self.respond(text, origin)

    async def respond(self, text: str, origin: str, unsure: bool = False,
                      confidence: float | None = None) -> None:
        """Answer a request: the orchestrator decides who handles it; control words are done here.
        confidence: the cloud's word confidence (F43: unsure free words are read back first, controls.py)."""
        # the WhatsApp reply loop is waiting for your answer (or you said "reply to them"): it takes the words
        if await whatsapp_reply.handle(self, text, origin, unsure):
            self.mark("decided", text=text, tier="whatsapp", action="reply")
            return
        if await coding.handle(self, text, origin, unsure):  # v1.34 talk mode: the words go to a coding agent
            return
        if self.dictating and origin == "voice":  # dictation: typed where the cursor is, not obeyed
            await dictation.dictate(self, text, origin)
            return
        if (text := await controls.join_cut_off(self, text, origin)) is None:  # F154: "close chrome and" + …
            return
        decision = orchestrator.decide(text)
        if origin in ("voice", "guest") and decision.tier in ("agent", "placeholder") \
                and await self._unclear_words(text):
            return
        if not (decision.tier == "control" and decision.action in ("yes", "no", "yes_all", "no_all")):
            self.unsure_heard = (0.0, "")  # F143: anything else said meanwhile drops the "Did you say …?"
        self.mark("decided", text=text, tier=decision.tier, action=decision.action)
        self.bus.publish("turn", origin=origin, text=text, tier=decision.tier, action=decision.action)
        logger.info("turn from %s: %r -> %s %s", origin, text, decision.tier, decision.action)
        if decision.tier == "control":  # harmless, so they act even when the hearing was unsure
            await self.control(decision.action, origin, decision.arg)
        elif decision.tier == "rule" and decision.action == "say":  # a fixed reply ("me or the computer?")
            await self.speak(decision.args["text"])
        elif decision.tier in ("rule", "learned") and not unsure and confidence is not None \
                and confidence < controls.CHECK_WORDS_BELOW and (words := controls.free_words(decision)):
            await controls.check_words(self, decision, words, origin)  # F43: "I heard X, is that right?" first
        elif decision.tier == "rule" and decision.actions and (not unsure or all(
                registry.get(a.kind).risk == "read" for a in decision.actions)):
            await self.act_in_order(decision.actions, origin)  # D132: "X aur Y" = the parts in order
        elif decision.tier in ("rule", "learned") and (not unsure or registry.get(decision.action).risk == "read"):
            await self._act_rule(decision, origin)  # the gate decides; questions are harmless
        elif unsure or controls.short_unsure(decision, text, confidence, origin):  # L5 (F143, F458): ask first
            await self.ask_heard(text)
        elif decision.tier == "agent":  # T2/T3: a model brain answers; its tool calls come back through the gate
            await brain_turn.think(self, text, origin, hard=decision.action == "sonnet")
        else:  # no model brain can answer: say why, plainly
            await self.speak(f"I can't answer that right now: {orchestrator.unavailable(decision.action == 'sonnet')}.")

    async def _act_rule(self, decision, origin: str) -> None:
        """One rule's action. "Click X" tries the page's tree, then OCR, then the screen agent (F39, v1.30). A screen
        peek, and on the phone "take a screenshot" (sent, not saved: D177) and "what's on my screen" (sent and
        described, F345), are screen_peek's."""
        if decision.action == "screen.click":
            await self.report(await screen_agent.click(self, decision.args, origin))
            return
        phone = origin.startswith("remote:")
        if decision.action == "screen.peek" or (phone and decision.action in ("screenshot.take", "screen.describe")):
            given = {"screen.peek": decision.args, "screenshot.take": {"send": True}}.get(decision.action, {})
            await self.report(await screen_peek.run(self, given, origin))
            return
        await self.act(Action(decision.action, decision.args, origin))

    async def _unclear_words(self, text: str) -> bool:
        """F11: a few spoken words that no rule knows, which must not become a brain turn. True = handled here.
        A yes/no question is open and the answer is short: it was meant for the question (17:42 "I can be able
        to" went to Claude while a send waited). Re-ask once; after that, say how to answer; never the brain.
        (Its second case, short words heard only by the local engine, went with that engine: D176.)"""
        words = text.split()
        asked = self.gate.latest()
        if asked and len(words) <= 5:  # "I can be able to": 5 words
            self.mark("decided", text=text, tier="control", action="reask")  # F304: the turn keeps its words
            if self.reasked != asked.token:
                self.reasked = asked.token
                await self.speak(f"Sorry, was that a yes or a no? {asked.question}")
            else:
                await self.speak("I'll keep the question open. Say yes or no, or use the buttons.")
            return True
        return False

    async def ask_heard(self, text: str) -> None:
        """Ask "Did you say: …?" about words heard unsurely, and remember them: F143 (11-23 16:49 "open
        anti-gravity ide" was asked about, the owner said "yes", and Jarvis answered "nothing waiting")."""
        self.unsure_heard = (time.monotonic(), text)
        await self.speak(f"Did you say: {text.rstrip('.!? ')}?")  # F458: never "apps.?"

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

    async def act_in_order(self, actions: list[Action], origin: str) -> None:
        """Several actions from one request, one after another through the gate. When one asks a question, the
        rest wait for your yes (F34's queue, run by brain_turn.run_later); a failure stops the rest."""
        for index, action in enumerate(actions):
            outcome = await self.act(Action(action.kind, action.args, origin))
            if outcome.status == "asked":
                self.later[outcome.token] = [(brain_turn.ACTION_STEP, Action(a.kind, a.args, origin))
                                             for a in actions[index + 1:]]
                return
            if outcome.status != "done":
                return

    async def answer(self, yes: bool, origin: str, token: str | None = None, signed: bool = False) -> list[Outcome]:
        """Your yes/no to the newest (or a specific) question; runs or drops what was asked (controls.answer).
        signed: a phone's yes made with your fingerprint (v1.28)."""
        return await controls.answer(self, yes, origin, token, signed)

    async def report(self, outcome: Outcome) -> None:
        """Say how an action ended: a question, done, or failed/refused (speaking.report)."""
        await speaking.report(self, outcome)

    async def set_level(self, level: str, origin: str) -> str:
        """Change the safety level. Only you can (no action/tool does this); lowering to 'free' asks first."""
        async def apply() -> str:
            """Write the level and tell every UI."""
            config.set_value("safety.level", level)
            self.bus.publish("setting", key="safety.level", value=level, origin=origin)
            logger.info("safety level set to %s by %s", level, origin)
            return f"Safety level is now {level}."

        # D175: a fingerprint-signed change from the phone was already approved by the owner's finger: no question
        if level == "free" and config.get("safety.level") != "free" and not origin.startswith("signed:"):
            await self.report(self.gate.ask([Action("jarvis.safety_level", {"level": "free"}, origin)],
                                            "Switch to free mode, with the fewest questions?", origin,
                                            "lowering the safety level", on_yes=apply))
            return "asked"
        message = await apply()
        await self.speak(message)
        return message

    def _partial(self, text: str) -> None:
        """A live partial transcript: show it on the screens while you are still talking."""
        self.bus.publish("partial", text=text)

    def _gate_event(self, event: str, **data) -> None:
        """Pass gate events to the UIs and keep the 'confirm' state in step with open questions."""
        self.bus.publish(event, **data)
        if event in ("confirm", "confirm_done"):
            latest = self.gate.latest()
            self.state.update(confirm=latest.question if latest else None)
            gesture_host.hold(latest is not None)  # v1.27: no hand clicks while a question is open
        if event == "confirm":  # F53: an answer is coming: have the hearing connected before the key goes down
            with contextlib.suppress(RuntimeError):  # no running loop (a test without one): nothing to warm
                asyncio.get_running_loop().create_task(self.listener.prewarm())

    async def _slow(self, words: str) -> None:
        """F49: an action still running after a few seconds: one short line, unless Jarvis is already speaking."""
        if not (self.speaker and self.speaker.busy):
            await speaking.say(self, "Working on it.", progress=True)

    async def progress(self, text: str) -> None:
        """F49: a step of a long action ("Pressing share…"), said only when Jarvis isn't already speaking. In
        hands-free mode it is only shown (bubble, captions): 11-21 11:35 the open mic heard "Clicking eDP-2 screen
        thumbnail" as the owner's words and Claude took a screenshot (F66)."""
        if self.handsfree.on:
            self.bus.publish("caption", who="jarvis", text=text)
            return
        if not (self.speaker and self.speaker.busy):
            await speaking.say(self, text, progress=True)

    def _is_answer(self, text: str) -> bool:
        """F50: is `text` a plain yes or no while a question is open? (Then the second ear isn't waited for.)"""
        if self.gate.latest() is None:
            return False
        decision = orchestrator.decide(text)
        return decision.tier == "control" and decision.action in ("yes", "no", "yes_all", "no_all")

    def status(self) -> str:
        """'Safety level task. Voice M1, text only, standby.' — how Jarvis is set right now."""
        extras = [f"Voice {config.get('voice.name')}"] + ["text only"] * self.muted + ["standby"] * self.standby \
            + ["dry run on"] * self.gate.dry_run
        return f"Safety level {config.get('safety.level')}. {', '.join(extras)}."

    async def _quit(self) -> str:
        """Yes to "shut yourself down": say goodbye, then the daemon's normal shutdown."""
        if self.on_quit:
            asyncio.get_running_loop().call_later(1.5, self.on_quit)  # time to say it before stopping
        return "Goodbye. Run python run.py to start me again."

    async def may_speak_unprompted(self) -> str:
        """'' if Jarvis may speak now without being asked, else why not (automation-catalog N).

        Not in standby, not in a call (F271: a real one, delivery.call_with; not just the mic in use), and never
        over a turn: a turn in progress is waited for (up to a minute).
        """
        if self.standby:
            return "standby"
        if await asyncio.get_running_loop().run_in_executor(None, delivery.call_with):
            return "in a call"
        for _ in range(120):
            if not (self.turn and not self.turn.done()) and not self.listener.listening:
                return ""
            await asyncio.sleep(0.5)
        return "busy"

    def _timer_due(self, timer: timers.Timer) -> None:
        """Called (from the timer's thread) when a timer or reminder is due: chime, then say it.

        The notification is already on screen (hands/timers.py). D198: it goes out through the delivery router
        (shown at once; during a call or a share it is held and said right after, never over your meeting).
        """
        async def announce() -> None:
            """Urgent: a reminder you set yourself cuts through a focus session, never through a call."""
            await delivery.deliver(self, delivery.Item("timer", timer.words(), "urgent"))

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
            asyncio.ensure_future(speaking.prewarm(self))  # one phrase at a time: a hello can go between (F341)
        if key.startswith("brain.") and key != "brain.question_effort":  # D226: that one goes with each question
            orchestrator.settings_changed()  # the next request starts Claude with the new model / manner
        if key == "companion.show_in_shares":
            self.loop.run_in_executor(None, hands_desktop.apply_share_setting)  # now, not at next login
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
        """Once a minute: let an idle Claude process exit and expire old questions."""
        while True:
            await asyncio.sleep(60)
            await orchestrator.housekeeping()  # an idle Claude process exits (D47)
            if not self.gate.latest():
                self.state.update(confirm=None)
