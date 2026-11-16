"""Jarvis main orchestrator: starts each part of Jarvis in order and connects them.

`python run.py` (no command) starts the Jarvis daemon here. With a command (doctor, paths, ctl …)
it runs that command instead. Each build step connects its part in Daemon.run(). What happens in
a conversation turn lives in jarvis/services/conversation.py; the commands in jarvis/ipc/commands.py.
"""

from __future__ import annotations  # type hints below name classes that are imported later (lazily)

import asyncio
import contextlib
import fcntl
import os
import shutil
import signal
import subprocess
import sys
import time

from jarvis import __version__, cli
from jarvis.core import config, log, paths
from jarvis.core.events import Bus, VoiceState
from jarvis.ipc import socket as ipc

# Only light modules are imported at the top: `python run.py ctl …` (the hotkey) goes through this
# file and must start fast. The daemon's heavy parts (web server, audio, speech models) are imported
# inside Daemon, where they are used.

logger = log.get("daemon")
LAG_WARN_MS = 50  # D59: anything that blocks the loop longer than this is logged


class AlreadyRunning(Exception):
    """Raised when another Jarvis daemon already holds the lock."""
    pass


class Daemon:
    """The running Jarvis: starts each part in order, keeps them connected, stops them in one place.

    The parts: the event bus + voice state (core), the conversation (turns, voice, safety gate),
    the command table, jarvis.sock, the web UI, the overlay and the WhatsApp extension's link.
    """

    def __init__(self) -> None:
        """Create the bus, the voice state, the conversation and the commands. Nothing starts yet."""
        from jarvis.ipc.commands import Commands
        from jarvis.services.conversation import Conversation
        from jarvis.whatsapp.channel import Channel

        self.bus = Bus()
        self.state = VoiceState(self.bus)  # idle / listening / thinking / speaking / confirm …
        self.stop = asyncio.Event()  # the ONE way to shut down: set this
        self.started = time.time()
        self.conversation = Conversation(self.bus, self.state)
        self.conversation.on_quit = self.stop.set  # "shut yourself down" uses the one shutdown path
        self.whatsapp = Channel()  # the WhatsApp extension's own socket (v1.19); it can only answer, never ask
        self.conversation.whatsapp = self.whatsapp  # the WhatsApp assistant's flows read through it
        self.commands = Commands(self.conversation, self.snapshot, self.stop, self.whatsapp).table

    async def run(self) -> int:
        """Start every part, wait until asked to stop, then shut down in one place. Returns the exit code."""
        from jarvis.actions import whatsapp as whatsapp_actions
        from jarvis.ipc.web import WebUI

        # 1. one Jarvis at a time; Ctrl+C / SIGTERM (systemd) both mean "stop"
        lock = take_lock()
        self.state.update(running=True, starting=True)
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, self.stop.set)
        # 2. how clients reach Jarvis: jarvis.sock, then the web UI (optional: Jarvis runs without it)
        server = await ipc.serve(self.commands, self.bus, self.snapshot)
        await self.whatsapp.start()
        whatsapp_actions.use(self.whatsapp, loop)  # the gate's WhatsApp sends go through this link (v1.19 part 5)
        monitor = asyncio.create_task(self.watch_loop_lag())
        web = WebUI(self.commands, self.bus, self.snapshot, int(config.get("ui.port")))
        try:
            port = await web.start()
        except Exception as error:
            logger.error("web UI did not start: %s", error)
            web, port = None, None
        # 3. ears, voice, safety gate (the voice model loads in the background)
        self.conversation.start()
        # 4. the desktop companion: its own small Quickshell process that reconnects by itself (D102). It
        #    remembers its place and size in ~/.jarvis/data/companion.json (QML can't ask core/paths.py).
        overlay = None
        if config.get("companion.enabled") and shutil.which("qs"):
            env = {**os.environ, "JARVIS_COMPANION_PLACE": str(paths.folder("data") / "companion.json")}
            overlay = subprocess.Popen(["qs", "-p", str(paths_root() / "ui" / "quickshell")], env=env,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.state.update(starting=False)
        sd_notify("READY=1")  # systemd (Type=notify): Jarvis is up
        logger.info("jarvis %s started (pid %d)", __version__, os.getpid())
        print(f"Jarvis {__version__} is running. Socket: {ipc.socket_path()}")
        if port:
            print(f"Web UI: http://jarvis.localhost:{port}  (open it logged in with:  python run.py ui)")
        print("Talk: Super+Z (again to send).  Watch: python run.py ctl watch.  Stop: Ctrl+C")
        await self.stop.wait()

        # --- the single shutdown path ---
        sd_notify("STOPPING=1")
        self.state.update(stopping=True)
        await self.conversation.close()
        if web:
            await web.stop()
        if overlay and overlay.poll() is None:
            overlay.terminate()
        server.close()
        await self.whatsapp.stop()
        monitor.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await monitor
        ipc.socket_path().unlink(missing_ok=True)
        lock.close()
        logger.info("jarvis stopped")
        print("Jarvis stopped.")
        return 0

    def snapshot(self) -> dict:
        """Everything a UI needs right after it connects: state, revision, version, safety, questions,
        the brain answering right now and the companion's settings (v1.18)."""
        from jarvis.brain import orchestrator  # already loaded by the conversation; imported here to keep `ctl` fast

        return {**self.state.snapshot(), **self.conversation.info(), "version": __version__, "pid": os.getpid(),
                "answering": orchestrator.answering(), "companion": config.load()["companion"],
                "uptime_s": round(time.time() - self.started, 1), "listeners": self.bus.listeners}

    async def watch_loop_lag(self) -> None:
        """Every 100 ms, check the event loop wasn't blocked; warn above LAG_WARN_MS (D59).

        Also the systemd watchdog ping: it is sent from here, so a frozen event loop stops the pings
        and systemd restarts Jarvis (WatchdogSec in systemd/jarvis.service).
        """
        last_ping = 0.0
        while True:
            if time.monotonic() - last_ping > 10:
                sd_notify("WATCHDOG=1")
                last_ping = time.monotonic()
            start = time.perf_counter()
            await asyncio.sleep(0.1)
            lag_ms = (time.perf_counter() - start - 0.1) * 1000
            if lag_ms > LAG_WARN_MS:
                logger.warning("event loop was blocked for %.0f ms", lag_ms)
                self.bus.publish("log", level="warning", text=f"event loop blocked {lag_ms:.0f} ms")


def paths_root():
    """The project folder (where ui/ lives): code assets only, never user data."""
    from pathlib import Path

    return Path(__file__).resolve().parent


def sd_notify(message: str) -> None:
    """Tell systemd how Jarvis is doing (READY=1, WATCHDOG=1, STOPPING=1). Does nothing outside systemd."""
    import socket

    address = os.environ.get("NOTIFY_SOCKET")
    if not address:
        return
    if address.startswith("@"):  # abstract socket name
        address = "\0" + address[1:]
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        try:
            sock.sendto(message.encode(), address)
        except OSError:
            pass


def take_lock():
    """Only one Jarvis daemon at a time (fcntl lock on daemon.lock, released when the process ends)."""
    folder = paths.runtime_dir()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock_file = folder / "daemon.lock"
    lock_file.touch(mode=0o600)
    handle = open(lock_file, "w")  # noqa: SIM115 - kept open for the daemon's lifetime
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as error:
        handle.close()
        raise AlreadyRunning("Jarvis is already running (python run.py ctl status)") from error
    handle.write(str(os.getpid()))
    handle.flush()
    return handle


def start_jarvis() -> int:
    """Prepare ~/.jarvis and logging, then run the daemon until it stops."""
    cli.start()  # data folder ~/.jarvis + config + logging
    try:
        return asyncio.run(Daemon().run())
    except AlreadyRunning as error:
        print(error)
        return 1


def main(argv: list[str] | None = None) -> int:
    """No command (or `daemon`) starts Jarvis; anything else is a CLI command."""
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] == "daemon":
        return start_jarvis()
    return cli.main(argv)


if __name__ == "__main__":
    sys.exit(main())
