"""Call controls on Meet, Zoom web, Teams and Discord (v1.23, browser.md §5). Importing registers them.

    web.call      {op}   mute, unmute, camera_off, camera_on, leave, admit, hand, join, end_all
    web.call_chat {}     every message in the call's chat, read from the page (F122)

"join" with no call page open joins the meeting on now in your calendars (v1.41, actions/calendar.py).
Buttons are found by their accessible names (browser/skills.CALL_BUTTONS) and pressed with a real click; each
press is checked (the button changed, the Leave button showed, the call let go of the mic). Moved out of
web_skills.py when that file reached the size limit; web_skills imports this file, so both register together.

Leaving and ending (F467): the page's own press is tried first (fast, exact names). When Meet shows no box and the
call is still on, the screen agent (services/screen_agent.py, wired in main.py as VISION) finishes it the way a
person would: the call's window is brought on screen and the real pointer clicks Leave call, then the choice you
asked for. Done is said only when the page or the mic shows the call is over.
"""

import contextlib
import re
import time

from jarvis.actions import browser
from jarvis.actions import share as share_flow
from jarvis.actions.registry import Spec, register
from jarvis.browser import act, obu, page, skills
from jarvis.browser import share as call_site
from jarvis.core import log
from jarvis.hands import media

logger = log.get("calls")


# ---------- web.call ----------

DONE_SIGN = {"mute": "unmute", "unmute": "mute", "camera_off": "camera_on", "camera_on": "camera_off"}
SAID = {"mute": "Muted.", "unmute": "Unmuted.", "camera_off": "Camera off.", "camera_on": "Camera on.",
        "leave": "Left the call.", "admit": "Let them in.", "hand": "Done.", "join": "Joining the call.",
        "end_all": "Ended the call for everyone."}
# F337 (12-06 16:05): after "End the call for everyone" Meet can ask once more, in a box with its own End button
END_CONFIRM = re.compile(r"^(end call|end|end the call|end meeting|end for everyone)$", re.I)
CHANGE_S = 2.5  # F113: how long a toggled button may take to show its new name (one look after 0.6 s missed it)
LEAVE_S = 8.0  # F168: how long leaving (and the host's choice box) may take; F337: 5 s missed a confirm box
POPUP_S = 4.0  # F467: Leave pressed, no host box and the call still on this long after = the press did nothing
JOIN_S = 25.0  # Meet connects for a few seconds after Join (F291); F317: a late-night rejoin took longer than 12 s
HOVER_EVERY_S = 3.0  # F317: Meet hides its bar (and its Leave button) while the mouse is still (F168)
# F351 (12-07 19:00): three joins in a row "pressed Join" and the page never moved on; the same join in a fresh tab
# worked in a second. Join still showing this long after a press = the press did nothing: press again, a click the
# second time and Enter on the button the third time.
JOIN_RETRY_S = 4.0
JOIN_PRESSES = 3
# F113: Meet's own shortcuts (Ctrl+D microphone, Ctrl+E camera), tried once when a click didn't change the button
MEET_KEYS = {"mute": ("d", "KeyD", 68), "unmute": ("d", "KeyD", 68), "camera_off": ("e", "KeyE", 69),
             "camera_on": ("e", "KeyE", 69)}
CTRL = 2  # CDP modifier bit for Ctrl
# F467: the screen agent, for a leave the page's own press couldn't do. main.py sets "look": goal -> (status,
# message), run in this worker thread. None (tests, no daemon) = no fallback.
VISION: dict = {"look": None}
# F467: the leave or end you approved, while the screen agent finishes it: screen.point lets its Leave / End clicks
# through without asking again (actions/screen.point_risk). "" = none running.
LEAVING: dict = {"op": ""}
# what the screen agent is told to do; it never clicks "End the call for everyone" for a plain leave
LEAVE_GOALS = {
    "leave": 'In the video call window, click the red "Leave call" (hang-up) button in the bottom bar. If a box '
             'then asks, click "Just leave the call". Never click "End the call for everyone". Done when the call '
             'screen is gone (you see "You left the meeting", Rejoin or Return to home screen).',
    "end_all": 'In the video call window, click the red "Leave call" (hang-up) button in the bottom bar, then in '
               'the box that opens click "End the call for everyone". If one more box asks to confirm, click its '
               'End call button. Done when the call screen is gone (you see the meeting ended, Rejoin or Return '
               'to home screen).',
}


def _snap(profile: str, tab: int) -> page.Snapshot:
    """A fresh snapshot of the call page's buttons."""
    return page.snapshot(obu.cdp(profile, tab, "Accessibility.getFullAXTree").get("nodes", []), profile, tab)


def _shows(profile: str, tab: int, op: str, seconds: float) -> str | None:
    """Look again every 0.3 s for up to `seconds` for the button `op`; its ref, or None."""
    end = time.monotonic() + seconds
    while True:
        found = skills.call_control(_snap(profile, tab), op)
        if found or time.monotonic() >= end:
            return found
        time.sleep(0.3)


def _meet_key(profile: str, tab: int, op: str) -> None:
    """Press Meet's shortcut for the microphone or the camera in the call tab."""
    key, code, vk = MEET_KEYS[op]
    for kind in ("keyDown", "keyUp"):
        obu.cdp(profile, tab, "Input.dispatchKeyEvent", {"type": kind, "key": key, "code": code,
                                                         "windowsVirtualKeyCode": vk, "modifiers": CTRL})


def _call(args: dict) -> str:
    """Press a call control by its accessible name, then check the call's button changed (the postcondition).
    F113: the change is waited for (up to CHANGE_S) and, on Meet, the keyboard shortcut is tried once.
    F114: end_all = leave, then Meet's "End the call for everyone" (only the host has it). F168: leaving is
    checked (_hang_up); F467: when the page's press did nothing, the screen agent finishes it (_leave_by_screen)."""
    op = str(args.get("op") or "")
    if op not in skills.CALL_BUTTONS and op != "end_all":
        raise ValueError(f"the call can't {op!r} (it can {', '.join(skills.CALL_BUTTONS)}, end_all)")
    if op == "join" and not call_site.call_tabs():
        # v1.41 (D273): "join the meeting" with no meeting page open = the one on now in your calendars
        from jarvis.actions import calendar  # here: calendar imports this file when it joins

        if (event := calendar.pick("")) is not None:
            return calendar.join_event(event)
    profile, tab, site = _call_tab()
    if op == "join":
        return _join(profile, tab)
    with act.OnTab(profile, tab):
        with contextlib.suppress(obu.Unavailable):  # F168 (as F160): Meet hides its bar while the mouse is still
            act.hover_page(profile, tab)
        snap = _snap(profile, tab)
        button = skills.call_control(snap, "leave" if op == "end_all" else op)
        if not button:
            if op in DONE_SIGN and skills.call_control(snap, DONE_SIGN[op]):
                return f"Already {SAID[op].lower().rstrip('.')}."
            raise LookupError(f"I can't find the call's button to {op.replace('_', ' ')}")
        # F337: who records now, to see the call let go of the mic after leaving (asked only when leaving)
        before = media.mic_user() if op in ("leave", "end_all") else ""
        act.click(*page.resolve(button))
        if op in ("leave", "end_all"):
            if (said := _hang_up(profile, tab, op, before)) is not None:
                return said
            # F467: the press did nothing. The screen agent looks at the call's window, so it goes on screen now,
            # while the tab is still claimed (bringing it forward needs the page)
            _bring_forward(profile, tab)
        elif op in DONE_SIGN:  # the button now offers the opposite: that's how we know it worked
            if not _shows(profile, tab, DONE_SIGN[op], CHANGE_S):
                if site != "meet" or op not in MEET_KEYS:
                    raise RuntimeError("the call didn't change (its button is the same)")
                _meet_key(profile, tab, op)
                if not _shows(profile, tab, DONE_SIGN[op], CHANGE_S):
                    raise RuntimeError("the call didn't change, by click or by Meet's shortcut")
        else:
            time.sleep(0.6)  # let the page react before the tab is given back
    if op in ("leave", "end_all"):  # the tab is given back first: the screen agent clicks it as a person would
        return _leave_by_screen(profile, tab, op, before)
    return SAID[op]


def _call_tab() -> tuple[str, int, str]:
    """(profile folder, tab id, site) of the call: the tab Jarvis just opened when it is one, else the first found.
    F291: an old Meet tab in another profile must not be the one joined."""
    calls = call_site.call_tabs()
    if not calls:
        raise LookupError("I don't see a call open in Chrome")
    chosen = next((c for c in calls if c[1] == browser.CURRENT["tab"]), calls[0])
    return chosen[0], chosen[1], chosen[3]


def _join(profile: str, tab: int) -> str:
    """Press Join and check it (F291: "you should be in the call" was never checked): done when the Leave button shows;
    a call that must let you in first is said as that; otherwise RuntimeError. F351: a press that did nothing (Join
    still on the page after JOIN_RETRY_S) is tried again, up to JOIN_PRESSES times."""
    with act.OnTab(profile, tab):
        with contextlib.suppress(obu.Unavailable):  # Meet hides its bar while the mouse is still (F168)
            act.hover_page(profile, tab)
        snap = _snap(profile, tab)
        if skills.call_control(snap, "leave"):
            return "You're already in the call."
        button = skills.call_control(snap, "join")
        if not button:
            raise LookupError("I can't find the Join button on the call's page")
        asking = "ask to join" in snap.labels[button].lower()
        before = media.mic_user()  # F336: who records now; Chrome starting to record after the click = in the call
        _press_join(snap.labels[button], button, 1)
        presses, pressed = 1, time.monotonic()
        end, hovered = time.monotonic() + JOIN_S, time.monotonic()
        while time.monotonic() < end:
            snap = _snap(profile, tab)
            if skills.call_control(snap, "leave"):
                # an "asking to be let in" page has a Leave button too: it counts only when Join was not a request
                return "You're in the call." if not asking else "I asked to join; the host has to let you in."
            again = skills.call_control(snap, "join")
            if asking and not again:
                return "I asked to join; the host has to let you in."
            if not asking and _chrome_took_mic(before):  # F336: Meet hid its bar, but the call has the mic
                return "You're in the call."
            if again and presses < JOIN_PRESSES and time.monotonic() - pressed > JOIN_RETRY_S:
                presses += 1  # F351: the page still shows Join, so the last press did nothing
                _press_join(snap.labels[again], again, presses)
                pressed = time.monotonic()
            elif time.monotonic() - hovered > HOVER_EVERY_S:  # F317: bring Meet's bar back to see its Leave button
                with contextlib.suppress(obu.Unavailable):
                    act.hover_page(profile, tab)
                hovered = time.monotonic()
            time.sleep(0.3)
        # F317 (12-03 01:27): "I don't see the call yet" though it may have worked. The Join button gone = the page
        # moved on: said as unsure, never as failed; still on the page = the press did nothing
        snap = _snap(profile, tab)
        if not skills.call_control(snap, "join"):
            return "I pressed Join and the join page is gone, but I can't see the call's buttons to be sure you're in."
        # F351: the log said only "pressed Join" before; what the page shows now tells the next failure's cause
        logger.warning("join: Join still on the page after %d presses; its buttons: %s", presses, _buttons(snap))
    raise RuntimeError("I pressed Join, but I don't see the call yet")


def _press_join(label: str, ref: str, attempt: int) -> None:
    """Press the Join button: a real click the first times, Enter on the focused button the last time (F351).
    Logs what was pressed and how, so a failed join can be read back from the log."""
    if attempt < JOIN_PRESSES:
        where = act.click(*page.resolve(ref))
        how = f"click at {where}"
    else:  # two clicks did nothing: the keyboard reaches the button even when something odd lies over it
        act.press_on(*page.resolve(ref), "Enter")
        how = "Enter on the button"
    logger.info("join: pressed %s (try %d, %s)", label, attempt, how)


def _buttons(snap: page.Snapshot) -> str:
    """The page's button names, short, for the log (F351). F462: menu items, links and options too, with their role,
    since a box's choices may not be buttons."""
    names = []
    for label in snap.labels.values():
        role, _, name = label.partition(" ")
        if role in ("button", "menuitem", "switch", "link", "option", "radio"):
            names.append(name.strip('"')[:30] if role == "button" else f"{role} {name.strip(chr(34))[:30]}")
    return ", ".join(names[:25]) or "none"


def _chrome_took_mic(before: str) -> bool:
    """F336 (12-06 15:04): Join worked (Chrome took the mic 20 s later, and Jarvis's call watch said "in a call on
    Meet") but the page's Leave button never showed in time, so the join was said to have failed. Chrome starting to
    record when it wasn't before is the call's own sign. Muted in the call, there is no such sign: nothing changes.
    On a Mac (P3 part 4) the recorder is only "an app"; starting right after Join, that is the call too."""
    user = media.mic_user()
    return not before and ("chrome" in user.lower() or user == media.UNNAMED)


def _chrome_let_go(before: str) -> bool:
    """F337: Chrome was recording (the call had the mic) and has stopped: the call is over for this computer.
    A Mac says only "an app" (P3): that app stopping during a hang-up counts the same."""
    if before == media.UNNAMED:
        return not media.mic_user()
    return "chrome" in before.lower() and "chrome" not in media.mic_user().lower()


def _hang_up(profile: str, tab: int, op: str, before: str) -> str | None:
    """After pressing Leave: answer the host's choice box, then check the call is really left. `before` is who
    recorded before the press (F337: the call letting go of the mic counts as left).
    F168 (11-25 00:47 "end this meet" -> "Left the call", but nothing happened): as the host, Meet first asks "Just
    leave the call" or "End the call for everyone", and Jarvis stopped there. Now leave picks "Just leave the call",
    end_all picks "End the call for everyone"; a guest gets no box (Leave leaves at once). It is done only when the
    Leave button is gone or Rejoin shows. Returns what to say, or None when the press did nothing (F467: no box and
    the call still on after POPUP_S, or still on after LEAVE_S): the screen agent then finishes it."""
    start = time.monotonic()
    end, chose, confirmed = start + LEAVE_S, False, False
    snap = None
    while time.monotonic() < end:
        snap = _snap(profile, tab)
        choice = None if chose else skills.call_control(snap, "end_all" if op == "end_all" else "leave_only")
        confirm = _end_confirm(snap) if op == "end_all" and chose and not confirmed else None
        if choice:
            act.click(*page.resolve(choice))
            chose = True
        elif confirm:  # F337: Meet asked once more ("End the call for everyone?" … End call)
            act.click(*page.resolve(confirm))
            confirmed = True
        elif _left(snap, before):
            if op == "end_all" and not chose:  # a guest: leaving was all it could do
                return "Left the call. Only the host can end it for everyone, so it goes on for the others."
            return SAID[op]
        elif not chose and time.monotonic() - start > POPUP_S:
            # F467 (12-17 22:05, 12-18 14:06): Meet showed no box and the call is still on: the press did nothing.
            # Pressing again from the page did nothing either (F462), so a real click on screen takes over.
            break
        time.sleep(0.3)
    # F462: what the page shows now tells the next failure's cause
    logger.warning("leave (%s): the page's own press did nothing; its buttons: %s", op,
                   _buttons(snap) if snap else "none")
    return None


def _left(snap: page.Snapshot, before: str) -> bool:
    """Is the call over on this page? Rejoin (or "Return to home screen") shows, the Leave button is gone, or the
    call let go of the mic (F337)."""
    return bool(skills.call_control(snap, "left")) or not skills.call_control(snap, "leave") or _chrome_let_go(before)


# ---------- leaving by the screen agent (F467) ----------

def _bring_forward(profile: str, tab: int) -> None:
    """Put the call's tab in front and its window on screen, so the screen agent sees it (the share's own way,
    F72). A call window that can't be told apart is left as it is: the agent then says what it sees."""
    with contextlib.suppress(LookupError, obu.Unavailable, RuntimeError):
        share_flow.WORLD.bring_forward(profile, tab)


def _leave_by_screen(profile: str, tab: int, op: str, before: str) -> str:
    """F467: the page's press did nothing, so the screen agent clicks Leave call and the choice asked for with the
    real pointer (LEAVE_GOALS). Its Leave / End clicks are part of the leave you approved (LEAVING). Done only when
    the call is over (_call_over); otherwise RuntimeError, as before."""
    if VISION["look"] is None:
        raise RuntimeError("I pressed Leave, but the call is still on")
    logger.info("leave (%s): the screen agent takes over", op)
    LEAVING["op"] = op
    try:
        status, message = VISION["look"](LEAVE_GOALS[op])
    finally:
        LEAVING["op"] = ""
    logger.info("leave (%s): screen agent %s: %s", op, status, message)
    if status == "asked":  # it needs your yes to pictures of the screen first; your yes goes on from there
        return message
    if _call_over(profile, tab, before):
        return SAID[op]
    raise RuntimeError(f"I pressed Leave, but the call is still on (on screen too: {message})")


def _call_over(profile: str, tab: int, before: str) -> bool:
    """After the screen agent: is the call over? Its tab is closed, or its page shows it left (_left)."""
    if tab not in {c[1] for c in call_site.call_tabs()}:
        return True
    try:
        with act.OnTab(profile, tab):
            with contextlib.suppress(obu.Unavailable):  # Meet hides its bar while the mouse is still (F168)
                act.hover_page(profile, tab)
            return _left(_snap(profile, tab), before)
    except (obu.Unavailable, LookupError):
        return _chrome_let_go(before)


def _end_confirm(snap: page.Snapshot) -> str | None:
    """F337: the End button of Meet's last "end the call for everyone?" box, or None. Meet's own bar button is
    "Leave call", so a button named exactly "End call" (or "End") is the box's."""
    for ref, label in snap.labels.items():
        role, _, name = label.partition(" ")
        if role == "button" and END_CONFIRM.match(name.strip('"')):
            return ref
    return None


# ---------- web.call_chat (F122) ----------

def _call_chat(_args: dict) -> str:
    """F122: every message in the open call's chat, word for word, read from the page (not OCR, which cut the
    text off and mixed it with the video area). Opens the chat panel first when it is closed."""
    calls = call_site.call_tabs()
    if not calls:
        raise LookupError("I don't see a call open in Chrome")
    profile, tab = calls[0][0], calls[0][1]
    with act.OnTab(profile, tab):
        raw = obu.evaluate(profile, tab, skills.CHAT_SCRIPT)
        if not raw:  # the panel is closed: open it, give the messages a moment to draw, read again
            button = skills.chat_button(_snap(profile, tab))
            if not button:
                raise LookupError("I can't find the call's chat (is the chat panel there?)")
            act.click(*page.resolve(button))
            time.sleep(1.0)
            raw = obu.evaluate(profile, tab, skills.CHAT_SCRIPT)
    text = skills.chat_text(raw)
    return text or "The call's chat is empty."


register(Spec(kind="web.call", title="Control the call (mute, camera, leave, admit, end for everyone)", risk="change",
              run=_call, describe=lambda a: "end the call for everyone" if a.get("op") == "end_all"
              else f"{str(a.get('op', '')).replace('_', ' ')} in the call",
              risk_of=lambda a: "loss" if a.get("op") in ("leave", "end_all") else "change",
              args={"op": "mute, unmute, camera_off, camera_on, leave, admit, hand, join, end_all (end it for "
                    "everyone; host only)"}, example={"op": "mute"}))
register(Spec(kind="web.call_chat", title="Read the call's chat", risk="view", run=_call_chat,
              describe=lambda a: "read the call's chat", example={}))
