"""Follow-up questions in the answer reader (D234): ask about the answer on screen and get replies below it, like a
chat on Claude's or ChatGPT's site, without sending the screen again.

    conv.begin(reader_chat.ask(conv, file, "why is the counter 2?"), "overlay", "typed")   # ipc/reader.py
    reader_chat.LIVE                       -> the follow-up being answered: {name, question, reply, phase, error}
    reader_chat.thread(answer_text)        -> (the first answer, [(question, reply), …])
    await reader_chat.listen(conv, "start") / "stop" / "cancel"   # the box's mic (D235), ipc/reader.py

The thread lives in the answer's own file (~/.jarvis/data/answers/answer-….md, written by brain_turn): each finished
follow-up is added at its end as a rule, the question quoted after "You asked:", and the reply, so the web reader and
any Markdown viewer still show it sensibly:

    ---

    > **You asked:** why is the counter 2?

    The reply, Markdown with LaTeX …

Context: the brain is told the whole thread (the first request, its answer and the follow-ups so far) with every
follow-up, in its snapshot (orchestrator.focus), not in the request's own words. So it never depends on what the Claude
process still remembers (it restarts after ~25 k tokens or when idle, and the 20 answers go back days), and the carried
"recent exchanges" (agent.py keep_recent) stay small. The screen picture is never sent again: the saved answer already
has the question written out ("## Question", prompts.FULL_ANSWER).

A follow-up is the conversation's turn (a voice request or Stop replaces it, the bot shows it thinking, History lists
it), but nothing is spoken: the reply is only for the reader. While it is written, LIVE holds it and "reader_chat"
events (at most LIVE_S apart) tell Reader.qml to ask for it (reader_live); when it ends, it is added to the file.

The mic (D235): the box's mic button speaks a follow-up instead of typing it. It uses Jarvis's one listener (the same
engines, name repair and Hinglish as Super+Z; hands-free's open mic when that is on), but its words go into the box
instead of becoming a request: live as you speak (the "partial" events every UI already gets), then the final text in
a "reader_listen" event. It ends when you tap the mic again, after END_SILENCE_S of quiet once you have spoken, or
after MAX_S. With ui.reader_voice_send on, the reader sends the words by itself when it ends; off, they wait in the
box for you to check and press Enter.
"""

import asyncio
import contextlib
import re
import time
from pathlib import Path

from jarvis.brain import orchestrator
from jarvis.core import config, log, paths
from jarvis.services import brain_turn
from jarvis.stt.listen import quiet

logger = log.get("brain")

LIVE_S = 0.25  # reader_chat events while the reply is written: at most 4 a second (each one re-renders the reply)
QUESTION_CHARS = 4000  # a longer question is cut: it is typed, and the whole thread goes along anyway
THREAD_CHARS = 30_000  # ~8 k tokens of thread told to the brain; a longer one keeps its start and its newest end
HEAD_CHARS = 12_000  # … the start (the request and most of the first answer) and the rest from the end
FOCUS = "reader_thread"  # orchestrator.focus name: told in this follow-up's snapshot, forgotten when it ends
FOCUS_S = 900  # a turn longer than this would be cut anyway; the focus is cleared at the end in any case

# one follow-up in the file: the rule, the quoted question (no blank line inside it: see quoted), a blank line
FOLLOW = re.compile(r"\n\n---\n\n> \*\*You asked:\*\* (.*?)\n\n", re.S)

RULES = ("The user is reading this conversation in the answer reader beside their work and has typed a follow-up "
         "question about it (their words follow, outside the snapshot). Answer the follow-up for the reader only: "
         "Markdown with LaTeX formulas, like your earlier answer; no spoken sentence first and no "
         f"{orchestrator.FULL_MARK} line. Don't repeat the question or the earlier answer: build on them. Fit the "
         "length to the follow-up (a short question gets a short answer). Don't look at the screen: everything needed "
         "is in this conversation, unless the user asks about what is on their screen now.")

# the follow-up being answered (one at a time: a new request cancels the old turn first)
LIVE: dict = {"name": "", "question": "", "reply": "", "phase": "", "error": ""}


# ---------- the thread in the answer's file ----------

def quoted(question: str) -> str:
    """The question as the quote after "You asked:": every line after the first starts with "> ", and an empty line
    is a bare ">" so the quote never has a blank line (a blank line ends it, see FOLLOW)."""
    lines = question.strip().splitlines()
    return "\n".join([lines[0], *(f"> {line}" if line.strip() else ">" for line in lines[1:])])


def thread(text: str) -> tuple[str, list[tuple[str, str]]]:
    """An answer's text (without its "# request" line) -> (the first answer, [(question, reply), …] in order)."""
    parts = FOLLOW.split(text)
    turns = [(re.sub(r"\n> ?", "\n", parts[i]).strip(), parts[i + 1].strip()) for i in range(1, len(parts) - 1, 2)]
    return parts[0].strip(), turns


def add(file: Path, question: str, reply: str) -> None:
    """Add a finished follow-up at the end of the answer's file (written whole and atomically, private like it)."""
    content = file.read_text(encoding="utf-8").rstrip("\n")
    paths.write_text_atomic(file, f"{content}\n\n---\n\n> **You asked:** {quoted(question)}\n\n{reply.strip()}\n")


def context(content: str) -> str:
    """What the brain is told with a follow-up: the rules and the whole thread so far, as data. A very long thread
    keeps its start (the request and the first answer) and its newest part, so the latest exchange is never lost."""
    if len(content) > THREAD_CHARS:
        tail = THREAD_CHARS - HEAD_CHARS
        content = f"{content[:HEAD_CHARS]}\n\n[… part of the conversation left out …]\n\n{content[-tail:]}"
    return f"{RULES}\nThe conversation so far:\n{orchestrator.untrusted(content, 'answer reader')}"


def shown(written: str) -> str:
    """What of the brain's words goes in the reader: all of it, or what follows FULL_MARK if it wrote one anyway (the
    part before is a spoken line). The start of a mark still arriving is held back, so it never flashes up."""
    mark = orchestrator.FULL_MARK
    if mark in written:
        before, after = written.split(mark, 1)
        return after.strip() or before.strip()
    for size in range(len(mark) - 1, 0, -1):  # "…===FU": maybe the start of the mark
        if written.endswith(mark[:size]):
            return written[:-size].rstrip()
    return written.strip()


# ---------- asking ----------

def _publish(conv, phase: str, **facts) -> None:
    """Update LIVE and tell the reader (it asks for the rendered reply itself: reader_live)."""
    LIVE.update(phase=phase, **facts)
    conv.bus.publish("reader_chat", phase=phase, name=LIVE["name"])


async def ask(conv, file: Path, question: str) -> None:
    """Answer one follow-up about the answer in `file`, silently, and add it to the file. Runs as the conversation's
    turn; a cancel (a new request, the reader's stop) keeps what was written so far, marked "(stopped)"."""
    question = question.strip()[:QUESTION_CHARS]
    LIVE.update(name=file.name, question=question, reply="", error="")
    _publish(conv, "thinking")
    conv.mark("decided", text=question, tier="reader", action="follow_up")  # History: "follow_up" in the reader
    conv.state.update(turn="thinking")  # the bot's thinking pose
    # 1. the whole thread, told in the snapshot for this follow-up only. Read right here (a few KB): no await may come
    # between "thinking" and the try below, or a stop there would leave the reader showing "Thinking…" for good
    try:
        content = file.read_text(encoding="utf-8")
    except OSError as error:
        _publish(conv, "failed", error=f"the answer can't be read ({error.strerror or error})")
        return
    orchestrator.focus(FOCUS, context(content), FOCUS_S)
    written, last = "", 0.0
    try:
        # 2. the brain that answers questions (Sonnet by default, D226), its words gathered, never spoken
        events = orchestrator.think(f"(A follow-up typed in the answer reader.) {question}",
                                    lambda name, given: brain_turn.run_tool(conv, name, given),
                                    hard=orchestrator.questions_sonnet())
        async with contextlib.aclosing(events):  # F30: a cancelled follow-up closes the brain's stream at once
            async for kind, value in events:
                if kind == "provider":
                    conv.bus.publish("brain", name=value)  # the companion's "thinking hard" pose for sonnet
                elif kind == "text":
                    conv.mark("first_text")
                    written += value
                    LIVE["reply"] = shown(written)
                    if time.monotonic() - last >= LIVE_S:  # the reader re-renders on each: not on every token
                        last = time.monotonic()
                        _publish(conv, "writing")
                elif kind == "tool":
                    conv.state.update(turn="working")
                elif kind == "done":
                    conv.mark("brain_done", brain=value)
    except asyncio.CancelledError:
        # 3a. stopped (the reader's stop, or a new request): what was written stays, marked, so the thread shows what
        # you saw; stopped before any words, nothing is saved and the reader puts the question back in its box
        if reply := shown(written):
            with contextlib.suppress(OSError):
                add(file, question, f"{reply}\n\n*(stopped)*")
            _publish(conv, "stopped", reply="")
        else:
            _publish(conv, "failed", error="stopped before an answer came")
        raise
    except orchestrator.BrainError as error:
        logger.warning("reader follow-up failed: %s", error)
        _publish(conv, "failed", error="my Claude usage limit is reached" if error.limited else str(error))
        conv.mishap("failed")
        return
    finally:
        orchestrator.focus(FOCUS, "")
    # 3b. finished: added to the thread, then the reader shows the file again
    reply = shown(written)
    if not reply:
        _publish(conv, "failed", error="no answer came back")
        return
    try:
        await asyncio.to_thread(add, file, question, reply)
    except OSError as error:
        _publish(conv, "failed", error=f"the reply couldn't be saved ({error.strerror or error})")
        return
    conv.mark("replied", reply=reply[:200])
    _publish(conv, "done", reply="")


# ---------- the mic (D235) ----------

CHECK_S = 0.1  # how often the mic's new audio is looked at
END_SILENCE_S = 1.5  # quiet this long after speaking = done (longer than hands-free's 0.7 s: a question has pauses)
NO_SPEECH_S = 8.0  # nothing said this long after the tap = never mind
MAX_S = 90.0  # a spoken question longer than this is cut (it is kept, and can be finished by typing)
LISTEN: dict = {"task": None, "end": None, "drop": False}  # the running listen, its "end now" event, discard it


def listening() -> bool:
    """Is the reader's mic open now?"""
    task = LISTEN["task"]
    return task is not None and not task.done()


async def listen(conv, op: str) -> dict:
    """The box's mic: op "start" opens it, "stop" ends it now (its words come in a reader_listen event), "cancel"
    ends it and drops the words. Returns {state, send}: send is ui.reader_voice_send, so the reader knows what
    ending will do. Raises RuntimeError when the microphone is in use or can't be opened."""
    send = bool(config.get("ui.reader_voice_send"))
    if op in ("stop", "cancel"):
        if listening():
            LISTEN["drop"] = op == "cancel"
            LISTEN["end"].set()
        return {"state": "stopping", "send": send}
    # 1. one mic: never while Super+Z, the wake word or the reader itself already has it
    if listening() or conv.listener.listening:
        raise RuntimeError("the microphone is in use")
    await conv.cancel("overlay")  # like Super+Z: whatever Jarvis is saying stops
    source = conv.handsfree.open_tap(ends_itself=False) if conv.handsfree.on else None  # its open mic, ended here
    try:
        await conv.listener.start(source)
    except RuntimeError:
        if source is not None:
            conv.handsfree.close_tap()
        raise
    conv.state.update(mic_open=True)  # the bot listens, as for Super+Z
    if conv.speech:
        asyncio.create_task(conv.speech.earcon("listen"))
    # 2. the watch that ends it, running on its own (not a turn: the follow-up it may lead to is the turn)
    LISTEN.update(end=asyncio.Event(), drop=False)
    # from where the audio is now: the watch starts a moment later, and words in between must count
    LISTEN["task"] = asyncio.create_task(_watch(conv, source is not None, len(conv.listener.audio)))
    conv.bus.publish("reader_listen", phase="listening", send=send)
    return {"state": "listening", "send": send}


async def _watch(conv, tapped: bool, seen: int) -> None:
    """Keep the mic open until a tap, the quiet after speaking, nothing said, or MAX_S; then get the words and hand
    them to the reader (reader_listen: done with text, or failed with why). seen: audio bytes before the mic opened."""
    started = last_speech = time.monotonic()
    spoke = False
    try:
        # 1. look at the new audio every CHECK_S (the speech engines get it as it comes, so this only decides when)
        while conv.listener.listening:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(LISTEN["end"].wait(), CHECK_S)
                break  # tapped
            now, new = time.monotonic(), conv.listener.audio[seen:]
            seen = len(conv.listener.audio)
            if new and not quiet(new):
                spoke, last_speech = True, now
            if (spoke and now - last_speech >= END_SILENCE_S) or (not spoke and now - started >= NO_SPEECH_S) \
                    or now - started >= MAX_S:
                break
        if not conv.listener.listening:  # Super+Z took the mic over: its own turn has the words now
            conv.bus.publish("reader_listen", phase="failed", error="the talk key took the microphone")
            return
        # 2. the final words: the same engines, repair and checks as a Super+Z turn
        heard = await conv.listener.stop()
    finally:
        if tapped:
            conv.handsfree.close_tap()  # the mic goes back to the wake word
        conv.state.update(mic_open=False)
    if LISTEN["drop"]:
        conv.bus.publish("reader_listen", phase="cancelled")
        return
    if heard.mic.get("verdict", "ok") not in ("ok", "no audio"):
        conv.bus.publish("log", level="warning", text=f"microphone: {heard.mic['verdict']}")
    if not heard.text:  # said plainly in the reader, never spoken (F215: offline is not "didn't catch that")
        conv.bus.publish("reader_listen", phase="failed",
                         error="speech is unavailable: no internet" if heard.offline else "I didn't catch that")
        return
    logger.info("reader mic heard %r (%s)", heard.text, heard.engine)
    conv.bus.publish("reader_listen", phase="done", text=heard.text, send=bool(config.get("ui.reader_voice_send")))
