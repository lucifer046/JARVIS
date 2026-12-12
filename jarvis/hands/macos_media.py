"""Volume, the microphone, media players and brightness on a Mac (platforms P3 part 3, D303; plan 03-macos.md §4).

    macos_media.volume(mic=False)        # (40, False): percent and muted, from AppleScript's volume settings
    macos_media.player_command("pause", "Spotify")
    macos_media.set_brightness(60)       # the built-in screen

hands/media.py calls these on a Mac (its `_mac()` switch); the level arithmetic (+10, never above 100) stays there.
- Volume and the microphone's level: AppleScript (`osascript`), no permission needed. A Mac has no mute for the
  microphone, so muting it sets its level to 0 and unmuting puts the level back.
- Players: Music and Spotify through AppleScript (play, pause, what's playing; macOS asks once to let Jarvis
  control each); anything else (a video in Chrome) through the keyboard's media keys, whose state can't be read.
- Brightness: the built-in screen's exact level through DisplayServices, the framework macOS's own brightness keys
  use (not public, but stable for years and used by every brightness tool); an external screen says unavailable.
- The microphone: CoreAudio says only that an app records, not which (audio/macos_audio.py); while Jarvis records
  itself, another app can't be told apart, so nothing is said then.
Every call into macOS is in the small functions at the end, which the tests replace (tests/test_macos_system.py).
"""

import ctypes
import re

from jarvis.audio import capture, macos_audio
from jarvis.hands import macos_input, tools

APPS = ("Music", "Spotify")  # the players AppleScript can ask what is playing
KEYS = "media keys"  # any other player (a video in Chrome): the keyboard's media keys, state unknown
MEDIA_KEYS = {"toggle": 16, "play": 16, "pause": 16, "next": 17, "previous": 18}  # NX_KEYTYPE_PLAY, NEXT, PREVIOUS
SCRIPT_OPS = {"play": "play", "pause": "pause", "toggle": "playpause", "next": "next track",
              "previous": "previous track"}
MIC_SAVED = {"level": 75}  # the microphone's level before a mute, put back by unmute (memory only)


# ---------- volume and the microphone ----------

def volume(mic: bool = False) -> tuple[int, bool]:
    """(percent, muted) of the output, or of the microphone (muted = its level is 0)."""
    settings = _osascript("get volume settings")  # "output volume:40, input volume:75, ..., output muted:false"
    found = {key.strip(): value.strip() for key, value in re.findall(r"([a-z ]+?):\s*([^,]+)", settings)}
    if mic:
        level = int(found.get("input volume", "0"))
        return level, level == 0
    if found.get("output volume", "missing value") == "missing value":  # a device macOS can't set (HDMI)
        raise tools.Unavailable("this Mac's sound output has no volume Jarvis can set")
    return int(found["output volume"]), found.get("output muted", "false").strip() == "true"


def set_level(percent: int, mic: bool = False) -> None:
    """Set the output (unmuting it, so you hear the change) or the microphone's level."""
    if mic:
        _osascript(f"set volume input volume {int(percent)}", change=True)
        return
    _osascript(f"set volume output volume {int(percent)} without output muted", change=True)


def set_muted(muted: bool, mic: bool = False) -> None:
    """Mute or unmute the output; the microphone's level goes to 0 and back."""
    if not mic:
        _osascript(f"set volume {'with' if muted else 'without'} output muted", change=True)
        return
    level = volume(mic=True)[0]
    if muted and level:
        MIC_SAVED["level"] = level
    set_level(0 if muted else (level or MIC_SAVED["level"]), mic=True)


MIC_USER = "an app"  # what a Mac says records from the microphone: CoreAudio can't say which app


def mic_user() -> str:
    """'an app' when another app records from the microphone, '' when none (or when Jarvis records itself)."""
    if capture.OPEN["mics"]:
        return ""
    try:
        return MIC_USER if macos_audio.input_running() else ""
    except (OSError, RuntimeError):
        return ""  # can't tell: don't block Jarvis on it


# ---------- media players ----------

def players() -> list[str]:
    """The players Jarvis can reach: Music and Spotify while they run, then the media keys (always there)."""
    return [app for app in APPS if _running(app)] + [KEYS]


def status(player: str) -> str:
    """Playing | Paused | Stopped; Unknown for the media keys (nothing says what they control)."""
    if player == KEYS:
        return "Unknown"
    return _osascript(f'tell application "{player}" to player state as string').strip().capitalize() or "Stopped"


def pick_player(op: str) -> str:
    """The playing app for pause and next, a paused one for play; the media keys when neither app runs."""
    found = [app for app in players() if app != KEYS]
    if not found:
        return KEYS
    states = {app: status(app) for app in found}
    wanted = ("Paused", "Stopped") if op == "play" else ("Playing",)
    return next((app for app in found if states[app] in wanted), found[0])


def player_command(op: str, player: str = "") -> str:
    """play | pause | toggle | next | previous on one player. Returns the player's name."""
    player = player or pick_player(op)
    if player == KEYS:
        macos_input.need_access()
        _media_key(MEDIA_KEYS[op])
    else:
        _osascript(f'tell application "{player}" to {SCRIPT_OPS[op]}', change=True)
    return player


def playing() -> bool:
    """Is Music or Spotify playing right now?"""
    return any(status(app) == "Playing" for app in players() if app != KEYS)


def track(player: str) -> tuple[str, str]:
    """(title, artist) of what Music or Spotify has; ("", "") when it can't say."""
    found = _osascript(f'tell application "{player}" to (name of current track) & "\\n" & (artist of current track)')
    title, _, artist = found.partition("\n")
    return title.strip(), artist.strip()


def now_playing() -> str:
    """What is playing, in words (Music and Spotify; what plays in Chrome comes in a later part)."""
    apps = [app for app in players() if app != KEYS]
    player = next((app for app in apps if status(app) == "Playing"), apps[0] if apps else "")
    if not player:
        return "Nothing is playing in Music or Spotify."
    title, artist = track(player)
    return f"{status(player)} in {player}: {title or 'something'}{f' by {artist}' if artist else ''}."


def playing_track() -> tuple[str, str]:
    """(title, artist) of the song playing in Music or Spotify; ("", "") when nothing plays there."""
    player = next((app for app in players() if app != KEYS and status(app) == "Playing"), None)
    return track(player) if player else ("", "")


# ---------- brightness (the built-in screen) ----------

def brightness() -> int:
    """The built-in screen's brightness in percent."""
    return round(_display_brightness() * 100)


def set_brightness(percent: int) -> None:
    """Set the built-in screen's brightness (percent; the caller keeps it above its minimum)."""
    if tools.DRY_RUN is not None:
        tools.DRY_RUN.append(f"brightness {percent}%")
        return
    _set_display_brightness(percent / 100)


# ---------- the Mac's own calls (the only lines that touch macOS; the tests replace them) ----------

def _osascript(script: str, change: bool = False) -> str:
    """One line of AppleScript; its answer. A change is only recorded in a dry run."""
    return (tools.change if change else tools.read)(["osascript", "-e", script])


def _running(app: str) -> bool:
    """Is this app running? (Asking this never starts it, unlike `tell application`.)"""
    return _osascript(f'application "{app}" is running').strip() == "true"


def _media_key(key: int) -> None:
    """Press and release one media key (play/pause, next, previous) as the keyboard does: a system-defined event."""
    if tools.DRY_RUN is not None:
        tools.DRY_RUN.append(f"media key {key}")
        return
    import AppKit
    import Quartz

    make = AppKit.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_
    for down in (True, False):  # subtype 8: a special key; data1 = the key, then 0xA down or 0xB up
        event = make(AppKit.NSEventTypeSystemDefined, (0, 0), 0xA00 if down else 0xB00, 0, 0, None, 8,
                     (key << 16) | ((0xA if down else 0xB) << 8), -1)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event.CGEvent())


def _displays():
    """(DisplayServices, the main display's id), or Unavailable without a built-in screen to set."""
    graphics = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    graphics.CGMainDisplayID.restype = ctypes.c_uint32
    try:
        services = ctypes.cdll.LoadLibrary("/System/Library/PrivateFrameworks/DisplayServices.framework/"
                                           "DisplayServices")
    except OSError as error:
        raise tools.Unavailable("this Mac's brightness isn't reachable") from error
    return services, graphics.CGMainDisplayID()


def _display_brightness() -> float:
    """The main display's brightness, 0.0-1.0."""
    services, display = _displays()
    level = ctypes.c_float(0)
    if services.DisplayServicesGetBrightness(ctypes.c_uint32(display), ctypes.byref(level)) != 0:
        raise tools.Unavailable("brightness can only be set on the Mac's own screen")
    return level.value


def _set_display_brightness(level: float) -> None:
    """Set the main display's brightness, 0.0-1.0."""
    services, display = _displays()
    if services.DisplayServicesSetBrightness(ctypes.c_uint32(display), ctypes.c_float(level)) != 0:
        raise tools.Unavailable("brightness can only be set on the Mac's own screen")
