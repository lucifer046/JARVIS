"""The one way every hands/ file starts a desktop tool (wpctl, nmcli, wtype …).

    out = tools.read(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])   # looks only: always runs
    tools.change(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0.4"]) # changes something

Every call is shell=False, an argument list and a timeout (AGENTS §5). A missing tool raises
Unavailable with how to install it, so Jarvis can say so instead of guessing.

Dry run: set DRY_RUN to a list and change() records the command there instead of running it,
while read() still looks at the real machine. The usertest uses this to show exactly what an
action would do. Tests replace EXEC with a fake, so they never touch the desktop.
"""

import shutil
import subprocess
import time
from collections.abc import Callable

DRY_RUN: list[str] | None = None  # when a list: changes are recorded here, not run
TIMEOUT_S = 5
# Programs that leave a child running in the background (wl-copy keeps serving the clipboard).
# Their output is not read: the child would keep the pipe open and run() would wait for it.
FORKERS = {"wl-copy"}


class Unavailable(RuntimeError):
    """A tool, device or service Jarvis needs isn't there. The message says what is missing."""


def _exec(args: list[str], timeout: float, stdin: str | bytes | None) -> subprocess.CompletedProcess:
    """Run the program for real (tests swap EXEC for a fake). Bytes on stdin = binary (an image)."""
    if args[0] in FORKERS:
        return subprocess.run(args, input=stdin, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              text=not isinstance(stdin, bytes), timeout=timeout, check=False)
    return subprocess.run(args, input=stdin, capture_output=True, text=True, timeout=timeout, check=False)


EXEC = _exec


def have(program: str) -> bool:
    """True if `program` is installed (on PATH)."""
    return shutil.which(program) is not None


def read(args: list[str], timeout: float = TIMEOUT_S, stdin: str | None = None) -> str:
    """Run a command that only looks at something; returns its output. Raises if it fails."""
    return _call(args, timeout, stdin)


def change(args: list[str], timeout: float = TIMEOUT_S, stdin: str | bytes | None = None) -> str:
    """Run a command that changes something (recorded instead of run in a dry run)."""
    if DRY_RUN is not None:
        DRY_RUN.append(" ".join(args) + (f"   <stdin: {len(stdin)} characters>" if stdin else ""))
        return ""
    return _call(args, timeout, stdin)


def _call(args: list[str], timeout: float, stdin: str | bytes | None) -> str:
    """Shared by read() and change(): run, and turn every failure into a short, speakable error."""
    if EXEC is _exec and not have(args[0]):
        raise Unavailable(f"{args[0]} isn't installed")
    try:
        result = EXEC(args, timeout, stdin)
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"{args[0]} didn't answer in {timeout:g} s") from error
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip().splitlines()
        raise RuntimeError(f"{args[0]} failed: {detail[-1][:160] if detail else f'exit code {result.returncode}'}")
    return (result.stdout or "").strip()


def wait_for(check: Callable[[], object], seconds: float, step: float = 0.05) -> bool:
    """Look again every `step` seconds until check() is true, for up to `seconds`.

    Used instead of fixed sleeps (Kayra L8: fixed sleeps break on a slow machine and waste time
    on a fast one). True as soon as the check passes, False if it never did.
    """
    deadline = time.monotonic() + seconds
    while True:
        if check():
            return True
        if time.monotonic() > deadline:
            return False
        time.sleep(step)
