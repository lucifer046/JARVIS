"""Jarvis's own updates (v1.29, D238): is there one, install it, undo the last one.

    found = update.check()        -> {"ok", "why", "behind", "version", "new_version", "changes", …} (update.py's)
    jarvis.update {}              install the update now: Jarvis restarts in a minute or two       (floor)
    jarvis.update_check {}        "Version 0.1.30 is ready: …" / "Jarvis 0.1.29 is up to date."    (read)
    jarvis.update_undo {}         go back to the version before the last update                    (floor)

The work is done by update.py in the project folder (standard library only), so there is one updater for Jarvis,
the About page and `jarvis update`. Installing restarts Jarvis, so update.py runs in its own short systemd unit
(`systemd-run --user --unit jarvis-update`): a child of Jarvis would be stopped with it. The record of runs is
~/.jarvis/data/updates.json (update.py writes it; services/updates.py marks a run as said).
"""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from jarvis.actions.registry import Spec, register
from jarvis.core import log, paths

logger = log.get("update")
ROOT = Path(__file__).resolve().parents[2]  # the project folder: update.py is here (code, never user data)
UNIT = "jarvis-update"
CHECK_TIMEOUT_S = 90  # update.py's own fetch gives up after 60 s
STATE: dict = {"status": {}}  # the last check, for the About page and "is there an update?"


def python() -> str:
    """The Python to run update.py with: the one the venv was made from, not the venv's own (setup.py may rebuild
    the venv while it runs)."""
    return getattr(sys, "_base_executable", "") or sys.executable


def check(fetch: bool = True) -> dict:
    """Ask update.py where this install stands (fetching from GitHub first). Never raises: a failure is a status
    with ok False and the reason."""
    command = [python(), str(ROOT / "update.py"), "--check", "--json"] + ([] if fetch else ["--no-fetch"])
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=CHECK_TIMEOUT_S, check=True,
                              cwd=ROOT)
        found = json.loads(done.stdout.strip().splitlines()[-1])
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError, ValueError, IndexError) as error:
        found = {"ok": False, "why": f"the update check failed ({type(error).__name__})", "behind": 0,
                 "checked": time.time()}
    STATE["status"] = found
    return found


def history() -> dict:
    """~/.jarvis/data/updates.json: {"runs": [...newest last], "offered": {...}} ({"runs": []} when none)."""
    try:
        found = json.loads((paths.folder("data") / "updates.json").read_text(encoding="utf-8"))
        return found if isinstance(found, dict) else {"runs": []}
    except (OSError, ValueError):
        return {"runs": []}


def save_history(found: dict) -> None:
    """Write the record back (the daemon only marks runs as said and notes what it offered)."""
    paths.write_text_atomic(paths.folder("data") / "updates.json", json.dumps(found, indent=1))


def launch(*extra: str) -> None:
    """Start update.py (with `extra`, e.g. --rollback) where Jarvis's restart can't stop it. Raises if it can't."""
    command = [python(), str(ROOT / "update.py"), *extra]
    if shutil.which("systemd-run"):
        # a transient user unit: outside jarvis.service, so restarting Jarvis doesn't stop the update. Its output
        # goes to the journal (journalctl --user -u jarvis-update); JARVIS_HOME and PATH are passed on
        env = [f"--setenv={name}={os.environ[name]}" for name in ("JARVIS_HOME", "PATH") if os.environ.get(name)]
        subprocess.run(["systemd-run", "--user", f"--unit={UNIT}", "--collect", "--quiet", *env, *command],
                       check=True, capture_output=True, text=True, timeout=30)
    else:  # no systemd: its own session, its output in the log folder
        with (paths.folder("logs") / "update.log").open("a") as out:
            subprocess.Popen(command, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
    logger.info("update started: %s", " ".join(extra) or "install")


# ---------- the actions ----------

def _check_install(args: dict) -> None:
    """F190: say why there is nothing to install before any question is asked."""
    found = STATE["status"] or check()
    if args.get("version") and args["version"] != found.get("new_version"):  # the usertest's example: never this
        raise RuntimeError(f"Version {args['version']} isn't the update that is ready.")
    if not found.get("ok"):
        raise RuntimeError(f"I can't update Jarvis: {found.get('why')}.")
    if not found.get("behind"):
        raise RuntimeError(f"Jarvis {found.get('version')} is already up to date.")


def _install(args: dict) -> str:
    """Start the update: it restarts Jarvis, which then says how it went."""
    launch()
    version = STATE["status"].get("new_version") or "the new version"
    return f"Updating to {version} now, sir. I'll restart in a minute or two."


def _status_words(args: dict) -> str:
    """Check now and say it in one line."""
    found = check()
    if not found.get("ok"):
        return f"I can't update myself here: {found.get('why')}."
    if not found.get("behind"):
        return f"Jarvis {found.get('version')} is up to date, sir."
    count = found.get("count") or found["behind"]
    return (f"Version {found.get('new_version') or 'new'} is ready, sir: {count} change{'s' if count != 1 else ''}. "
            "Say \"update Jarvis\" to install it.")


def _undo(args: dict) -> str:
    """Go back to the version before the last update."""
    if not any(run.get("result") == "updated" for run in history().get("runs", [])):
        raise RuntimeError("There's no update to undo.")
    launch("--rollback")
    return "Going back to the previous version, sir. I'll restart in a minute or two."


register(Spec(kind="jarvis.update", title="Install the Jarvis update (restarts Jarvis)", risk="floor", run=_install,
              check=_check_install, describe=lambda a: "install the Jarvis update and restart",
              args={"version": "optional: install only if this is the version that is ready"},
              example={"version": "0.0.0"}))  # refused by the check: the usertest never installs an update
register(Spec(kind="jarvis.update_check", title="Is there a Jarvis update?", risk="read", run=_status_words,
              describe=lambda a: "check for a Jarvis update", example={}))
register(Spec(kind="jarvis.update_undo", title="Go back to the Jarvis version before the last update", risk="floor",
              run=_undo, describe=lambda a: "undo the last Jarvis update and restart", example={}))
