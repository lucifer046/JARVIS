"""Jarvis main orchestrator: starts each part of Jarvis in order and connects them.

`python run.py` (no command) starts the Jarvis daemon here. With a command (doctor, paths, ctl …)
it runs that command instead. Each build step connects its part in Daemon.run(). What happens in
a conversation turn lives in jarvis/services/conversation.py; the commands in jarvis/ipc/commands.py.
"""

from __future__ import annotations  # type hints below name classes that are imported later (lazily)

import asyncio
import contextlib
import fcntl
import importlib
import os
import shutil
import signal
import subprocess
import sys
import threading
import time

from jarvis import __version__, cli
from jarvis.core import config, embed, log, paths, platform
from jarvis.core.events import Bus, VoiceState
from jarvis.hands import desktop, system
from jarvis.ipc import reader
from jarvis.ipc import socket as ipc

# Only light modules are imported at the top: `python run.py ctl …` (the hotkey) goes through this
# file and must start fast. The daemon's heavy parts (web server, audio, speech models) are imported
# inside Daemon, where they are used.

logger = log.get("daemon")
LAG_WARN_MS = 50  # D59: anything that blocks the loop longer than this is logged
# a clock that keeps counting while the computer sleeps, so a sleep is never taken for a blocked loop: Linux's
# CLOCK_BOOTTIME; a Mac has none, but its CLOCK_MONOTONIC counts sleep too (P3: Jarvis crashed on a Mac without this)
BOOT_CLOCK = getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC)



CLOCK_JUMP_S = 30  # F8: a clock change at least this big is logged


def clock_jump_s(start_boot: float, start_wall: float, now_boot: float, now_wall: float) -> float:
    """How far the wall clock moved by itself between two looks, in seconds (0 when it simply ran on).

    The boot clock never jumps and counts sleep, so wall-clock time beyond it = the clock was set (time sync)."""
    return (now_wall - start_wall) - (now_boot - start_boot)


def loop_lag_ms(start: float, start_boot: float, now: float, now_boot: float) -> float:
    """How much longer than 100 ms one sleep of the lag watch took, in ms; 0 when the laptop slept meanwhile.

    F7 (11-19 12:07, 11-20 19:56): a "stall" of ~2 s logged just as the laptop woke up was the suspend itself.
    The boot clock counts sleep and the monotonic one doesn't, so a gap of over 0.5 s between them = it slept.
    """
    if (now_boot - start_boot) - (now - start) > 0.5:
        return 0.0
    return (now - start - 0.1) * 1000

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
        self.code_at, self.update_waiting = 0.0, False  # F54: the code this run uses; newer code on disk
        self.conversation = Conversation(self.bus, self.state)
        self.conversation.on_quit = self.stop.set  # "shut yourself down" uses the one shutdown path
        self.whatsapp = Channel()  # the WhatsApp extension's own socket (v1.19); it can only answer, never ask
        self.conversation.whatsapp = self.whatsapp  # the WhatsApp assistant's flows read through it
        self.commands = Commands(self.conversation, self.snapshot, self.stop, self.whatsapp).table

    async def run(self) -> int:
        """Start every part, wait until asked to stop, then shut down in one place. Returns the exit code."""
        from jarvis.actions import builtin, calls, inbox, registry
        from jarvis.actions import share as share_actions
        from jarvis.actions import whatsapp as whatsapp_actions
        from jarvis.hands import shortcuts
        from jarvis.ipc import devices
        from jarvis.ipc.devices import DeviceCommands
        from jarvis.ipc.phone import PhoneServer
        from jarvis.ipc.web import WebUI
        from jarvis.services import browser as browser_service
        from jarvis.services import care, controls, proactive, screen_agent, screen_peek, whatsapp_later
        from jarvis.services import routines as routines_service
        from jarvis.services import updates as updates_service
        from jarvis.services import whatsapp as whatsapp_service
        from jarvis.services.gesture import host as gesture_host

        # 1. one Jarvis at a time; Ctrl+C / SIGTERM (systemd) both mean "stop"
        lock = take_lock()
        # D201: the settings still blank in your config get their new defaults once (a value you set is never
        # touched); D325: the old proactive kinds become the mind's settings once (what you had off stays off)
        if added := config.upgrade():
            logger.info("config upgraded, added: %s", ", ".join(added))
        # D150 (owner's choice, replaces D128's reset): the safety level you chose is kept across restarts, free too
        logger.info("safety level: %s (kept from before the restart)", config.get("safety.level"))
        self.state.update(running=True, starting=True)
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, self.stop_asked, sig.name)
        # 2. how clients reach Jarvis: jarvis.sock, then the web UI (optional: Jarvis runs without it)
        server = await ipc.serve(self.commands, self.bus, self.snapshot)
        await self.whatsapp.start()
        whatsapp_actions.use(self.whatsapp, loop)  # the gate's WhatsApp sends go through this link (v1.19 part 5)
        # F17: when no WhatsApp window is open, the link starts the owner's WhatsApp app itself
        self.whatsapp.opener = lambda: whatsapp_service.open_app(self.conversation)
        # v1.30 (F40): a stuck screen share asks the screen agent to answer Chrome's own share dialog
        share_actions.VISION["pick"] = lambda goal: screen_agent.for_share(self.conversation, loop, goal)
        # F467: a leave or end the call page's own press couldn't do is finished by the screen agent
        calls.VISION["look"] = lambda goal: screen_agent.for_call(self.conversation, loop, goal)
        # F49: long actions (worker threads) say how they are getting on
        registry.PROGRESS["say"] = lambda text: asyncio.run_coroutine_threadsafe(self.conversation.progress(text), loop)
        self.code_at = code_stamp()  # F54: the code this run started with
        monitor = asyncio.create_task(self.watch_loop_lag())
        stalls_stop = threading.Event()  # F92: the stall watcher, a daemon thread stopped at shutdown
        threading.Thread(target=watch_stalls, args=(threading.get_ident(), stalls_stop), daemon=True,
                         name="stall-watch").start()
        # F460: the memory model is loaded off the main loop now, not inside the first voice turn
        threading.Thread(target=embed.warm, daemon=True, name="embed-warm").start()
        beat = asyncio.create_task(browser_service.heartbeat(self.bus))  # v1.20: browser connect/disconnect log
        daily = asyncio.create_task(routines_service.run(self.conversation))  # v1.25: briefing, wrap-up, backup
        # v1.35 (D183): the day watcher, the work limit and everything else Jarvis says by itself
        watcher = asyncio.create_task(proactive.run(self.conversation))
        # v1.29 (D238): a new version on GitHub is asked about; the last update's result is said once
        updating = asyncio.create_task(updates_service.run(self.conversation))
        # v1.46 (D313): WhatsApp messages scheduled for a time are sent when it comes
        later = asyncio.create_task(whatsapp_later.loop(self.conversation))
        # D198 part 16: before a shutdown, a sleep or a lock, the gate asks what is still going on
        self.conversation.gate.before_leaving = care.leaving_note
        inbox.start()  # v1.26 part 4: other apps' message notifications (sender and app only) for "who messaged me"
        # D218: your keyboard shortcuts (Settings -> Shortcuts) written to keys.lua and loaded in Hyprland
        keys = asyncio.create_task(asyncio.to_thread(shortcuts.apply))
        keys.add_done_callback(lambda task: logger.info("shortcuts at start: %s", task.result()))
        # D321: a Stay awake that No-lock turned on, left on past its end by a reboot (its timer was lost), goes off
        awake = asyncio.create_task(asyncio.to_thread(system.end_stay_awake_if_over))
        awake.add_done_callback(_log_stay_awake)
        web = WebUI(self.commands, self.bus, self.snapshot, int(config.get("ui.port")))
        try:
            port = await web.start()
        except Exception as error:
            logger.error("web UI did not start: %s", error)
            web, port = None, None
        if port:  # F368: "open the control panel" by voice (the ui.open action), the same window as `run.py ui`
            builtin.UI["open"] = open_web_ui
        # D214: a full worked answer opens the answer reader, docked on the right of the screen
        reading = asyncio.create_task(reader.watch(self.bus)) if port else None
        # 3. ears, voice, safety gate (the voice model loads in the background). F236: the sound library's first
        #    import took 2 s from a cold disk on the event loop (11-28); it is loaded in a thread first, so the
        #    socket and the web UI keep answering meanwhile, and Speaker.start finds it ready
        with contextlib.suppress(Exception):  # no sound library: Speaker.start says so, as before
            await loop.run_in_executor(None, importlib.import_module, "sounddevice")
        # F503: what the last run held for you (WhatsApp's round-up, lines not said yet, the held queue) comes back
        # before anything can be checked or said
        from jarvis.services import delivery, whatsapp_auto
        whatsapp_auto.load_held()
        delivery.load_held()
        self.conversation.start()
        # 3a. D204: WhatsApp opened out of sight at start, for the extension (only when the assistant is set up)
        whatsapp_start = asyncio.create_task(self._whatsapp_at_start())
        # 3b. phone access (v1.28, D163): its own HTTPS listener on the LAN and Tailscale addresses, only when
        #     phone.enabled is on; "turn off phone access" and the Devices page switch it
        phone = PhoneServer(self.commands, self.bus, self.snapshot, self.conversation)
        DeviceCommands.PHONE["server"] = phone
        controls.PHONE.update(switch=phone.switch, forget=devices.revoke_all)
        screen_peek.PHONE.update(send=phone.send_picture, connected=phone.connected)  # D177: pictures to the phone
        try:
            bound = await phone.start()
            if bound:
                print(f"Phone access: https://{bound[0]}:{config.get('phone.port')}")
        except Exception as error:  # like the web UI: Jarvis runs without it
            logger.error("phone access did not start: %s", error)
        if config.get("gesture.enabled"):  # v1.27: off unless you chose it; the camera starts in a worker thread
            gestures = asyncio.create_task(asyncio.to_thread(gesture_host.switch, True, self.bus.publish))
            gestures.add_done_callback(lambda task: logger.info("gestures at start: %s", task.result()))
        # 4. the desktop companion: its own small Quickshell process that reconnects by itself (D102). It
        #    remembers its place and size in ~/.jarvis/data/companion.json (QML can't ask core/paths.py).
        overlay = None
        if config.get("companion.enabled") and shutil.which("qs") and desktop.can("overlay"):  # P0: not on GNOME, Mac
            env = {**os.environ, "JARVIS_COMPANION_PLACE": str(paths.folder("data") / "companion.json")}
            overlay = subprocess.Popen(["qs", "-p", str(paths_root() / "ui" / "quickshell")], env=env,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif config.get("companion.enabled") and desktop.name() == "macos":
            overlay = mac_companion(shortcuts)  # D306: the same character, drawn by Qt (no Quickshell on a Mac)
        self.state.update(starting=False)
        sd_notify("READY=1")  # systemd (Type=notify): Jarvis is up
        logger.info("jarvis %s started (pid %d)", __version__, os.getpid())
        print(f"Jarvis {__version__} is running. Socket: {ipc.socket_path()}")
        if port:
            print(f"Web UI: http://jarvis.localhost:{port}  (open it logged in with:  python run.py ui)")
        print("Talk: Super+Z (again to send).  Watch: python run.py ctl watch.  Stop: Ctrl+C")
        await self.stop.wait()

        # --- the single shutdown path ---
        # F6 (11-17 02:08): an overlay answer arrived while the parts were closing and failed with "cannot schedule
        # new futures after shutdown". First of all, every command (socket, web UI) gets a plain refusal.
        for name in self.commands:
            self.commands[name] = refuse_while_stopping
        sd_notify("STOPPING=1")
        self.state.update(stopping=True)
        began = time.monotonic()
        await stop_step("conversation", self.conversation.close())
        if gesture_host.running():  # v1.27: the camera is released (its light goes out) before Jarvis exits
            await asyncio.to_thread(gesture_host.switch, False, self.bus.publish)
        with contextlib.suppress(Exception):  # phones first: their connections close before the web UI's
            await stop_step("phone listener", phone.stop())
        DeviceCommands.PHONE["server"] = None
        controls.PHONE.update(switch=None, forget=None)
        if web:
            await stop_step("web UI", web.stop())
        if overlay and overlay.poll() is None:
            overlay.terminate()
        server.close()
        inbox.stop()
        await stop_step("WhatsApp", self.whatsapp.stop())
        monitor.cancel()
        stalls_stop.set()
        beat.cancel()
        daily.cancel()
        watcher.cancel()
        updating.cancel()
        later.cancel()
        if reading:
            reading.cancel()
        whatsapp_start.cancel()  # a stop within its first 20 s opens nothing
        with contextlib.suppress(Exception):  # F93: leave no debugger attached in Chrome; never block the stop
            await asyncio.wait_for(browser_service.end_all(), 5)
        with contextlib.suppress(asyncio.CancelledError):
            await monitor
        with contextlib.suppress(asyncio.CancelledError):
            await beat
        with contextlib.suppress(asyncio.CancelledError):
            await daily
        with contextlib.suppress(asyncio.CancelledError):  # saves today's totals on its way out
            await watcher
        ipc.socket_path().unlink(missing_ok=True)
        lock.close()
        logger.info("jarvis stopped in %.1f s", time.monotonic() - began)
        print("Jarvis stopped.")
        return controls.EXIT["code"]  # D305: 75 on a Mac after "restart", so the Jarvis app starts it again

    def stop_asked(self, signal_name: str) -> None:
        """Ctrl+C or systemd's SIGTERM: begin the one shutdown path. Logged at once (F365), so a stop that
        systemd has to kill still says in the log that it began, and when."""
        logger.info("stop asked (%s)", signal_name)
        self.stop.set()

    def snapshot(self) -> dict:
        """Everything a UI needs right after it connects: state, revision, version, safety, questions,
        the brain answering right now and the companion's settings (v1.18)."""
        from jarvis.brain import orchestrator  # already loaded by the conversation; imported here to keep `ctl` fast
        from jarvis.hands import shortcuts

        return {**self.state.snapshot(), **self.conversation.info(), "version": __version__, "pid": os.getpid(),
                "answering": orchestrator.answering(), "companion": config.load()["companion"],
                "uptime_s": round(time.time() - self.started, 1), "listeners": self.bus.listeners,
                "update_waiting": self.update_waiting, "talk_key": shortcuts.talk_key(),  # D305: a Mac's own names
                "system": platform.system()}  # linux or macos: the web UI words each page for this computer

    async def check_code(self) -> None:
        """F54: Jarvis's code changed on disk since this run started: say so in the UIs once (never restart by
        itself: a turn or a share may be running). `python run.py restart` applies it."""
        newest = await asyncio.get_running_loop().run_in_executor(None, code_stamp)
        if newest > self.code_at:
            self.update_waiting = True
            logger.info("Jarvis's code was updated on disk; restart to use it (python run.py restart)")
            self.bus.publish("update_waiting")

    async def _whatsapp_at_start(self) -> None:
        """D204: open WhatsApp out of sight a little after start (services/whatsapp_window.py); log what happened."""
        # 20 s: at login Chrome may bring WhatsApp back by itself, and its extension then connects; either one
        # means there is nothing to open
        from jarvis.services import whatsapp_window  # late, like main's other imports: no work at import time
        await asyncio.sleep(20)
        try:
            logger.info("WhatsApp at start: %s", await whatsapp_window.open_at_start(self.conversation))
        except Exception:  # a broken settings file must not stop Jarvis
            logger.exception("WhatsApp at start failed")

    async def watch_loop_lag(self) -> None:
        """Every 100 ms, check the event loop wasn't blocked; warn above LAG_WARN_MS (D59).

        Also the systemd watchdog ping: it is sent from here, so a frozen event loop stops the pings
        and systemd restarts Jarvis (WatchdogSec in systemd/jarvis.service).
        """
        last_ping, last_code_check = 0.0, time.monotonic()
        while True:
            if time.monotonic() - last_ping > 10:
                sd_notify("WATCHDOG=1")
                last_ping = time.monotonic()
            if not self.update_waiting and time.monotonic() - last_code_check > CODE_CHECK_S:
                last_code_check = time.monotonic()
                await self.check_code()
            start, boot, wall = time.perf_counter(), time.clock_gettime(BOOT_CLOCK), time.time()
            BEAT["at"] = time.monotonic()  # F92: the stall watcher thread reads this
            await asyncio.sleep(0.1)
            now_boot = time.clock_gettime(BOOT_CLOCK)
            lag_ms = loop_lag_ms(start, boot, time.perf_counter(), now_boot)
            if lag_ms > LAG_WARN_MS:
                logger.warning("event loop was blocked for %.0f ms", lag_ms)
                if lag_ms > STALL_DUMP_MS:  # F92: was published only on a clock change (wrong indent)
                    self.bus.publish("log", level="warning", text=f"event loop blocked {lag_ms:.0f} ms")
            if abs(jump := clock_jump_s(boot, wall, now_boot, time.time())) >= CLOCK_JUMP_S:
                # F8 (11-18, 11-19): start lines were stamped hours off, most likely before the clock was synced at
                # boot. Now a change of the clock is written down, so such stamps can be explained
                logger.info("the system clock moved by %+.0f s (time sync or a manual change)", jump)


# ---------- F92: where the event loop is stuck ----------

# F92 (11-21 10:49: 3611 ms; 2-2.7 s on earlier days): the lag check above sees a stall only after it ended, so it
# can't say what blocked. A small thread watches the loop's heartbeat (BEAT, set every 100 ms) and, once a stall
# passes STALL_DUMP_MS, logs the loop thread's stack (once per stall). CLOCK_MONOTONIC stops during a suspend, so
# a suspend is never reported.
STALL_DUMP_MS = 500
BEAT = {"at": 0.0}


def stall_report(thread_id: int, since_s: float) -> str:
    """The log text for a stall: how long so far and the last lines of the loop thread's stack."""
    import traceback

    frame = sys._current_frames().get(thread_id)
    stack = "".join(traceback.format_stack(frame)[-8:]) if frame else "  (the loop thread is gone)\n"
    return f"event loop stalled for {since_s * 1000:.0f} ms so far; it is in:\n{stack.rstrip()}"


def waiting(thread_id: int) -> bool:
    """Is the loop thread waiting in its selector (idle, not blocked)? F441: around a suspend the heartbeat looks
    seconds old while the loop only waits in select/poll, and that was logged as a stall."""
    frame = sys._current_frames().get(thread_id)
    return frame is not None and frame.f_code.co_filename.endswith("selectors.py")


def watch_stalls(thread_id: int, stop) -> None:
    """Thread body: every 100 ms, compare the heartbeat with the clock; log the stack once per stall (never while
    the loop only waits for something to do, F441)."""
    dumped = 0.0
    while not stop.wait(0.1):
        beat = BEAT["at"]
        if beat and beat != dumped and time.monotonic() - beat > STALL_DUMP_MS / 1000:
            dumped = beat
            if not waiting(thread_id):
                logger.warning(stall_report(thread_id, time.monotonic() - beat))


STEP_LIMIT_S = 10.0  # F199: no part may hold up the stop longer than this (systemd kills Jarvis at 90 s)


def _log_stay_awake(task) -> None:
    """D321: log the start's Stay awake check; a failure is logged, never raised (Jarvis starts anyway)."""
    try:
        if task.result():
            logger.info("no-lock: Stay awake was still on after No-lock's end; turned off")
    except Exception as error:  # an odd Omarchy or systemd answer must not stop the start
        logger.warning("no-lock: couldn't check Stay awake at start: %s", error)


def open_web_ui(page: str = "") -> None:
    """Open the logged-in web UI window (D101) on `page`; the ui.open action calls it from a worker thread."""
    from jarvis.ipc import web

    subprocess.Popen(web.open_command(web.ui_url(page)), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


async def stop_step(name: str, work, limit: float = STEP_LIMIT_S) -> None:
    """One step of the shutdown, given at most `limit` seconds; a step over 0.5 s is logged with its time, so a
    slow stop says which part held it up (F199: a 36 s stop left nothing in the log)."""
    started = time.monotonic()
    try:
        await asyncio.wait_for(work, limit)
    except TimeoutError:
        logger.warning("stop: %s still busy after %g s, left behind", name, limit)
    took = time.monotonic() - started
    if took > 0.5:
        logger.info("stop: %s took %.1f s", name, took)


async def refuse_while_stopping(args: dict, origin: str):
    """Every command's answer once shutdown has begun (F6): nothing new starts while the parts close."""
    raise RuntimeError("Jarvis is shutting down")


CODE_CHECK_S = 60  # F54: how often the code on disk is compared with the code running


def code_stamp() -> float:
    """The newest change time of Jarvis's Python code (main.py and jarvis/), for F54's "restart to update"."""
    root = paths_root()
    return max((file.stat().st_mtime for file in [root / "main.py", *(root / "jarvis").rglob("*.py")]), default=0.0)


def mac_companion(shortcuts):
    """Start the hover bot on a Mac (D306): macos/companion/companion.py, a PySide6 process like Linux's Quickshell
    one. Its windows are Jarvis's own (never closed, moved or read by Jarvis). None when PySide6 isn't installed
    (python setup.py installs it on a Mac); its errors go to the Mac's log folder."""
    import importlib.util
    from pathlib import Path

    if importlib.util.find_spec("PySide6") is None:
        logger.warning("the hover bot needs PySide6 on a Mac: run python setup.py")
        return None
    from jarvis.hands import macos

    keys = shortcuts.current()
    env = {**os.environ, "JARVIS_COMPANION_PLACE": str(paths.folder("data") / "companion.json"),
           "JARVIS_SOCKET": str(ipc.socket_path()), "JARVIS_TALK_KEY": shortcuts.talk_key(),
           "JARVIS_YES_KEY": "+".join(shortcuts.shown(keys.get("yes", "")))}
    log_file = Path.home() / "Library" / "Logs" / "Jarvis" / "hover-bot.log"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    with open(log_file, "a", encoding="utf-8") as errors:
        process = subprocess.Popen([sys.executable, str(paths_root() / "macos" / "companion" / "companion.py")],
                                   env=env, stdout=subprocess.DEVNULL, stderr=errors)
    macos.OWN_PIDS.add(process.pid)
    logger.info("hover bot started (pid %d)", process.pid)
    return process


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
