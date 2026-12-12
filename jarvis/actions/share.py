"""Screen share that never hangs (screen-share.md, D28, v1.21): an observation-driven state machine.

    RESOLVE -> PRECHECK -> ARM -> PRESS -> OBSERVE (250 ms ticks) -> VERIFY -> AFTER -> done
                                              └─ stuck -> ESCALATE (menu item, then the screen agent, v1.30)
Within SHARE_BUDGET_S (25 s) it is sharing, or Jarvis says exactly how far it got and why. It never waits
silently and never says "sharing" before the call page shows it (VERIFY). Every run writes a trace
(~/.jarvis/logs/share-trace.json): states, what was seen, what was decided, with times and versions.

Actions (importing registers them):
    share.start  {surface: screen | window | tab, monitor?, app?, tab?, audio?, instead?}   floor (asks; names the
                 private apps that would be visible). No surface, or an unclear window/tab: nothing is shared and
                 the question comes back ("Your entire screen, a window, or a tab?", D147, share_pick.py)
    share.stop   {}      stop presenting (restores do-not-disturb if Jarvis set it)              view
    share.status {}      "am I sharing?"                                                          read
    share.check  {}      what could stop sharing from working (portal, picker helper, Chrome)     read
    share.setup  {}      set Jarvis's portal picker helper (asked; undo puts the old picker back)  change
Chrome's "Choose what to share" dialog is drawn inside the Chrome window (no new window, so no page click or Enter
reaches it): it is read with OCR on this computer and its tab and Share button clicked (share_pick.answer_box,
F97); when that fails, the screen agent (services/screen_agent.py, wired in main.py as VISION) looks at the screen
(F40), and with that off too, you are told to click Share. Those clicks belong to the share you said yes to.
"Stop everything" ends an attempt within one tick (cancel(), F98).
The computer is reached through a World (real by default); tests give a fake one and replay every path.
"""

import contextlib
import json
import re
import time
from dataclasses import dataclass, field

from jarvis.actions.registry import Spec, progress, register
from jarvis.actions.share_pick import (
    NeedChoice,
    Target,
    answer_box,
    picker_goal,
    private_on_screen,
    resolve,
    share_goal,
)
from jarvis.browser import act, obu, page
from jarvis.browser import share as web
from jarvis.core import log, paths, platform
from jarvis.hands import desktop, keymouse, media

logger = log.get("share")

SHARE_BUDGET_S = 25.0  # the whole attempt (screen-share.md §4)
TICK_S = 0.25  # how often OBSERVE looks
STUCK_S = 4.0  # nothing new this long after a press = escalate
STABLE_S = 1.0  # the presenting sign must stay this long (VERIFY)
AFTER_WATCH_S = 10.0  # live 11-21: Chrome opened the portal picker AGAIN after Share; watch this long after VERIFY …
PICKER_QUIET_S = 2.0  # … until no picker has been open for this long
PICKER_ROUNDS = 3  # answer a reappearing picker at most this many times, then say so
BOX_AFTER_S = 1.0  # F97: not presenting this long after the picker answered (or a tab press) = read Chrome's box
BOX_GAP_S = 2.0  # … again at most every this often (one OCR read takes ~0.6-1 s) …
BOX_TRIES = 3  # … and at most this many times
WAKE_S = 0.4  # F160: Meet shows its hidden bottom bar this soon after the pointer moves over the call
BUTTON_WAIT_S = 3.0  # F101: the share button may take this long to come back after Stop presenting
PICKER_CLASSES = ("share-picker", "hyprland-preview-share-picker", "xdg-desktop-portal")
TRACES_KEPT = 20  # share attempts kept in logs/share-traces.jsonl
STATE: dict = {"sharing": None, "dnd_set": False, "starting": False, "stop": False}  # what is shared now;
# starting: a share you said yes to is running (only then may the screen agent press Chrome's Share button unasked)
# stop: "stop everything" was said during an attempt (F98); the OBSERVE loop ends at its next tick
VISION: dict = {"pick": None}  # main.py sets it: goal -> what the screen agent did (runs in this worker thread)


# ---------- the trace ----------

@dataclass
class Trace:
    """Every step of one attempt, for "why did it get stuck?" (screen-share.md §6)."""
    started: float = field(default_factory=time.monotonic)
    steps: list = field(default_factory=list)

    def note(self, state: str, text: str) -> None:
        """One step: when (s since start), which state, what happened."""
        self.steps.append({"t": round(time.monotonic() - self.started, 2), "state": state, "note": text})
        logger.info("share %s: %s", state, text)

    def save(self, result: str = "") -> None:
        """Write the last attempt to ~/.jarvis/logs/share-trace.json (replaced each time), and add it to
        share-traces.jsonl, which keeps the last TRACES_KEPT attempts: one trace only showed the newest failure,
        not the pattern across attempts (11-21: two of five failed the same way)."""
        record = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "result": result, "steps": self.steps}
        logs = paths.folder("logs")
        paths.write_text_atomic(logs / "share-trace.json", json.dumps(record, indent=1))
        history = logs / "share-traces.jsonl"
        lines = history.read_text(encoding="utf-8").splitlines() if history.exists() else []
        paths.write_text_atomic(history, "\n".join([*lines[-(TRACES_KEPT - 1):], json.dumps(record)]) + "\n")


# ---------- the computer ----------

class World:
    """How the state machine sees and touches the computer. Tests replace it with a fake."""

    def windows(self) -> list[desktop.Window]:
        """Every window (Hyprland)."""
        return desktop.windows()

    def active(self) -> desktop.Window | None:
        """The focused window."""
        return desktop.active()

    def monitors(self) -> list[dict]:
        """The screens (name, focused, x, y …)."""
        return desktop.monitors()

    def controls(self, profile: str, tab: int) -> page.Snapshot:
        """A fresh accessibility snapshot of the call page."""
        nodes = obu.cdp(profile, tab, "Accessibility.getFullAXTree").get("nodes", [])
        return page.snapshot(nodes, profile, tab)

    def page_text(self, profile: str, tab: int) -> str:
        """The call page's visible text (for "You are presenting")."""
        return str(obu.evaluate(profile, tab, "document.body ? document.body.innerText : ''", timeout=5) or "")

    def click(self, profile: str, tab: int, backend_id: int) -> None:
        """A trusted click (CDP input: Meet only starts a share from a real gesture)."""
        act.click(profile, tab, backend_id)

    def wake(self, profile: str, tab: int) -> None:
        """Show Meet's hidden bottom bar before its share button is looked for (F160). Never fatal."""
        with contextlib.suppress(obu.Unavailable):
            act.hover_page(profile, tab)

    def run_script(self, profile: str, tab: int, script: str):
        """Run a script in the call page."""
        return obu.evaluate(profile, tab, script, timeout=5)

    def enter_on(self, window: desktop.Window) -> bool:
        """Press Enter in `window` ONLY if it really has the focus after focusing it (no blind Enter, H1)."""
        desktop.focus(window)
        time.sleep(0.15)
        now = desktop.active()
        if not now or now.address != window.address:
            return False
        keymouse.press_keys("enter")
        return True

    def dnd(self) -> bool:
        """Is do-not-disturb on?"""
        return media.dnd()

    def set_dnd(self, on: bool) -> None:
        """Silence notifications during a share (and restore afterwards)."""
        media.set_dnd(on)

    def claim(self, profile: str, tab: int) -> None:
        """Let Jarvis act on the call tab."""
        web.claim(profile, tab)

    def release(self, profile: str, tab: int) -> None:
        """Give the call tab back and detach the debugger (its bar would be in the share)."""
        web.release(profile, tab)

    def sleep(self, seconds: float) -> None:
        """Wait (tests skip it)."""
        time.sleep(seconds)

    def bring_forward(self, profile: str, tab: int) -> str:
        """Put the call's tab in front of its window and that window on screen (its workspace). Returns the
        workspace the owner was on before ('' when nothing moved). F72 (11-21 11:34, 11:36): asked from another
        workspace, Chrome's dialog opened where nobody, not even the screen agent, could see it."""
        before = desktop.current_workspace()
        obu.cdp(profile, tab, "Page.bringToFront")
        title = str(obu.evaluate(profile, tab, "document.title", timeout=5) or "").strip()
        for _ in range(10):  # the window's title follows its front tab a moment later
            hits = [w for w in desktop.windows() if "chrom" in w.app.lower()
                    and re.sub(r" - (Google Chrome|Chromium)$", "", w.title).strip() == title]
            if len(hits) == 1:
                break
            time.sleep(0.1)
        else:
            raise LookupError("I can't tell which window shows the call")
        if hits[0].workspace == before and (now := desktop.active()) and now.address == hits[0].address:
            return ""
        desktop.focus(hits[0])
        return before if hits[0].workspace != before else ""

    def go_back(self, workspace: str) -> None:
        """Back to the workspace the owner was on (an entire-screen share should show their work, not Meet)."""
        desktop.go_to_workspace(workspace)

    def tabs(self, profile: str) -> list[dict]:
        """The owner's tabs in that profile, most recently used first (to pick "this tab", D147)."""
        return obu.user_tabs(profile)

    def answer_box(self, target: Target) -> str:
        """Read Chrome's in-window share box with OCR and press its tab and Share (F97; see share_pick)."""
        return answer_box(target)

    def can_look(self) -> bool:
        """Can the screen agent help (wired by the daemon, and your privacy setting allows pictures)?"""
        from jarvis.core import config  # here: only a share needs it

        return VISION["pick"] is not None and str(config.get("privacy.screen_to_cloud")) != "never"

    def vision(self, goal: str) -> str | None:
        """The screen agent works toward `goal` (looks, moves the pointer, clicks); None when it can't help."""
        return VISION["pick"](goal) if self.can_look() else None


WORLD = World()


# ---------- the run ----------

def find_button(snap: page.Snapshot, pattern: re.Pattern) -> str | None:
    """The ref of the first button whose name matches (role button / menuitem)."""
    for ref, label in snap.labels.items():
        role, _, name = label.partition(" ")
        if role in ("button", "menuitem", "link") and pattern.search(name.strip('"')):
            return ref
    return None


def presenting(profile: str, tab: int, world: World) -> bool:
    """Does the call page say we are presenting? (text or a Stop presenting control)"""
    try:
        if web.PRESENTING.search(world.page_text(profile, tab)):
            return True
        return find_button(world.controls(profile, tab), web.STOP_BUTTON) is not None
    except (obu.Unavailable, LookupError):
        return False



def run(target: Target, profile: str, tab: int, world: World = WORLD, instead: bool = False) -> str:
    """Share `target` from the call tab. Returns the sentence to say. Raises RuntimeError with the state reached
    when it can't (the trace is saved either way)."""
    trace = Trace()
    trace.note("RESOLVE", f"{target.words()} from tab {tab} in {profile}")
    STATE.update(starting=True, stop=False)
    result = "failed"
    try:
        said = _run(target, profile, tab, world, instead, trace)
        result = said
        return said
    except RuntimeError as error:
        result = f"failed: {error}"
        raise
    finally:
        STATE["starting"] = False
        trace.save(result)


def _run(target: Target, profile: str, tab: int, world: World, instead: bool, trace: Trace) -> str:
    """The states after RESOLVE (see the module docstring)."""
    # PRECHECK: the tab, the portal and Chrome (H8), and already presenting (idempotent)
    world.claim(profile, tab)
    problems = web.precheck()
    status = web.picker_status()
    trace.note("PRECHECK", f"picker {status}; " + ("; ".join(problems) or "portal, env and Chrome look right"))
    # F40: say it now, not after 25 s of nothing (a tab share never goes through the system's picker)
    if status == "not-installed" and not world.can_look() and target.surface != "tab":
        world.release(profile, tab)
        raise RuntimeError("Jarvis's share picker isn't set up, so I can't answer the share dialogs. Say "
                           "\"set up screen sharing\" once, then ask again")
    if presenting(profile, tab, world):
        if not instead:
            world.release(profile, tab)
            return "You're already sharing."
        _stop(profile, tab, world, trace)
    # ARM: the one-shot request for the helper, and the page hook (surface, sound)
    request_id = ""
    if status == "installed" and target.surface == "screen":
        request_id = web.request_monitor(target.monitor)
    elif status == "installed" and target.surface == "window" and target.window:
        request_id = web.request_window(target.window.address, target.window.app, target.window.title)
    hooked = world.run_script(profile, tab, web.hook_script(target.surface, target.audio))
    no_request = "none (a tab share needs no picker)" if target.surface == "tab" else \
        "none (picker helper not set: you may have to pick)"
    trace.note("ARM", f"request {request_id or no_request}; "
                      f"page hook {'set' if hooked else 'not set'}")
    # FRONT: the call on screen, so Chrome's dialog shows where the screen agent (and the owner) can see it
    try:
        came_from = world.bring_forward(profile, tab)
        trace.note("FRONT", f"the call's window is in front (was on workspace {came_from})" if came_from
                   else "the call's window was already in front")
    except (LookupError, obu.Unavailable, RuntimeError) as error:
        came_from = ""
        trace.note("FRONT", f"couldn't bring the call forward: {error}")
    # PRESS: the share control, by its accessible name
    before = {w.address for w in world.windows()}
    world.wake(profile, tab)  # F160: Meet's bar may be hidden; it comes back in ~0.3 s after the pointer moves
    world.sleep(WAKE_S)
    snap = world.controls(profile, tab)
    button = find_button(snap, web.SHARE_BUTTON)
    for tick in range(int(BUTTON_WAIT_S / TICK_S)):  # F101: right after Stop presenting, Meet redraws Share later
        if button:
            break
        if tick % 4 == 3:  # F160: once a second, in case the bar hid again
            world.wake(profile, tab)
        world.sleep(TICK_S)
        snap = world.controls(profile, tab)
        button = find_button(snap, web.SHARE_BUTTON)
    if not button:
        web.withdraw()
        world.release(profile, tab)
        say, seen = web.no_button_reason(snap.labels)  # F157: the join screen, or the buttons Meet drew instead
        trace.note("PRESS", seen)
        raise RuntimeError(say)
    world.click(*page.resolve(button))
    trace.note("PRESS", f"clicked {snap.labels[button]}")
    if status == "you-pick":  # P3 part 4, a Mac: Chrome's dialog is yours (the hook already chose its first tab)
        world.release(profile, tab)
        return "Choose what to share in Chrome's dialog, then press Share."
    # OBSERVE -> VERIFY, with escalation when nothing happens
    deadline = time.monotonic() + SHARE_BUDGET_S
    last_change, entered, escalated, acked = time.monotonic(), set(), 0, False
    # F97: Chrome's box comes after the picker's answer (a screen or window) or straight after the press (a tab)
    box_from = time.monotonic() if target.surface == "tab" or not request_id else None
    box_tries, box_last = 0, 0.0
    while time.monotonic() < deadline:
        world.sleep(TICK_S)
        if STATE["stop"]:  # F98: "stop everything" during the attempt
            web.withdraw()
            world.release(profile, tab)
            trace.note("STOP", "you said stop")
            raise RuntimeError("Stopped the share, as you asked")
        if presenting(profile, tab, world):
            world.sleep(STABLE_S)
            if presenting(profile, tab, world):
                trace.note("VERIFY", "the page shows we are presenting")
                _no_picker_left(target, world, trace)
                return _after(target, profile, tab, world, trace, came_from)
        if request_id and not acked and (answer := web.ack(request_id)):
            acked, last_change = True, time.monotonic()
            box_from = time.monotonic()
            trace.note("OBSERVE", f"picker helper {answer.get('result')}: {answer.get('reason')}")
        now = time.monotonic()
        if box_from is not None and box_tries < BOX_TRIES and now - box_from >= BOX_AFTER_S \
                and now - box_last >= BOX_GAP_S and not [w for w in world.windows() if w.address not in before]:
            box_tries, box_last = box_tries + 1, now
            note = world.answer_box(target)  # read on this computer; clicks only the box's own words
            trace.note("OBSERVE", note)
            if "pressed Share" in note:
                last_change = time.monotonic()
            elif box_tries >= 2 and not escalated and world.can_look():
                last_change = 0.0  # F161: OCR missed Share twice; the screen agent now, not STUCK_S later
        for window in [w for w in world.windows() if w.address not in before and w.address not in entered]:
            last_change = time.monotonic()
            if any(c in window.app.lower() for c in PICKER_CLASSES):
                entered.add(window.address)
                if not acked and world.can_look():  # no helper answered: pick in it now, not after STUCK_S
                    trace.note("OBSERVE", f"the portal's picker opened ({window.app}): "
                                          f"{world.vision(picker_goal(target))}")
                else:
                    trace.note("OBSERVE", f"the portal's picker opened ({window.app}): waiting for your pick")
            elif "chrome" in window.app.lower() or "chromium" in window.app.lower():
                ok = world.enter_on(window)  # Chrome's own "choose what to share" dialog, preselected by the hook
                trace.note("OBSERVE", f"Chrome's share dialog: Enter {'pressed' if ok else 'NOT pressed (focus)'}")
                entered.add(window.address)
        if time.monotonic() - last_change > STUCK_S and escalated < 2:
            escalated += 1
            last_change = time.monotonic()
            trace.note("ESCALATE", _escalate(target, profile, tab, world, first=escalated == 1))
    if presenting(profile, tab, world):  # the screen agent may have finished the share after the budget ran out
        trace.note("VERIFY", "the page shows we are presenting (after the escalation)")
        _no_picker_left(target, world, trace)
        return _after(target, profile, tab, world, trace, came_from)
    web.withdraw()
    world.release(profile, tab)
    reached = trace.steps[-1]["note"] if trace.steps else "nothing"
    raise RuntimeError(f"I couldn't start sharing within {SHARE_BUDGET_S:.0f} seconds; the last thing I saw: "
                       f"{reached}. The trace is in logs/share-trace.json")


def _pickers(world: World) -> list[desktop.Window]:
    """The system's share picker windows open right now (exact, from Hyprland's window list: no picture)."""
    return [w for w in world.windows() if any(c in w.app.lower() for c in PICKER_CLASSES)]


def _no_picker_left(target: Target, world: World, trace: Trace) -> None:
    """After VERIFY: Meet says "presenting" before Chrome's SECOND portal request is answered (live 11-21: the
    picker opened again after Share, and the share wasn't live). Watch until no picker has been open for
    PICKER_QUIET_S; answer one that appears (the helper, else the screen agent); never say "sharing" while one is
    open. RuntimeError when it can't be answered."""
    deadline = time.monotonic() + AFTER_WATCH_S
    quiet_since, rounds = time.monotonic(), 0
    while time.monotonic() < deadline:
        open_now = _pickers(world)
        if not open_now:
            if time.monotonic() - quiet_since >= PICKER_QUIET_S:
                trace.note("AFTER", f"no share picker left open (answered again {rounds} time(s))")
                return
            world.sleep(TICK_S)
            continue
        if rounds >= PICKER_ROUNDS or not world.can_look():
            web.withdraw()
            trace.note("AFTER", f"the share picker is still open ({open_now[0].app})")
            raise RuntimeError(f"Meet says you're presenting, but the system's share picker is still open: pick "
                               f"{target.words()} in it to finish")
        rounds += 1
        trace.note("AFTER", f"the share picker opened again ({open_now[0].app}): {world.vision(picker_goal(target))}")
        quiet_since = time.monotonic()
    if _pickers(world):
        web.withdraw()
        raise RuntimeError(f"the system's share picker is still open: pick {target.words()} in it to finish")


def _escalate(target: Target, profile: str, tab: int, world: World, first: bool = True) -> str:
    """Stuck after the press: first L2 on the call page (a menu "Your entire screen / A window / A tab" -> its
    item); else the screen agent answers Chrome's own dialog, which no page click reaches (F40). The share button
    is pressed again only when the agent saw NO dialog at all (F65, 11-21 11:36: after stop-and-start the first
    press opened nothing, and the agent said "done" without a click until time ran out); while a dialog is open a
    second press would only reopen it (F40)."""
    snap = world.controls(profile, tab)
    item = find_button(snap, re.compile(web.MENU_ITEMS[target.surface], re.I))
    if item and first:
        world.click(*page.resolve(item))
        return f"picked the menu item {snap.labels[item]}"
    did = world.vision(share_goal(target))
    if did is None:  # F97: say it at once, then keep watching: the owner's click finishes the share
        if first:
            progress("Click Share in Chrome's box.")
        return "nothing to press on the page, and the screen agent is off (screen pictures are set to never)"
    if first and " after 0 clicks" in did:  # the agent clicked nothing: no dialog opened from the first press
        world.wake(profile, tab)  # F160: the first press may only have shown Meet's hidden bar
        world.sleep(WAKE_S)
        button = find_button(world.controls(profile, tab), web.SHARE_BUTTON)
        if button:
            world.click(*page.resolve(button))
            return f"{did} No share dialog had opened, so the share button was pressed again"
    return did


def _after(target: Target, profile: str, tab: int, world: World, trace: Trace, came_from: str = "") -> str:
    """AFTER: give the tab back (no debugger bar in the share), silence notifications, remember the share, and for a
    whole-screen share go back to the workspace the owner was on (FRONT moved them to the call)."""
    web.withdraw()  # the helper's request covered this attempt only: a later manual share is the owner's own
    world.release(profile, tab)
    if came_from and target.surface == "screen":
        try:
            world.go_back(came_from)
            trace.note("AFTER", f"back to workspace {came_from}")
        except Exception as error:  # the share itself worked
            trace.note("AFTER", f"couldn't go back to workspace {came_from}: {error}")
    STATE["dnd_set"] = False
    try:
        if not world.dnd():
            world.set_dnd(True)
            STATE["dnd_set"] = True
    except Exception as error:  # notifications may be unavailable: the share itself worked
        trace.note("AFTER", f"do-not-disturb unavailable: {error}")
    STATE["sharing"] = {"what": target.words(), "profile": profile, "tab": tab, "since": time.time()}
    trace.note("AFTER", f"sharing {target.words()}; do-not-disturb {'on' if STATE['dnd_set'] else 'unchanged'}")
    # F103: this is what Jarvis says, so it is short; the details are in the trace
    return "Screen sharing started, sir."


def _stop(profile: str, tab: int, world: World, trace: Trace | None = None) -> bool:
    """Press Stop presenting on the call page. True if it was found."""
    snap = world.controls(profile, tab)
    button = find_button(snap, web.STOP_BUTTON)
    if button:
        world.click(*page.resolve(button))
    if trace:
        trace.note("STOP", f"pressed {snap.labels[button]}" if button else "no stop button")
    return button is not None


# ---------- the actions ----------

def _call_tab() -> tuple[str, int]:
    """The call tab to share from: exactly one open call, or say what's wrong."""
    calls = web.call_tabs()
    if not calls:
        raise LookupError("I don't see a Meet, Zoom, Teams or Discord call open in Chrome")
    if len(calls) > 1:
        raise LookupError("You have more than one call open; close the others first")
    return calls[0][0], calls[0][1]


def _target(args: dict) -> Target:
    """What to share, with the call tab when a tab must be picked (its title comes from the owner's tabs)."""
    return resolve(args, WORLD, _call_tab() if args.get("surface") == "tab" else None)


def _start(args: dict) -> str:
    """share.start: resolve, find the call tab, run the state machine. An open choice returns its question."""
    try:
        target = _target(args)
    except NeedChoice as question:  # D147: "Your entire screen, a window, or a tab?" — nothing is shared
        return str(question)
    profile, tab = _call_tab()
    return run(target, profile, tab, instead=bool(args.get("instead")))


def _start_risk(args: dict) -> str:
    """'floor' (always asks) for a real share; 'read' when the choice is still open, so the question comes back
    at once instead of a yes/no about nothing (D147). Anything else unknown asks as before."""
    try:
        _target(args)
    except NeedChoice:
        return "read"
    except Exception:  # Hyprland or Chrome can't be asked now: the share still asks first
        return "floor"
    return "floor"


def cancel() -> bool:
    """F98: "stop everything" ends a running share attempt at its next tick. True if one was running."""
    if STATE["starting"]:
        STATE["stop"] = True
    return bool(STATE["starting"])


def _describe_start(args: dict) -> str:
    """'share your entire screen (Telegram is open on it)' — the question names private apps (screen-share.md §5)."""
    try:  # a question must always have words, even when Hyprland can't be asked right now
        target = _target(args)
        private = private_on_screen(target, WORLD)
    except NeedChoice as question:
        return str(question)
    except Exception:
        return f"share {args.get('app') or args.get('surface') or 'your screen'}"
    # F103: no "(I may look at the screen…)" here: this text is spoken, and the owner wants it short
    return f"share {target.words()}" + (f" ({', '.join(private)} open on it)" if private else "")


def _stop_action(_args: dict) -> str:
    """share.stop: Stop presenting, then restore do-not-disturb if Jarvis set it."""
    profile, tab = _call_tab()
    WORLD.claim(profile, tab)
    try:
        stopped = _stop(profile, tab, WORLD)
    finally:
        WORLD.release(profile, tab)
    if STATE["dnd_set"]:
        WORLD.set_dnd(False)
        STATE["dnd_set"] = False
    STATE["sharing"] = None
    return "Screen sharing stopped, sir." if stopped else "I don't think you were sharing."


def _status(_args: dict) -> str:
    """share.status: what Jarvis started sharing, and since when. On a Mac you finish a share in Chrome's dialog
    yourself, so Jarvis never knows it started: there the call page says it ("You are presenting", F435)."""
    sharing = STATE["sharing"]
    if not sharing and platform.system() == "macos":
        return "You're sharing your screen in the call." if _page_presenting() else "You're not sharing your screen."
    if not sharing:
        return "You're not sharing anything that I started."
    minutes = int((time.time() - sharing["since"]) // 60)
    return f"You're sharing {sharing['what']} (for {minutes} minute{'s' if minutes != 1 else ''})."


def _page_presenting() -> bool:
    """Does the open call page say you are presenting? False when there is no call or it can't be read."""
    try:
        profile, tab = _call_tab()
        return bool(web.PRESENTING.search(WORLD.page_text(profile, tab)))
    except (LookupError, obu.Unavailable):
        return False


def _check(_args: dict) -> str:
    """share.check: the dry check (screen-share.md §6 `doctor share`)."""
    status = {"installed": "Jarvis's share picker is set", "not-installed":
              "the share picker helper isn't set (you'll pick in the picker; run `python run.py share setup`)",
              "no-portal": "no Hyprland portal", "you-pick": "you choose what to share in Chrome's dialog"
              }[web.picker_status()]
    problems = web.precheck()
    return "; ".join([status, *problems]) + ("." if not problems else "")


register(Spec(kind="share.start", title="Share the screen in a call", risk="floor", run=_start,
              describe=_describe_start, risk_of=_start_risk,
              args={"surface": "screen, window or tab (none: the question comes back)",
                    "monitor": "optional: monitor name", "app": "optional: the window's app, for surface window",
                    "tab": "optional: which tab ('this' = the one used last, or words of its title)",
                    "audio": "optional: true = with sound", "instead": "optional: true = stop the current share first"},
              example={"surface": "screen"}))
def _setup(_args: dict) -> str:
    """share.setup (F40): point the portal at Jarvis's picker helper and restart the portal so it applies."""
    said = web.setup()
    return said + ("" if web.restart_portal() else " Restart your session for it to apply.")


def _undo_setup(_args: dict, before: str) -> None:
    """Undo share.setup: put the old picker back, unless Jarvis's helper was already set before."""
    if before != "installed":
        web.remove()
        web.restart_portal()


register(Spec(kind="share.setup", title="Set up Jarvis's screen-share picker", risk="change", run=_setup,
              describe=lambda a: "set Jarvis's share picker helper in the screen-sharing portal (undo puts back the "
                                 "old one)",
              snapshot=lambda a: web.picker_status(), undo=_undo_setup, example={}))
register(Spec(kind="share.stop", title="Stop sharing the screen", risk="view", run=_stop_action,
              describe=lambda a: "stop sharing your screen", example={}))
register(Spec(kind="share.status", title="Am I sharing my screen?", risk="read", run=_status,
              describe=lambda a: "say whether you're sharing", example={}))
register(Spec(kind="share.check", title="Check screen sharing can work", risk="read", run=_check,
              describe=lambda a: "check screen sharing", example={}))
