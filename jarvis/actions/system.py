"""System actions: media and display (C), connectivity (D), power (E), timers (F), questions (G).

Importing this module registers them with the gate. Each one only calls jarvis/hands/. Replies
such as "Volume 40." are short fixed phrases, so after the first time they are spoken straight
from the voice cache (templated phrases, D86).

Risk (policy.py): questions are "read"; volume, brightness, Bluetooth … are "change" and can be
undone; turning Wi-Fi OFF and sleep are "loss", shutdown / restart "floor" (D128/D129: they ask, or are said
first with a 3-second "stop" at safety level free).
"""

import time
from datetime import datetime

from jarvis.actions.registry import NO_UNDO, Spec, register
from jarvis.core import config
from jarvis.hands import media, system, timers, tools

VERIFY_WAIT_S = 2.0  # Bluetooth, Wi-Fi and players can take a moment to report their new state


def _eventually(check) -> bool:
    """Did `check()` become true within VERIFY_WAIT_S? (verify helper, no fixed sleeps)"""
    return tools.wait_for(check, VERIFY_WAIT_S)


def _do(effect, words: str) -> str:
    """Run effect() and return the fixed reply (for actions whose answer is always the same)."""
    effect()
    return words


def _on(args: dict) -> bool:
    """The 'on' argument as a bool (accepts true/false, on/off, yes/no, 1/0)."""
    value = args.get("on", True)
    return value if isinstance(value, bool) else str(value).strip().lower() in ("true", "on", "yes", "1")


def _toggle_spec(kind: str, title: str, thing: str, read, write, example_on: bool, risk: str = "change") -> None:
    """Register an on/off action that can be checked (read) and undone (write the old value)."""
    register(Spec(
        kind=kind, title=title, risk=risk,
        run=lambda a: _do(lambda: write(_on(a)), f"{thing} {'on' if _on(a) else 'off'}."),
        describe=lambda a: f"turn {thing.lower()} {'on' if _on(a) else 'off'}",
        verify=lambda a, _: tools.DRY_RUN is not None or _eventually(lambda: read() == _on(a)),
        snapshot=lambda a: read(), undo=lambda a, before: write(before),
        args={"on": "true or false"},
        example={"on": example_on},
    ))


# ---------- C. media players ----------

def _media(args: dict) -> str:
    """Play / pause / next / previous on the right player."""
    op = str(args.get("op", "toggle"))
    if op not in ("play", "pause", "toggle", "next", "previous"):
        raise ValueError("op must be play, pause, toggle, next or previous")
    media.player_command(op, args.get("player", ""))
    return {"play": "Playing.", "pause": "Paused.", "next": "Next.", "previous": "Previous."}.get(op, "Done.")


def _media_snapshot(args: dict):
    """Before play/pause: which player and its state. A skipped track can't be un-skipped: NO_UNDO."""
    player = media.pick_player(str(args.get("op", "toggle")))
    args["player"] = player  # bind: the same player is checked and undone
    if args.get("op") in ("next", "previous"):
        return NO_UNDO
    return {"player": player, "status": media.status(player)}


def _media_verify(args: dict, _result) -> bool:
    """For play/pause, the player really is playing/paused now. Skips are trusted (no clear signal), and so is a
    player whose state can't be read (a Mac's media keys, P3: "Unknown")."""
    op = args.get("op")
    if op not in ("play", "pause") or tools.DRY_RUN is not None:
        return True
    wanted = "Playing" if op == "play" else "Paused"
    return _eventually(lambda: media.status(args["player"]) in (wanted, "Unknown"))


def _media_undo(_args: dict, saved: dict) -> None:
    """Put play/pause back the way it was."""
    media.player_command("play" if saved["status"] == "Playing" else "pause", saved["player"])


MEDIA_WORDS = {"play": "play the media", "pause": "pause the media", "toggle": "play or pause the media",
               "next": "skip to the next track", "previous": "go back a track"}

register(Spec(
    kind="media.control", title="Play, pause or skip media", risk="view",
    run=_media, describe=lambda a: MEDIA_WORDS.get(str(a.get("op")), "control the media"),
    verify=_media_verify, snapshot=_media_snapshot, undo=_media_undo,
    args={"op": "play | pause | toggle | next | previous"},
    example={"op": "toggle"},
))

register(Spec(
    kind="media.playing", title="Say what is playing", risk="read",
    run=lambda a: media.now_playing(), describe=lambda a: "say what is playing", example={},
))


# ---------- C. volume, microphone, brightness ----------

def _level_spec(kind: str, title: str, word: str, get, set_, risk: str = "change") -> None:
    """Register a 0-100 level ('40', '+10', '-10') with verify and undo."""
    register(Spec(
        kind=kind, title=title, risk=risk,
        run=lambda a: f"{word} {set_(a.get('level', ''))}.",
        describe=lambda a: f"set the {word.lower()} to {a.get('level')}",
        verify=lambda a, result: tools.DRY_RUN is not None or _eventually(lambda: f"{word} {get()}." == result),
        snapshot=lambda a: get(), undo=lambda a, before: set_(before),
        args={"level": "0-100, or +10 / -10"},
        example={"level": "+0"},  # "+0" changes nothing: safe to run for real
    ))


# D128: what you hear and see is "view" (never asks); the microphone stays "change" (a call depends on it)
_level_spec("volume.set", "Set the volume", "Volume", lambda: media.audio()[0], media.set_volume, risk="view")
_level_spec("mic.volume", "Set the microphone volume", "Microphone",
            lambda: media.audio(media.MIC)[0], lambda level: media.set_volume(level, media.MIC))
_level_spec("brightness.set", "Set the screen brightness", "Brightness", media.brightness, media.set_brightness,
            risk="view")


def _mute(device: str):
    """(read, write) for the mute state of the speaker or the microphone."""
    return (lambda: media.audio(device)[1]), (lambda on: media.set_mute(on, device))


_toggle_spec("volume.mute", "Mute the sound", "Mute", *_mute(media.SPEAKER), example_on=False, risk="view")
_toggle_spec("mic.mute", "Mute the microphone", "Microphone mute", *_mute(media.MIC), example_on=False)
_toggle_spec("nightlight.set", "Night light on or off", "Night light", media.nightlight, media.set_nightlight,
             example_on=False, risk="view")
_toggle_spec("dnd.set", "Do not disturb on or off", "Do not disturb", media.dnd, media.set_dnd, example_on=False)

register(Spec(
    kind="notifications.clear", title="Clear notifications", risk="change",
    run=lambda a: _do(media.clear_notifications, "Cleared."),
    describe=lambda a: "clear all notifications", example={},
))


# ---------- D. connectivity ----------

register(Spec(
    kind="wifi.on", title="Turn Wi-Fi on", risk="change",
    run=lambda a: _do(lambda: system.set_wifi(True), "Wi-Fi on."), describe=lambda a: "turn Wi-Fi on",
    verify=lambda a, _: tools.DRY_RUN is not None or _eventually(system.wifi_on),
    snapshot=lambda a: system.wifi_on(), undo=lambda a, before: system.set_wifi(before),
    example={},
))

register(Spec(
    # D128: cuts the internet (and Claude and cloud speech) until "Wi-Fi on"; nothing is lost, but a download or a
    # call may break: "loss" (asks, or a countdown at "free")
    kind="wifi.off", title="Turn Wi-Fi off", risk="loss",
    run=lambda a: _do(lambda: system.set_wifi(False), "Wi-Fi off."), describe=lambda a: "turn Wi-Fi off",
    verify=lambda a, _: tools.DRY_RUN is not None or _eventually(lambda: not system.wifi_on()),
    snapshot=lambda a: system.wifi_on(), undo=lambda a, before: system.set_wifi(before),
    example={},
))

_toggle_spec("bluetooth.set", "Bluetooth on or off", "Bluetooth", system.bluetooth_on, system.set_bluetooth,
             example_on=True)


# ---------- E. power and session ----------

register(Spec(
    kind="session.lock", title="Lock the screen", risk="change",
    run=lambda a: system.power("lock"), describe=lambda a: "lock the screen", example={},
))

def _no_lock(args: dict) -> str:
    """Turn No-lock mode on (for `hours`, or no_lock.hours) or off; the reply says until when."""
    if not _on(args):
        system.set_no_lock(False)
        return "No-lock is off. Your PC locks and sleeps normally again."
    until = system.set_no_lock(True, float(args.get("hours") or config.get("no_lock.hours")))
    when = datetime.fromtimestamp(until).strftime("%H:%M") if until else "the set time"
    return f"No-lock is on until {when}. The PC won't lock or sleep by itself."  # D321: no screensaver on Omarchy


register(Spec(
    # D188: while you are away, the PC never locks by itself and never sleeps (a locked PC is out of Jarvis's reach),
    # until it is turned off or no_lock.hours pass. D321: on Omarchy through its own Stay awake (no screensaver either),
    # so nothing has to be set up by hand. "Lock the PC" still locks. "change": it can be undone, and it ends by itself
    kind="session.no_lock", title="No-lock mode on or off", risk="change",
    run=_no_lock,
    describe=lambda a: f"turn No-lock mode {'on' if _on(a) else 'off'}",
    verify=lambda a, _: tools.DRY_RUN is not None or (system.no_lock_until() > 0) == _on(a),
    snapshot=lambda a: system.no_lock_until() > 0,
    undo=lambda a, was_on: system.set_no_lock(was_on, float(config.get("no_lock.hours"))),
    args={"on": "true or false", "hours": "how long it stays on (optional; no_lock.hours by default)"},
    example={"on": False},
))

register(Spec(
    # D128: sleep keeps everything open ("loss": asks, countdown at "free"); shut down and restart close every app
    # and can lose unsaved work everywhere ("floor": asks; said first with a "stop" window at free, D129)
    kind="power.action", title="Sleep, shut down or restart the computer", risk="floor",
    risk_of=lambda a: "loss" if str(a.get("op")) == "sleep" else "floor",
    run=lambda a: system.power(_power_op(a)),
    describe=lambda a: {"sleep": "put the computer to sleep", "shutdown": "shut down the computer",
                        "restart": "restart the computer"}.get(str(a.get("op")), "change the power state"),
    args={"op": "sleep | shutdown | restart"},
    example={"op": "sleep"},
))


def _power_op(args: dict) -> str:
    """The power op, checked (lock has its own action)."""
    op = str(args.get("op", ""))
    if op not in ("sleep", "shutdown", "restart"):
        raise ValueError("op must be sleep, shutdown or restart")
    return op


register(Spec(
    kind="power.profile", title="Change the power profile", risk="change",
    run=lambda a: _do(lambda: system.set_power_profile(str(a.get("name"))), f"Power profile {a.get('name')}."),
    describe=lambda a: f"switch to the {a.get('name')} power profile",
    verify=lambda a, _: tools.DRY_RUN is not None or _eventually(
        lambda: system.power_profile() == system.PROFILES.get(str(a.get("name")), a.get("name"))),
    snapshot=lambda a: system.power_profile(), undo=lambda a, before: system.set_power_profile(before),
    args={"name": "performance | balanced | power-saver"},
    example={"name": "balanced"},
))


# ---------- F. timers and reminders ----------

def _set_timer(args: dict) -> str:
    """Set the timer; the reply says when, in words."""
    due, text = float(args["due"]), str(args.get("text", ""))
    if due <= time.time():
        raise ValueError("that time has already passed")
    timers.add(due, text)
    when = timers.describe_due(due)
    return f"I'll remind you {when}: {text}." if text else f"Timer set, {when}."


def _list_timers(_args: dict) -> str:
    """The timers still to come, in words."""
    pending = timers.pending()
    if not pending:
        return "No timers are set."
    return " ".join(f"{'Reminder ' + repr(t.text) if t.text else 'Timer'} {timers.describe_due(t.due)}."
                    for t in pending)


register(Spec(
    kind="timer.set", title="Set a timer or reminder", risk="change",
    run=_set_timer,
    describe=lambda a: f"set a {'reminder' if a.get('text') else 'timer'} {timers.describe_due(float(a['due']))}",
    snapshot=lambda a: float(a["due"]), undo=lambda a, due: timers.cancel(due=due),
    args={"due": "when, as epoch seconds", "text": "what to remind you of (optional)"},
    example={"due": "0", "text": "usertest"},  # the usertest swaps in a time 1 hour ahead
))

register(Spec(
    kind="timer.list", title="Say which timers are set", risk="read",
    run=_list_timers, describe=lambda a: "list the timers", example={},
))

register(Spec(
    kind="timer.cancel", title="Cancel a timer", risk="change",
    run=lambda a: _cancelled(timers.cancel(str(a.get("which", "next")))),
    describe=lambda a: f"cancel {'all timers' if a.get('which') == 'all' else 'the timer'}",
    args={"which": "next | last | all"},
    example={"which": "next"},
))


def _cancelled(count: int) -> str:
    """'Timer cancelled.' / 'Cancelled 3 timers.' / 'No timers are set.'"""
    return {0: "No timers are set.", 1: "Timer cancelled."}.get(count, f"Cancelled {count} timers.")


# ---------- G. questions about the machine ----------

register(Spec(
    kind="device.info", title="Answer a question about the computer", risk="read",
    run=lambda a: system.info(str(a.get("topic", ""))),
    describe=lambda a: f"check the {a.get('topic')}",
    args={"topic": " | ".join(system.TOPICS)},
    example={"topic": "battery"},
))
