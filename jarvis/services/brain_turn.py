"""A model-brain turn: the reply spoken while it streams, and the brain's tool calls run through the gate.

    await brain_turn.think(conversation, "move my browser windows to workspace 3", "voice")
    await brain_turn.think(conversation, "solve the question on my screen", "voice", hard=True)
    text, failed = await brain_turn.run_tool(conversation, "window", {"op": "move_to_workspace", …})

Split out of services/conversation.py (size limit); these are plain functions on the Conversation.
- The reply is spoken clause by clause as it is written (D51): first words ~1-2 s after you stop talking.
- Which brain answers is the orchestrator's choice: Claude Haiku, Sonnet for hard requests, or a
  backup brain (Groq, the local model) when Claude can't answer (router.py). The turn is marked with
  the brain that really answered, for the Timeline, History and "why did you do that?".
- Tool calls become typed Actions that the ONE safety gate checks, runs, verifies and records for
  undo. Questions the gate asks are answered by you, never by a brain.
- Sonnet (T3) may need a picture of your window: privacy.screen_to_cloud decides (ask = a yes/no
  question first; the picture is taken when asked and only sent on your yes). Its full worked
  answer is shown on the Chat page and saved, not read aloud; only the short answer is spoken.
- Haiku can hand a request to Sonnet with its `escalate` tool; Sonnet answers right after it.
"""

import asyncio
import re
import time

from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.core import config, log, paths
from jarvis.hands import screen
from jarvis.hands import tools as hand_tools
from jarvis.services import learning, speaking, whatsapp

logger = log.get("brain")
NOT_SPOKEN = re.compile(r"[*#`]+")  # markdown marks a brain might still write: never read aloud


# ---------- starting a turn ----------

async def think(conv, text: str, origin: str, hard: bool = False, only: str | None = None,
                about_screen: bool | None = None) -> None:
    """Answer `text` with a model brain. A hard request about the screen may first ask to send a picture.

    only: one brain and no other (an escalation goes to Sonnet only). about_screen: None = decide from
    the words; an escalation passes what YOUR words said, since Haiku's task text may not mention it.
    """
    about_screen = orchestrator.wants_screen(text) if about_screen is None else about_screen
    setting = str(config.get("privacy.screen_to_cloud"))
    if hard and about_screen and setting != "never":
        try:  # taken now, while the window you mean is in front; kept in memory, sent only if allowed
            picture, title = await asyncio.get_running_loop().run_in_executor(None, screen.window_picture)
        except (hand_tools.Unavailable, RuntimeError, OSError) as error:
            logger.warning("no window picture: %s", error)
            picture, title = None, ""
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
    await answer(conv, text, hard=hard, only=only)


async def answer(conv, text: str, hard: bool = False, picture: bytes | None = None, only: str | None = None) -> None:
    """Ask the brains (orchestrator.think), speaking the reply as it streams. Failures are said plainly."""
    conv.state.update(turn="thinking")
    used: list[str] = []
    split = FullAnswer()
    if hard or only == "sonnet":  # Sonnet takes a few seconds: say so first (brain.md §5)
        await conv.speak("Let me think about that.")
        conv.state.update(turn="thinking")

    async def pieces():
        """The spoken text pieces; which brain answers, failovers, tool calls and timings noted on the way."""
        async for kind, value in orchestrator.think(text, lambda name, given: run_tool(conv, name, given),
                                                    hard, picture, only):
            if kind == "provider":
                conv.mark("brain", tier=value)  # the brain that really answers (the last one tried)
                conv.bus.publish("brain", name=value)  # the companion's "thinking hard" pose for sonnet
            elif kind == "failover":
                conv.bus.publish("log", level="warning", text=f"{value[0]} couldn't answer ({value[1]}); "
                                                              "trying the next brain")
            elif kind == "text":
                conv.mark("first_text")  # time to the first words (only the first counts)
                for piece in split.feed(value):
                    yield NOT_SPOKEN.sub("", piece)
            elif kind == "tool":
                used.append(value[0])
                conv.state.update(turn="working")
            elif kind == "done":
                conv.mark("brain_done", brain=value)
        if rest := split.end():
            yield NOT_SPOKEN.sub("", rest)

    try:
        reply = await speaking.say_stream(conv, pieces())
    except orchestrator.BrainError as error:
        logger.warning("model brains failed: %s", error)
        await _fail(conv, "I've reached my Claude usage limit, and no other brain could answer." if error.limited
                    else f"I couldn't answer that: {error}")
        return
    except hand_tools.Unavailable as error:
        await _fail(conv, f"My brain is unavailable: {error}.")
        return
    finally:
        conv.mark("tools", tools=used)
    if split.full.strip():
        await _show_full(conv, text, split.full.strip())
    escalation = (conv.current or {}).pop("escalate", None)
    if escalation:  # Haiku handed it over: Sonnet answers now (it may also ask to see your window)
        await think(conv, escalation, conv.current.get("origin", "voice") if conv.current else "voice",
                    hard=True, only="sonnet", about_screen=bool(orchestrator.SCREEN.search(text.lower())))
        return
    if not reply.strip() and not split.full.strip():  # only tools, nothing said: the done sound is enough
        if conv.speech and not conv.muted:
            await conv.speech.earcon("done")
        conv.mark("replied", reply="(done)")


# ---------- the full worked answer (Sonnet) ----------

class FullAnswer:
    """Splits a streamed reply at FULL_MARK: before it is spoken, after it is only shown.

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
        if orchestrator.FULL_MARK in self.held:
            spoken, self.full = self.held.split(orchestrator.FULL_MARK, 1)
            self.held, self.past_mark = "", True
            return [spoken]
        keep = len(orchestrator.FULL_MARK) - 1
        spoken, self.held = self.held[:-keep], self.held[-keep:]
        return [spoken] if spoken else []

    def end(self) -> str:
        """Whatever was held back, once the reply is complete."""
        held, self.held = self.held, ""
        return "" if self.past_mark else held


async def _show_full(conv, request: str, full: str) -> None:
    """Save the full answer (~/.jarvis/data/answers, private) and show it on the Chat page."""
    file = paths.folder("data") / "answers" / time.strftime("answer-%Y%m%d-%H%M%S.md")
    paths.write_text_atomic(file, f"# {request}\n\n{full}\n")
    conv.bus.publish("answer", text=full, file=str(file))
    await conv.speak("The full answer is on the Chat page.")


# ---------- tool calls ----------

async def run_tool(conv, name: str, given: dict) -> tuple[str, bool]:
    """One tool call from a brain: its Actions through the gate, one after another. (text for it, is_error)."""
    if name == orchestrator.WHATSAPP:  # reads; a send becomes a whatsapp.send action through the gate there
        return await whatsapp.tool(conv, given)
    if name == orchestrator.ESCALATE and orchestrator.can_escalate():
        if conv.current is not None:
            conv.current["escalate"] = str(given.get("task") or "").strip() or "the user's last request"
        return "Handed to the stronger model, which answers next. Say nothing more.", False
    try:
        found = orchestrator.tool_actions(name, given)
    except (ValueError, LookupError, KeyError, TypeError) as error:
        return f"error: {error}", True
    if isinstance(found, str):  # find_action (or an escalation that isn't possible): a plain answer
        return found, False
    # mutating actions run one by one, never together (Kayra: a concurrent batch once typed into
    # the wrong window); the gate checks each one on its own
    outcomes = []
    for action in found:
        if (conv.current or {}).get("guest"):  # hands-free: a voice that isn't yours (the gate refuses changes)
            action.origin = "guest"
        outcomes.append(await conv.gate.submit(action))
        learning.acted(conv, action, outcomes[-1])  # for follow-ups, "why?" and the learned fast path
    conv.bus.publish("tool", name=name, results=[o.status for o in outcomes])
    logger.info("tool %s (%s) -> %s", name, orchestrator.answering(), [o.status for o in outcomes])
    return orchestrator.tool_result(outcomes)


async def _fail(conv, message: str) -> None:
    """Say a failure with the fail sound."""
    if conv.speech:
        await conv.speech.earcon("fail")
    await conv.speak(message)
