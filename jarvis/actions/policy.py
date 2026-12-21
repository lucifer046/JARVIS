"""The policy: ALLOW, COUNTDOWN, FINGERPRINT, CONFIRM or DENY for an action. Plain code, no model (safety.md §1).

The answer depends on the action's risk class, your safety level, and who asked (D128, D174):
               read    view    change    loss        floor       always      deny
  ask          ALLOW   ALLOW   CONFIRM   CONFIRM     CONFIRM     CONFIRM     DENY
  task         ALLOW   ALLOW   ALLOW     CONFIRM     CONFIRM     CONFIRM     DENY     (default)
  free         ALLOW   ALLOW   ALLOW     COUNTDOWN   COUNTDOWN   COUNTDOWN*  DENY
COUNTDOWN: Jarvis says what it is about to do and waits COUNTDOWN_S; "stop" or a key press cancels it
(services/controls.py countdown). D174 (2026-11-24, owner: "for free mode it shouldn't ask me questions", F166):
at "free" nothing asks yes or no, except two things that still ask at every level:
  - deleting or moving your files (FILES_ALWAYS_ASK: trash, delete, organize, move), once for all of them (F373);
  - * a click that spends money (Pay, Buy, Order, Checkout …: money_words).
A paired phone (origin "remote:<id>", v1.28) may use "free" too, but its countdown is a FINGERPRINT: no spoken
countdown (nobody at the PC may hear it, D163) and no question; the phone opens its fingerprint prompt at once and
the action runs on a signed yes. At "task" and "ask" a phone's risky actions ask as before (yes needs the
fingerprint). "deny" is never done. A terminal command line is judged first by what it does (D334, v1.48, in
actions/terminal.py): read runs, an ordinary change runs at task and free, a loss is said first at "free" and asked
at the others, sudo, system folders and downloads ask at every level; only the owner's own requests get it.
The level you choose, "free" too, stays after a restart (D150, owner's choice).
The proactive mind (origin "proactive", D325): what Jarvis does by its own idea, nobody having asked. A change
follows your level as usual (it runs at task and free, asks at ask); anything that could lose work (loss, floor,
always) asks yes or no at every level, never a countdown: you may not be looking when it starts.
READ_BACK (D182, owner's rule 2026-11-26): a prompt to a coding agent is shown for COUNTDOWN_S at "free" (nothing
spoken: the owner reads it on a screen and says "stop" if it's wrong) and read back as a question at task and ask.
D186 (owner, 2026-11-26): from the phone at "free" it is the same 3-second showing (on the phone too, where Stop
cancels it), not a fingerprint: nothing is spoken at the PC, so D174's reason for the fingerprint doesn't apply.
"""

from dataclasses import dataclass

from jarvis.actions import terminal
from jarvis.actions.registry import Action, Spec

# D182: words a coding agent will act on are read back or shown first; D191: so are words typed into Claude Desktop;
# F212: so is the choice picked in an agent's question (it may be "Yes, I trust this folder")
READ_BACK = ("agent.start", "agent.prompt", "agent.answer", "claudedesktop.prompt")
LEVELS = ("ask", "task", "free")
PROACTIVE = "proactive"  # D325: the origin of what the mind (or another part) does by itself
PROTECTED_SETTINGS = {"safety.level"}  # only you change these (UI, ctl, a spoken control word) — never an action
PROTECTED_SECTIONS = ("phone.", "keys.")  # v1.28 (D163): every phone setting too (who may reach Jarvis, which
# folders); D218: your keyboard shortcuts (they belong to the PC in front of you)


def protected(key) -> bool:
    """True for a setting only you may change (never an action, never a phone)."""
    return key in PROTECTED_SETTINGS or str(key).startswith(PROTECTED_SECTIONS)

# v1.48 (D334): the terminal's rules are in actions/terminal.py (it judges each command by what it does). Only the
# owner's own requests get it: never what Jarvis does by itself, WhatsApp's runner, a scheduled send or a guest voice
NO_TERMINAL = {PROACTIVE, "whatsapp", "later", "guest"}

# D174 (owner's rule, F166): what still asks yes or no at "free". Deleting or moving files ("from my file system")…
FILES_ALWAYS_ASK = {"files.trash", "files.delete", "files.organize", "files.move"}
# D183, the no-cheat rule: these are "always" only while they would loosen a used-up work limit (actions/day.py),
# and then they ask yes or no at every level: no countdown at "free" that runs by itself
LIMIT_KINDS = {"jarvis.setting", "worktime.today_off"}
# F459 (a friend's Mac, 12-17): "close all the apps" was counted down and done during a Meet call. While another app
# holds the microphone (a call, most likely), closing everything asks yes or no at every level: no countdown.
CALL_ASKS = {"windows.close_all"}


def in_call() -> bool:
    """Is another app recording from a microphone now (a call)? False when that can't be told."""
    from jarvis.hands import media  # here, not at the top: only close-all needs it, and only when asked

    try:
        return bool(media.mic_user())
    except Exception:  # can't tell: never block the gate on it
        return False
# … and a click that spends money: these words in what is clicked (Send, Delete, Post … only count down at "free")
MONEY_WORDS = {"pay", "buy", "purchase", "order", "checkout", "subscribe", "donate", "payment"}


def money_words(action: Action) -> bool:
    """Does this action click or press something that spends money ("Pay now", "Place order", "Buy")?"""
    text = " ".join(str(v) for v in action.args.values() if isinstance(v, str)).lower()
    words = set("".join(c if c.isalnum() else " " for c in text).split())
    return bool(words & MONEY_WORDS)


@dataclass
class Verdict:
    """The policy's answer for one action."""
    decision: str  # ALLOW | COUNTDOWN | FINGERPRINT | CONFIRM | DENY
    reason: str


def classify(action: Action, spec: Spec, level: str) -> Verdict:
    """ALLOW / COUNTDOWN / FINGERPRINT / CONFIRM / DENY for `action` at safety `level` (ask | task | free)."""
    verdict = _classify(action, spec, level)
    if action.origin == PROACTIVE and verdict.decision == "COUNTDOWN":  # D325: nobody asked for it, so it asks
        return Verdict("CONFIRM", f"{verdict.reason}; Jarvis's own idea: asked first")
    if verdict.decision == "COUNTDOWN" and action.origin.startswith("remote:") and spec.kind not in READ_BACK:
        # D174: a phone's countdown would be spoken at the PC, where nobody may hear it; the owner's fingerprint on
        # the phone stands in for it (the phone opens its prompt by itself; no yes-or-no question). D186: a coding-agent
        # prompt keeps its silent 3-second showing instead (nothing is spoken; the phone shows it, with Stop)
        return Verdict("FINGERPRINT", f"{verdict.reason}; from the phone: your fingerprint, no question")
    return verdict


def _uninstalls(args: dict) -> bool:
    """v1.40 (D272): do an action's words start Jarvis's uninstall ("uninstall.sh", "jarvis uninstall")? Typing them
    into a terminal or a coding agent's prompt would get round the shell's deny list."""
    words = " ".join(str(value) for value in args.values()).lower()
    return "uninstall.sh" in words or "jarvis uninstall" in words or "run.py uninstall" in words


def _classify(action: Action, spec: Spec, level: str) -> Verdict:
    """The verdict as if asked at the PC (classify turns a phone's COUNTDOWN into FINGERPRINT)."""
    if level not in LEVELS:
        level = "ask"  # an unknown level is treated as the safest one
    risk = spec.risk_of(action.args) if spec.risk_of else spec.risk
    if _uninstalls(action.args):  # v1.40: not typed into a terminal or an agent's prompt either
        return Verdict("DENY", "only you can uninstall Jarvis, in your own terminal")
    if spec.kind == "jarvis.setting" and protected(action.args.get("key")):
        return Verdict("DENY", f"{action.args.get('key')} can only be changed by you directly")
    if spec.kind == "shell.run":  # D334: judged by what the line does; the table below then decides as for any action
        if action.origin in NO_TERMINAL:
            return Verdict("DENY", "the terminal is only for your own requests, never for Jarvis's own ideas, "
                                   "WhatsApp or a voice that isn't yours")
        risk, why = shell_risk(str(action.args.get("command", "")))
        if risk == "deny":
            return Verdict("DENY", why)
        if risk == "always":  # sudo, a system folder, a download or a send: a yes or no at every level
            return Verdict("CONFIRM", why)
        if risk == "loss" and level == "free":
            return Verdict("COUNTDOWN", f"{why}; safety level 'free': said first, and 'stop' cancels it")
        if risk == "loss":
            return Verdict("CONFIRM", why)
    if risk == "deny":
        return Verdict("DENY", f"{spec.title}: Jarvis never does this")
    if action.origin == "guest" and risk != "read" and spec.kind.startswith("whatsapp."):
        # words sent in your name to other people: never on an unrecognised voice, not even asked (D94)
        return Verdict("DENY", "only your own voice can send or delete WhatsApp messages; press Super Z")
    if action.origin == "guest" and risk != "read":
        # hands-free heard a voice it couldn't match to yours (v1.17, D67). F4 (D127): the owner's own voice
        # failed the check 10 times out of 10, so a flat refusal locked them out. Now it asks instead, and the
        # question can only be answered by a key or a button (Super Y, Yes on the overlay, or Super Z + "yes"):
        # someone else talking near the mic still can't change anything, because a guest's "yes" is refused.
        return Verdict("CONFIRM", "voice not recognised: a key or a button must answer")
    if spec.kind in FILES_ALWAYS_ASK and risk != "read":  # D174: your files are deleted or moved: asks at every level
        return Verdict("CONFIRM", f"{spec.title}: deleting or moving your files always asks")
    if spec.kind in READ_BACK:  # D182: the owner checks the exact words an agent will act on
        if level == "free":
            return Verdict("COUNTDOWN", "safety level 'free': shown for 3 s, and 'stop' cancels it")
        return Verdict("CONFIRM", "a prompt to a coding agent is read back first")
    if spec.kind in CALL_ASKS and "*" not in (action.args.get("keep") or []) and in_call():
        return Verdict("CONFIRM", "an app is using the microphone (a call?): closing everything asks first")
    if risk == "always" and spec.kind in LIMIT_KINDS:
        return Verdict("CONFIRM", "your work time is used up today: loosening the limit asks first")
    if risk == "always":
        # D174: Send, Delete, Post … only count down at "free" (not for WhatsApp's own auto runner: it keeps a draft)
        if level == "free" and not money_words(action) and action.origin != "whatsapp":
            return Verdict("COUNTDOWN", "safety level 'free': said first, and 'stop' cancels it")
        return Verdict("CONFIRM", f"{spec.title}: always asks" + (" (it spends money)" if money_words(action) else ""))
    if risk == "floor":  # D129 (owner's choice): at "free" said first, and "stop" cancels it
        # ... except WhatsApp's own auto runner (origin "whatsapp"): a send that broke a limit is never counted down
        # and sent; it asks, and the runner then keeps it as a draft (services/whatsapp_auto.py)
        if level == "free" and action.origin != "whatsapp":
            return Verdict("COUNTDOWN", "safety level 'free': said first, and 'stop' cancels it")
        return Verdict("CONFIRM", f"{spec.title}: asks (data could be lost, or it reaches other people)")
    if risk == "loss":  # D128: unsaved work in one app could be lost
        if level == "free":
            return Verdict("COUNTDOWN", "safety level 'free': said first, and 'stop' cancels it")
        return Verdict("CONFIRM", f"{spec.title}: unsaved work could be lost, so it asks")
    if risk == "change" and level == "ask":
        return Verdict("CONFIRM", "safety level 'ask': every change is confirmed")
    return Verdict("ALLOW", f"{risk} action at level '{level}'")  # read and view always; change below "ask"


def shell_risk(command: str) -> tuple[str, str]:
    """('read' | 'change' | 'loss' | 'always' | 'deny', why) for a command line (actions/terminal.py, D334)."""
    return terminal.judge(command)
