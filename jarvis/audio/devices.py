"""Sound devices and the system around them: headphones or speakers, echo cancelling, device changes, sleep.

    devices.defaults()                -> ("bluez_output…", "alsa_input…")   (PipeWire's default sink, source)
    devices.output_kind("bluez_output…") -> "headphones" | "speakers"
    echo = EchoCancel(); echo.start(); …; echo.stop()   # only for hands-free on the speakers (D58)
    asyncio.create_task(devices.watch_devices(on_change))   # a default device appeared / changed / left
    asyncio.create_task(devices.watch_sleep(on_sleep, on_wake))  # logind: the laptop sleeps / wakes (D57)

Everything goes through `pactl` (PipeWire's PulseAudio side) and `gdbus`, with an argument list and
no shell. The two watchers are long-running monitor processes on purpose (they stream events);
every other call has a timeout.

Echo cancelling (D58, your choice in v1.16): while hands-free is on AND the sound goes to speakers,
Jarvis loads PipeWire's WebRTC echo canceller (`module-echo-cancel`, not saved in your config) and
makes its sink and source the defaults, so everything you hear — music, videos, Jarvis's own voice —
is removed from what the mic hears. The defaults it replaced are saved in the runtime folder and put
back when hands-free stops; after a crash, the next start puts them back (`cleanup()`).

On a Mac (P3) the devices come from audio/macos_audio.py (`_MAC` below). It has no echo canceller Jarvis can load,
so hands-free there needs headphones (services/handsfree.py says so); sleep and wake will come from the Jarvis app.
"""

import asyncio
import contextlib
import json
import os
import subprocess

from jarvis.core import log, paths, platform

logger = log.get("audio")
TIMEOUT_S = 5
ECHO_SINK, ECHO_SOURCE = "jarvis_echo_sink", "jarvis_echo_source"
HEADPHONE_WORDS = ("headphone", "headset", "earphone", "earbud", "buds", "hands-free", "handsfree")


def _pactl(*args: str) -> str:
    """Run pactl with these arguments; its output, or RuntimeError with its error."""
    try:
        done = subprocess.run(["pactl", *args], capture_output=True, text=True, timeout=TIMEOUT_S, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(f"pactl failed: {error}") from error
    if done.returncode != 0:
        raise RuntimeError(f"pactl {args[0]} failed: {done.stderr.strip()[:200]}")
    return done.stdout


def _mac():
    """audio/macos_audio.py on a Mac (P3), else None: Linux runs the code below, as before."""
    if platform.system() != "macos":
        return None
    from jarvis.audio import macos_audio

    return macos_audio


def defaults() -> tuple[str, str]:
    """(default sink, default source) as PipeWire names (a Mac's device names there)."""
    if mac := _mac():
        return mac.defaults()
    info = json.loads(_pactl("-f", "json", "info"))
    return info.get("default_sink_name", ""), info.get("default_source_name", "")


def output_kind(sink: str) -> str:
    """'headphones' (no echo cancelling needed) or 'speakers'. Unknown counts as speakers (the safe side)."""
    if mac := _mac():
        return mac.kind(sink)
    found = next((s for s in json.loads(_pactl("-f", "json", "list", "sinks")) if s.get("name") == sink), None)
    props = (found or {}).get("properties", {})
    words = " ".join([sink, str((found or {}).get("active_port") or ""), str(props.get("device.form_factor") or ""),
                      str(props.get("node.description") or "")]).lower()
    if "speaker" in words and not any(w in words for w in HEADPHONE_WORDS):
        return "speakers"
    if any(w in words for w in HEADPHONE_WORDS):
        return "headphones"
    if props.get("device.bus") == "bluetooth":  # a Bluetooth device that says nothing: usually buds or a headset
        return "headphones"
    return "speakers"


def media_playing() -> bool:
    """Is any app other than Jarvis playing sound right now? (D63: then a spoken "yes" could be a video's.)

    Counts playback streams that are running (not paused) and belong to a real program. Filter chains
    such as your "studio" EQ effects and echo-cancel streams have no program and are skipped; so is
    Jarvis's own voice (this process). On a Mac: no. Hands-free runs there only with headphones (no echo
    canceller), so nothing that plays can reach the microphone and be taken for your "yes".
    """
    if _mac():
        return False
    own = os.getpid()
    for stream in json.loads(_pactl("-f", "json", "list", "sink-inputs")):
        pid = str(stream.get("properties", {}).get("application.process.id") or "")
        if not stream.get("corked", True) and pid.isdigit() and int(pid) != own:
            return True
    return False


def is_bluetooth(source: str) -> bool:
    """Is this mic a Bluetooth headset's? (Opening one drops the headset to call quality, D57.)"""
    if mac := _mac():
        return mac.is_bluetooth(source)
    return source.startswith("bluez_")


# ---------- echo cancelling (D58) ----------

class EchoCancel:
    """PipeWire's echo canceller between the current speakers and mic, made the default while it runs."""

    def __init__(self):
        """Nothing is loaded until start()."""
        self.module = ""
        self.saved: tuple[str, str] | None = None

    @property
    def running(self) -> bool:
        """Is the canceller loaded by this object?"""
        return bool(self.module)

    def start(self) -> None:
        """Load the canceller on top of today's defaults and make it the default sink + source."""
        if self.running:
            return
        sink, source = defaults()
        # noise suppression off (D115): on the owner's recording it shortened every word and changed the voice, so the
        # wake word was caught 4-5 times instead of 6-11 and the voice check scored them as someone else (0.27-0.47
        # instead of 0.47-0.71). The echo itself is still cancelled.
        self.module = _pactl("load-module", "module-echo-cancel", "aec_method=webrtc", f"sink_master={sink}",
                             f"source_master={source}", f"sink_name={ECHO_SINK}", f"source_name={ECHO_SOURCE}",
                             "aec_args=webrtc.noise_suppression=false").strip()
        self.saved = (sink, source)
        _saved_file().write_text(json.dumps({"sink": sink, "source": source, "module": self.module}))
        _pactl("set-default-sink", ECHO_SINK)
        _pactl("set-default-source", ECHO_SOURCE)
        logger.info("echo cancelling on (module %s) between %s and %s", self.module, sink, source)

    def stop(self) -> None:
        """Put your default devices back and unload the canceller (safe to call twice)."""
        if not self.running:
            return
        _restore(self.saved, self.module)
        self.module, self.saved = "", None


def _saved_file():
    """Where the replaced defaults are kept while the canceller runs (runtime folder: gone after logout)."""
    folder = paths.runtime_dir()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return folder / "echo-cancel.json"


def _restore(saved: tuple[str, str] | None, module: str) -> None:
    """Defaults back (only if they are still ours: you may have picked another device meanwhile), unload."""
    with contextlib.suppress(RuntimeError):
        sink, source = defaults()
        if saved and sink == ECHO_SINK:
            _pactl("set-default-sink", saved[0])
        if saved and source == ECHO_SOURCE:
            _pactl("set-default-source", saved[1])
    with contextlib.suppress(RuntimeError):
        if module:
            _pactl("unload-module", module)
    _saved_file().unlink(missing_ok=True)
    logger.info("echo cancelling off; your devices are back")


def cleanup() -> None:
    """At start: a canceller left by a crash is removed and your defaults are put back (nothing to do on a Mac)."""
    if _mac():
        return
    file = _saved_file()
    if file.exists():
        with contextlib.suppress(ValueError, OSError):
            saved = json.loads(file.read_text())
            _restore((saved["sink"], saved["source"]), saved.get("module", ""))
    with contextlib.suppress(RuntimeError, ValueError):  # one loaded some other way: unloaded by its name
        for module in json.loads(_pactl("-f", "json", "list", "modules")):
            if ECHO_SINK in str(module.get("argument", "")):
                _pactl("unload-module", str(module.get("index", "")))


# ---------- watching for changes ----------

async def watch_devices(on_change) -> None:
    """Call `on_change()` (a coroutine function) when the default devices may have changed.

    `pactl subscribe` streams one line per event; events come in bursts, so they are gathered for
    0.5 s first. If pactl stops (PipeWire restarted), it is started again after 5 s. A Mac's are polled.
    """
    if mac := _mac():
        await mac.watch(on_change)
        return
    while True:
        try:
            proc = await asyncio.create_subprocess_exec("pactl", "subscribe", stdout=asyncio.subprocess.PIPE,
                                                        stderr=asyncio.subprocess.DEVNULL)
        except OSError as error:
            logger.warning("can't watch sound devices: %s", error)
            return
        try:
            while line := await proc.stdout.readline():
                text = line.decode(errors="replace")
                # a default changed ("on server"), or a device came or went; volume changes are ignored
                if "on server" in text or any(f"'{kind}' on {what} #" in text for kind in ("new", "remove")
                                              for what in ("sink", "source")):
                    await _drain_for(proc, 0.5)
                    await on_change()
        finally:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
        await asyncio.sleep(5)


async def _drain_for(proc, seconds: float) -> None:
    """Read and drop the rest of a burst of events for `seconds`."""
    with contextlib.suppress(TimeoutError):
        async with asyncio.timeout(seconds):
            while await proc.stdout.readline():
                pass


async def watch_sleep(on_sleep, on_wake) -> None:
    """Call `on_sleep()` before the laptop sleeps and `on_wake()` after it wakes (logind's PrepareForSleep). A Mac
    has no logind: the Jarvis app forwards sleep and wake there (P3 part 5)."""
    if _mac():
        return
    args = ["gdbus", "monitor", "--system", "--dest", "org.freedesktop.login1",
            "--object-path", "/org/freedesktop/login1"]
    while True:
        try:
            proc = await asyncio.create_subprocess_exec(*args, stdout=asyncio.subprocess.PIPE,
                                                        stderr=asyncio.subprocess.DEVNULL)
        except OSError as error:
            logger.warning("can't watch for sleep: %s", error)
            return
        try:
            while line := await proc.stdout.readline():
                text = line.decode(errors="replace")
                if "PrepareForSleep" in text:
                    await (on_sleep() if "(true" in text else on_wake())
        finally:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
        await asyncio.sleep(5)
