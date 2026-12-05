"""Update Jarvis to the newest version on GitHub, or go back to the one before (v1.29, D238).

  python update.py              check, and install the update if there is one (you ran it: nothing is asked)
  python update.py --check      only say whether there is one (--json: as JSON, for Jarvis's About page)
  python update.py --rollback   go back to the version before the last update
  jarvis update [--check | --rollback]   the same, from anywhere

Updates come from the `main` branch on GitHub (setting updates.branch). An install is a git clone; an update is a
fast-forward to origin/main (never a merge, never a reset of your changes), then setup.py again (libraries, the voice
for this CPU, models, web UI), then a restart of the Jarvis service (and of the Omarchy bar when the bar panel's
files changed: it keeps the files it loaded). If the new Jarvis isn't up within RESTART_WAIT_S,
the old version comes back the same way. A developer's checkout (another branch, local changes, local commits not on
main) is never updated: it is told why.

Jarvis runs this file in its own short systemd unit (`systemd-run --user`) after your yes, so it survives Jarvis's
restart. Standard library only (and jarvis/core/paths.py, which is too): it must work while the libraries change.
Every run is kept in ~/.jarvis/data/updates.json; the new Jarvis reads the last one and says how it went.
"""

import argparse
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))  # jarvis/core/paths.py, when run as a script
from jarvis.core import paths  # noqa: E402  (standard library only)

REMOTE = "origin"
SERVICE = "jarvis"
FETCH_TIMEOUT_S = 60  # a slow network: give up and say "couldn't reach GitHub", never hang the check
RESTART_WAIT_S = 120  # the new Jarvis must be up (systemd: active, running) by then, else it goes back
SETUP_TIMEOUT_S = 1800  # setup may download a voice model (383 MB) on a slow line
KEEP_RUNS = 30  # updates.json keeps the last 30 runs
BAR_PLUGIN = Path.home() / ".config" / "omarchy" / "plugins" / "jarvis.assistant"  # setup.py --desktop's link
CHANGES_SHOWN = 10


# ---------- git ----------

def git(*args: str, timeout: float = 30) -> str:
    """One git command in the project folder; its output. Raises CalledProcessError on failure."""
    done = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, timeout=timeout,
                          check=True)
    return done.stdout.strip()


def branch_setting() -> str:
    """updates.branch from config.toml ("main" when unset). tomllib: this runs before tomlkit is installed."""
    try:
        with paths.config_file().open("rb") as file:
            return str(tomllib.load(file).get("updates", {}).get("branch") or "main")
    except (OSError, tomllib.TOMLDecodeError):
        return "main"


def version_of(ref: str) -> str:
    """The __version__ in jarvis/__init__.py at a git ref ("" when it can't be read)."""
    try:
        text = git("show", f"{ref}:jarvis/__init__.py")
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return ""
    found = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    return found.group(1) if found else ""


def status(fetch: bool = True) -> dict:
    """Where this install stands. Keys: ok (an update can be installed now, or there is nothing to install),
    why (when it can't be updated), branch, head, remote, behind (commits), ahead, version, new_version, changes (the
    newest titles), count (changes, without merges), checked."""
    want = branch_setting()
    found = {"ok": False, "why": "", "branch": "", "want": want, "head": "", "remote": "", "behind": 0, "ahead": 0,
             "version": "", "new_version": "", "changes": [], "count": 0, "checked": time.time()}
    if not shutil.which("git") or not (ROOT / ".git").exists():
        found["why"] = "this copy of Jarvis isn't a git clone, so it can't update itself"
        return found
    try:
        found.update(branch=git("rev-parse", "--abbrev-ref", "HEAD"), head=git("rev-parse", "HEAD"),
                     version=version_of("HEAD"))
        if fetch:
            git("fetch", "--quiet", REMOTE, want, timeout=FETCH_TIMEOUT_S)
        remote = f"{REMOTE}/{want}"
        found["remote"] = git("rev-parse", remote)
        behind, ahead = git("rev-list", "--left-right", "--count", f"{remote}...HEAD").split()
        found.update(behind=int(behind), ahead=int(ahead), new_version=version_of(remote))
        # the commits' titles, without "Merge pull request …" (main gets its changes through pull requests)
        found["changes"] = [line for line in git("log", "--no-merges", "--format=%s", f"HEAD..{remote}").splitlines()
                            if line][:CHANGES_SHOWN]
        found["count"] = int(git("rev-list", "--count", "--no-merges", f"HEAD..{remote}") or 0)
    except subprocess.TimeoutExpired:
        found["why"] = "GitHub didn't answer in time (no internet?)"
        return found
    except subprocess.CalledProcessError as error:
        found["why"] = f"git failed: {(error.stderr or error.stdout or '').strip()[:200]}"
        return found
    # a developer's checkout: never touched (the owner works on another branch with commits of their own)
    if found["branch"] != want:
        found["why"] = f"you're on branch {found['branch']}; updates come from {want}"
    elif local_changes():
        found["why"] = "this copy has local changes"
    elif found["ahead"]:
        found["why"] = f"this copy has {found['ahead']} commit(s) of its own that aren't on {want}"
    else:
        found["ok"] = True
    return found


def local_changes() -> bool:
    """True if a tracked file was changed here (untracked files, like a local note, don't count)."""
    return bool(git("status", "--porcelain", "--untracked-files=no"))


# ---------- the record of runs (~/.jarvis/data/updates.json) ----------

def history_file() -> Path:
    """~/.jarvis/data/updates.json: {"runs": [...newest last], "offered": the remote commit last offered}."""
    return paths.folder("data") / "updates.json"


def history() -> dict:
    """The record ({"runs": [], "offered": ""} when there is none or it can't be read)."""
    try:
        found = json.loads(history_file().read_text(encoding="utf-8"))
        return found if isinstance(found, dict) else {"runs": []}
    except (OSError, ValueError):
        return {"runs": []}


def record(run: dict) -> None:
    """Add one run to the record (the newest KEEP_RUNS are kept)."""
    found = history()
    found["runs"] = [*found.get("runs", []), run][-KEEP_RUNS:]
    paths.write_text_atomic(history_file(), json.dumps(found, indent=1))


# ---------- the service ----------

def systemctl(*args: str) -> subprocess.CompletedProcess:
    """One `systemctl --user` command (its result; never raises for a non-zero exit)."""
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=120, check=False)


def service_running() -> bool:
    """True if Jarvis runs as the systemd user service (then it is restarted after an update)."""
    return bool(shutil.which("systemctl")) and systemctl("is-active", SERVICE).stdout.strip() == "active"


def wait_ready(limit_s: float = RESTART_WAIT_S) -> bool:
    """After a restart: True once systemd says Jarvis is active and running twice in a row (Type=notify: only after
    Jarvis said READY), False if it failed or didn't get there in time."""
    end, good = time.monotonic() + limit_s, 0
    while time.monotonic() < end:
        state = systemctl("show", SERVICE, "-p", "ActiveState", "-p", "SubState", "--value").stdout.split()
        if state == ["active", "running"]:
            good += 1
            if good >= 2:
                return True
        elif state and state[0] == "failed":
            return False
        else:
            good = 0
        time.sleep(2)
    return False


def set_up(say) -> None:
    """Run setup.py with the new code (libraries, the voice, models, the web UI). Raises if it fails."""
    say("setting up the new version (libraries, voice, models, web UI)")
    subprocess.run([sys.executable, str(ROOT / "setup.py")], cwd=ROOT, check=True, timeout=SETUP_TIMEOUT_S)


def restart(say) -> bool:
    """Restart the service and wait for it. True when the new Jarvis is up (or there is no service to restart)."""
    if not service_running():
        say("Jarvis isn't running as a service: start it again to use the new version (python run.py)")
        return True
    say("restarting Jarvis")
    systemctl("restart", SERVICE)
    return wait_ready()


def refresh_bar(before: str, say) -> None:
    """D244: restart the Omarchy bar when the bar panel's files changed since `before`. The bar keeps the plugin
    files it loaded until it restarts, so a new panel (the update button, for one) would not show until then."""
    if not BAR_PLUGIN.exists() or not shutil.which("omarchy-restart-shell"):
        return  # no bar panel on this computer
    try:
        changed = git("diff", "--name-only", before, "HEAD", "--", "ui/quickshell")
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return
    if changed:
        say("restarting the Omarchy bar so it shows the new Jarvis panel")
        subprocess.run(["omarchy-restart-shell"], capture_output=True, timeout=60, check=False)


# ---------- update and rollback ----------

def apply(say=print) -> dict:
    """Check, and install the update if there is one. Returns the run that was recorded (or the status, when there
    was nothing to do or it couldn't be done)."""
    with lock():
        found = status()
        if not found["ok"]:
            say(f"no update: {found['why']}")
            return found
        if not found["behind"]:
            say(f"Jarvis {found['version']} is up to date")
            return found
        run = {"at": time.time(), "from": found["head"], "to": found["remote"], "from_version": found["version"],
               "to_version": found["new_version"], "changes": found["changes"], "result": "", "why": "",
               "said": False}
        say(f"updating {found['version']} -> {found['new_version']} ({found['behind']} change(s))")
        try:
            git("merge", "--ff-only", "--quiet", found["remote"], timeout=120)
            set_up(say)
            if restart(say):
                run["result"] = "updated"
            else:
                run.update(result="rolled back", why="the new version didn't start")
                go_back(found["head"], say)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as error:
            run.update(result="rolled back", why=f"{type(error).__name__}: {str(error)[:200]}")
            go_back(found["head"], say)
        record(run)
        refresh_bar(found["head"], say)  # rolled back: nothing changed, so nothing restarts
        say(f"{run['result']}" + (f": {run['why']}" if run["why"] else ""))
        return run


def go_back(commit: str, say) -> None:
    """Put the code back to `commit`, set up and restart. Used after a failed update and by --rollback."""
    say(f"going back to {commit[:8]}")
    git("reset", "--keep", commit)  # --keep: refuses rather than throw away a change made meanwhile
    try:
        set_up(say)
    finally:
        restart(say)


def rollback(say=print) -> dict:
    """Go back to the version before the last successful update."""
    with lock():
        last = next((r for r in reversed(history().get("runs", [])) if r.get("result") == "updated"), None)
        if not last:
            say("there is no update to undo")
            return {"result": "", "why": "no update to undo"}
        if git("rev-parse", "HEAD") != last["to"]:
            say("Jarvis has changed since that update, so it isn't undone automatically")
            return {"result": "", "why": "changed since the last update"}
        run = {"at": time.time(), "from": last["to"], "to": last["from"], "from_version": last["to_version"],
               "to_version": last["from_version"], "changes": [], "result": "undone", "why": "", "said": False}
        go_back(last["from"], say)
        record(run)
        refresh_bar(last["to"], say)
        return run


class lock:  # noqa: N801 (used as `with lock():`, like a function)
    """One update at a time (a second one waits for none: it stops with a message)."""

    def __enter__(self):
        """Take ~/.jarvis/data/update.lock or exit."""
        path = paths.folder("data") / "update.lock"
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.file = path.open("w")
        try:
            fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("an update is already running") from None
        return self

    def __exit__(self, *exc):
        """Release the lock."""
        self.file.close()


def main(argv: list[str] | None = None) -> int:
    """The command line (see the top of this file)."""
    parser = argparse.ArgumentParser(description="Update Jarvis from GitHub, or undo the last update")
    parser.add_argument("--check", action="store_true", help="only say whether there is an update")
    parser.add_argument("--json", action="store_true", help="with --check: print the status as JSON")
    parser.add_argument("--no-fetch", action="store_true", help="with --check: don't ask GitHub, use what is known")
    parser.add_argument("--rollback", action="store_true", help="go back to the version before the last update")
    options = parser.parse_args(argv)
    os.chdir(ROOT)
    if options.check:
        found = status(fetch=not options.no_fetch)
        if options.json:
            print(json.dumps(found))
        elif not found["ok"]:
            print(f"No update: {found['why']}")
        elif found["behind"]:
            print(f"Update ready: {found['version']} -> {found['new_version']}")
            print("\n".join(f"  - {line}" for line in found["changes"]))
        else:
            print(f"Jarvis {found['version']} is up to date.")
        return 0
    result = rollback() if options.rollback else apply()
    return 1 if result.get("result") == "rolled back" else 0


if __name__ == "__main__":
    sys.exit(main())
