"""Media players, volume, microphone, brightness, night light, do-not-disturb (family C).

    media.player_command("pause")     # MPRIS: the player that is playing
    media.set_volume("+10")           # "40", "+10", "-10"; never above 100 % (or above where it already is)
    media.set_dnd(True)

Media players are reached over MPRIS with `gdbus` (playerctl isn't installed here, D42). Jarvis's
own voice is not an MPRIS player, so "pause" can never pause Jarvis.
Volume and microphone go through PipeWire. The speaker is the one Omarchy's volume keys, top bar and volume popup
use: `omarchy-audio-output-sink` looks through a DSP filter in front of the speakers (a speaker tuning, EasyEffects)
to the real output, changed with `pactl` (F182); without Omarchy, the default speaker through `wpctl`. Brightness
goes through Omarchy's own script,
which knows which of this laptop's two backlights is the screen; plain `brightnessctl` otherwise.
Night light and do-not-disturb are toggles in Omarchy, so the state is read first and only
toggled when it differs (D42).
On a Mac (P3) volume, the microphone, the players and brightness come from hands/macos_media.py (`_mac()` below);
the level arithmetic here is shared. Night light, do-not-disturb and clearing notifications say unavailable there.
"""

import json
import os
import re

from jarvis.core import log, platform
from jarvis.hands import desktop, tools

logger = log.get("media")
MIN_BRIGHTNESS = 5  # never darker than this by voice: a black screen is hard to fix by voice
MPRIS = "org.mpris.MediaPlayer2"


def _mac():
    """hands/macos_media.py on a Mac (P3), else None: Linux runs the code below, as before."""
    if platform.system() != "macos":
        return None
    from jarvis.hands import macos_media

    return macos_media


# ---------- media players (MPRIS) ----------

def _bus(dest: str, path: str, method: str, *args: str, change: bool = False) -> str:
    """One D-Bus call on the session bus through gdbus."""
    command = ["gdbus", "call", "--session", "--dest", dest, "--object-path", path, "--method", method, *args]
    return tools.change(command) if change else tools.read(command)


def players() -> list[str]:
    """The bus names of every running media player (on a Mac: Music, Spotify and the media keys)."""
    if mac := _mac():
        return mac.players()
    names = _bus("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus.ListNames")
    return re.findall(rf"'({re.escape(MPRIS)}\.[^']+)'", names)


def _property(player: str, name: str, interface: str = f"{MPRIS}.Player") -> str:
    """A player property as gdbus prints it, e.g. "(<'Playing'>,)"."""
    return _bus(player, "/org/mpris/MediaPlayer2", "org.freedesktop.DBus.Properties.Get", interface, name)


def status(player: str) -> str:
    """Playing | Paused | Stopped (Unknown for a Mac's media keys)."""
    if mac := _mac():
        return mac.status(player)
    found = re.search(r"'(\w+)'", _property(player, "PlaybackStatus"))
    return found.group(1) if found else "Stopped"


def pick_player(op: str) -> str:
    """Which player a command is for: the playing one for pause/next, a paused one for play."""
    if mac := _mac():
        return mac.pick_player(op)
    found = players()
    if not found:
        raise tools.Unavailable("no media player is open")
    states = {p: status(p) for p in found}
    wanted = ("Paused", "Stopped") if op == "play" else ("Playing",)
    return next((p for p in found if states[p] in wanted), found[0])


def player_command(op: str, player: str = "") -> str:
    """play | pause | toggle | next | previous on one player. Returns the player's bus name."""
    if mac := _mac():
        return mac.player_command(op, player)
    method = {"play": "Play", "pause": "Pause", "toggle": "PlayPause", "next": "Next", "previous": "Previous"}[op]
    player = player or pick_player(op)
    _bus(player, "/org/mpris/MediaPlayer2", f"{MPRIS}.Player.{method}", change=True)
    return player


def playing() -> bool:
    """Is any media player playing right now? (The phone's Play / Pause tile, D190.)"""
    if mac := _mac():
        return mac.playing()
    return any(status(p) == "Playing" for p in players())


def _track(player: str) -> tuple[str, str]:
    """(title, artist) of what a player has; a YouTube video's artist is its channel ("WEB II"). "" when missing."""
    meta = _property(player, "Metadata")
    title = re.search(r"'xesam:title': <'((?:[^'\\]|\\.)*)'>", meta)
    artist = re.search(r"'xesam:artist': <\['((?:[^'\\]|\\.)*)'", meta)
    return (title.group(1) if title else ""), (artist.group(1) if artist else "")


def now_playing() -> str:
    """What is playing, in words."""
    if mac := _mac():
        return mac.now_playing()
    found = players()
    if not found:
        return "Nothing is playing."
    player = next((p for p in found if status(p) == "Playing"), found[0])
    title, artist = _track(player)
    app = re.search(r"'([^']*)'", _property(player, "Identity", MPRIS))
    what = (title or "something") + (f" by {artist}" if artist else "")
    return f"{status(player)} in {app.group(1) if app else 'a player'}: {what}."


def playing_track() -> tuple[str, str]:
    """(title, artist) of the media playing right now, in any window or tab; ("", "") when nothing plays."""
    if mac := _mac():
        return mac.playing_track()
    player = next((p for p in players() if status(p) == "Playing"), None)
    return _track(player) if player else ("", "")


# ---------- volume and microphone (wpctl) ----------

SPEAKER, MIC = "@DEFAULT_AUDIO_SINK@", "@DEFAULT_AUDIO_SOURCE@"


def _real_speaker() -> str:
    """The sink whose volume and mute are what you hear, as Omarchy's keys and top bar see it; "" when Omarchy's
    resolver isn't there (then the default speaker is used, through wpctl).

    F182 (live 11-25): the default sink here is a DSP filter (effect_input.laptop_speaker_studio). Jarvis changed the
    filter's own level and mute, so the speakers got quieter while the top bar showed the real speaker's number, and
    a mute from Jarvis could not be undone with the keyboard's mute key, which toggles the real speaker."""
    if not tools.have("omarchy-audio-output-sink"):
        return ""
    try:
        return tools.read(["omarchy-audio-output-sink"]).strip()
    except RuntimeError:
        return ""


def audio(device: str = SPEAKER) -> tuple[int, bool]:
    """(volume in percent, muted?) of the speaker (the real one, see _real_speaker) or the default microphone."""
    if mac := _mac():
        return mac.volume(mic=device == MIC)
    if device == SPEAKER and (sink := _real_speaker()):
        volume = re.search(r"(\d+)%", tools.read(["pactl", "get-sink-volume", sink]))  # "… / 40% / -23.88 dB"
        if not volume:
            raise RuntimeError("couldn't read the volume")
        return int(volume.group(1)), "yes" in tools.read(["pactl", "get-sink-mute", sink])
    out = tools.read(["wpctl", "get-volume", device])  # "Volume: 0.40" or "Volume: 0.40 [MUTED]"
    found = re.search(r"Volume:\s*([\d.]+)", out)
    if not found:
        raise RuntimeError("couldn't read the volume")
    return round(float(found.group(1)) * 100), "MUTED" in out


def target_level(level: str | int, current: int, low: int = 0) -> int:
    """'40' -> 40, '+10' -> current + 10, '-10' -> current - 10; kept between `low` and 100, except that a level
    already above 100 (Omarchy's keys go to 150 %) is never pulled down by "volume up"."""
    text = str(level).strip().rstrip("%")
    relative = text[:1] in "+-"
    value = current + int(text) if relative else int(text)
    high = max(100, current) if relative else 100  # a step never jumps a level above 100 % down to 100
    return max(low, min(high, value))


def set_volume(level: str | int, device: str = SPEAKER) -> int:
    """Set the speaker (or mic) volume; also unmutes, so you hear the change. Returns the new percent."""
    percent = target_level(level, audio(device)[0])
    if mac := _mac():
        mac.set_level(percent, mic=device == MIC)
        return percent
    if device == SPEAKER and (sink := _real_speaker()):
        tools.change(["pactl", "set-sink-volume", sink, f"{percent}%"])
        tools.change(["pactl", "set-sink-mute", sink, "0"])
        return percent
    tools.change(["wpctl", "set-volume", device, f"{percent / 100:.2f}"])
    tools.change(["wpctl", "set-mute", device, "0"])
    return percent


def set_mute(muted: bool, device: str = SPEAKER) -> None:
    """Mute or unmute the speaker (the real one, see _real_speaker) or the default microphone."""
    if mac := _mac():
        mac.set_muted(muted, mic=device == MIC)
        return
    if device == SPEAKER and (sink := _real_speaker()):
        tools.change(["pactl", "set-sink-mute", sink, "1" if muted else "0"])
        return
    tools.change(["wpctl", "set-mute", device, "1" if muted else "0"])


UNNAMED = "an app"  # mic_user() on a Mac (macos_media.MIC_USER): something records, but not what (P3)


def mic_in_use() -> bool:
    """Is another app recording from a microphone right now (a call, a recorder)? Jarvis's own is ignored.

    Used to keep Jarvis quiet during calls (automation-catalog N). Read from PipeWire's object list.
    """
    return bool(mic_user())


# the app last seen recording ('' = none): a change is logged once, so the log says who held the mic (F233)
_MIC = {"user": ""}


def mic_user() -> str:
    """The name of the other app recording from a microphone now, '' when none (or when it can't be told)."""
    if mac := _mac():  # a Mac can't name it: "an app"
        return mac.mic_user()
    try:
        objects = json.loads(tools.read(["pw-dump"], timeout=3))
    except (RuntimeError, ValueError):
        return ""  # can't tell: don't block Jarvis on it
    user = ""
    for item in objects:
        info = item.get("info") or {}
        props = info.get("props") or {}
        pid = props.get("application.process.id")
        # F233: a mic filter (the "Clean Mic" denoiser) has its own capture stream: passive, with no process id.
        # It runs whenever anything records, Jarvis's push-to-talk included, so it is never a call by itself
        if (not str(props.get("media.class", "")).startswith("Stream/Input/Audio") or info.get("state") != "running"
                or props.get("node.passive") or pid is None or str(pid) == str(os.getpid())):
            continue
        user = str(props.get("application.name") or props.get("application.process.binary") or "an app")
        break
    if user != _MIC["user"]:
        logger.info(f"mic in use by {user}" if user else f"mic free again (was {_MIC['user']})")
        _MIC["user"] = user
    return user


# ---------- brightness ----------

def brightness() -> int:
    """Screen brightness in percent."""
    if mac := _mac():
        return mac.brightness()
    if tools.have("omarchy-brightness-display"):
        return int(tools.read(["omarchy-brightness-display", "--no-osd"]).strip().rstrip("%"))
    return int(tools.read(["brightnessctl", "-m"]).split(",")[3].rstrip("%"))


def set_brightness(level: str | int) -> int:
    """Set screen brightness ('60', '+10', '-10'), never below MIN_BRIGHTNESS. Returns the new percent."""
    percent = target_level(level, brightness(), MIN_BRIGHTNESS)
    if mac := _mac():
        mac.set_brightness(percent)
    elif tools.have("omarchy-brightness-display"):
        tools.change(["omarchy-brightness-display", f"{percent}%"])  # also shows Omarchy's on-screen meter
    else:
        tools.change(["brightnessctl", "set", f"{percent}%"])
    return percent


# ---------- night light and do-not-disturb ----------

def nightlight() -> bool:
    """Is the night light on?"""
    desktop.need("night_light", "the night light")
    return '"enabled":true' in tools.read(["omarchy-toggle-nightlight", "--status"]).replace(" ", "")


def set_nightlight(on: bool) -> None:
    """Turn the night light on or off (Omarchy only has a toggle, so toggle only when needed)."""
    if nightlight() != on:
        tools.change(["omarchy-toggle-nightlight"], timeout=10)  # it may wait for hyprsunset to start


def dnd() -> bool:
    """Is do-not-disturb on (notifications silenced)?"""
    desktop.need("dnd", "do not disturb")
    return tools.read(["omarchy-shell", "notifications", "isDnd"]).strip() == "on"


def set_dnd(on: bool) -> None:
    """Silence notifications, or let them through again."""
    desktop.need("dnd", "do not disturb")
    tools.change(["omarchy-shell", "notifications", "setDnd", "on" if on else "off"])


def clear_notifications() -> None:
    """Dismiss every notification on screen."""
    desktop.need("clear_notifications", "clearing notifications")
    tools.change(["omarchy-shell", "notifications", "dismissAll"])
