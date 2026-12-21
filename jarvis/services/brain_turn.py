"""A model-brain turn: the reply spoken while it streams, and the brain's tool calls run through the gate.

    await brain_turn.think(conversation, "move my browser windows to workspace 3", "voice")
    await brain_turn.think(conversation, "solve the question on my screen", "voice", hard=True)
    text, failed = await brain_turn.run_tool(conversation, "window", {"op": "move_to_workspace", …})

Split out of services/conversation.py (size limit); these are plain functions on the Conversation.
- The reply is spoken clause by clause as it is written (D51): first words ~1-2 s after you stop talking.
- Which brain answers is the orchestrator's choice: Claude Haiku, Sonnet for questions (D226), or
  Groq when Claude can't answer (router.py; Groq is paused in v1, D181). The turn is marked with
  the brain that really answered, for the Timeline, History and "why did you do that?".
- Tool calls become typed Actions that the ONE safety gate checks, runs, verifies and records for
  undo. Questions the gate asks are answered by you, never by a brain.
- Sonnet (T3) may need a picture of your window: privacy.screen_to_cloud decides (ask = a yes/no
  question first; the picture is taken when asked and only sent on your yes). Its full worked
  answer is shown on the Chat page and saved, not read aloud; only the short answer is spoken.
- Haiku can hand a request to Sonnet with its `escalate` tool; Sonnet answers right after it.
"""

import asyncio
import contextlib
import re
import time

from jarvis.actions import browser_agent, registry, study_mode
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.core import config, log, paths
from jarvis.hands import screen
from jarvis.hands import tools as hand_tools
from jarvis.services import delivery, learning, screen_agent, screen_peek, speaking, whatsapp
from jarvis.stt import whisper

logger = log.get("brain")
# markdown marks a brain might still write: never shown or read aloud. Only marks that format: "C#" and "a * b" stay
NOT_SPOKEN = re.compile(r"\*\*+|`+|^#{1,6} ", re.M)

# F284 (12-02 19:34, 19:42): with one question's picture still in its conversation, Haiku answered the next two from it
LOOK_NOW = ("The screen may have changed: anything you saw on it earlier is old, and its question may be a different "
            "one now. If the user asks about what is on the screen, call the screen tool (op read) first and answer "
            "only from that new look.")


# F303 (the owner, 12-04: stopping study mode "won't ask why … it's not that much strict"): the answer to "why do
# you want to stop?" is judged here; a distraction gets one push-back, and the user can always insist (D203)
STOP_WHY = (
    "You just asked the user why they want to stop study mode; these words are their answer. A real reason (a meal, a "
    "class or a call, an errand, feeling unwell or very tired, done for the day): call studymode.stop with reason = "
    "their reason in a few words, or studymode.break (minutes) if they ask for a break. A distraction (a game, videos, "
    "social media, chatting, boredom): don't stop yet; say in one short sentence what is left and that it is worth "
    "finishing, and ask if they still want to stop; if they then insist, call studymode.stop with their reason. If "
    "they say they'll keep studying, call nothing.")


# ---------- starting a turn ----------

async def think(conv, text: str, origin: str, hard: bool = False, only: str | None = None,
                about_screen: bool | None = None) -> None:
    """Answer `text` with a model brain. A question about the screen for Sonnet (hard) may first ask to send a picture.

    only: one brain and no other (an escalation goes to Sonnet only). about_screen: None = decide from
    the words; an escalation passes what YOUR words said, since Haiku's task text may not mention it.
    """
    if hindi := await whisper.hindi_heard():  # F129: the real Hindi words (song names), not Whisper's English guess
        orchestrator.note("The user spoke Hindi. The same words in Hindi script (use them for Hindi names such as "
                          "songs and films: search them in English letters, quote them in Devanagari): "
                          + orchestrator.untrusted(hindi, "speech"))
    # F258: what Jarvis said by itself lately ("something new is listening on port 5173"), so "what's listening on
    # those boards?" is understood even in a fresh brain process after a restart (told for this turn only)
    spoken_last = conv.said[-1][1] if conv is not None and conv.said else ""  # F294: what "what did you say" means
    orchestrator.focus("said_lately", delivery.lately_line(last=spoken_last), 120)
    if study_mode.asked_why():  # F303: Jarvis just asked why the user wants to stop study mode
        orchestrator.note(STOP_WHY)
    about_screen = orchestrator.about_screen(text) if about_screen is None else about_screen
    hard = hard and orchestrator.questions_sonnet()  # D226: Haiku chosen -> no "picture for Sonnet" question
    # F263: the system prompt alone left the full answer to the model, which once skipped it. Only for the brain that
    # writes it: the one chosen for questions (with Sonnet chosen, Haiku escalates instead)
    if orchestrator.is_study(text) and (hard or not orchestrator.questions_sonnet()):
        orchestrator.note(f"This is a study question: after the short spoken answer, write {orchestrator.FULL_MARK} "
                          "and the full explanation for the reader (the concept in detail, the intuition, worked "
                          "examples, common mistakes; if the user asked for the concept only, don't give the "
                          "answer to their own question).")
    setting = str(config.get("privacy.screen_to_cloud"))
    if hard and about_screen and setting != "never":
        try:  # taken now, while the window you mean is in front; kept in memory, sent only if allowed
            loop = asyncio.get_running_loop()
            private = await loop.run_in_executor(None, screen.target_is_private)
            picture, title = await loop.run_in_executor(None, screen.window_picture)
        except (hand_tools.Unavailable, RuntimeError, OSError) as error:
            logger.warning("no window picture: %s", error)
            picture, title = None, ""
        if picture is not None and setting == "always" and private:  # no question asked, so never a private window
            picture = None
        if picture is not None and setting == "always":
            await answer(conv, text, hard=True, picture=picture, only=only)
            return
        if picture is not None:  # "ask": your yes sends it, your no sends nothing
            async def send() -> str:
                """Your yes: Sonnet answers with the picture (inside the yes turn)."""
                await answer(conv, text, hard=True, picture=picture, only=only)
                return ""

            question = f"Send a picture of \"{title[:40] or 'this window'}\" to Claude?"
            await conv.report(conv.gate.ask([Action("brain.screen_to_cloud", {"window": title[:60]}, origin)],
                                            question, origin, "a picture of your screen would leave this computer",
                                            on_yes=send))
            return
    if about_screen:  # F284: no picture goes along, so the brain must look itself; never left to the prompt alone
        orchestrator.note(LOOK_NOW)
    await answer(conv, text, hard=hard, only=only)


async def answer(conv, text: str, hard: bool = False, picture: bytes | None = None, only: str | None = None) -> None:
    """Ask the brains (orchestrator.think), speaking the reply as it streams. Failures are said plainly."""
    conv.state.update(turn="thinking")
    conv.brain_said = (0.0, "")  # a new answer: an older question of the brain's is no longer open
    used: list[str] = []
    split = FullAnswer()
    if hard or only == "sonnet":  # Sonnet takes a few seconds: say so first (brain.md §5)
        await conv.speak("Let me think about that.")
        conv.state.update(turn="thinking")

    async def pieces():
        """The spoken text pieces; which brain answers, failovers, tool calls and timings noted on the way. What the
        brain says is kept in conv.brain_said even if the turn is cut off (a "yes" to its question needs it)."""
        fresh = False
        events = orchestrator.think(text, lambda name, given: run_tool(conv, name, given), hard, picture, only)
        async with contextlib.aclosing(events):  # F30: a cut-off turn closes the brain's stream at once
            async for kind, value in events:
                if kind == "provider":
                    conv.mark("brain", tier=value)  # the brain that really answers (the last one tried)
                    conv.bus.publish("brain", name=value)  # the companion's "thinking hard" pose for sonnet
                elif kind == "failover":
                    conv.bus.publish("log", level="warning", text=f"{value[0]} couldn't answer ({value[1]}); "
                                                                  "trying the next brain")
                elif kind == "text":
                    conv.mark("first_text")  # time to the first words (only the first counts)
                    conv.brain_said = (time.monotonic(), conv.brain_said[1] + value if fresh else value)
                    fresh = True
                    for piece in split.feed(value):
                        yield NOT_SPOKEN.sub("", piece)
                elif kind == "tool":
                    used.append(value[0])
                    conv.state.update(turn="working")
                elif kind == "done":
                    conv.mark("brain_done", brain=value)
        if rest := split.end():
            yield NOT_SPOKEN.sub("", rest)

    stream = pieces()
    try:
        reply = await speaking.say_stream(conv, stream if hard or only == "sonnet" else with_ack(stream))
    except orchestrator.BrainError as error:
        logger.warning("model brains failed: %s", error)
        if await _shutting_down(conv):  # F427: quitting mid-answer ends the brain too; that is no failure to say
            return
        await _fail(conv, "I've reached my Claude usage limit, and no other brain could answer." if error.limited
                    else f"I couldn't answer that: {error}")
        return
    except hand_tools.Unavailable as error:
        await _fail(conv, f"My brain is unavailable: {error}.")
        return
    finally:
        conv.mark("tools", tools=used)
        with contextlib.suppress(RuntimeError):  # F30: closed now, not whenever it is garbage-collected
            await stream.aclose()
        await asyncio.to_thread(browser_agent.give_back)  # D338: a tab of yours used for this request goes back
    if reply.startswith(ACK) and reply[len(ACK):].strip():  # F347: the spoken filler stays out of the written reply
        conv.mark("replied", reply=speaking.shown(reply[len(ACK):].strip()))  # ("On it. I couldn't send it" read oddly)
    if split.full.strip():
        spoken = bool(reply.replace(ACK, "").strip())
        if not spoken:  # F265: only the full answer came: say its gist, not just "on screen"
            if said := gist(split.full):
                await conv.speak(said)
                spoken = True
        await _show_full(conv, text, split.full.strip(), spoken)
    escalation = (conv.current or {}).pop("escalate", None)
    if escalation:  # Haiku handed it over: Sonnet answers now (it may also ask to see your window)
        await think(conv, escalation, conv.current.get("origin", "voice") if conv.current else "voice",
                    hard=True, only="sonnet", about_screen=bool(orchestrator.SCREEN.search(text.lower())))
        return
    if not reply.replace(ACK, "").strip() and not split.full.strip():  # F52: only tools, nothing said
        actions = (conv.current or {}).get("actions") or []
        done = [a["said"] for a in actions if a.get("status") == "done" and a.get("said")]
        if done and not any(a.get("status") == "asked" for a in actions):  # a question was said already
            await conv.speak("Done: " + "; ".join(done[:3]) + ".")  # 11-21 09:46: two tools ran, nothing was said
            return
        if conv.speech and not conv.muted:
            await conv.speech.earcon("done")
        conv.mark("replied", reply="(done)")


ACK = "On it. "
ACK_S = 1.5  # F49: a brain turn silent this long says "On it." once (median first words 2.9 s, p90 6.6 s)


async def with_ack(chunks):
    """Pass the spoken pieces through; if none came within ACK_S, say ACK first (in the same voice stream, so it
    never talks over the answer). F49: 11-21 09:42 a turn was silent for 49 s."""
    pieces = chunks.__aiter__()
    waiting = asyncio.ensure_future(pieces.__anext__())
    try:
        done, _ = await asyncio.wait({waiting}, timeout=ACK_S)
        if not done:
            yield ACK
        while True:
            try:
                piece = await waiting
            except StopAsyncIteration:
                return
            yield piece
            waiting = asyncio.ensure_future(pieces.__anext__())
    finally:
        waiting.cancel()


# ---------- the full worked answer (Sonnet) ----------

CODE_FENCE = "```"


class FullAnswer:
    """Splits a streamed reply at FULL_MARK: before it is spoken, after it is only shown.
    F464 (12-17 15:52): a code block written before any mark ("The code is on screen." and a ```python block) was
    never shown, and the reader stayed shut; code is never spoken, so the reply is split at its first fence too.

    The mark can arrive cut across two pieces, so the last few characters are held back until
    the next piece shows whether they start the mark.
    """

    def __init__(self):
        """Nothing seen yet."""
        self.held, self.full, self.past_mark = "", "", False

    def feed(self, piece: str) -> list[str]:
        """The part of this piece that may be spoken now."""
        if self.past_mark:
            self.full += piece
            return []
        self.held += piece
        mark, fence = self.held.find(orchestrator.FULL_MARK), self.held.find(CODE_FENCE)
        if mark >= 0 and (fence < 0 or mark < fence):
            spoken, self.full = self.held.split(orchestrator.FULL_MARK, 1)
            self.held, self.past_mark = "", True
            return [spoken]
        if fence >= 0:  # F464: the code and everything after it go to the reader
            spoken, self.full = self.held[:fence], self.held[fence:]
            self.held, self.past_mark = "", True
            return [spoken]
        keep = len(orchestrator.FULL_MARK) - 1
        spoken, self.held = self.held[:-keep], self.held[-keep:]
        return [spoken] if spoken else []

    def end(self) -> str:
        """Whatever was held back, once the reply is complete. A mark that came after the code is taken out."""
        held, self.held = self.held, ""
        self.full = "\n".join(line for line in self.full.split("\n") if line.strip() != orchestrator.FULL_MARK)
        return "" if self.past_mark else held


GIST_HEADING = re.compile(r"^(?:#+\s*|\*\*)(?:summary|the answer|answer|in short|result|so)\b", re.I)


def gist(full: str) -> str:
    """One or two sentences to say when the brain wrote only the full answer (F265, 12-01: three answers in a row
    were only "The full answer is on your screen."): its summary or answer part if it has one, else its first
    paragraph; markdown and LaTeX marks taken out, at most 300 characters. '' when there is no plain text."""
    blocks = [b.strip() for b in re.split(r"\n\s*\n", full) if b.strip()]
    pick = ""
    for index, block in enumerate(blocks):
        if GIST_HEADING.match(block):
            head, _, body = block.partition("\n")  # "## Summary\ntext" or "**Answer:** text" in one block
            pick = body or (head if head.startswith("**") else "") or (blocks[index + 1] if index + 1 < len(blocks)
                                                                      else "")
            break
    if not pick:  # the first paragraph of plain text (not a heading, list, table, code or a display formula)
        pick = next((b for b in blocks if not b.startswith(("#", "```", "|", "-", "* ", "$$", "1."))), "")
    plain = re.sub(r"\\[a-zA-Z]+", "", pick)  # \frac, \mathbb … are not words
    plain = " ".join(re.sub(r"[*#`$_{}]", "", plain).split())
    sentences = re.split(r"(?<=[.!?])\s+", plain)
    return " ".join(sentences[:2])[:300].strip()


async def _show_full(conv, request: str, full: str, spoken: bool = False) -> None:
    """Save the full answer (~/.jarvis/data/answers, private) and show it: in the answer reader, docked on the right
    of the screen with its formulas (D214, ipc/reader.py opens it on reader=True), and on the Chat page.
    spoken: a short answer was said first. F311 (42 turns since 11-28): the "on your screen" line then became the
    turn's saved reply and what "say that again" repeated; it is now a progress line, so the spoken answer stays."""
    file = paths.folder("data") / "answers" / time.strftime("answer-%Y%m%d-%H%M%S.md")
    paths.write_text_atomic(file, f"# {request}\n\n{full}\n")
    # F120: English letters on screen
    conv.bus.publish("answer", text=speaking.shown(full), file=str(file), reader=True)
    if not spoken:
        await conv.speak("The full answer is on your screen.")
        return
    try:
        await speaking.say(conv, "The full answer is on your screen.", progress=True)
    finally:
        if asyncio.current_task() is not conv.turn:  # outside a turn nothing else clears "speaking" (as speak())
            conv.state.update(turn=None)


# ---------- tool calls ----------

async def run_tool(conv, name: str, given: dict) -> tuple[str, bool]:
    """One tool call from a brain, as one STEP of the request: steps run one after another in the order asked,
    and after a step that failed, was refused or is waiting for the user's yes, the later steps are not run
    (F19, 11-19 23:09: "close the chat and then close WhatsApp" called both at once; the first failed and the
    second closed WhatsApp anyway). Returns (text for the brain, is_error)."""
    turn = conv.current if conv.current is not None else {}
    given = _leave_unless_everyone(given, str(turn.get("text") or ""))
    asked_at = time.monotonic()  # F287: asked before a step failed = planned together with it, not a corrected try
    async with turn.setdefault("steps_lock", asyncio.Lock()):  # never side by side, even if asked together
        if (later := turn.get("later")) is not None:
            # F34 (11-20 23:03): "close WhatsApp and then switch to workspace one" asked about the close and the
            # switch was never run. A step after a question is kept and runs after the yes (run_later)
            later.append((name, given))
            return ("QUEUED: not done yet. Jarvis runs this step after the user's yes to the earlier question "
                    "(and drops it on a no). Don't ask about it now."), False
        # F138 (11-23 15:53): "close the chat and switch to workspace 1": the close failed and the switch was
        # skipped. A failed step still stops later changes, but a view-only step (a workspace switch, a focus)
        # changes nothing and needs nothing from the failed one, so it runs. F274 (12-02 12:51): a screen peek failed
        # and the next look was skipped; a read-only step also runs when the failed step was itself read-only
        harmless = {"view", "read"} if turn.get("read_failed") else {"view"}
        corrected = _corrected(turn, name, given, asked_at)
        if turn.get("stopped") and not corrected and not (turn.get("step_failed") and _risks(name, given) <= harmless):
            return (f"NOT DONE: this step was not run because an earlier step {turn['stopped']}. Tell the user "
                    "which step did not happen and that the rest was not done."), True
        before = set(conv.gate.pending)
        text, failed = await _run_step(conv, name, given)
        if failed and text.startswith(NOT_RUN):  # F313: a call that never ran changed nothing: later steps still run
            return text, failed
        if corrected and not failed:  # F287: the corrected try worked, so the request goes on
            for key in ("stopped", "step_failed", "read_failed", "failed_call"):
                turn.pop(key, None)
        if failed:
            if corrected or "failed_call" not in turn:  # a look that fails meanwhile is not the step to correct
                turn["failed_call"] = {"name": name, "given": given, "at": time.monotonic(),
                                       "tries": (turn["failed_call"]["tries"] + 1) if corrected else 0,
                                       "refused": not text.startswith(("failed:", "error:"))}
            turn["stopped"], turn["step_failed"] = f"({name}) failed", True
            turn["read_failed"] = _risks(name, given) <= {"view", "read"}
        elif "NOT DONE YET" in text or text.startswith("NOT "):  # asked, or WhatsApp's own NOT SENT / NOT DONE
            turn["stopped"] = f"({name}) is waiting for the user's answer; do the rest after their yes"
            if new := [t for t in conv.gate.pending if t not in before]:  # the question this step asked
                turn["later"] = conv.later.setdefault(new[-1], [])
                for token in [t for t in conv.later if t not in conv.gate.pending]:  # expired questions
                    conv.later.pop(token, None)
        return text, failed


# F313 (12-03 16:32): a wrong call ('studymode.break' as a scene name) blocked the right call after it, and the
# dinner break never happened. A call that couldn't be turned into actions did nothing, so it stops nothing
NOT_RUN = "error (nothing was done; call the right tool now)"
CORRECTED_TRIES = 2  # F287: corrected tries of a failed step in one request
CORRECTED_TOOLS = ("browser", "web", "shell")  # only where a wrong profile, tab, address or command is usual, and
# trying again is safe (D334: a terminal command corrected after its error; only reads and ordinary changes)


def _corrected(turn: dict, name: str, given: dict, asked_at: float) -> bool:
    """F287 (12-02 22:38): is this call a corrected try of the step that failed (a wrong profile name), not the
    request's next step? The same tool and op with other arguments, asked after the failure was known, at most
    CORRECTED_TRIES times; never after a refusal, nor for a step that can't be taken back (a send, leaving a call)."""
    failed = turn.get("failed_call")
    return bool(failed and not failed["refused"] and failed["tries"] < CORRECTED_TRIES and asked_at >= failed["at"]
                and name == failed["name"] and name in CORRECTED_TOOLS and given.get("op") == failed["given"].get("op")
                and given != failed["given"] and _risks(name, given) <= {"view", "read", "change"})


FOR_EVERYONE = re.compile(r"\bfor (?:everyone|everybody|all)\b", re.I)  # the owner's words that end a call for everyone
NOT_SAID = re.compile(r"\b(?:not|never|without|dont)\b|n['’]t\b", re.I)  # "don't end it for everyone"


def _leave_unless_everyone(given: dict, said: str) -> dict:
    """F276 (12-02 13:19): Claude chose end_all for "end this meet for me", and a call ended for everyone can't be
    undone. Unless the user's own words say "for everyone" (or all), the brain's call step is turned into leaving
    (a copy)."""
    if FOR_EVERYONE.search(said) and not NOT_SAID.search(said):
        return given
    if given.get("op") == "call" and given.get("action") == "end_all":
        return {**given, "action": "leave"}
    if given.get("kind") == "web.call" and (given.get("args") or {}).get("op") == "end_all":
        return {**given, "args": {**given["args"], "op": "leave"}}
    return given


def _risks(name: str, given: dict) -> set[str]:
    """The risk classes of a tool call's actions (registry.RISKS): {"view"} only moves the view (F138: a workspace
    switch, focusing a window), {"read"} only looks (F274). {"change"} when it can't be told: WhatsApp and the
    screen agent run their own steps, and a call that makes no action is never taken for a harmless one."""
    if name in (orchestrator.WHATSAPP, orchestrator.ESCALATE) or (
            name == orchestrator.SCREEN_TOOL and given.get("op") == "agent"):
        return {"change"}
    try:
        found = orchestrator.tool_actions(name, given)
        if isinstance(found, str) or not found:
            return {"change"}
        specs = [(registry.get(action.kind), action) for action in found]
    except (ValueError, LookupError, KeyError, TypeError):
        return {"change"}
    return {spec.risk_of(action.args) if spec.risk_of else spec.risk for spec, action in specs}


ACTION_STEP = "action"  # a queued step that is already an Action (conversation.act_in_order), not a tool call


async def run_later(conv, steps: list) -> None:
    """F34: after your yes, the request's remaining steps, in order, each through the gate (it may ask again).

    Stops at the first step that fails or is refused. If a step asks its own question, the steps after it
    wait for that answer the same way. A WhatsApp step goes through its own tool and its words are told to
    Claude (they are written for Claude, not to be read aloud)."""
    for index, (name, given) in enumerate(steps):
        if name == ACTION_STEP:  # a ready-made Action (the parts of a rule request, D132): no tool to resolve
            outcome = await conv.act(given)
            if outcome.status == "asked":
                conv.later[outcome.token] = steps[index + 1:]
                return
            if outcome.status != "done":
                return
            continue
        if name == orchestrator.SCREEN_TOOL and given.get("op") in ("agent", "peek"):  # after the yes (v1.30, D177)
            text, failed = await (screen_agent if given["op"] == "agent" else screen_peek).tool(conv, given)
            orchestrator.note(f"After the user's yes, Jarvis ran the next step (screen agent): {text}")
            if failed:
                await conv.speak("The next step didn't work, so I stopped there.")
                return
            continue
        if name == orchestrator.WHATSAPP or name == orchestrator.ESCALATE:
            text, failed = await whatsapp.tool(conv, given) if name == orchestrator.WHATSAPP else ("", True)
            orchestrator.note(f"After the user's yes, Jarvis ran the next step ({name}): {text}")
            if failed:
                await conv.speak("The next step didn't work, so I stopped there.")
                return
            continue
        try:
            found = orchestrator.tool_actions(name, given)
        except (ValueError, LookupError, KeyError, TypeError) as error:
            logger.info("queued step %s could not run: %s", name, error)
            await conv.speak("I couldn't do the next step of that request, so I stopped there.")
            return
        if isinstance(found, str):  # an answer, not an action
            continue
        for action in found:
            outcome = await conv.act(action)  # spoken by conv.report, recorded for undo and "why?"
            logger.info("queued step %s -> %s", action.kind, outcome.status)
            if outcome.status == "asked":  # this step asks too: the rest waits for that answer
                conv.later[outcome.token] = steps[index + 1:]
                return
            if outcome.status != "done":
                return


async def _picture_to_phone(conv) -> None:
    """F345: Claude reading the screen for a phone's turn also sends that phone the picture, once a turn, so you see
    what it is talking about. Best effort: a phone that went offline only misses the picture."""
    turn = conv.current or {}
    asker = str(turn.get("origin") or "")
    if asker.startswith("remote:") and not turn.get("screen_sent"):
        turn["screen_sent"] = True
        await screen_peek.send(conv, {}, orchestrator.answering() or "claude", asker)


async def _run_step(conv, name: str, given: dict) -> tuple[str, bool]:
    """One tool call: its Actions through the gate, one after another. (text for the brain, is_error)."""
    if name == orchestrator.WHATSAPP:  # reads; a send becomes a whatsapp.send action through the gate there
        return await whatsapp.tool(conv, given)
    if name == orchestrator.SCREEN_TOOL and given.get("op") == "agent":  # v1.30: each of its clicks is a gate action
        return await screen_agent.tool(conv, given)
    if name == orchestrator.SCREEN_TOOL and given.get("op") == "peek":  # D177: words, or the picture to the phone
        return await screen_peek.tool(conv, given)
    if name == orchestrator.SCREEN_TOOL and given.get("op") == "click_text":  # F501: page tree, OCR, then the agent
        click = {"text": str(given.get("text") or ""), "ordinal": int(given.get("ordinal") or 0)}
        return orchestrator.tool_result([await screen_agent.click(conv, click, orchestrator.answering() or "claude")])
    if name == orchestrator.SCREEN_TOOL and given.get("op") in ("read", "describe"):
        await _picture_to_phone(conv)
    if name == TERMINAL and (over := _terminal_step(conv)):
        return over, True
    if name == orchestrator.ESCALATE and orchestrator.can_escalate():
        if conv.current is not None:
            conv.current["escalate"] = str(given.get("task") or "").strip() or "the user's last request"
        return "Handed to the stronger model, which answers next. Say nothing more.", False
    try:
        found = orchestrator.tool_actions(name, given)
    except (ValueError, LookupError, KeyError, TypeError) as error:
        # F240: a call the tool can't turn into actions was told only to the brain, so the log never said why a
        # turn failed. The op and the argument names are logged, never the values (they may be your words)
        logger.warning("tool %s (%s) could not run: %s: %s (op %r, args %s)", name, orchestrator.answering(),
                       type(error).__name__, error, (given or {}).get("op", ""), sorted(given or {}))
        return f"{NOT_RUN}: {error}", True
    if isinstance(found, str):  # find_action (or an escalation that isn't possible): a plain answer
        return found, False
    # mutating actions run one by one, never together (Kayra: a concurrent batch once typed into
    # the wrong window); the gate checks each one on its own
    outcomes = []
    # F372: the turn this call belongs to. The call runs outside the turn's task, so a press that cuts the turn off
    # doesn't stop it, and conv.current may be the NEXT turn by the time it finishes
    turn = conv.current
    for action in found:
        if (conv.current or {}).get("guest"):  # hands-free: a voice that isn't yours (the gate refuses changes)
            action.origin = "guest"
        outcomes.append(await conv.gate.submit(action))
        learning.acted(conv, action, outcomes[-1], turn)  # for follow-ups, "why?" and the learned fast path
    conv.bus.publish("tool", name=name, results=[o.status for o in outcomes])
    logger.info("tool %s (%s) -> %s", name, orchestrator.answering(), [o.status for o in outcomes])
    return orchestrator.tool_result(outcomes)


# ---------- the terminal loop (v1.48, D334) ----------

TERMINAL = "shell"  # the brain's terminal tool (actions/terminal.py)
TERMINAL_STEPS = 20  # commands in one request: a loop that needs more is work for a Claude Code session
TERMINAL_S = 180  # and about 3 minutes from its first command
WORKING = "Working on it in the terminal…"


def _terminal_step(conv) -> str:
    """Count one terminal step of the request in progress: '' while it may run, the brain's words when the request has
    used up TERMINAL_STEPS or TERMINAL_S. The first step shows a short "working on it" line on the screens."""
    turn = conv.current if conv.current is not None else {}
    used = turn.setdefault("terminal", {"steps": 0, "since": time.monotonic()})
    used["steps"] += 1
    if used["steps"] == 1:
        conv.bus.publish("caption", who="jarvis", text=WORKING)
    if used["steps"] > TERMINAL_STEPS or time.monotonic() - used["since"] > TERMINAL_S:
        return (f"NOT DONE: this request has used the terminal's limit ({TERMINAL_STEPS} commands or about "
                f"{TERMINAL_S // 60} minutes). Stop here: tell the user in a sentence how far you got, and offer to "
                "hand the rest to a Claude Code session they can watch.")
    return ""


SHUTDOWN_GRACE_S = 0.5  # F427: the brain may end a moment before Jarvis itself marks that it is shutting down


async def _shutting_down(conv) -> bool:
    """Is Jarvis shutting down? F427 (12-12, a Mac): Jarvis was quit while answering and said "the brain process
    stopped: no details; Groq is paused". Quitting ends the brain's process at the same moment as Jarvis's own, so
    a failure is checked again after a short wait before it is said."""
    for wait in (0.0, SHUTDOWN_GRACE_S):
        await asyncio.sleep(wait)
        if conv.state.facts.get("stopping"):
            logger.info("the brain ended while Jarvis shuts down: nothing is said")
            return True
    return False


async def _fail(conv, message: str) -> None:
    """Say a failure with the fail sound (the desktop character crashes its head); the turn is saved as failed."""
    conv.mishap("failed")
    if conv.current is not None:
        conv.current["step_failed"] = True  # F273: the request was not answered, so the turn is not "done"
    if conv.speech:
        await conv.speech.earcon("fail")
    await conv.speak(message)
