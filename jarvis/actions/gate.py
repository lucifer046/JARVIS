"""The ONE safety gate: every action goes through Gate.submit() — policy, confirmation, run, verify, undo, audit.

    outcome = await gate.submit(Action("jarvis.setting", {"key": "voice.name", "value": "F2"}, "voice"))
    outcome.status:  done | failed | asked | denied

CONFIRM creates a single-use token (5 min, safety.md §3). Only the USER redeems it: Gate.answer() is
called by the daemon when you say/click/press yes or no, never by a model, and only from the origin
that asked or a local one; a paired phone's yes needs the owner's fingerprint signature (v1.28).
Everything is written to the audit log (~/.jarvis/logs/audit.jsonl): what kind, which decision and why,
who asked, how it ended. Argument values are NOT logged (they can be
messages, paths or commands); only their names.
"""

import asyncio
import json
import secrets
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace

from jarvis.actions import policy, registry
from jarvis.actions.registry import Action
from jarvis.core import config, log, paths
from jarvis.hands import desktop, system
from jarvis.hands import tools as hand_tools

logger = log.get("actions")
TOKEN_TTL_S = 300
UNDO_DEPTH = 10  # hands.md: the last 10 reversible actions …
QUIET_KINDS = ("share.start",)  # F103: a share takes ~10 s and the owner wants it silent until "started"
LEAVING_KINDS = ("power.action", "session.lock")  # D198 part 16: before these, what is still going on is said
SHOWN_KINDS = policy.READ_BACK  # D182: at "free" the prompt is shown on the screens for 3 s, nothing is spoken
SLOW_S = 2.5  # F49: an action still running after this long says "Working on it" once
# F522: work nobody is waiting for (a WhatsApp reply sent by itself, Jarvis's own idea) never says "Working on it":
# 12-21 an auto send took 8 s during a call and the line stayed on the screens with no request running
BACKGROUND_ORIGINS = {"whatsapp", "proactive"}
UNDO_MAX_AGE_S = 300  # … from the last 5 minutes (older ones are no longer what you mean by "undo")
LOCAL_ORIGINS = {"voice", "text", "ui", "cli", "overlay"}  # all on this PC: any of them may answer a question
SIGNED = "signed:"  # D175: a phone's change signed with the owner's fingerprint for exactly that command (ipc/phone.py)


def by_owner(origin: str) -> bool:
    """Is this the owner in person: at the PC, or on a paired phone with a fingerprint signature for this very
    change (D175)? Settings only the owner may change (WhatsApp modes, watching, limits …) check this."""
    return origin in LOCAL_ORIGINS or origin.startswith(SIGNED)
# F147: the origins of actions a brain (and the share helper it starts) makes for the request being answered. During
# a phone's turn they are relabelled with the phone's origin, so the phone's rules apply to them too
BRAIN_ORIGINS = {"claude", "sonnet", "coding", "groq", "local", "share"}
# WhatsApp is touched ONLY by the WhatsApp assistant (D94, whatsapp.md §9): these general actions click, type or
# copy in the focused window, so they are refused while it is WhatsApp (a typed Enter there sends a message
# past the community boundary, the modes and the read-back). Reading the screen and scrolling stay allowed.
TOUCHES_FOCUS = {"input.type", "input.keys", "mouse.click", "screen.click", "screen.copy_text"}
# D188: actions that work on what is shown. The screensaver is closed first (pictures close it themselves, in
# hands/screen.py), so Jarvis can work while you are away and the first key or click isn't lost on it
USES_SCREEN = ("app.", "window.", "windows.", "workspace.", "input.", "mouse.", "screen.")
# Linux classes, then a Mac's bundle ids (P3; com.google.chrome also starts every Chrome web app's id there)
BROWSERS = ("google-chrome", "chromium", "brave", "firefox", "com.google.chrome", "org.chromium.chromium",
            "com.brave.browser", "org.mozilla.firefox", "com.apple.safari")
NO_WHATSAPP = ("WhatsApp is only handled by the WhatsApp assistant (ask me to reply or send a message there), "
               "so I won't click or type in WhatsApp")


@dataclass
class Outcome:
    """How one submitted action ended (what the UI shows and Jarvis says)."""
    status: str  # done | failed | asked | denied
    message: str  # short, speakable
    token: str = ""  # set when status == "asked"
    kind: str = ""
    key_only: bool = False  # F4: an "asked" question that only a key or a button can answer (unrecognised voice)
    fingerprint: bool = False  # D174: asked of a phone at "free": answered by the fingerprint, no yes-or-no question
    blocked: bool = False  # D269: the policy refused it outright (dangerous): the character is angry, not crashed


@dataclass
class Pending:
    """A question waiting for yes/no."""
    token: str
    actions: list[Action]
    question: str
    origin: str
    expires: float
    fingerprint: str = field(default="")  # the exact actions asked about; re-checked before running
    on_yes: Callable[[], Awaitable[str]] | None = None  # for questions that aren't registry actions (safety level)


class Gate:
    """Owns the policy check, pending confirmations, the undo stack and the audit log."""

    def __init__(self, publish: Callable[..., object] | None = None):
        """publish(event, **data) sends events to the UIs (the daemon passes bus.publish)."""
        self.publish = publish or (lambda *a, **k: None)
        self.pending: dict[str, Pending] = {}
        self.answered_at = -1e9  # time.monotonic() of the last answer (F304: a late spoken yes after a button)
        self.undo_stack: deque = deque(maxlen=UNDO_DEPTH)  # (action, snapshot, when) of things that can be undone
        self.cannot_undo = ""  # the newest finished change that can't be undone, in words ("" = none since)
        # D128: says "Closing X, say stop to cancel" and waits; True = go ahead. Called as countdown(words, quiet,
        # shown); quiet (F103, QUIET_KINDS) says only "Okay, sir." and still waits for "stop"; shown (D182,
        # SHOWN_KINDS) says nothing and shows the words on the screens instead. Set by the conversation;
        # without it (tests, usertests) a countdown is asked as a question instead, the safe way round
        self.countdown: Callable[[str, bool, bool], Awaitable[bool]] | None = None
        # F49 (11-21 10:49: 26 s of silence after "yes" to a share): an action still running after SLOW_S says so
        # once (set by the conversation; nothing in tests)
        self.on_slow: Callable[[str], Awaitable[None]] | None = None
        # v1.26 plan dry-run ("dry run on"): only "read" actions run; everything else is described with what the
        # policy would say, and nothing changes. Kept in memory only, so every start is a normal one (like "free")
        self.dry_run = False
        # F147: the origin of the turn running now ("" when none), set by the conversation
        self.turn_origin: Callable[[], str] = lambda: ""
        # D198 part 16: before a shutdown, a sleep or a lock, a note of what is still going on ("Before you go, sir:
        # Codex is still working."). Called as before_leaving(kind, args, kinds of the open questions) in a worker
        # thread; '' = nothing to say. Set by main.py (services/care.py); None in tests and usertests
        self.before_leaving: Callable[[str, dict, list[str]], str] | None = None

    # ---------- submit ----------

    async def submit(self, action: Action, signed: bool = False) -> Outcome:
        """Check one action and, if allowed, run it. A CONFIRM returns 'asked' with a token instead.

        signed: the caller already holds the owner's fingerprint signature for exactly this action (a phone's signed
        command, ipc/phone.py) and answers the question at once: it is asked and audited as usual, but not announced
        to the screens (no "confirm" event), so the phone opens no second fingerprint prompt for it."""
        turn = self.turn_origin()
        if turn.startswith("remote:") and action.origin in BRAIN_ORIGINS:
            # F147 (2026-11-24): a phone asked, a brain made the action: it is the phone's (no "free" level, no
            # spoken countdown on the PC; risky ones ask on the phone and need the owner's fingerprint)
            action = Action(action.kind, action.args, turn)
        try:
            spec = registry.get(action.kind)
        except KeyError as error:
            return self._finish(action, "DENY", str(error), Outcome("denied", "I don't know how to do that.",
                                                                     kind=action.kind))
        verdict = policy.classify(action, spec, str(config.get("safety.level")))
        if verdict.decision == "DENY":
            # D269: something Jarvis never does (a deny-listed command, your key files, a protected setting): the
            # desktop character is angry on your behalf for a moment ("angry" event; display only)
            self.publish("angry", why="blocked")
            return self._finish(action, "DENY", verdict.reason,
                                Outcome("denied", f"I won't do that: {verdict.reason}.", kind=action.kind,
                                        blocked=True))
        words = spec.describe(action.args)  # only the first letter is raised: "Close "Claude"?" keeps its capitals
        action.said = words  # F369: what the history shows is what was said, not a describe() after the run
        risk = spec.risk_of(action.args) if spec.risk_of else spec.risk
        if self.dry_run and risk != "read":  # a preview: say what would happen, change nothing
            self._audit(action, "DRY_RUN", verdict.reason, "not run")
            would = {"ALLOW": "would run", "COUNTDOWN": "would count down, then run",
                     "FINGERPRINT": "would wait for your fingerprint",
                     "CONFIRM": "would ask you first"}[verdict.decision]
            return Outcome("done", f"DRY RUN, nothing done: {words} ({risk}; {would}).", kind=action.kind)
        if spec.check and verdict.decision in ("COUNTDOWN", "CONFIRM", "FINGERPRINT"):
            try:  # F190 (log 01:49, 01:58): a start counted down for 3 s, then "I can't find a project called …"
                await asyncio.get_running_loop().run_in_executor(None, spec.check, action.args)
            except Exception as error:
                return self._finish(action, "CHECK", str(error),
                                    Outcome("failed", f"That didn't work: {error}", kind=action.kind))
        note = await self._leaving(action)
        if note and verdict.decision == "COUNTDOWN":  # part 16: something is still going on, so ask instead of
            verdict = replace(verdict, decision="CONFIRM")  # counting down: you can say no (stricter, never looser)
        if verdict.decision == "COUNTDOWN" and self.countdown is not None:
            self._audit(action, "COUNTDOWN", verdict.reason, "said")
            if not await self.countdown(f"{words[:1].upper()}{words[1:]}", action.kind in QUIET_KINDS,
                                        action.kind in SHOWN_KINDS):
                self._audit(action, "CANCELLED", "user said stop during the countdown", "not run")
                return Outcome("failed", "Okay, I won't.", kind=action.kind)  # not a mishap: the owner's choice
            return await self._run(action)
        question = f"{note} " * bool(note) + f"{words[:1].upper()}{words[1:]}?"  # part 16: the note goes first
        if verdict.decision == "FINGERPRINT":  # D174: a phone at "free": its fingerprint is the go-ahead
            return self.ask([action], question, action.origin, verdict.reason, fingerprint=True, quiet=signed)
        if verdict.decision in ("CONFIRM", "COUNTDOWN"):
            return self.ask([action], question, action.origin, verdict.reason, quiet=signed)
        self._audit(action, "ALLOW", verdict.reason, "running")
        outcome = await self._run(action)
        if note and outcome.status == "done":  # a lock runs at once: the note is said with it
            outcome = replace(outcome, message=f"{note} {outcome.message}")
        return outcome

    async def _leaving(self, action: Action) -> str:
        """Part 16's note before a shutdown, a sleep or a lock ('' for any other action, or nothing going on)."""
        if self.before_leaving is None or action.kind not in LEAVING_KINDS:
            return ""
        waiting = [p.actions[0].kind for p in self.pending.values() if p.actions]
        try:
            return await asyncio.get_running_loop().run_in_executor(None, self.before_leaving, action.kind,
                                                                    action.args, waiting)
        except Exception as error:  # a bad look must never stand in the way of a shutdown
            logger.info("before leaving: %s", error)
            return ""

    async def submit_all(self, actions: list[Action], question: str, reason: str, said: str = "") -> list[Outcome]:
        """Several actions the owner chose together (F445: the WhatsApp loop's "send all"), under the policy like
        submit(), as ONE step: at "free", when every action would count down, `said` (or the question) is said once
        and they all run unless "stop"; when any would ask, ONE question covers them all. Returns the outcomes of
        the actions that ran, a single 'asked' or 'denied' Outcome, or [] when the owner said "stop"."""
        if self.dry_run:  # a preview: each one is described as submit() would
            return [await self.submit(action) for action in actions]
        # 1. the policy for each action, exactly as submit() would judge it
        level, decisions = str(config.get("safety.level")), set()
        for action in actions:
            try:
                spec = registry.get(action.kind)
            except KeyError as error:
                return [self._finish(action, "DENY", str(error),
                                     Outcome("denied", "I don't know how to do that.", kind=action.kind))]
            verdict = policy.classify(action, spec, level)
            if verdict.decision == "DENY":
                return [self._finish(action, "DENY", verdict.reason,
                                     Outcome("denied", f"I won't do that: {verdict.reason}.", kind=action.kind))]
            if spec.check and verdict.decision != "ALLOW":
                try:
                    await asyncio.get_running_loop().run_in_executor(None, spec.check, action.args)
                except Exception as error:
                    return [self._finish(action, "CHECK", str(error),
                                         Outcome("failed", f"That didn't work: {error}", kind=action.kind))]
            action.said = spec.describe(action.args)
            decisions.add(verdict.decision)
        # 2. anything that asks (or no voice to count down with): one question for all of them
        if decisions & {"CONFIRM", "FINGERPRINT"} or ("COUNTDOWN" in decisions and self.countdown is None):
            return [self.ask(actions, question, actions[0].origin, reason, fingerprint="FINGERPRINT" in decisions)]
        # 3. "free": said once, and "stop" cancels all of them
        if "COUNTDOWN" in decisions:
            for action in actions:
                self._audit(action, "COUNTDOWN", f"{reason}: said once for {len(actions)}", "said")
            if not await self.countdown(said or question, False, False):
                for action in actions:
                    self._audit(action, "CANCELLED", "user said stop during the countdown", "not run")
                return []  # the owner's own stop: nothing ran, and the caller says so its own way
        else:
            for action in actions:
                self._audit(action, "ALLOW", reason, "running")
        return [await self._run(action) for action in actions]

    def ask(self, actions: list[Action], question: str, origin: str, reason: str = "",
            on_yes: Callable[[], Awaitable[str]] | None = None, fingerprint: bool = False,
            quiet: bool = False) -> Outcome:
        """Hold actions until the user answers. Returns an 'asked' Outcome carrying the token.

        on_yes: instead of running `actions`, call this on "yes" (used for the safety level, which is
        deliberately NOT a registered action, so no model can ever submit it).
        fingerprint (D174): a phone at "free": its app opens the fingerprint prompt at once (the "confirm" event
        says so); the yes still has to be signed, exactly as for any phone question.
        """
        token = secrets.token_urlsafe(6)
        pending = Pending(token, actions, question, origin, time.time() + TOKEN_TTL_S, _fingerprint(actions), on_yes)
        self.pending[token] = pending
        for action in actions:
            self._audit(action, "CONFIRM", reason, f"asked {token}")
        if not quiet:  # a signed send answers at once: the phone must not open a second prompt for it
            self.publish("confirm", token=token, question=question, origin=origin, expires_in=TOKEN_TTL_S,
                         fingerprint=fingerprint)
        return Outcome("asked", question, token, actions[0].kind, key_only=origin == "guest", fingerprint=fingerprint)

    # ---------- the user's answer ----------

    def questions(self) -> list[dict]:
        """Open questions for a UI: [{token, question, origin, expires_in}], newest last."""
        self._expire()
        return [{"token": p.token, "question": p.question, "origin": p.origin,
                 "expires_in": round(p.expires - time.time())} for p in sorted(self.pending.values(),
                                                                                key=lambda p: p.expires)]

    def latest(self) -> Pending | None:
        """The newest question still open (what a spoken "yes" answers)."""
        self._expire()
        return max(self.pending.values(), key=lambda p: p.expires, default=None)

    async def answer(self, token: str | None, yes: bool, origin: str, signed: bool = False) -> list[Outcome]:
        """The user said yes or no. token=None answers the newest question. Returns what happened.

        signed (v1.28, D163): a phone's yes carries a signature made with the owner's fingerprint, already checked
        by the phone server. A phone (origin "remote:<id>") may say no to any question, but yes only when signed;
        then it may answer any open question, the PC's too. A spoken "yes" on the phone is never signed.
        """
        self._expire()
        pending = self.pending.get(token) if token else self.latest()
        if pending is None:
            return [Outcome("failed", "There's nothing waiting for an answer.")]
        if origin == "guest":  # F4: a voice that isn't yours never answers, not even its own question
            return [Outcome("denied", "Only a key or a button can answer that.")]
        if origin.startswith("remote:"):
            if yes and not signed:  # the question stays open for the fingerprint or the PC
                return [Outcome("denied", "A yes from the phone needs your fingerprint.")]
        elif origin not in LOCAL_ORIGINS and origin != pending.origin:
            return [Outcome("denied", "That question can only be answered on this computer.")]
        del self.pending[pending.token]  # single use: gone whatever the answer
        self.answered_at = time.monotonic()
        if not yes:
            for action in pending.actions:
                self._audit(action, "DECLINED", "user said no", pending.token)
            self.publish("confirm_done", token=pending.token, answer="no")
            return [Outcome("failed", "Okay, I won't.", kind=pending.actions[0].kind)]
        if _fingerprint(pending.actions) != pending.fingerprint:  # target binding: exactly what was asked
            return [Outcome("denied", "That request changed after I asked, so I didn't do it.")]
        self.publish("confirm_done", token=pending.token, answer="yes")
        if pending.on_yes:
            self._audit(pending.actions[0], "CONFIRMED", f"user said yes ({origin})", pending.token)
            return [Outcome("done", await pending.on_yes(), kind=pending.actions[0].kind)]
        outcomes = []
        for action in pending.actions:
            self._audit(action, "CONFIRMED", f"user said yes ({origin})", pending.token)
            outcomes.append(await self._run(action))
        return outcomes

    def cancel_questions(self) -> int:
        """Drop every open question (panic / cancel). Returns how many there were."""
        count = len(self.pending)
        for token in list(self.pending):
            self.publish("confirm_done", token=token, answer="cancelled")
        self.pending.clear()
        return count

    # ---------- undo ----------

    async def undo(self) -> Outcome:
        """Reverse the most recent action that can be undone."""
        if self.cannot_undo:  # never quietly undo something older than what you just saw happen
            what, self.cannot_undo = self.cannot_undo, ""
            return Outcome("failed", f"I can't undo that: {what} can't be taken back.")
        while self.undo_stack and time.time() - self.undo_stack[-1][2] > UNDO_MAX_AGE_S:
            self.undo_stack.pop()  # too old to be what you mean (the rest are older still)
        if not self.undo_stack:
            return Outcome("failed", "There's nothing from the last few minutes I can undo.")
        action, saved, _when = self.undo_stack.pop()
        spec = registry.get(action.kind)
        try:
            await asyncio.get_running_loop().run_in_executor(None, spec.undo, action.args, saved)
        except Exception as error:
            self._audit(action, "UNDO", str(error), "failed")
            return Outcome("failed", f"I couldn't undo that: {error}", kind=action.kind)
        self._audit(action, "UNDO", "user asked", "done")
        self._tell_no_lock(action.kind)
        self.publish("action", kind=action.kind, status="undone", message=f"Undid: {spec.describe(action.args)}")
        return Outcome("done", f"Undone: {spec.describe(action.args)}.", kind=action.kind)

    # ---------- running ----------

    async def _run(self, action: Action) -> Outcome:
        """Snapshot (for undo) -> run -> verify, all in a worker thread (actions may be slow, D59)."""
        spec = registry.get(action.kind)
        loop = asyncio.get_running_loop()
        if action.kind.startswith(USES_SCREEN):  # before the WhatsApp check: it looks at the window in front
            await loop.run_in_executor(None, desktop.wake_screen)
        # checked here, just before running (also after a yes): the window in front may have changed since
        if action.kind in TOUCHES_FOCUS and await loop.run_in_executor(None, _whatsapp_in_front, action):
            return self._finish(action, "DENY", "WhatsApp is in front",
                                Outcome("denied", f"I won't do that: {NO_WHATSAPP}.", kind=action.kind))
        # the companion's working pose and bubble ("Opening Firefox"): said before it runs, which may take a while
        self.publish("doing", kind=action.kind, text=spec.describe(action.args), origin=action.origin)
        quiet = action.kind in QUIET_KINDS
        slow = None
        if self.on_slow and not quiet and action.origin not in BACKGROUND_ORIGINS:
            slow = asyncio.create_task(self._slow_notice(spec.describe(action.args)))
        try:
            saved = await loop.run_in_executor(None, spec.snapshot, action.args) if spec.snapshot else None
            result = await loop.run_in_executor(None, spec.run, action.args)
            if spec.verify and not await loop.run_in_executor(None, spec.verify, action.args, result):
                raise RuntimeError("it didn't take effect")
        except Exception as error:
            return self._finish(action, "RAN", str(error),
                                Outcome("failed", f"That didn't work: {error}", kind=action.kind))
        finally:
            if slow:
                slow.cancel()
        if spec.undo and saved is not registry.NO_UNDO:
            self.undo_stack.append((action, saved, time.time()))
            self.cannot_undo = ""
        elif (spec.risk_of(action.args) if spec.risk_of else spec.risk) != "read":  # a change that can't go back
            self.cannot_undo = spec.describe(action.args)
        message = str(result) if result else "Done."
        return self._finish(action, "RAN", "ok", Outcome("done", message, kind=action.kind))

    async def _slow_notice(self, words: str) -> None:
        """After SLOW_S of running, say once that Jarvis is still at it (F49)."""
        await asyncio.sleep(SLOW_S)
        await self.on_slow(words)

    def _finish(self, action: Action, decision: str, reason: str, outcome: Outcome) -> Outcome:
        """Audit the end of an action and tell the UIs."""
        self._audit(action, decision, reason, outcome.status)
        self._tell_no_lock(action.kind)
        self.publish("action", kind=action.kind, status=outcome.status, message=outcome.message,
                     origin=action.origin)
        return outcome

    def _tell_no_lock(self, kind: str) -> None:
        """After No-lock mode changed (run or undone): its end time (0 = off) to the UIs, as a setting (D188)."""
        if kind == "session.no_lock":
            self.publish("setting", key="no_lock", value=system.no_lock_until())

    def _expire(self) -> None:
        """Forget questions older than TOKEN_TTL_S."""
        now = time.time()
        for token, pending in list(self.pending.items()):
            if pending.expires < now:
                del self.pending[token]
                self.publish("confirm_done", token=token, answer="expired")

    def _audit(self, action: Action, decision: str, reason: str, result: str) -> None:
        """One line per step in ~/.jarvis/logs/audit.jsonl. Argument names only, never their values."""
        entry = {"at": round(time.time(), 3), "kind": action.kind, "origin": action.origin, "decision": decision,
                 "reason": reason, "result": result, "args": sorted(action.args)}
        file = paths.folder("logs") / "audit.jsonl"
        with open(file, "a", encoding="utf-8") as out:
            out.write(json.dumps(entry) + "\n")
        file.chmod(0o600)
        logger.info("%s %s (%s) %s: %s", decision, action.kind, action.origin, result, reason)


def is_whatsapp(app: str, title: str) -> bool:
    """Is this window WhatsApp? Its web app (class chrome-web.whatsapp.com__-<profile>), or a browser
    window whose open tab is WhatsApp (the tab's title is the window title), or WhatsApp's own Mac app."""
    app = app.lower()
    return app.startswith(("chrome-web.whatsapp.com", "net.whatsapp.")) or \
        (app.startswith(BROWSERS) and "whatsapp" in title.lower())


def _whatsapp_in_front(action: Action) -> bool:
    """Would this action land in WhatsApp? The window it names (screen.click's address), else the focused one.
    Without Hyprland (tests, another desktop) there is no WhatsApp window to protect."""
    try:
        window = desktop.find(str(action.args["address"])) if action.args.get("address") else desktop.active()
    except (hand_tools.Unavailable, RuntimeError):
        return False
    return window is not None and is_whatsapp(window.app, window.title)


def _fingerprint(actions: list[Action]) -> str:
    """A string that changes if any action's kind or arguments change (binds a 'yes' to exactly them)."""
    return json.dumps([[a.kind, a.args] for a in actions], sort_keys=True, default=str)


def audit_tail(count: int = 50) -> list[dict]:
    """The last `count` audit entries, newest last (for the web page and `ctl audit`)."""
    file = paths.folder("logs") / "audit.jsonl"
    if not file.exists():
        return []
    lines = file.read_text(encoding="utf-8").splitlines()[-count:]
    return [json.loads(line) for line in lines if line.strip()]
