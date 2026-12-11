"""Sound devices on a Mac (platforms P3 part 3, D303; plan 03-macos.md §4): which output and input are in use,
headphones or speakers, whether a microphone is recording, and device changes.

    out, mic = macos_audio.defaults()          # ("MacBook Pro Speakers", "MacBook Pro Microphone")
    macos_audio.kind(out)                      # "speakers" | "headphones"
    macos_audio.input_running()                # is any app recording from the default microphone?

audio/devices.py calls these on a Mac instead of PipeWire's `pactl`. The device names come from `SwitchAudioSource`
(Homebrew `switchaudio-osx`). Whether the microphone records comes from CoreAudio's "running somewhere" flag, read
with ctypes (no library to install); CoreAudio can't say which app it is, only that one is. Standard library only:
this is the audio layer, below hands/. Every call into macOS is in the small functions at the end, which the tests
replace (tests/test_macos_system.py).
"""

import asyncio
import ctypes
import subprocess

TIMEOUT_S = 5
POLL_S = 2  # how often device changes are looked for (macOS has no command that streams them, as pactl does)
HEADPHONE_WORDS = ("headphone", "headset", "earphone", "earbud", "buds", "airpods", "beats", "hands-free")
BLUETOOTH_WORDS = ("airpods", "beats", "buds", "bluetooth", "headset", "hands-free")


def defaults() -> tuple[str, str]:
    """(output device, input device) as macOS names them."""
    return _switch("output"), _switch("input")


def kind(output: str) -> str:
    """'headphones' or 'speakers' from the device's name. Unknown counts as speakers (the safe side, as on Linux)."""
    name = output.lower()
    return "headphones" if any(word in name for word in HEADPHONE_WORDS) else "speakers"


def is_bluetooth(source: str) -> bool:
    """Is this microphone a Bluetooth headset's (AirPods and the like)? Opening one drops it to call quality."""
    return any(word in source.lower() for word in BLUETOOTH_WORDS)


def input_running() -> bool:
    """Is any app recording from the default microphone right now (Jarvis included)?"""
    return _running_somewhere()


async def watch(on_change) -> None:
    """Call `on_change()` (a coroutine function) when the default output or input changes: polled every POLL_S."""
    last = None
    while True:
        try:
            now = await asyncio.get_running_loop().run_in_executor(None, defaults)
        except RuntimeError:
            now = None  # SwitchAudioSource missing or not answering: try again later
        if now is not None and last is not None and now != last:
            await on_change()
        last = now if now is not None else last
        await asyncio.sleep(POLL_S)


# ---------- the Mac's own calls (the only lines that touch macOS; the tests replace them) ----------

def _switch(direction: str) -> str:
    """The current device for output or input (SwitchAudioSource -c). RuntimeError when it can't say."""
    try:
        done = subprocess.run(["SwitchAudioSource", "-c", "-t", direction], capture_output=True, text=True,
                              timeout=TIMEOUT_S, check=False)
    except FileNotFoundError as error:
        raise RuntimeError("SwitchAudioSource isn't installed (brew install switchaudio-osx)") from error
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("SwitchAudioSource didn't answer") from error
    if done.returncode != 0:
        raise RuntimeError(f"SwitchAudioSource failed: {done.stderr.strip()[:160]}")
    return done.stdout.strip()


class _Address(ctypes.Structure):
    """CoreAudio's AudioObjectPropertyAddress: which property, in which scope, of which element."""
    _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("element", ctypes.c_uint32)]


def _code(text: str) -> int:
    """A CoreAudio four-letter code ('gone') as its number."""
    return int.from_bytes(text.encode("ascii"), "big")


def _running_somewhere() -> bool:
    """CoreAudio: the default input device's kAudioDevicePropertyDeviceIsRunningSomewhere ('gone')."""
    core = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
    size, device, running = ctypes.c_uint32(4), ctypes.c_uint32(0), ctypes.c_uint32(0)
    # 1. the default input device of the system object (1): kAudioHardwarePropertyDefaultInputDevice 'dIn '
    where = _Address(_code("dIn "), _code("glob"), 0)
    if core.AudioObjectGetPropertyData(1, ctypes.byref(where), 0, None, ctypes.byref(size), ctypes.byref(device)):
        raise RuntimeError("CoreAudio didn't name the microphone")
    # 2. is that device running for any process?
    where = _Address(_code("gone"), _code("glob"), 0)
    size = ctypes.c_uint32(4)
    if core.AudioObjectGetPropertyData(device, ctypes.byref(where), 0, None, ctypes.byref(size),
                                       ctypes.byref(running)):
        raise RuntimeError("CoreAudio didn't say whether the microphone is in use")
    return bool(running.value)
