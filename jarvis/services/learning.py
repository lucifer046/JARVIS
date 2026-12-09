"""Learning from you, and explaining itself: the learned fast path, corrections, "why?" and "that was wrong".

    learning.acted(conv, action, outcome)     # every action of a turn is noted (follow-ups, "why", learning)
    learning.after_turn(conv, record, status) # a finished Claude turn may teach the fast path (D49)
    learning.explain(conv)                    # "Why did you do that?" -> a short spoken answer
    await learning.wrong(conv, "voice")       # "That was wrong" -> noted, shortcut dropped, Claude told
    learning.correct(conv, heard, meant, origin)  # "No, I said Rekha" -> the name is remembered

Plain functions on the Conversation (services/conversation.py), split out to keep that file small.
The learning itself lives in the brain (brain/fastpath/learned.py, reached through the orchestrator);
this file decides WHEN to learn: only from a Claude turn that ran exactly one action without a question.
"""

from jarvis.actions import registry
from jarvis.actions.gate import Outcome
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.core import log
from jarvis.services import coding, history

logger = log.get("learning")

WHY = {  # how each brain came to answer, in words (for "why did you do that?")
    "control": "That's one of my fixed control words.",
    "rule": "That matches one of my built-in commands, so I didn't need to think about it.",
    "learned": "Claude answered that sentence the same way three times before, so I've learned it and did it "
               "straight away, without asking Claude.",
    "claude": "I asked Claude, and Claude decided what to do.",
    "sonnet": "It needed harder thinking, so I asked Claude Sonnet, the stronger model.",
    "coding": "It was about your coding agents, so my coding desk answered: Claude in a conversation of its own.",
    "groq": "Claude couldn't answer just then, so Groq's model answered instead.",
    "agent": "I tried my brains, but none of them could answer it.",
    "talk": "You were talking straight to a coding agent, so I passed your words to it.",
    "placeholder": "None of my brains could answer it, so I told you why.",
}
MODELS = ("claude", "sonnet", "coding", "groq")  # tiers where a model brain answered
NOT_EXPLAINED = {"why", "wrong", "repeat", "cancel", "ping", "status"}  # control words "why?" looks past


# ---------- noting what each turn did ----------

def acted(conv, action: Action, outcome: Outcome, turn: dict | None = None) -> None:
    """Note one finished action in the current turn (for "why", learning) and for follow-ups ("close it").

    turn: the turn the action was asked in, when it may finish after that turn (a brain's tool call). F372
    (12-09 20:03): a phone press cut off "play Kesariya" while its song was still starting; Claude's tool call runs
    outside the turn, so 4 s later the play was written into the NEXT turn ("close YouTube"). An action whose turn
    is over is now only logged; it still counts for follow-ups ("close it")."""
    coding.follow(conv, action, outcome)  # v1.34: a prompt to a coding agent: say when it's done
    if outcome.status == "done":
        orchestrator.acted_on(action.kind, action.args)
    if conv.current is None:
        return
    if turn is not None and turn is not conv.current:
        logger.info("%s finished (%s) after its turn %r ended; not added to the turn now running", action.kind,
                    outcome.status, str(turn.get("text") or "")[:60])
        return
    try:  # F369: the words said before it ran; describe() now could see a changed machine
        said = action.said or registry.get(action.kind).describe(action.args)
    except KeyError:
        said = action.kind
    # saved with the turn: kind, how it ended, and the action in words (argument values only in words)
    conv.current.setdefault("actions", []).append({"kind": action.kind, "status": outcome.status, "said": said})
    # kept in memory only, for learning: the exact action
    conv.current.setdefault("raw_actions", []).append((action.kind, dict(action.args), outcome.status))


def after_turn(conv, record: dict, status: str) -> None:
    """A turn ended: a learned answer is checked; a simple Claude answer is counted towards learning it."""
    raw, text = record.get("raw_actions") or [], record.get("text") or ""
    if record.get("tier") == "learned" and text:
        orchestrator.learned_used(text, status == "done" and bool(raw) and raw[0][2] == "done")
    # Claude teaches the fast path (D49); a backup brain's choice isn't trusted enough
    elif (record.get("tier") in ("claude", "sonnet") and status == "done" and len(raw) == 1
          and raw[0][2] == "done"):
        row = orchestrator.learn(text, raw[0][0], raw[0][1])  # "done" straight from submit = no question asked
        if row and row["learned"] and row["hits"] == row["needed"]:
            logger.info("learned %r -> %s", row["sentence"], row["kind"])
            conv.bus.publish("learned", sentence=row["sentence"], kind=row["kind"])
            conv.bus.publish("log", level="info", text=f"learned: \"{row['sentence']}\" now works instantly")


# ---------- "why did you do that?" / "that was wrong" ----------

def last_turn(conv) -> dict | None:
    """The newest finished turn worth talking about (skips "why", "repeat", "stop" …)."""
    for turn in reversed(conv.history):
        if turn.get("tier") != "control" or turn.get("action") not in NOT_EXPLAINED or turn.get("actions"):
            return turn
    return None


def explain(conv) -> str:
    """'You said "…". <how it was decided>. <what was done, asked or refused>.'"""
    turn = last_turn(conv)
    if not turn or not turn.get("text"):
        return "I haven't done anything yet."
    how = "You said yes to my question." if turn.get("action") == "yes" else WHY.get(turn.get("tier"), "")
    parts = [f"You said: {turn['text']}.", how]
    for action in turn.get("actions") or []:
        parts.append({"done": f"I did this: {action['said']}.",
                      "asked": f"I asked you first before I would {action['said']}.",
                      "denied": f"I refused to {action['said']}, because of my safety rules.",
                      }.get(action["status"], f"I tried to {action['said']}, but it didn't work."))
    if not turn.get("actions") and turn.get("tier") in MODELS:
        parts.append("It didn't change anything on your computer.")
    return " ".join(p for p in parts if p)


async def wrong(conv, origin: str, turn_id: str | None = None) -> str:
    """You said the last turn (or turn `turn_id`) was wrong: note it, stop it being learned, tell Claude."""
    if turn_id:  # from the History page: the turn may be older than the 200 kept in memory
        turn = next((t for t in [*conv.history, *history.read_jsonl("turns.jsonl")] if t.get("id") == turn_id), None)
    else:
        turn = last_turn(conv)
    if not turn or not turn.get("text"):
        return "There's nothing to correct yet."
    history.append_jsonl("feedback.jsonl", {"at": history.now(), "turn": turn.get("id"), "text": turn["text"],
                                            "tier": turn.get("tier"), "origin": origin, "verdict": "wrong"})
    conv.bus.publish("feedback", turn=turn.get("id"), verdict="wrong")
    tier = turn.get("tier")
    if tier == "learned":
        orchestrator.learned_block(turn["text"])
        reply = "Sorry. I've dropped that shortcut, so Claude will handle that sentence next time."
    elif tier in MODELS:
        orchestrator.learned_block(turn["text"])  # never learn an answer you called wrong
        orchestrator.note(f"The user said your answer to \"{turn['text']}\" was wrong.")
        reply = "Sorry. I won't learn that one, and I've told my brain."
    else:
        reply = "Sorry. That was one of my built-in commands; I've noted it so it can be fixed."
    if any(a["status"] == "done" for a in turn.get("actions") or []) and conv.gate.undo_stack:
        reply += " Say undo to put it back."
    logger.info("turn %s marked wrong by %s (%s)", turn.get("id"), origin, tier)
    return reply


# ---------- heard-text corrections ----------

def correct(conv, heard: str, meant: str, origin: str) -> str:
    """You told Jarvis what you really said: remember the name so it is heard right next time."""
    meant = meant.strip()
    if not meant:
        return "What should I have heard?"
    history.remember_correction(heard, meant, origin)
    conv.bus.publish("correction", heard=heard, meant=meant, origin=origin)
    logger.info("correction from %s: %r -> %r", origin, heard, meant)
    return f"Got it: {meant}. I'll listen for that."
