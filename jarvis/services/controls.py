"""Control words (T0): what Jarvis does for "stop", "yes", "undo", "repeat", "hands free" … itself.

    await controls.run(conversation, "undo", "voice")

They are matched in brain/fastpath/control.py and answered here, in well under a millisecond plus
the spoken reply, never by a model. Split out of services/conversation.py (v1.17, size limit).
A voice that isn't yours (hands-free speaker check, v1.17) may only use the harmless ones.
"""

import asyncio
import os
import re
import signal
import time

from jarvis.actions import share
from jarvis.actions import update as update_actions  # v1.29 (D238): also registers the update actions
from jarvis.actions.gate import Outcome
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.core import config, log, paths, platform
from jarvis.hands import keymouse
from jarvis.services import brain_turn, dictation, learning, whatsapp, whatsapp_direct, whatsapp_reply
from jarvis.services.gesture import host as gesture_host
from jarvis.whatsapp import community

CAPABILITIES = ("I can open and switch apps and workspaces, move and close windows, type and press keys, "
                "control music, volume and brightness, Wi-Fi and Bluetooth, set timers and reminders, read and "
                "click things on your screen, take screenshots, and answer questions about your computer. "
                "Say undo to take something back.")

logger = log.get("controls")
COUNTDOWN_S = 3.0  # D128/D129: at safety level "free", a risky action is said and waits this long for "stop"


# v1.28 (D163): phone access, set by main.py. switch(on) starts or stops the phone listener and returns the words
# to say; forget() revokes every paired phone and returns how many (both live in ipc/, above this layer)
PHONE: dict = {"switch": None, "forget": None}

# harmless for a voice that isn't yours (the WhatsApp kill switch only ever makes Jarvis do less)
ANSWERED_LATELY_S = 30  # F304: a yes or no this soon after a question was answered is about that question
GUEST_OK = {"cancel", "repeat", "ping", "capabilities", "status", "why", "whatsapp_off"}


async def run(conv, action: str, origin: str, arg: str = "") -> None:
    """Carry out a control word (T0). Answers are short and mostly from the phrase cache.

    arg carries extra detail for some words: the corrected name for "no, I said …".
    """
    if origin == "guest" and action not in GUEST_OK:  # hands-free heard a voice that isn't yours
        await conv.speak(f"Only {config.user_name()} can ask me that. Press Super Z if it was you.")
        return
    if action in ("yes", "no"):
        await conv.answer(action == "yes", origin)
    elif action in ("yes_all", "no_all"):  # F304: "no for both": every open question, newest first
        tokens = [p.token for p in sorted(conv.gate.pending.values(), key=lambda p: p.expires, reverse=True)]
        if not tokens:
            await conv.answer(action == "yes_all", origin)  # nothing open: the same reply as a plain yes or no
        for token in tokens:
            await conv.answer(action == "yes_all", origin, token)
    elif action == "cancel":
        # a background WhatsApp check first: "stop" during an auto send's countdown must stop that send even
        # while another question is open (services/whatsapp_auto.py)
        stopped = await whatsapp.stop()
        if stopped:
            conv.bus.publish("log", level="info", text="WhatsApp check stopped")
        if conv.gate.pending:  # "cancel" while a question is open = "no"
            await conv.answer(False, origin)
        elif conv.speech:
            await conv.speech.earcon("stop")
    elif action == "stop_check":  # F32: really stop it, and say what happened (never a "Skipped" that isn't)
        stopped = await whatsapp.stop()
        whatsapp_reply.end()
        await conv.speak("Stopped the WhatsApp check." if stopped else "No WhatsApp check is running.")
    elif action == "whatsapp_off":  # the kill switch: nothing more is sent by itself until you switch it again
        await whatsapp.stop()
        whatsapp_reply.end()
        was_auto = sum(1 for g in community.load()["groups"] if g["mode"] == "auto")
        community.all_to_draft()
        conv.bus.publish("log", level="info", text="WhatsApp stopped: auto groups back to draft")
        await conv.speak(f"WhatsApp stopped. {was_auto} auto group{'s' if was_auto != 1 else ''} back to drafts."
                         if was_auto else "WhatsApp stopped. No group was sending by itself.")
    elif action == "reader":  # D218: ipc/reader.py opens it (services can't import ipc: the bus carries it)
        if any((paths.folder("data") / "answers").glob("answer-*.md")):
            conv.bus.publish("reader_open", origin=origin)
            await conv.speak("Here's your last answer.")
        else:
            await conv.speak("There's no full answer yet. Ask me to explain something.")
    elif action == "panic":  # safety.md §4b: drop everything (the same as Super+A, D130)
        await conv.stop_everything(origin)
    elif action == "undo":
        if await whatsapp_direct.undo_send(conv, origin):  # right after a WhatsApp send: delete it (asks first)
            return
        undone = await conv.gate.undo()
        orchestrator.note(f"The user said undo; result: {undone.message}")
        await conv.report(undone)
    elif action == "repeat":
        await conv.speak(conv.last_reply or "I haven't said anything yet.")
    elif action in ("mute_voice", "unmute_voice"):
        conv.muted = action == "mute_voice"
        conv.bus.publish("setting", key="muted", value=conv.muted, origin=origin)
        await conv.speak("Okay.")
    elif action.startswith("safety_"):
        await conv.set_level(action.removeprefix("safety_"), origin)
    elif action in ("gesture_on", "gesture_off"):  # v1.27: the camera and MediaPipe start in a worker thread
        await conv.speak(await asyncio.to_thread(gesture_host.switch, action == "gesture_on", conv.bus.publish))
    elif action in ("phone_access_on", "phone_access_off", "phone_forget"):  # v1.28: only at the PC
        await conv.speak(await phone_access(action, origin))
    elif action in ("dry_run_on", "dry_run_off"):  # v1.26: a preview of what requests would do
        conv.gate.dry_run = action == "dry_run_on"
        conv.bus.publish("setting", key="safety.dry_run", value=conv.gate.dry_run)
        await conv.speak("Dry run on: I'll only tell you what I would do, and change nothing." if conv.gate.dry_run
                         else "Dry run off: I'll act again.")
    elif action == "correct":
        await conv.speak(learning.correct(conv, conv.last_heard, arg, origin))
    elif action == "why":
        await conv.speak(learning.explain(conv))
    elif action == "wrong":
        await conv.speak(await learning.wrong(conv, origin))
    elif action in ("dictation_on", "dictation_off"):
        await dictation.switch(conv, action == "dictation_on", origin)
    elif action in ("hands_free", "hands_free_off"):
        await conv.speak(await (conv.handsfree.start(origin) if action == "hands_free"
                                else conv.handsfree.stop(origin)))
    elif action in ("standby", "wake"):
        conv.standby = action == "standby"
        conv.bus.publish("setting", key="standby", value=conv.standby, origin=origin)
        await conv.speak("Standing by. Timers will only show a notification." if conv.standby else "I'm back.")
    elif action == "ping":
        await conv.speak("I'm here.")
    elif action == "capabilities":
        await conv.speak(CAPABILITIES)
    elif action == "status":
        await conv.speak(conv.status())
    elif action == "quit":
        await conv.report(conv.gate.ask([Action("jarvis.quit", {}, origin)], "Shut myself down?", origin,
                                        "stopping Jarvis", on_yes=conv._quit))
    elif action == "restart" and update_ready():  # D238: "update yourself" with a GitHub update ready installs it
        await conv.report(await conv.gate.submit(Action("jarvis.update", {}, origin)))
    elif action == "restart":  # F88: a yes, then systemd restarts the service with the code now on disk
        await conv.report(conv.gate.ask([Action("jarvis.restart", {}, origin)], "Restart myself to use the new code?",
                                        origin, "restarting Jarvis", on_yes=lambda: restart(conv)))


# ---------- phone access (v1.28, D163) ----------

# ---------- F392: a Mac's open mic has a limit ----------

# F392 (12-12, the first Mac run): the talk key is press-again-to-send, and one press was missed: the mic stayed open
# 109 s, recorded Jarvis's own question and went out as a garbled request. On a Mac a recording now ends by itself
# after this long, as if the key were pressed again. Dictation (meant to run long) and a phone's mic have no limit;
# Linux keeps its behaviour.
MAC_LISTEN_MAX_S = 60
# F434 (12-12): a long request cut at the limit ("… after analyzing just update the") was acted on as if complete.
# Now its words are kept, Jarvis says where it stopped, and what you say next (within this long) is joined to them
LIMIT_JOIN_S = 120.0
LIMIT: dict = {"task": None, "cut": False}  # cut: the recording that just ended was ended by the limit


def limit_listening(conv, origin: str, phone: bool) -> None:
    """Start the limit for a recording that just opened (a Mac only; never for dictation or a phone)."""
    unlimit_listening(conv)
    LIMIT["cut"] = False
    if platform.system() == "macos" and not conv.dictating and not phone:
        LIMIT["task"] = asyncio.create_task(_end_listening_after(conv, origin, MAC_LISTEN_MAX_S))


def unlimit_listening(conv) -> None:
    """The recording ended (the key was pressed again): its limit is no longer needed."""
    task, LIMIT["task"] = LIMIT["task"], None
    if task is not None and task is not asyncio.current_task():
        task.cancel()


async def _end_listening_after(conv, origin: str, seconds: float) -> None:
    """After `seconds`, end a recording that is still open, as a second press of the talk key does."""
    await asyncio.sleep(seconds)
    if conv.listener.listening:
        logger.info("the mic was open %d s: the recording ends by itself (F392)", seconds)
        LIMIT["cut"] = True  # F434: its words are kept for the rest, never acted on alone
        await conv.talk("stop", origin)


async def phone_access(action: str, origin: str) -> str:
    """"Turn off phone access" / "turn on phone access" / "forget my phone": done at the PC only. Returns the words."""
    if origin.startswith("remote:"):  # a phone never changes who may reach Jarvis
        return "Phone access can only be changed at the computer."
    if PHONE["switch"] is None:
        return "Phone access is unavailable."
    if action == "phone_forget":
        count = PHONE["forget"]()
        return f"Forgot {count} phone{'s' if count != 1 else ''}. Pair again to use one." if count \
            else "No phone was paired."
    return await PHONE["switch"](action == "phone_access_on")


# ---------- restarting with new code (F88) ----------

def update_ready() -> bool:
    """D238: the last check found a GitHub update this install can take (so "update yourself" means installing it,
    not only a restart with the code already on disk)."""
    found = update_actions.STATE["status"]
    return bool(found.get("ok") and found.get("behind"))


RESTART = ["systemctl", "--user", "--no-block", "restart", "jarvis.service"]
RESTART_CODE = 75  # D305: on a Mac the daemon exits with this, and the Jarvis app starts it again at once
EXIT = {"code": 0}  # what main.py's daemon returns when it stops (RESTART_CODE after a restart on a Mac)


async def restart(conv) -> str:
    """Ask systemd to restart Jarvis's service 1.5 s from now (time to say so). --no-block queues the job in
    systemd itself, so stopping this process can't cut the restart off half way. Returns the words to say."""
    import subprocess

    def queue() -> None:
        """Hand the restart to systemd (never waits for it: it stops this very process)."""
        try:
            subprocess.run(RESTART, capture_output=True, timeout=10, check=False)
        except (OSError, subprocess.TimeoutExpired) as error:
            logger.warning("restart unavailable: %s", error)

    if os.environ.get("JARVIS_LAUNCHER"):  # D305, a Mac: the Jarvis app started us and starts us again
        logger.info("restart asked: the Jarvis app starts Jarvis again to use the new code")
        EXIT["code"] = RESTART_CODE
        # the one shutdown path, as a stop from the app would (main.py's SIGTERM handler), 1.5 s from now
        asyncio.get_running_loop().call_later(1.5, os.kill, os.getpid(), signal.SIGTERM)
        return "Restarting, sir. I'll be back in a few seconds."
    if not os.environ.get("INVOCATION_ID"):  # set by systemd for its services: no service = nothing to restart
        return "I can't restart myself: I'm not running as the Jarvis service. Stop me and run python run.py."
    logger.info("restart asked: systemd restarts Jarvis to use the new code")
    asyncio.get_running_loop().call_later(1.5, lambda: asyncio.get_running_loop().run_in_executor(None, queue))
    return "Restarting, sir. I'll be back in a few seconds."


# ---------- yes / no to a question (split out of services/conversation.py, size limit) ----------

async def answer(conv, yes: bool, origin: str, token: str | None = None, signed: bool = False) -> list:
    """Your yes/no to the newest (or a specific) question (conversation.answer): runs or drops what was asked, tells
    Claude, lets the WhatsApp reply loop go on, and runs the request's later steps after a yes (F34).
    signed: a phone's yes made with your fingerprint (v1.28; checked by ipc/phone.py before it gets here)."""
    asked = conv.gate.pending.get(token) if token else conv.gate.latest()
    if asked is None and token is None and (heard := heard_asked(conv)):
        # F143 (11-23 16:49): Jarvis asked "Did you say: open anti-gravity ide?", the owner said "yes", and it
        # answered "nothing waiting". The yes confirms the words: they are run now as if heard clearly
        conv.unsure_heard = (0.0, "")  # answered: a second yes is not another answer to it
        if yes:
            await conv.respond(heard, origin)
        else:
            await conv.speak("Okay, I won't.")
        return []
    if asked is None and token is None and time.monotonic() - conv.gate.answered_at < ANSWERED_LATELY_S:
        # F304 (12-03 20:55): a button answered the question, and the spoken "yes" 13 s later got "There's nothing
        # waiting for an answer", as if it had been lost
        await conv.speak("That one's already answered, sir.")
        return []
    if asked is None and token is None and brain_asked(conv):
        # live 11-21 11:25: Claude asked "should I …?" in words, the owner said "yes", and Jarvis answered "There's
        # nothing waiting for an answer". A yes/no right after the brain's own question is the answer to it
        conv.brain_said = (0.0, "")  # answered: a second yes is not another answer to it
        await brain_turn.think(conv, "Yes." if yes else "No.", origin)
        return []
    if asked and yes and not signed and origin.startswith("remote:"):
        # v1.28 (D163): the gate refuses a phone's yes without the fingerprint and the question stays open; asked
        # before anything else moves (the WhatsApp loop, a running turn), so nothing changes for a refused yes
        outcomes = await conv.gate.answer(token, yes, origin)
        await conv.report(outcomes[0])
        return outcomes
    whatsapp_reply.answering(asked.token if asked else "")  # a second yes meanwhile is not a new reply
    if yes and origin == "voice" and (why := conv.handsfree.spoken_yes_refused(asked)):
        await conv.speak(why)  # D63: media is playing; the question stays open for the key or a button
        return [Outcome("denied", why)]
    if asked and origin != "voice" and conv.turn and not conv.turn.done() \
            and asyncio.current_task() is not conv.turn and (conv.current or {}).get("question") == asked.token:
        # F12 (11-19 17:42): a voice turn began while this question was open and is still talking about it;
        # the button answered it meanwhile, so that turn is out of date: stop it and say the real result now
        await conv.cancel("answered elsewhere")
    outcomes = await conv.gate.answer(token, yes, origin, signed)
    if asked and yes:
        for action, outcome in zip(asked.actions, outcomes, strict=False):
            learning.acted(conv, action, outcome)
    if asked:  # Claude may have asked it: tell it how it ended (your answer never passes through it)
        orchestrator.note(f"The user said {'yes' if yes else 'no'} to \"{asked.question}\"; result: "
                          + "; ".join(o.message for o in outcomes))
    if asked and any(a.kind == "whatsapp.send" for a in asked.actions):
        orchestrator.focus("whatsapp_draft", "")  # F28: the draft is answered; Claude stops offering edits
    if asked and not yes and not whatsapp_reply.owns(asked.token) and any(
            a.kind == "whatsapp.send" for a in asked.actions):
        # F2: a declined message is not the end of it: ask what to change (the loop asks its own way)
        orchestrator.note("The user declined that WhatsApp message; if they say what to change, call op send "
                          "again with the changed words.")
        await conv.speak("Okay, not sent. What should I change?")
        return outcomes
    # F208 (log 2026-11-27 01:22): a command Claude asked to run ("why is Antigravity crashing?" -> coredumpctl) was
    # run on your yes, but what it means was said only in the next, unrelated turn. A long output (one that would be
    # shown, not spoken: speaking.report, F13) is shown, and Claude explains it now (shell.run comes only from
    # Claude's shell tool). A short one is still simply said
    output = [o for o in outcomes if yes and o.kind == "shell.run" and o.status == "done"
              and (len(o.message) > 160 or "\n" in o.message)]
    for outcome in outcomes:
        if outcome in output:
            conv.bus.publish("answer", text=outcome.message)
            continue
        await conv.report(outcome)
    if asked:  # the WhatsApp reply loop's read-back: it goes on, whether you spoke or pressed a button
        await whatsapp_reply.after_answer(conv, asked.token, yes, outcomes, origin)
    if asked and (steps := conv.later.pop(asked.token, None)):  # F34: the rest of a "do A and then B"
        if yes and all(o.status == "done" for o in outcomes):
            await brain_turn.run_later(conv, steps)
        else:
            orchestrator.note("The later steps of that request were not done (the first step didn't happen).")
            await conv.speak("So I didn't do the rest of that request either.")
    if output:
        orchestrator.note("The command you asked for ran. Answer the user's request with its output now:\n"
                          + orchestrator.untrusted("\n".join(o.message for o in output)))
        await brain_turn.think(conv, "Yes.", origin)
    return outcomes


# ---------- stop everything (Super+A, D130) ----------

# F309 (12-03 16:31): Super+A during a reply's read-back cancelled the send, and nothing said so (the owner heard
# only the stop sound; a minute later "your reply is still unsent"). What a countdown is about to do is kept here
# while it waits, so a stop can say what it stopped.
COUNTING = {"words": ""}

async def stop_everything(conv, origin: str) -> str:
    """D130, Super+A (and "stop everything"): stop whatever Jarvis is doing, at once. Speech is cut mid-word,
    Claude's answer and the turn stop, a WhatsApp check, auto-send or free-mode countdown stops, open questions
    and a request's waiting steps are dropped, the mic closes, held keys are let go. What already happened
    stays done ("undo" still works). A countdown it stops is said aloud as not done (F309)."""
    stopped_countdown = COUNTING["words"]
    conv.countdown_stop.set()
    if conv.speech:
        conv.speech.stop()  # silence first: the sound buffer is emptied, not finished
    stopped = await whatsapp.stop()
    share.cancel()  # F98: a running share attempt ends at its next tick (it runs in a worker thread)
    whatsapp_reply.end()
    dropped = conv.gate.cancel_questions()
    conv.state.update(confirm=None)
    conv.later.clear()  # F34's waiting steps: none of them runs now
    keymouse.release_all()
    if conv.listener.listening:
        conv.handsfree.close_tap()
        await conv.listener.cancel()
        conv.state.update(mic_open=False)
    if asyncio.current_task() is conv.turn:  # said by voice: the word itself runs in this turn
        await orchestrator.interrupt()
    else:
        await conv.cancel(origin)
    logger.info("stopped everything (%s): check %s, %d question(s) dropped", origin,
                "stopped" if stopped else "none", dropped)
    conv.bus.publish("log", level="info", text="Stopped everything")
    if conv.speech:
        await conv.speech.earcon("stop")
    if stopped_countdown:  # F309: the one thing a stop can take away that the owner may have wanted
        orchestrator.note(f"The user pressed stop during a countdown, so this was NOT done: {stopped_countdown}")
        await conv.speak("Stopped. That wasn't sent or done; ask again if you still want it.")
    return "stopped"


# ---------- the free-mode countdown (D128, D129) ----------

async def countdown(conv, words: str, quiet: bool = False, shown: bool = False) -> bool:
    """D128, safety level "free": say what is about to happen, then wait COUNTDOWN_S. "Stop" or any key press
    (both call cancel()) stops it. True = go ahead. Runs in whichever task submitted the action (a brain's
    tool call arrives outside the turn), so it waits on an event, not on the turn being cancelled.
    quiet (F103, a screen share): only "Okay, sir." is said; "stop" still cancels it during the wait.
    shown (D182, a prompt to a coding agent): nothing is said; the words are shown on the bubble, the web and the
    phone for COUNTDOWN_S, so the owner reads them and says "stop" if they're wrong."""
    conv.countdown_stop.clear()
    COUNTING["words"] = words[:200]  # F309: what a stop would cancel
    if shown:
        conv.bus.publish("caption", who="jarvis", text=f"{words} — in {COUNTDOWN_S:g} s. Say stop to cancel.")
    else:
        await conv.speak("Okay, sir." if quiet else f"{words}. Say stop to cancel.")
    try:
        await asyncio.wait_for(conv.countdown_stop.wait(), COUNTDOWN_S)
        return False
    except TimeoutError:
        return True
    finally:
        COUNTING["words"] = ""


BRAIN_QUESTION_S = 60  # a yes/no within this long after the brain asked something answers the brain


def brain_asked(conv) -> bool:
    """Did the brain just ask the user something in words (its latest words, even cut off, hold a question mark)?"""
    when, text = conv.brain_said
    return bool(text) and "?" in text and time.monotonic() - when < BRAIN_QUESTION_S


def heard_asked(conv) -> str:
    """F143: the words Jarvis just asked "Did you say …?" about (within BRAIN_QUESTION_S), or ''."""
    when, text = conv.unsure_heard
    return text if text and time.monotonic() - when < BRAIN_QUESTION_S else ""


# ---------- unsure free words (F43) ----------

CHECK_WORDS_BELOW = 0.80  # F43, owner's choice: 0.73-0.74 were misheard, 0.9+ were right
# F458 (a friend's Mac, 12-17): "Create all apps." (0.61, meant "quit all the apps") and "greet our labs" (0.69, Groq
# alone) went to Claude as requests. A few spoken words no rule knows, heard this unsurely by either engine, are asked
# about first ("Did you say: …?"); a yes runs them. A longer request carries its own meaning: Claude gets it.
SHORT_UNSURE_WORDS, SHORT_UNSURE_BELOW = 5, 0.70


def short_unsure(decision, text: str, confidence: float | None, origin: str) -> bool:
    """F458: should these words be asked about before a brain gets them? Spoken, at most SHORT_UNSURE_WORDS words,
    for a brain (no rule knew them), and heard with a confidence under SHORT_UNSURE_BELOW."""
    return (origin == "voice" and decision.tier in ("agent", "placeholder") and confidence is not None
            and confidence < SHORT_UNSURE_BELOW and len(text.split()) <= SHORT_UNSURE_WORDS)
FREE_WORDS = {"screen.click": "text", "web.click": "name", "web.search": "query", "browser.open": "query"}


def free_words(decision) -> str:
    """The free words (a search, a click target) a rule decision would use, or '' when it has none (F43)."""
    for kind, args in [(a.kind, a.args) for a in decision.actions] or [(decision.action, decision.args or {})]:
        if kind in FREE_WORDS and str(args.get(FREE_WORDS[kind]) or "").strip():
            return str(args[FREE_WORDS[kind]]).strip()
    return ""


async def check_words(conv, decision, words: str, origin: str) -> None:
    """F43 (11-21 09:45: "tom he who song" at 0.74 was searched): ask before free words heard unsurely are used.
    Your yes runs the request as it was heard; your no does nothing."""
    async def heard_right() -> str:
        """Your yes: the request runs exactly as decided."""
        if decision.tier == "rule" and decision.actions:
            await conv.act_in_order(decision.actions, origin)
        else:
            await conv._act_rule(decision, origin)
        return ""

    await conv.report(conv.gate.ask([Action(decision.action, decision.args, origin)],
                                    f"I heard \"{words}\". Is that right?", origin, "unsure hearing",
                                    on_yes=heard_right))


# ---------- a request cut off after "and" (F154) ----------

CUT_OFF_S = 30.0  # the next request within this long finishes the cut-off one
LIMITED = "\x00limit"  # marks kept words that the mic's limit cut (F434), so they are joined without "and"
# "close chrome and" / "… and then" / "… aur" (Hindi): the request stops on a joining word
_DANGLING = re.compile(r"[\s,]+(?:and then|and|then|after that|aur|phir)[\s.,!?]*$", re.I)


async def join_cut_off(conv, text: str, origin: str) -> str | None:
    """F154 (11-24 17:08): the phone sent "close chrome and" (the owner's thumb came up mid-sentence). Claude asked
    "Close Chrome and what?" and did nothing, so the next turn, "shut down my laptop", shut down with Chrome still
    open. Now a request that ends on "and" / "then" is kept, Jarvis asks "And then?", and the next request (same
    origin, within CUT_OFF_S) is joined to it: "close chrome and shut down my laptop", which the rules run in
    order. A control word ("stop", "no", "cancel") is never joined: it drops the kept part.
    F434 (a Mac): a recording the mic's limit ended is kept whole the same way, for LIMIT_JOIN_S, and joined to
    the next one without an "and" (the sentence simply goes on).
    Returns the text to answer now, or None when the words were only kept."""
    at, start, who = conv.cut_off
    conv.cut_off = (0.0, "", "")
    joiner, wait = (" ", LIMIT_JOIN_S) if start.endswith(LIMITED) else (" and ", CUT_OFF_S)
    if start and who == origin and time.monotonic() - at < wait \
            and orchestrator.decide(text).tier != "control":
        text = f"{start.removesuffix(LIMITED)}{joiner}{text}"
    if LIMIT["cut"] and origin == "voice":
        LIMIT["cut"] = False
        conv.cut_off = (time.monotonic(), text + LIMITED, origin)
        last = " ".join(text.split()[-5:])
        logger.info("a recording ended by the mic's limit: %d words kept for the rest (F434)", len(text.split()))
        await conv.speak(f"I stopped listening after a minute, at \"{last}\". Say the rest.")
        return None
    kept = _DANGLING.sub("", text).strip()
    if kept != text.strip() and len(kept.split()) >= 2:  # "and" alone is no request; "close chrome and" is
        conv.cut_off = (time.monotonic(), kept, origin)
        logger.info("request cut off after a joining word: %r kept for the next turn", kept)
        await conv.speak("And then?")
        return None
    return text
